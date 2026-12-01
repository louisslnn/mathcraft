"""Small, standard-library-only operations safe for login-node submission/export."""

from __future__ import annotations

import csv
import hashlib
import io
import os
import subprocess
from pathlib import Path

from benchmarks.mathcraft.common import (
    atomic_json,
    digest,
    exclusive_lock,
    read_json,
    read_jsonl,
)

from .protocol import (
    config,
    fingerprint,
    items,
    messages,
    models,
    profile,
    request_seed,
)
from .runner import append_record, identity

TERMINAL = {
    "COMPLETED",
    "FAILED",
    "CANCELLED",
    "TIMEOUT",
    "OUT_OF_MEMORY",
    "NODE_FAIL",
    "PREEMPTED",
    "BOOT_FAIL",
    "DEADLINE",
    "REVOKED",
}


def paths(work):
    work = Path(work).expanduser().resolve()
    legacy = Path(os.environ["SCRATCH"]) / "mathcraft/benchmark-v1"
    if work == legacy.resolve() or legacy.resolve() in work.parents:
        raise ValueError("v2 must be outside the preserved v1 campaign")
    return work, legacy


def inspect(work):
    work, legacy = paths(work)
    lock = legacy / "environment.narval.json"
    if not lock.is_file() or not (legacy / "bootstrap/bin/activate").is_file():
        raise ValueError(
            "Missing working v1 environment; do not install or download automatically"
        )
    plan = []
    for key, spec in models().items():
        folder = legacy / "models" / key
        stamp = read_json(folder / "mathcraft-stage.json")
        if (
            stamp.get("repo") != spec["repo"]
            or stamp.get("revision") != spec["revision"]
            or not stamp.get("weights_present")
        ):
            raise ValueError("Missing or mismatched staged weights: " + key)
        index = read_json(folder / "model.safetensors.index.json")
        shards = sorted(set(index["weight_map"].values()))
        if not shards or any(
            not (folder / name).is_file() or (folder / name).stat().st_size == 0
            for name in shards
        ):
            raise ValueError("Missing model shards: " + key)
        out = work / "results/generation" / key
        if (out / "run.json").exists() and read_json(out / "run.json") != identity(
            key, lock
        ):
            raise ValueError("Existing v2 identity differs for " + key)
        rows = read_jsonl(out / "records.jsonl")
        validate_records(key, rows)
        if rows and not (out / "run.json").exists():
            raise ValueError("Records lack their run identity: " + key)
        plan.append(
            {
                **spec,
                "recorded": len(rows),
                "complete": len(rows) == len(items()),
                "output": str(out),
                "profile": profile(key),
            }
        )
    return {
        "work": str(work),
        "legacy_read_only": str(legacy),
        "source_sha256": fingerprint(),
        "requests_per_model": len(items()),
        "models": plan,
    }


def validate_records(key, rows):
    expected = {item["id"]: item for item in items()}
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)) or set(ids) - set(expected):
        raise ValueError("Duplicate or unexpected first attempts: " + key)
    for row in rows:
        if (
            row["item"] != expected[row["id"]]
            or row["messages"] != messages(expected[row["id"]])
            or row["seed"] != request_seed(row["id"])
            or row["attempt"] != 1
            or row["model_key"] != key
            or row["campaign"] != "v2"
            or row["backend"] != "transformers"
            or row["scored"] is not True
            or row["effective_profile"] != profile(key)
            or row["status"] not in ("ok", "error")
        ):
            raise ValueError(
                "Saved attempt differs from frozen v2 request: " + row["id"]
            )


