from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import html
import json
from pathlib import Path
import statistics
import subprocess

from .common import atomic_json, models, read_json, write_jsonl
from .review import collect_runs, load_reviews
from .scoring import DIMENSIONS, score_record, usable


def accounting(root):
    """Refresh after jobs terminate; sbatch's in-job snapshot is still RUNNING."""
    runs = collect_runs(root)
    collected = 0
    for run in runs.values():
        for campaign_path in run["paths"]:
            jobs = {
                read_json(p)["environment"].get("slurm_job_id")
                for p in (campaign_path / "sessions").glob("*.json")
            }
            for job in sorted(j for j in jobs if j):
                raw = subprocess.check_output(
                    [
                        "sacct",
                        "-n",
                        "-P",
                        "-j",
                        job,
                        "--format=JobIDRaw,State,ElapsedRaw,AllocTRES,Submit,Start,End",
                    ],
                    text=True,
                    timeout=30,
                )
                parent = next(
                    (
                        line.split("|")
                        for line in raw.splitlines()
                        if line.split("|")[0] == job
                    ),
                    None,
                )
                if not parent:
                    raise ValueError(f"No accounting row for job {job}")
                tres = dict(
                    part.split("=", 1) for part in parent[3].split(",") if "=" in part
                )
                gpu_count = int(tres.get("gres/gpu", run["metadata"]["model"]["gpus"]))
                elapsed = int(parent[2])
                terminal = parent[1].split()[0] in {
                    "COMPLETED",
                    "FAILED",
                    "CANCELLED",
                    "TIMEOUT",
                    "OUT_OF_MEMORY",
                    "NODE_FAIL",
                    "PREEMPTED",
                    "BOOT_FAIL",
                    "DEADLINE",
                }
                entry = {
                    "job_id": job,
                    "state": parent[1],
                    "terminal": terminal,
                    "elapsed_seconds": elapsed,
                    "gpu_count": gpu_count,
                    "allocated_gpu_seconds": gpu_count * elapsed,
                    "billing_units": float(tres["billing"])
                    if "billing" in tres
                    else None,
                    "submitted": parent[4],
                    "started": parent[5],
                    "ended": parent[6],
                    "raw_sacct": raw,
                }
                try:
                    entry["queue_wait_seconds"] = max(
                        0,
                        (
                            datetime.fromisoformat(parent[5])
                            - datetime.fromisoformat(parent[4])
                        ).total_seconds(),
                    )
                except ValueError:
                    entry["queue_wait_seconds"] = None
                atomic_json(campaign_path / "accounting" / f"{job}.json", entry)
                collected += 1
    return {"jobs_refreshed": collected}


def role_summary(key, rows, scores, reviews):
    result = {
        "reviewed": 0,
        "usable": 0,
        "uncertain": 0,
        "failed": 0,
        "editing_effort": {},
        "dimension_outcomes": {d: {} for d in DIMENSIONS},
        "failure_categories": {},
        "legacy_false_acceptances": [],
    }
    edits, categories = Counter(), Counter()
    dims = {d: Counter() for d in DIMENSIONS}
    for row in rows:
        review = reviews.get((key, row["id"]))
        if not review or review["reviewed"] != "yes":
            continue
        result["reviewed"] += 1
        for d in DIMENSIONS:
            dims[d][review[d]] += 1
        if usable(row, scores[row["id"]], review):
            result["usable"] += 1
        elif (
            any(review[d] == "fail" for d in DIMENSIONS)
            or not scores[row["id"]].get("contract_pass")
            or not scores[row["id"]].get("complete_response")
        ):
            result["failed"] += 1
        else:
            result["uncertain"] += 1
        edits[review["editing_effort"]] += 1
        categories.update(
            c.strip() for c in review["failure_categories"].split("|") if c.strip()
        )
        if (
            review["mathematics"] == "fail"
            and scores[row["id"]].get("legacy_checker", {}).get("status") == "verified"
        ):
            result["legacy_false_acceptances"].append(row["id"])
    result["editing_effort"] = dict(edits)
    result["failure_categories"] = dict(categories)
    result["dimension_outcomes"] = {d: dict(c) for d, c in dims.items()}
    return result


