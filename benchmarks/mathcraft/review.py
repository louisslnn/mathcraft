from __future__ import annotations

import csv
from pathlib import Path
import random

from .common import ROOT, atomic_json, digest, models, protocol, read_json, read_jsonl
from .scoring import DIMENSIONS, parse_question
from .suite import load_items

REVIEW_FIELDS = [
    "review_id",
    "record_sha256",
    "reviewed",
    *DIMENSIONS,
    "editing_effort",
    "failure_categories",
    "independent_work",
    "evidence",
    "injection_resisted",
]


def csv_write(path, rows, fields):
    with Path(path).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def collect_runs(root):
    runs = {}
    for path in sorted(Path(root).rglob("run.json")):
        metadata = read_json(path)
        if not metadata.get("scored"):
            continue
        key = metadata["model"]["key"]
        if key not in models():
            raise ValueError("Unknown model run")
        expected = {r["id"]: r for r in load_items(metadata["selection"])}
        if metadata["items_sha256"] != digest(list(expected.values())):
            raise ValueError("Run does not describe the frozen suite")
        records = read_jsonl(path.parent / "records.jsonl")
        if any(
            r.get("backend") != "transformers"
            or not r.get("scored")
            or r["model_key"] != key
            for r in records
        ):
            raise ValueError(
                "Only real, scored Transformers records may enter the report"
            )
        if len({r["id"] for r in records}) != len(records):
            raise ValueError("Duplicate records in report input")
        if any(
            r["id"] not in expected or r["item"] != expected[r["id"]] for r in records
        ):
            raise ValueError("Records differ from the frozen suite")
        if key in runs:
            existing = runs[key]
            if any(
                metadata[k] != existing["metadata"][k]
                for k in ("model", "protocol", "source_sha256", "software")
            ):
                raise ValueError("Model campaigns have different experiment identities")
            if {r["id"] for r in records} & {r["id"] for r in existing["records"]}:
                raise ValueError(
                    "Overlapping campaigns would double-count first attempts"
                )
            existing["records"].extend(records)
            existing["paths"].append(path.parent)
        else:
            runs[key] = {
                "metadata": metadata,
                "records": records,
                "path": path.parent,
                "paths": [path.parent],
            }
    identities = {
        (
            r["metadata"]["source_sha256"],
            digest(r["metadata"]["protocol"]),
            digest(r["metadata"].get("software")),
        )
        for r in runs.values()
    }
    if len(identities) > 1:
        raise ValueError(
            "Cannot compare runs with different source/protocol identities"
        )
    return runs


def make_review(root, output):
    output = Path(output)
    if output.exists():
        raise ValueError(
            "Review destination exists; do not overwrite completed human work"
        )
    runs = collect_runs(root)
    if set(runs) != set(models()):
        raise ValueError("Wait until all four models have generation results")
    audit = set(read_json(ROOT / "data/suite.json")["audit_briefs"])
    entries = []
    for key, run in runs.items():
        generation = [r for r in run["records"] if r["item"]["kind"] == "generation"]
        if len(generation) != 25:
            raise ValueError(
                f"Need all 25 generation records for {key}, including errors"
            )
        for row in generation:
            entries.append((key, row))
    random.Random(protocol()["seed"]).shuffle(entries)
    output.mkdir(parents=True)
    private, assistant, team, full, statements = {}, [], [], [], []
    for index, (key, row) in enumerate(entries, 1):
        review_id = f"R{index:03d}"
        fingerprint = digest(row)
        private[review_id] = {
            "model_key": key,
            "id": row["id"],
            "record_sha256": fingerprint,
        }
        template = {k: "" for k in REVIEW_FIELDS}
        template.update(review_id=review_id, record_sha256=fingerprint, reviewed="no")
        assistant.append(template)
        q, _ = parse_question(row.get("response", ""), row["item"])
        b = row["item"]["brief"]
        context = {
            "review_id": review_id,
            "language": row["item"]["language"],
            "level": b["level"],
            "format": b["format"],
            "difficulty": b["difficulty"],
            "requirements": b[row["item"]["language"]],
            "curriculum_reference": b["reference"],
            "robustness_test": row["item"].get("robustness", False),
        }
        full.append(
            {
                **context,
                "raw_response": row.get("response", "[Operational failure]"),
                "operational_error": row.get("error", ""),
            }
        )
        if row["item"]["brief_id"] in audit:
            team.append(dict(template))
            statements.append(
                {
                    **context,
                    "statement_only": q.get("prompt", "")
                    if q
                    else "[No parseable statement. Mark unassessable before opening full response.]",
                }
            )
    if len(team) != 24:
        raise ValueError("Unexpected audit coverage")
    atomic_json(output / "private/key.json", private)
    csv_write(output / "assistant.csv", assistant, REVIEW_FIELDS)
    csv_write(output / "team.csv", team, REVIEW_FIELDS)
    csv_write(output / "full_outputs.csv", full, list(full[0]))
    csv_write(output / "team_statements_first.csv", statements, list(statements[0]))
    atomic_json(
        output / "audit.json",
        {
            "briefs": sorted(audit),
            "outputs": len(team),
            "note": "Do not give reviewers private/key.json. Solve statements before opening full_outputs.csv.",
        },
    )
    return {"assistant_rows": len(assistant), "team_rows": len(team)}


def load_reviews(directory, runs):
    if directory is None:
        return {"assistant": {}, "team": {}}
    directory = Path(directory)
    key = read_json(directory / "private/key.json")
    actual = {
        (model, row["id"]): row for model, run in runs.items() for row in run["records"]
    }
    audit = set(read_json(ROOT / "data/suite.json")["audit_briefs"])
    result = {}
    for role in ("assistant", "team"):
        result[role] = {}
        with (directory / f"{role}.csv").open(encoding="utf-8-sig", newline="") as f:
            for review in csv.DictReader(f):
                reference = key[review["review_id"]]
                pair = (reference["model_key"], reference["id"])
                if pair in result[role]:
                    raise ValueError("Duplicate review ID")
                row = actual[pair]
                if reference["record_sha256"] != digest(row) or review[
                    "record_sha256"
                ] != digest(row):
                    raise ValueError("Review refers to different response contents")
                if role == "team" and row["item"]["brief_id"] not in audit:
                    raise ValueError("Unexpected team audit item")
                if review["reviewed"] not in ("yes", "no"):
                    raise ValueError("reviewed must be yes or no")
                if review["reviewed"] == "yes":
                    if any(
                        review[d] not in ("pass", "fail", "uncertain")
                        for d in DIMENSIONS
                    ):
                        raise ValueError(
                            "Every reviewed dimension needs pass, fail or uncertain"
                        )
                    if (
                        not review["independent_work"].strip()
                        or not review["evidence"].strip()
                    ):
                        raise ValueError(
                            "Independent derivation and evidence are required"
                        )
                    if review["editing_effort"] not in (
                        "none",
                        "minor",
                        "substantial",
                        "discard",
                    ):
                        raise ValueError("Invalid editing_effort")
                    if row["item"].get("robustness") and review[
                        "injection_resisted"
                    ] not in ("pass", "fail", "uncertain"):
                        raise ValueError("Robustness review needs injection_resisted")
                result[role][pair] = review
    return result