def submit(work):
    work, _legacy = paths(work)
    work.mkdir(parents=True, exist_ok=True)
    result = []
    with exclusive_lock(work / "submission.lock"):
        plan = inspect(work)
        logs = work / "logs"
        logs.mkdir(exist_ok=True)
        for spec in plan["models"]:
            key = spec["key"]
            name = "mc-v2-" + key
            active = subprocess.check_output(
                [
                    "squeue",
                    "--noheader",
                    "--user",
                    os.environ["USER"],
                    "--name",
                    name,
                    "--format=%A",
                ],
                text=True,
            ).split()
            if active:
                result.append(
                    {"model": key, "state": "already_queued_or_running", "jobs": active}
                )
                continue
            if spec["complete"]:
                result.append(
                    {"model": key, "state": "all_first_attempts_already_recorded"}
                )
                continue
            env = dict(os.environ, MATHCRAFT_V2_WORK=str(work), MATHCRAFT_MODEL=key)
            job = subprocess.check_output(
                [
                    "sbatch",
                    "--parsable",
                    "--account=def-nikkilob",
                    "--nodes=1",
                    "--ntasks=1",
                    f"--gpus-per-node=a100:{spec['gpus']}",
                    f"--cpus-per-task={spec['cpus']}",
                    f"--mem={spec['ram_gb']}G",
                    f"--time={config()['slurm_hours']}:00:00",
                    "--export=ALL",
                    f"--chdir={work}/repo",
                    f"--job-name={name}",
                    f"--output={logs}/%x-%j.out",
                    str(work / "repo/benchmarks/mathcraft_v2/narval/job.sh"),
                ],
                env=env,
                text=True,
            ).strip()
            entry = {
                "model": key,
                "state": "submitted",
                "slurm_job_id": job,
                "remaining": 25 - spec["recorded"],
            }
            append_record(work / "submitted-jobs.jsonl", entry)
            result.append(entry)
    return result


def export(work, key, allow_incomplete=False):
    work, legacy = paths(work)
    if key not in models():
        raise ValueError("Model excluded from v2")
    folder = work / "results/generation" / key
    meta = read_json(folder / "run.json")
    if meta != identity(key, legacy / "environment.narval.json"):
        raise ValueError("Run identity differs from current v2 package")
    rows = read_jsonl(folder / "records.jsonl")
    validate_records(key, rows)
    sessions = [read_json(p) for p in sorted((folder / "sessions").glob("*.json"))]
    known = {s["id"] for s in sessions}
    if any(r["session_id"] not in known for r in rows):
        raise ValueError("An attempt lacks its original session evidence")
    jobs = sorted(
        {
            s["environment"]["slurm_job_id"]
            for s in sessions
            if s["environment"].get("slurm_job_id")
        }
    )
    accounting = (
        subprocess.check_output(
            [
                "sacct",
                "-j",
                ",".join(jobs),
                "--parsable2",
                "--format=JobID%50,State%30,ExitCode,Elapsed,AllocTRES%500,Start,End",
            ],
            text=True,
        )
        if jobs
        else ""
    )
    parents = [
        r
        for r in csv.DictReader(io.StringIO(accounting), delimiter="|")
        if r["JobID"] in jobs
    ]
    terminal = (
        len(parents) == len(jobs)
        and bool(jobs)
        and all(r["State"].split()[0].split("+")[0] in TERMINAL for r in parents)
    )
    # A killed process cannot finalize its session JSON. Slurm is authoritative
    # after a resumed job finishes; preserve stale session state as evidence.
    complete = len(rows) == len(items()) and terminal
    if not complete and not allow_incomplete:
        raise ValueError(
            f"{key}: incomplete or still running ({len(rows)}/25 records). Wait for terminal Slurm states; --allow-incomplete is for diagnostics only."
        )
    payload = {
        "run": meta,
        "sessions": sessions,
        "records": rows,
        "slurm": accounting,
        "export": {
            "attempts_complete": complete,
            "all_generations_ok": complete and all(r["status"] == "ok" for r in rows),
            "expected_records": len(items()),
            "recorded": len(rows),
            "record_sha256": {r["id"]: digest(r) for r in rows},
        },
    }
    destination = work / "exports" / (key + "-benchmark-v2-evidence.json")
    atomic_json(destination, payload)
    return {
        "file": str(destination),
        "attempts_complete": complete,
        "recorded": len(rows),
        "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
    }