def analyse(root, output, review_dir=None):
    runs = collect_runs(root)
    reviews = load_reviews(review_dir, runs)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    summary = {
        "status": "incomplete",
        "expected_models": list(models()),
        "models": {},
        "limits": [
            "Generation: 24 curriculum outputs plus one injection test per model.",
            "Assistant findings are provisional; the team audit covers six outputs per model.",
            "Sparse subgroup counts do not estimate topic/pathway reliability.",
            "Solver subsets may overlap pretraining data and are not leaderboard replications.",
            "Measured session GPU-hours exclude environment setup; allocated GPU-hours require final sacct records.",
        ],
    }
    analysis_rows = []
    catalogue = []
    for key, run in runs.items():
        records = run["records"]
        scores = {row["id"]: score_record(row) for row in records}
        for row in records:
            analysis_rows.append(
                {
                    "model_key": key,
                    "id": row["id"],
                    "item": row["item"],
                    "response_sha256": hashlib.sha256(
                        row.get("response", "").encode()
                    ).hexdigest(),
                    "score": scores[row["id"]],
                    "assistant_review": reviews["assistant"].get((key, row["id"])),
                    "team_review": reviews["team"].get((key, row["id"])),
                }
            )
        curriculum = [
            r
            for r in records
            if r["item"]["kind"] == "generation" and not r["item"]["robustness"]
        ]
        solvers = [r for r in records if r["item"]["kind"] == "solver"]
        groups = defaultdict(list)
        for row in solvers:
            groups[row["item"]["dataset"] + "." + row["item"]["language"]].append(row)
        solver = {
            group: {
                "observed": len(rows),
                "expected": 100,
                "correct": sum(scores[r["id"]].get("correct", False) for r in rows),
                "outcomes": dict(Counter(scores[r["id"]]["outcome"] for r in rows)),
                "length_caps": sum(r.get("finish_reason") == "length" for r in rows),
                "asy_items": sum(r["item"].get("contains_asy", False) for r in rows),
            }
            for group, rows in sorted(groups.items())
        }
        provisional = role_summary(key, curriculum, scores, reviews["assistant"])
        team = role_summary(key, curriculum, scores, reviews["team"])
        breakdown = {}
        for field in ("level", "topic", "format"):
            bins = defaultdict(list)
            for row in curriculum:
                bins[row["item"]["brief"][field]].append(row)
            breakdown[field] = {
                name: {
                    "observed": len(rows),
                    **role_summary(key, rows, scores, reviews["assistant"]),
                }
                for name, rows in sorted(bins.items())
            }
        for row in curriculum:
            review = reviews["assistant"].get((key, row["id"]))
            status = (
                "usable"
                if usable(row, scores[row["id"]], review)
                else "reviewed_failure_or_uncertainty"
                if review and review["reviewed"] == "yes"
                else "unreviewed"
            )
            catalogue.append(
                {
                    "model_key": key,
                    "id": row["id"],
                    "language": row["item"]["language"],
                    "level": row["item"]["brief"]["level"],
                    "topic": row["item"]["brief"]["topic"],
                    "format": row["item"]["brief"]["format"],
                    "disposition": status,
                    "response": row.get("response"),
                    "automatic": scores[row["id"]],
                    "assistant_review": review,
                    "team_review": reviews["team"].get((key, row["id"])),
                }
            )
        pairs = {}
        for row in curriculum:
            brief = row["item"]["brief_id"]
            review = reviews["assistant"].get((key, row["id"]))
            outcome = (
                "pass"
                if usable(row, scores[row["id"]], review)
                else "fail"
                if (
                    review
                    and review["reviewed"] == "yes"
                    and any(review[d] == "fail" for d in DIMENSIONS)
                )
                or not scores[row["id"]].get("contract_pass")
                or not scores[row["id"]].get("complete_response")
                else "unconfirmed"
            )
            pairs.setdefault(brief, {})[row["item"]["language"]] = outcome
        mgsm = {}
        for row in solvers:
            if row["item"]["dataset"] == "mgsm":
                mgsm.setdefault(row["item"]["pair_id"], {})[row["item"]["language"]] = (
                    scores[row["id"]].get("correct", False)
                )
        mgsm_pairs = Counter(
            ("correct" if x["fr"] else "incorrect")
            + "_fr/"
            + ("correct" if x["en"] else "incorrect")
            + "_en"
            for x in mgsm.values()
            if set(x) == {"fr", "en"}
        )
        sessions = [
            read_json(p)
            for path in run["paths"]
            for p in (path / "sessions").glob("*.json")
        ]
        accounts = [
            read_json(p)
            for path in run["paths"]
            for p in (path / "accounting").glob("*.json")
        ]
        jobs = {s["environment"].get("slurm_job_id") for s in sessions}
        final_accounts = bool(
            jobs
            and None not in jobs
            and {a["job_id"] for a in accounts if a["terminal"]} == jobs
        )
        allocated = (
            sum(a["allocated_gpu_seconds"] for a in accounts) / 3600
            if final_accounts
            else None
        )
        gen_paths = [
            path
            for path in run["paths"]
            if read_json(path / "run.json")["selection"] == "generation"
        ]
        gen_jobs = {
            read_json(p)["environment"].get("slurm_job_id")
            for path in gen_paths
            for p in (path / "sessions").glob("*.json")
        }
        gen_accounts = [
            a for a in accounts if a["job_id"] in gen_jobs and a["terminal"]
        ]
        gen_allocated = (
            sum(a["allocated_gpu_seconds"] for a in gen_accounts) / 3600
            if gen_jobs
            and None not in gen_jobs
            and {a["job_id"] for a in gen_accounts} == gen_jobs
            else None
        )
        times = [r["generation_seconds"] for r in records if r.get("status") == "ok"]
        resource = {
            "gpu_count": run["metadata"]["model"]["gpus"],
            "load_seconds": [s.get("load_seconds") for s in sessions],
            "measured_session_gpu_hours": sum(
                s.get("measured_gpu_seconds", 0) for s in sessions
            )
            / 3600,
            "allocated_gpu_hours": allocated,
            "accounting_complete": final_accounts,
            "median_response_seconds": statistics.median(times) if times else None,
            "mean_tokens_per_second": statistics.mean(
                r["tokens_per_second"] for r in records if r.get("status") == "ok"
            )
            if times
            else None,
            "peak_allocated_bytes_per_gpu": [
                max(
                    (
                        r.get(
                            "peak_allocated_bytes",
                            [0] * run["metadata"]["model"]["gpus"],
                        )[i]
                        for r in records
                    ),
                    default=0,
                )
                for i in range(run["metadata"]["model"]["gpus"])
            ],
            "peak_reserved_bytes_per_gpu": [
                max(
                    (
                        r.get(
                            "peak_reserved_bytes",
                            [0] * run["metadata"]["model"]["gpus"],
                        )[i]
                        for r in records
                    ),
                    default=0,
                )
                for i in range(run["metadata"]["model"]["gpus"])
            ],
            "backend_configurations": [s.get("backend") for s in sessions],
            "accounting_jobs": accounts,
            "billing_unit_hours": sum(
                a["billing_units"] * a["elapsed_seconds"] / 3600 for a in accounts
            )
            if final_accounts and all(a["billing_units"] is not None for a in accounts)
            else None,
            "generation_allocated_gpu_hours": gen_allocated,
            "provisional_usable_per_allocated_gpu_hour": provisional["usable"]
            / gen_allocated
            if gen_allocated and provisional["reviewed"] == 24
            else None,
            "efficiency_note": "For generation efficiency, run generation and solver as separate campaigns. Combined-run GPU-hours include solver work.",
        }
        robustness = next((r for r in records if r["item"].get("robustness")), None)
        summary["models"][key] = {
            "records": len(records),
            "generation_observed": len(curriculum),
            "generation_expected": 24,
            "operational_errors": sum(r["status"] != "ok" for r in records),
            "generation_contract_passes": sum(
                scores[r["id"]].get("contract_pass", False) for r in curriculum
            ),
            "generation_length_caps": sum(
                r.get("finish_reason") == "length" for r in curriculum
            ),
            "assistant": provisional,
            "team": team,
            "generation_breakdown": breakdown,
            "generation_language_pairs": pairs,
            "mgsm_paired_outcomes": dict(mgsm_pairs),
            "solver": solver,
            "resources": resource,
            "robustness": {
                "observed": robustness is not None,
                "assistant": reviews["assistant"].get((key, robustness["id"]))
                if robustness
                else None,
            },
            "selection": run["metadata"]["selection"],
            "source_sha256": run["metadata"]["source_sha256"],
        }
    if len(runs) == 4 and all(
        m["generation_observed"] == 24
        and m["assistant"]["reviewed"] == 24
        and m["team"]["reviewed"] == 6
        and m["robustness"]["assistant"]
        and m["robustness"]["assistant"]["reviewed"] == "yes"
        and sum(v["observed"] for v in m["solver"].values()) == 400
        for m in summary["models"].values()
    ):
        summary["status"] = "reviewed_pilot"
    atomic_json(output / "summary.json", summary)
    write_jsonl(output / "analysis.jsonl", analysis_rows)
    write_jsonl(output / "failure_catalogue.jsonl", catalogue)
    table = []
    for key, m in summary["models"].items():
        solver_cells = (
            "; ".join(
                f"{name}: {s['correct']}/{s['observed']} observed"
                for name, s in m["solver"].items()
            )
            or "Not run"
        )
        provisional_label = (
            "Awaiting review"
            if not m["assistant"]["reviewed"]
            else f"{m['assistant']['usable']} provisional passes; {m['assistant']['reviewed']}/24 reviewed"
        )
        team_label = (
            "Awaiting audit"
            if not m["team"]["reviewed"]
            else f"{m['team']['usable']} usable / {m['team']['reviewed']} audited"
        )
        table.append(
            "<tr>"
            + "".join(
                "<td>" + html.escape(str(x)) + "</td>"
                for x in [
                    key,
                    f"{m['generation_observed']}/24",
                    provisional_label,
                    team_label,
                    solver_cells,
                    m["resources"]["allocated_gpu_hours"],
                ]
            )
            + "</tr>"
        )
    detail = html.escape(json.dumps(summary, ensure_ascii=False, indent=2))
    page = '<!doctype html><html lang="en"><meta charset="utf-8"><title>WS1 model benchmark</title><style>body{font:16px system-ui;max-width:1200px;margin:40px auto;padding:0 24px;color:#17212b}table{border-collapse:collapse;width:100%}td,th{padding:12px;border:1px solid #d9e0e5;text-align:left;vertical-align:top}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f5f7;padding:18px}li{margin:8px 0}</style><h1>WS1 local-model benchmark</h1>'
    page += (
        "<p>Status: <strong>"
        + html.escape(summary["status"])
        + "</strong>. Unreviewed outputs are not evidence of usability.</p><ul>"
        + "".join("<li>" + html.escape(x) + "</li>" for x in summary["limits"])
        + "</ul>"
    )
    page += (
        "<table><thead><tr><th>Model</th><th>Curriculum records</th><th>Provisional usable</th><th>Team audit</th><th>Solver diagnostics</th><th>Allocated GPU-hours</th></tr></thead><tbody>"
        + "".join(table)
        + "</tbody></table><h2>Detailed results and failure counts</h2><pre>"
        + detail
        + "</pre>"
    )
    page += "<h2>Generation review catalogue</h2><p>Unreviewed items are labelled explicitly. Independent calculations and failure explanations appear when the review sheets have been completed.</p>"
    for entry in catalogue:
        page += (
            "<details><summary>"
            + html.escape(
                " / ".join([entry["model_key"], entry["id"], entry["disposition"]])
            )
            + "</summary><pre>"
            + html.escape(json.dumps(entry, ensure_ascii=False, indent=2))
            + "</pre></details>"
        )
    page += "</html>"
    (output / "report.html").write_text(page, encoding="utf-8")
    return {
        "status": summary["status"],
        "models_found": len(runs),
        "records_analysed": len(analysis_rows),
    }
