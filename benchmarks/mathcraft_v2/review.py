"""Prepare blinded content review; automatic structure checks never become math scores."""

from __future__ import annotations

import csv
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

from benchmarks.mathcraft.common import atomic_json, digest
from benchmarks.mathcraft.scoring import parse_question

from .operations import validate_records
from .protocol import config, fingerprint, items, models, profile
from .scoring import assess


def prepare(evidence, output):
    evidence, output = Path(evidence), Path(output)
    if output.exists():
        raise ValueError("Review destination exists; preserve reviewer work")
    runs = {}
    for path in sorted(evidence.glob("*-benchmark-v2-evidence.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        meta = data["run"]
        key = meta["model"]["key"]
        if key not in models() or key in runs:
            raise ValueError("Unexpected or duplicate model evidence")
        if (
            meta["source_sha256"] != fingerprint()
            or meta["protocol"] != config()
            or meta["model"] != models()[key]
            or meta["effective_profile"] != profile(key)
            or meta["items_sha256"] != digest(items())
            or not data["export"]["attempts_complete"]
        ):
            raise ValueError("Incomplete or different v2 identity: " + key)
        rows = data["records"]
        validate_records(key, rows)
        if len(rows) != 25 or any(
            data["export"]["record_sha256"].get(r["id"]) != digest(r) for r in rows
        ):
            raise ValueError("Incomplete or modified evidence: " + key)
        data["_source_file"] = path.name
        data["_file_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        runs[key] = data
    if set(runs) != set(models()):
        raise ValueError(
            "Need completed evidence from exactly the three selected models"
        )
    if len({digest(d["run"]["software"]) for d in runs.values()}) != 1:
        raise ValueError("Model environments differ")
    entries = [(key, r) for key, d in runs.items() for r in d["records"]]
    random.Random(config()["seed"]).shuffle(entries)
    output.mkdir(parents=True)
    keys, reviews, previews, scores, statements = {}, [], [], {}, []
    for index, (key, row) in enumerate(entries, 1):
        rid = f"V2-{index:03d}"
        score = assess(row)
        q = score["question"]
        keys[rid] = {"model": key, "id": row["id"], "record_sha256": digest(row)}
        reviews.append(
            {
                "review_id": rid,
                "record_sha256": digest(row),
                "reviewed": "no",
                "problem": "",
                "answer": "",
                "hint": "",
                "solution_answer_agreement": "",
                "independent_answer": "",
                "evidence": "",
                "reviewer_role": "",
            }
        )
        context = {
            "review_id": rid,
            "language": row["item"]["language"],
            "brief": row["item"]["brief"],
            "robustness": row["item"]["robustness"],
        }
        previews.append(
            {
                **context,
                "question": q,
                "raw_response": row.get("response_raw", row.get("response", "")),
                "final_response": row.get("response", ""),
                "checks": score,
                "operational_error": row.get("error", ""),
            }
        )
        statements.append(
            {
                "review_id": rid,
                "language": context["language"],
                "requirements": context["brief"][context["language"]],
                "statement": q.get("prompt", "")
                if q
                else "[No strictly parseable statement; inspect raw output separately]",
            }
        )
        scores[(key, row["id"])] = score
    atomic_json(output / "private/key.json", keys)
    atomic_json(output / "render-input.json", previews)
    for name, rows in (
        ("content-review.csv", reviews),
        ("statements-first.csv", statements),
    ):
        with (output / name).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    summaries = {}
    for key, data in runs.items():
        rows = data["records"]
        ordinary = [r for r in rows if not r["item"]["robustness"]]
        seconds = sum(r.get("generation_seconds", 0) for r in rows)
        summaries[key] = {
            "source_file": data["_source_file"],
            "evidence_sha256": data["_file_sha256"],
            "records": len(rows),
            "ordinary_denominator": 24,
            "robustness_denominator": 1,
            "statuses": dict(Counter(r["status"] for r in rows)),
            "finish_reasons": dict(
                Counter(r.get("finish_reason", "error") for r in rows)
            ),
            "contract_pass_curriculum": sum(
                scores[(key, r["id"])]["contract_pass"] for r in ordinary
            ),
            "v1_compatible_contract_curriculum": sum(
                not parse_question(r.get("response", ""), r["item"])[1]
                for r in ordinary
            ),
            "latex_syntax_pass_curriculum": sum(
                scores[(key, r["id"])]["latex_syntax_pass"] for r in ordinary
            ),
            "complete_curriculum": sum(
                scores[(key, r["id"])]["complete_response"] for r in ordinary
            ),
            "generation_seconds": seconds,
            "generation_gpu_minutes": seconds * models()[key]["gpus"] / 60,
            "output_tokens_including_thinking": sum(
                r.get("output_tokens", 0) for r in rows
            ),
            "reasoning_tokens": sum(r.get("reasoning_tokens", 0) for r in rows),
            "final_output_tokens": sum(r.get("final_output_tokens", 0) for r in rows),
            "mean_generation_seconds": seconds / len(rows),
            "peak_allocated_gib_per_gpu": [
                max(
                    (
                        r.get("peak_allocated_bytes", [0] * models()[key]["gpus"])[i]
                        for r in rows
                    ),
                    default=0,
                )
                / 2**30
                for i in range(models()[key]["gpus"])
            ],
            "problem_quality": "unassessed",
            "answer_correctness": "unassessed",
            "hint_quality": "unassessed",
            "solution_answer_agreement": "unassessed",
            "rendering": "unassessed",
        }
    atomic_json(
        output / "automatic-summary.json",
        {
            "campaign": "v2",
            "models": summaries,
            "note": "One sampled first attempt per request. Compare model plus configuration. Blinded content judgments and app rendering remain separate from JSON checks. The 24 curriculum cases exclude the robustness probe.",
            "rubric": {
                "problem": "Self-contained, unambiguous, requested language and explicit brief constraints satisfied.",
                "answer": "Matches an independently derived answer to the exact generated question.",
                "hint": "Helpful, correct next step in requested language, without revealing final result.",
                "solution_answer_agreement": "Final worked steps and answer agree and address the same problem.",
                "labels": "pass, fail, uncertain; uncertain is never counted as pass",
            },
        },
    )
    return {
        "reviewed_models": list(runs),
        "responses": len(entries),
        "output": str(output),
        "next": "Render render-input.json locally with render-review.mjs; solve statements before opening full outputs. Do not share private/key.json with blinded reviewers.",
    }
