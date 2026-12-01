from __future__ import annotations

import os
import subprocess
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from benchmarks.mathcraft.common import (
    atomic_json,
    canonical,
    digest,
    exclusive_lock,
    read_json,
    read_jsonl,
)
from benchmarks.mathcraft.inference import Backend as V1Backend
from benchmarks.mathcraft.inference import Tokenizer as V1Tokenizer
from benchmarks.mathcraft.inference import environment, set_offline

from .protocol import (
    config,
    fingerprint,
    items,
    messages,
    models,
    profile,
    request_seed,
)
from .scoring import assess


def now():
    return datetime.now(UTC).isoformat()


def software():
    return {
        "python": environment()["python"],
        "packages": environment()["packages"],
        "pip_freeze": sorted(
            subprocess.check_output(
                [__import__("sys").executable, "-m", "pip", "freeze"], text=True
            ).splitlines()
        ),
    }


class Tokenizer(V1Tokenizer):
    def encode(self, chat):
        if self.model["loader"] == "mistral3":
            return super().encode(chat)
        tokens = self.tokenizer.apply_chat_template(
            chat,
            tokenize=True,
            add_generation_prompt=True,
            return_dict=False,
            enable_thinking=True,
        )
        if (
            not isinstance(tokens, list)
            or not tokens
            or not all(type(t) is int for t in tokens)
        ):
            raise TypeError("Chat template must return flat integer token IDs")
        return tokens

    def split_response(self, generated, eos_ids):
        content = list(generated)
        if content and content[-1] in eos_ids:
            content.pop()
        if self.model["loader"] != "qwen35":
            return {
                "response_raw": self.tokenizer.decode(generated),
                "response": self.tokenizer.decode(content),
                "reasoning_tokens": 0,
                "final_output_tokens": len(content),
                "final_response_status": "ok",
            }
        raw = self.tokenizer.decode(generated, skip_special_tokens=False)
        boundary = self.tokenizer.convert_tokens_to_ids("</think>")
        if (
            boundary is None
            or self.tokenizer.decode([boundary], skip_special_tokens=False)
            != "</think>"
        ):
            raise ValueError(
                "Pinned Qwen tokenizer lacks its official thinking boundary"
            )
        if boundary not in content:
            return {
                "response_raw": raw,
                "response": "",
                "reasoning_tokens": len(content),
                "final_output_tokens": 0,
                "final_response_status": "missing_thinking_boundary",
            }
        at = content.index(boundary)
        final = content[at + 1 :]
        return {
            "response_raw": raw,
            "response": self.tokenizer.decode(final, skip_special_tokens=True),
            "reasoning_tokens": at,
            "final_output_tokens": len(final),
            "final_response_status": "ok",
        }


class PresencePenalty:
    """Subtract once per token seen in generated text, never from prompt tokens."""

    def __init__(self, prompt_length, penalty):
        self.prompt_length = prompt_length
        self.penalty = penalty

    def __call__(self, input_ids, scores):
        import torch

        result = scores.clone()
        for batch in range(input_ids.shape[0]):
            seen = torch.unique(input_ids[batch, self.prompt_length :]).to(
                scores.device
            )
            result[batch, seen] -= self.penalty
        return result


class Backend(V1Backend):
    def __init__(self, model, cache):
        started = time.perf_counter()
        super().__init__(model, cache)
        self.tokenizer = Tokenizer(Path(cache) / model["key"], model)
        self.profile = profile(model["key"])
        self.details.update(
            qwen_thinking=self.profile["enable_thinking"],
            effective_profile=self.profile,
            presence_penalty_implementation="generated-token-presence-v1",
        )
        self.load_seconds = time.perf_counter() - started

    def generate(self, chat, seed):
        import transformers

        torch = self.torch
        p = config()
        ids = self.tokenizer.encode(chat)
        if len(ids) > p["max_input_tokens"]:
            raise ValueError("Prompt exceeds validated input ceiling; never truncate")
        torch.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
        device = self.model.get_input_embeddings().weight.device
        inputs = torch.tensor([ids], dtype=torch.long, device=device)
        eos = self.model.generation_config.eos_token_id
        if eos is None:
            raise ValueError("Missing repository EOS token")
        eos_ids = eos if isinstance(eos, list) else [eos]
        pad = self.model.generation_config.pad_token_id
        if pad is None:
            pad = eos_ids[0]
        sampling = {
            k: v
            for k, v in self.profile.items()
            if k not in ("enable_thinking", "presence_penalty")
        }
        generation_config = transformers.GenerationConfig(
            **sampling,
            num_beams=1,
            max_new_tokens=p["max_new_tokens"],
            max_time=p["timeout_seconds"],
            use_cache=True,
            eos_token_id=eos,
            pad_token_id=pad,
        )
        processors = []
        if self.profile["presence_penalty"]:
            processors.append(
                PresencePenalty(len(ids), self.profile["presence_penalty"])
            )
        self.sync()
        for i in range(self.count):
            torch.cuda.reset_peak_memory_stats(i)
        started = time.perf_counter()
        with torch.inference_mode():
            output = self.model.generate(
                input_ids=inputs,
                attention_mask=torch.ones_like(inputs),
                generation_config=generation_config,
                logits_processor=transformers.LogitsProcessorList(processors),
            )
        self.sync()
        seconds = time.perf_counter() - started
        generated = output[0, len(ids) :].tolist()
        finish = (
            "eos"
            if generated and generated[-1] in eos_ids
            else "length"
            if len(generated) >= p["max_new_tokens"]
            else "timeout"
            if seconds >= p["timeout_seconds"]
            else "other"
        )
        return dict(
            self.tokenizer.split_response(generated, eos_ids),
            generated_token_ids=generated,
            finish_reason=finish,
            input_tokens=len(ids),
            output_tokens=len(generated),
            generation_seconds=seconds,
            tokens_per_second=len(generated) / seconds if seconds else None,
            gpu_seconds=seconds * self.count,
            peak_allocated_bytes=[
                torch.cuda.max_memory_allocated(i) for i in range(self.count)
            ],
            peak_reserved_bytes=[
                torch.cuda.max_memory_reserved(i) for i in range(self.count)
            ],
        )


