"""Build a small transferable package. Never connect to Narval or include weights."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import tarfile
from pathlib import Path

from .protocol import REPO, ROOT, fingerprint, preview, source_files

COMMANDS = """MathCraft v2 manual commands

1. ON YOUR MAC, OUTSIDE THE NARVAL SSH SESSION

cd "/Users/maximerobatche-claive/Documents/McGill/Cours/Capstone Design/Benchmarking open weight models/benchmark-v2"
scp mathcraft-benchmark-v2.tar.gz narval:scratch/mathcraft/

2. IN YOUR EXISTING NARVAL TERMINAL

module load StdEnv/2023 python/3.11
work="$SCRATCH/mathcraft/benchmark-v2"
mkdir -p "$work"
tar -xzf "$SCRATCH/mathcraft/mathcraft-benchmark-v2.tar.gz" -C "$work"
bash -l "$work/launch-v2.sh"

The launcher prints each model and job ID. It submits exactly:
  qwen-9b     1 A100, 6 CPUs, 64 GiB RAM
  qwen-27b   2 A100, 12 CPUs, 128 GiB RAM
  mistral-24b 2 A100, 12 CPUs, 128 GiB RAM
Account: def-nikkilob. Maximum 7 hours per job, ending as soon as finished.
These limits are ceilings, not forecasts. Maximum allocated GPU time across
the three jobs would be 35 GPU hours if every allocation used its whole limit.
The experiment is 25 first attempts per model, 75 total.
Qwen Math 7B is excluded. No downloads or package installations are performed.

3. MONITOR ON NARVAL

squeue -u "$USER"
cat "$SCRATCH/mathcraft/benchmark-v2/submitted-jobs.jsonl"
ls -lt "$SCRATCH/mathcraft/benchmark-v2/logs"

Use the actual job IDs printed by the launcher:
  sacct -j JOB_ID --format=JobID,State,ExitCode,Elapsed
  tail -n 40 "$SCRATCH/mathcraft/benchmark-v2/logs/mc-v2-MODEL-JOB_ID.out"
Replace MODEL and JOB_ID with the displayed values.
No output log is expected while a job is still pending.

4. EXPORT AFTER ALL THREE JOBS HAVE TERMINATED

bash -l "$SCRATCH/mathcraft/benchmark-v2/export-v2.sh"

This writes three separate files under:
  $SCRATCH/mathcraft/benchmark-v2/exports/
Each ends in -benchmark-v2-evidence.json. Incomplete/running jobs are rejected.
All 25 attempts must be present; failed attempts remain in the evidence.
An export marked all_generations_ok=false requires inspecting its errors.

5. DOWNLOAD ON YOUR MAC, OUTSIDE THE SSH SESSION

cd "/Users/maximerobatche-claive/Documents/McGill/Cours/Capstone Design/Benchmarking open weight models/benchmark-v2"
scp 'narval:scratch/mathcraft/benchmark-v2/exports/*-benchmark-v2-evidence.json' .

Give the three JSON files to the assistant for content assessment and report
comparison. Rendering and mathematical review run locally, not on login nodes.

RESUMPTION

Rerun launch-v2.sh only after inspecting a failed/interrupted job. It skips
queued/running jobs and completed first attempts, including recorded errors.
It resumes missing cases. It never automatically retries a poor response.
Do not modify or re-extract changed code while a v2 job is running. Changed
identities are rejected; a later protocol requires a different campaign.

PRESERVATION AND PREVIEW

benchmark-v1 is read only: its models and environment are reused and its
source/results are not edited. V2 files and results live in benchmark-v2.
preview-prompts.json and INITIAL_PROMPTS.txt contain the exact initial inputs.
response is the final candidate JSON; response_raw and generated_token_ids
retain the original generation, including Qwen thinking and special tokens.
Separating thinking does not repair malformed JSON or mathematics.
"""

README = """# MathCraft generation benchmark v2

This is a three-model, teacher-facing generation pilot: Qwen3.5-9B,
Qwen3.5-27B and Mistral Small 3.2 24B, at the original pinned revisions.
Each receives 24 bilingual curriculum requests plus one French robustness
probe, once. The separate 400-question solver diagnostic is not run.

The required full question schema keeps prompt, solution, answer, hint first,
then teacherTip, format, topic, subtopic, prepLevel, difficulty and
verification_expression. LaTeX and correct JSON escaping remain mandatory.
Display math blocks use separate lines to work with the application's
React Markdown, remark-math and rehype-katex renderer.

Qwen uses thinking mode, temperature 1.0, top_p 0.95, top_k 20 and a custom
generated-token presence penalty of 1.5. Mistral uses standard instruct mode,
temperature 0.15, top_p 1.0 and no top-k or presence filtering. Both use
sampling, repetition_penalty 1.0, BF16, batch one, a 4096-token input ceiling,
8192 generated tokens maximum and 900 seconds per request. A ceiling or
timeout is reported as incomplete, with no automatic retry.

