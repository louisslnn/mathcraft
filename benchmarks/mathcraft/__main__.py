from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

from .common import ROOT, REPO, digest, models, read_json, source_fingerprint
from .suite import load_items


def submit(args):
    import os

    model = models()[args.model]
    work = Path(args.work).expanduser().resolve()
    logs = work / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    if not args.smoke:
        for key in models():
            smoke_path = work / "results/smoke" / key
            from .common import read_jsonl

            meta = read_json(smoke_path / "run.json")
            rows = read_jsonl(smoke_path / "records.jsonl")
            if (
                meta["source_sha256"] != source_fingerprint()
                or len(rows) != 2
                or any(r["status"] != "ok" for r in rows)
            ):
                raise ValueError(f"Missing/stale successful smoke test: {key}")
        if not (work / "environment.narval.json").exists():
            raise ValueError("Missing frozen Narval environment")
    env = dict(
        os.environ,
        MATHCRAFT_WORK=str(work),
        MATHCRAFT_MODEL=args.model,
        MATHCRAFT_SELECTION=args.suite,
        MATHCRAFT_SMOKE="1" if args.smoke else "0",
    )
    hours = args.hours or (
        0.5 if args.smoke else 2 if args.suite == "generation" else 8
    )
    minutes = max(1, round(hours * 60))
    command = [
        "sbatch",
        "--parsable",
        "--account=def-nikkilob",
        "--nodes=1",
        "--ntasks=1",
        f"--gpus-per-node=a100:{model['gpus']}",
        f"--cpus-per-task={model['cpus']}",
        f"--mem={model['ram_gb']}G",
        f"--time={minutes}",
        f"--job-name=mc-{args.model}-{'smoke' if args.smoke else args.suite}",
        "--export=ALL",
        f"--chdir={REPO}",
        f"--output={logs}/%x-%j.out",
        str(ROOT / "narval/job.sh"),
    ]
    result = subprocess.check_output(command, env=env, text=True).strip()
    return {
        "slurm_job_id": result,
        "model": args.model,
        "smoke": args.smoke,
        "time_limit_minutes": minutes,
    }


def main():
    parser = argparse.ArgumentParser(
        description="WS1 reproducible local-model benchmark; run from repository root."
    )
    subs = parser.add_subparsers(dest="command", required=True)
    p = subs.add_parser(
        "prepare", help="Download and freeze public diagnostic subsets (no models)"
    )
    p.add_argument("--cache", type=Path, default=ROOT / "cache/datasets")
    subs.add_parser("validate", help="Check the frozen suite and reference answers")
    p = subs.add_parser(
        "stage", help="Download pinned model/tokenizer artifacts on an online node"
    )
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--model", choices=list(models()), action="append")
    p.add_argument("--tokenizers-only", action="store_true")
    p = subs.add_parser(
        "preflight",
        help="Tokenize all 425 requests under all four official templates, offline",
    )
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p = subs.add_parser(
        "freeze-env", help="Capture or verify the exact working environment"
    )
    p.add_argument("--output", type=Path, required=True)
    p = subs.add_parser(
        "run", help="Run/resume first attempts; needs CUDA A100s and staged weights"
    )
    p.add_argument("--model", choices=list(models()), required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument(
        "--suite", choices=["generation", "solver", "all"], default="generation"
    )
    p.add_argument("--preflight", type=Path)
    p.add_argument("--environment-lock", type=Path)
    p.add_argument("--smoke", action="store_true")
    p.add_argument(
        "--limit",
        type=int,
        help="Stop cleanly after N NEW records; subsequent runs resume",
    )
    p = subs.add_parser(
        "review",
        help="Create blinded CSV sheets after all 100 generation records exist",
    )
    p.add_argument("--runs", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p = subs.add_parser(
        "analyse", help="Score real records and produce HTML/JSON reports"
    )
    p.add_argument("--runs", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--reviews", type=Path)
    p = subs.add_parser(
        "accounting", help="Refresh sacct accounting after jobs complete; run on Narval"
    )
    p.add_argument("--runs", type=Path, required=True)
    p = subs.add_parser(
        "submit", help="Submit one model/campaign to Slurm (uses def-nikkilob)"
    )
    p.add_argument("--model", choices=list(models()), required=True)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--suite", choices=["generation", "solver"], default="generation")
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--hours", type=float)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            from .suite import prepare

            result = prepare(args.cache)
        elif args.command == "validate":
            from .scoring import solver_score

            items = load_items("all")
            failures = []
            for row in items:
                if (
                    row["kind"] == "solver"
                    and not solver_score(r"\boxed{" + row["gold"] + "}", row["gold"])[
                        "correct"
                    ]
                ):
                    failures.append(row["id"])
            if failures:
                raise ValueError("Reference extraction failed: " + ", ".join(failures))
            result = {
                "items": len(items),
                "generation": 25,
                "solver": 400,
                "suite_sha256": digest(items),
                "source_sha256": source_fingerprint(),
                "reference_errors": 0,
            }
        elif args.command == "stage":
            from .inference import stage

            result = stage(
                args.cache, args.model or list(models()), args.tokenizers_only
            )
        elif args.command == "preflight":
            from .inference import preflight

            proof = preflight(args.cache, args.output)
            result = {
                key: value["max_input_tokens"] for key, value in proof["models"].items()
            }
        elif args.command == "freeze-env":
            from .inference import freeze_environment

            result = freeze_environment(args.output)
        elif args.command == "run":
            if not args.smoke and (
                args.preflight is None or args.environment_lock is None
            ):
                parser.error("Scored runs need --preflight and --environment-lock")
            if args.limit is not None and args.limit < 1:
                parser.error("--limit must be positive")
            from .inference import run

            result = run(
                args.model,
                args.cache,
                args.output,
                args.suite,
                args.preflight,
                args.smoke,
                args.limit,
                args.environment_lock,
            )
        elif args.command == "review":
            from .review import make_review

            result = make_review(args.runs, args.output)
        elif args.command == "analyse":
            from .report import analyse

            result = analyse(args.runs, args.output, args.reviews)
        elif args.command == "accounting":
            from .report import accounting

            result = accounting(args.runs)
        else:
            if args.hours is not None and not 0 < args.hours <= 24:
                parser.error("--hours must be greater than 0 and at most 24")
            result = submit(args)
        if result is not None:
            print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