def preflight(key, cache):
    set_offline()
    tokenizer = Tokenizer(Path(cache) / key, models()[key])
    counts = {item["id"]: len(tokenizer.encode(messages(item))) for item in items()}
    failed = {
        case: count
        for case, count in counts.items()
        if count > config()["max_input_tokens"]
    }
    if failed:
        raise ValueError(f"Prompt tokenization exceeds ceiling: {failed}")
    return {
        "source_sha256": fingerprint(),
        "model": models()[key],
        "input_tokens": counts,
        "max_input_tokens": max(counts.values()),
    }


def identity(key, environment_lock):
    return {
        "model": models()[key],
        "protocol": config(),
        "source_sha256": fingerprint(),
        "items_sha256": digest(items()),
        "messages_sha256": digest([messages(i) for i in items()]),
        "software": read_json(environment_lock),
        "effective_profile": profile(key),
        "selection": "generation",
        "scored": True,
        "campaign": "v2",
    }


def run(key, cache, output, environment_lock):
    if key not in models():
        raise ValueError("Only the three selected generation models are allowed")
    if not os.environ.get("SLURM_JOB_ID"):
        raise RuntimeError(
            "Run inference inside the submitted Slurm job, never on a login node"
        )
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    meta = identity(key, environment_lock)
    with exclusive_lock(output / "run.lock"):
        if (output / "run.json").exists() and read_json(output / "run.json") != meta:
            raise ValueError("Run identity changed; use a new campaign directory")
        rows = read_jsonl(output / "records.jsonl")
        expected = {item["id"]: item for item in items()}
        if len({r["id"] for r in rows}) != len(rows) or any(
            r["id"] not in expected for r in rows
        ):
            raise ValueError(
                "Duplicate or foreign records; preserve and inspect evidence"
            )
        if any(
            r["item"] != expected[r["id"]]
            or r["messages"] != messages(expected[r["id"]])
            or r["model_key"] != key
            or r["seed"] != request_seed(r["id"])
            for r in rows
        ):
            raise ValueError("Existing record differs from this campaign")
        remaining = [
            item for item in items() if item["id"] not in {r["id"] for r in rows}
        ]
        if not remaining:
            print("All 25 first attempts recorded; no model loaded.", flush=True)
            return {"model": key, "records": len(rows), "already_complete": True}
        set_offline()
        if software() != meta["software"]:
            raise ValueError(
                "Environment differs from the working v1 lock; no automatic installation"
            )
        atomic_json(output / "run.json", meta)
        proof = preflight(key, cache)
        atomic_json(output / "tokenization.json", proof)
        print(
            f"{key}: tokenization passed, maximum {proof['max_input_tokens']} tokens. Loading model.",
            flush=True,
        )
        session = {
            "id": uuid.uuid4().hex,
            "started_utc": now(),
            "state": "starting",
            "environment": environment(),
            "gpu_count": models()[key]["gpus"],
        }
        session_path = output / "sessions" / (session["id"] + ".json")
        atomic_json(session_path, session)
        started = time.perf_counter()
        try:
            backend = Backend(models()[key], cache)
            session.update(
                state="running",
                load_seconds=backend.load_seconds,
                backend=backend.details,
            )
            atomic_json(session_path, session)
            for item in remaining:
                row = {
                    "id": item["id"],
                    "item": item,
                    "messages": messages(item),
                    "model_key": key,
                    "session_id": session["id"],
                    "seed": request_seed(item["id"]),
                    "attempt": 1,
                    "backend": "transformers",
                    "scored": True,
                    "campaign": "v2",
                    "effective_profile": profile(key),
                }
                try:
                    row.update(
                        backend.generate(row["messages"], row["seed"]), status="ok"
                    )
                    if row["input_tokens"] != proof["input_tokens"][item["id"]]:
                        raise ValueError("Runtime tokenization differs from preflight")
                    row["automatic_checks"] = assess(row)
                except Exception as error:
                    row.update(
                        status="error",
                        error_type=type(error).__name__,
                        error=str(error),
                    )
                    append_record(output / "records.jsonl", row)
                    raise
                append_record(output / "records.jsonl", row)
                print(
                    f"{key}: {row['id']} {row['finish_reason']} {row['generation_seconds']:.1f}s "
                    f"thinking={row['reasoning_tokens']} final={row['final_output_tokens']}",
                    flush=True,
                )
            session["state"] = "finished"
        except BaseException as error:
            session.update(
                state="failed", error_type=type(error).__name__, error=str(error)
            )
            raise
        finally:
            session.update(
                ended_utc=now(), elapsed_seconds=time.perf_counter() - started
            )
            atomic_json(session_path, session)
    return {"model": key, "records": len(items()), "new_records": len(remaining)}


def append_record(path, row):
    with Path(path).open("a", encoding="utf-8") as stream:
        stream.write(canonical(row) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