These are developer-recommended starting profiles for practical deployment
comparison, not experimentally proven optima. Changes in both prompt and
inference prevent attributing v1-to-v2 changes to one factor. One sample
per brief is a small pilot, not a stable accuracy estimate.

The source lives alongside the frozen benchmarks/mathcraft implementation
and inherits its working model loader without changing it. V2 records a
fingerprint covering its implementation plus inherited runtime sources,
exact prompts, profiles, fixed per-case seeds, revisions and software lock.
Per-case seeds derive from SHA256 of "551:CASE_ID"; all attempts save the
effective seed. Bitwise reproducibility across different hardware/library
versions is not guaranteed.

Runtime only occurs in Slurm. Tokenization is checked inside the same job
before loading weights. Existing full A100 allocations, staged weights and
the Alliance Python environment are reused. The launcher installs nothing,
downloads nothing and never requests a shared SSH connection.

Evidence retains raw text and generated token IDs. For Qwen the final
candidate is decoded only after the official </think> token. If the token
is absent, extraction fails explicitly. No fences, JSON defects, conflicting
answers or incomplete fields are repaired. All recorded first attempts,
including errors, are retained on resume.

Automatic validation checks JSON, metadata, field order, completion and
LaTeX syntax. It does not establish mathematics or useful pedagogy.
Local review prepares blinded worksheets and uses the existing frontend
Markdown/KaTeX stack to flag render failures and produce an HTML preview.
Reviewers derive the answer from the statement before opening the full
response. The generated verification expression is not independent proof.
Keep assistant and teacher judgments distinct. Curriculum counts use 24;
the separate robustness result uses one.

Read RUN_COMMANDS.txt for upload, launch, status, export and download steps.
Local tests use mocks and tiny CPU models only and do not prove that the
new v2 campaign has executed successfully on Narval.
"""


def build(destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    metadata = preview()
    (destination / "preview-prompts.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    text = [
        "MATHCRAFT V2 EXACT INITIAL INPUTS",
        "Source SHA256: " + metadata["source_sha256"],
        "All three models receive these messages. The generated prompt field is a student question.",
        "Decoding profiles:\n" + json.dumps(metadata["protocol"]["profiles"], indent=2),
    ]
    systems = {}
    for request in metadata["requests"]:
        system = request["messages"][0]["content"]
        if system not in systems:
            systems[system] = "SYSTEM " + str(len(systems) + 1)
            text.extend(["\n" + systems[system], system])
    for request in metadata["requests"]:
        text.extend(
            [
                "\nREQUEST " + request["id"],
                "SEED " + str(request["seed"]),
                systems[request["messages"][0]["content"]],
                request["messages"][1]["content"],
            ]
        )
    initial = "\n".join(text) + "\n"
    (destination / "INITIAL_PROMPTS.txt").write_text(initial, encoding="utf-8")
    (destination / "RUN_COMMANDS.txt").write_text(COMMANDS, encoding="utf-8")
    (destination / "README.md").write_text(README, encoding="utf-8")
    members = {
        "repo/" + str(p.relative_to(REPO)): p.read_bytes() for p in source_files()
    }
    members["repo/benchmarks/__init__.py"] = (
        REPO / "benchmarks/__init__.py"
    ).read_bytes()
    for p in (ROOT / "tests").glob("*.py"):
        members["repo/" + str(p.relative_to(REPO))] = p.read_bytes()
    for name in ("launch-v2.sh", "export-v2.sh"):
        members[name] = (ROOT / "narval" / name).read_bytes()
    members.update(
        {
            "RUN_COMMANDS.txt": COMMANDS.encode(),
            "README.md": README.encode(),
            "INITIAL_PROMPTS.txt": initial.encode(),
            "preview-prompts.json": (destination / "preview-prompts.json").read_bytes(),
        }
    )
    manifest = {
        name: hashlib.sha256(data).hexdigest() for name, data in members.items()
    }
    members["package-manifest.json"] = (
        json.dumps(
            {
                "source_sha256": fingerprint(),
                "sha256": manifest,
                "excluded": [
                    "weights",
                    "datasets",
                    "wheelhouse",
                    "bootstrap",
                    "v1 results",
                    "qwen-math-7b inference",
                ],
            },
            indent=2,
        ).encode()
        + b"\n"
    )
    archive = destination / "mathcraft-benchmark-v2.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name, data in sorted(members.items()):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o755 if name.endswith(".sh") else 0o644
            info.mtime = 0
            tar.addfile(info, io.BytesIO(data))
    sha = hashlib.sha256(archive.read_bytes()).hexdigest()
    (destination / "SHA256SUMS").write_text(f"{sha}  {archive.name}\n")
    print(
        json.dumps(
            {
                "archive": str(archive),
                "bytes": archive.stat().st_size,
                "sha256": sha,
                "source_sha256": metadata["source_sha256"],
                "models": list(metadata["models"]),
                "requests_per_model": 25,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT.parents[2] / "Benchmarking open weight models/benchmark-v2",
    )
    build(parser.parse_args().output)
