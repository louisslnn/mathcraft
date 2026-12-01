from __future__ import annotations

import argparse
import json
from pathlib import Path

from benchmarks.mathcraft.common import atomic_json

from .protocol import config, example, items, models, preview
from .scoring import assess


def main():
    parser = argparse.ArgumentParser(
        description="MathCraft v2: three teacher-facing generation models, one first attempt per request"
    )
    subs = parser.add_subparsers(dest="command", required=True)
    p = subs.add_parser(
        "preview", help="Save every exact system/user input and the decoding profiles"
    )
    p.add_argument("--output", type=Path, required=True)
    subs.add_parser(
        "validate",
        help="Fast local schema, LaTeX fixture, and 25-item checks; no model inference",
    )
    for name in ("inspect", "submit"):
        p = subs.add_parser(name)
        p.add_argument("--work", type=Path, required=True)
    p = subs.add_parser("run", help="GPU inference inside Slurm only")
    p.add_argument("--model", choices=list(models()), required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--environment-lock", type=Path, required=True)
    p = subs.add_parser(
        "export", help="Export completed real first attempts and fresh Slurm accounting"
    )
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--model", choices=list(models()), required=True)
    p.add_argument("--allow-incomplete", action="store_true")
    p = subs.add_parser(
        "review",
        help="Prepare blinded reviews, automatic diagnostics, and renderer input locally",
    )
    p.add_argument("--evidence", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "preview":
            atomic_json(args.output, preview())
            result = {
                "file": str(args.output),
                "requests": 25,
                "models": list(models()),
            }
        elif args.command == "validate":
            suite = items()
            assert len(suite) == 25 and len({r["id"] for r in suite}) == 25
            assert sum(not r["robustness"] for r in suite) == 24
            for lang in ("en", "fr"):
                row = {
                    "id": "example",
                    "item": suite[0],
                    "response": json.dumps(example(lang), ensure_ascii=False),
                    "status": "ok",
                    "finish_reason": "eos",
                    "final_response_status": "ok",
                }
                score = assess(row)
                assert score["contract_pass"] and score["latex_syntax_pass"], score
            result = {
                "curriculum": 24,
                "robustness": 1,
                "models": list(models()),
                "example_checks": "passed",
                "protocol": config()["version"],
            }
        elif args.command == "review":
            from .review import prepare

            result = prepare(args.evidence, args.output)
        elif args.command == "run":
            from .runner import run

            result = run(args.model, args.cache, args.output, args.environment_lock)
        else:
            from . import operations

            result = (
                operations.export(args.work, args.model, args.allow_incomplete)
                if args.command == "export"
                else getattr(operations, args.command)(args.work)
            )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, RuntimeError, KeyError, AssertionError) as error:
        parser.exit(1, f"{type(error).__name__}: {error}\n")


if __name__ == "__main__":
    main()
