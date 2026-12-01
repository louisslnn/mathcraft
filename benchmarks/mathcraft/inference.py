from __future__ import annotations

from datetime import datetime, timezone
import importlib.metadata
import importlib.util
import os
from pathlib import Path
import platform
import subprocess
import time
import uuid

from .common import (
    atomic_json,
    canonical,
    digest,
    exclusive_lock,
    models,
    protocol,
    read_json,
    read_jsonl,
    source_fingerprint,
)
from .suite import load_items, messages


def stage(cache, keys, tokenizers_only=False):
    """Run on an internet-connected login node; download no duplicate consolidated weights."""
    os.environ.setdefault("HF_HOME", str(Path(cache).resolve() / ".hf-home"))
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    from huggingface_hub import snapshot_download

    for key in keys:
        model = models()[key]
        path = Path(cache).resolve() / key
        previous = (
            read_json(path / "mathcraft-stage.json")
            if (path / "mathcraft-stage.json").exists()
            else {}
        )
        snapshot_download(
            model["repo"],
            revision=model["revision"],
            local_dir=path,
            allow_patterns=["*.json", "*.txt", "*.jinja", "README.md", "LICENSE"],
        )
        if not tokenizers_only:
            index = read_json(path / "model.safetensors.index.json")
            names = sorted(set(index["weight_map"].values()))
            snapshot_download(
                model["repo"],
                revision=model["revision"],
                local_dir=path,
                allow_patterns=names,
            )
            if any(not (path / name).exists() for name in names):
                raise RuntimeError(f"Incomplete weights: {key}")
        atomic_json(
            path / "mathcraft-stage.json",
            {
                "repo": model["repo"],
                "revision": model["revision"],
                "weights_present": not tokenizers_only
                or (
                    previous.get("revision") == model["revision"]
                    and previous.get("weights_present", False)
                ),
            },
        )
        print(f"Staged {key}: {path}", flush=True)


class Tokenizer:
    def __init__(self, path, model):
        self.model = model
        self.path = Path(path)
        stamp = read_json(self.path / "mathcraft-stage.json")
        if stamp["revision"] != model["revision"] or stamp["repo"] != model["repo"]:
            raise ValueError("Staged model revision does not match manifest")
        if model["loader"] == "mistral3":
            from mistral_common.tokens.tokenizers.mistral import MistralTokenizer

            self.tokenizer = MistralTokenizer.from_file(str(self.path / "tekken.json"))
        else:
            from transformers import AutoTokenizer

            self.tokenizer = AutoTokenizer.from_pretrained(
                path, local_files_only=True, trust_remote_code=False
            )

    def encode(self, chat):
        if self.model["loader"] == "mistral3":
            from mistral_common.protocol.instruct.request import ChatCompletionRequest

            return self.tokenizer.encode_chat_completion(
                ChatCompletionRequest(messages=chat)
            ).tokens
        kwargs = {"enable_thinking": False} if self.model["loader"] == "qwen35" else {}
        tokens = self.tokenizer.apply_chat_template(
            chat, tokenize=True, add_generation_prompt=True, return_dict=False, **kwargs
        )
        if (
            not isinstance(tokens, list)
            or not tokens
            or not all(type(t) is int for t in tokens)
        ):
            raise TypeError(
                "Chat template did not return a flat sequence of integer token IDs"
            )
        return tokens

    def decode(self, tokens):
        if self.model["loader"] == "mistral3":
            return self.tokenizer.decode(tokens)
        return self.tokenizer.decode(tokens, skip_special_tokens=True)


def set_offline():
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"


def preflight(cache, output):
    set_offline()
    p = protocol()
    items = load_items("all")
    result = {
        "source_sha256": source_fingerprint(),
        "suite_sha256": digest(items),
        "models": {},
    }
    failures = []
    for key, model in models().items():
        tokenizer = Tokenizer(Path(cache) / key, model)
        counts = {}
        for item in items:
            count = len(tokenizer.encode(messages(item)))
            counts[item["id"]] = count
            limit = (
                p["generation_max_input_tokens"]
                if item["kind"] == "generation"
                else p["solver_max_input_tokens"]
            )
            if count > limit:
                failures.append(f"{key}/{item['id']}: {count} input tokens > {limit}")
        result["models"][key] = {
            "revision": model["revision"],
            "input_tokens": counts,
            "max_input_tokens": max(counts.values()),
        }
    result["failures"] = failures
    atomic_json(output, result)
    if failures:
        raise ValueError(
            "Preflight failed; do not truncate inputs:\n" + "\n".join(failures)
        )
    return result


def environment():
    packages = {}
    for name in [
        "torch",
        "numpy",
        "transformers",
        "accelerate",
        "mistral-common",
        "huggingface-hub",
        "tokenizers",
        "safetensors",
    ]:
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    try:
        smi = subprocess.check_output(["nvidia-smi"], text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        smi = "unavailable"
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": packages,
        "nvidia_smi": smi,
        "fla_installed": importlib.util.find_spec("fla") is not None,
        "causal_conv1d_installed": importlib.util.find_spec("causal_conv1d")
        is not None,
        "slurm_job_id": os.environ.get("SLURM_JOB_ID"),
        "host": platform.node(),
    }


def freeze_environment(path):
    snapshot = {
        "python": platform.python_version(),
        "packages": environment()["packages"],
        "pip_freeze": sorted(
            subprocess.check_output(
                [__import__("sys").executable, "-m", "pip", "freeze"], text=True
            ).splitlines()
        ),
    }
    path = Path(path)
    with exclusive_lock(str(path) + ".lock"):
        if path.exists() and read_json(path) != snapshot:
            raise ValueError(
                "Environment differs from existing lock; keep one environment for this protocol"
            )
        atomic_json(path, snapshot)
    return snapshot


class Backend:
    def __init__(self, model, cache):
        set_offline()
        import torch
        import transformers

        self.torch = torch
        self.spec = model
        self.count = torch.cuda.device_count()
        if not torch.cuda.is_available() or self.count != model["gpus"]:
            raise RuntimeError(
                f"Need exactly {model['gpus']} CUDA GPUs; found {self.count}"
            )
        self.gpus = []
        for i in range(self.count):
            device = torch.cuda.get_device_properties(i)
            if (
                "A100" not in device.name
                or "MIG" in device.name
                or device.total_memory < 38 * 1024**3
            ):
                raise RuntimeError(
                    "Scored runs require full A100-40GB GPUs, not MIG slices"
                )
            self.gpus.append(
                {
                    "index": i,
                    "name": device.name,
                    "total_bytes": device.total_memory,
                    "capability": list(torch.cuda.get_device_capability(i)),
                }
            )
        path = Path(cache) / model["key"]
        if not read_json(path / "mathcraft-stage.json")["weights_present"]:
            raise ValueError("Only tokenizer files were staged")
        started = time.perf_counter()
        self.tokenizer = Tokenizer(path, model)
        klass = {
            "qwen2": "AutoModelForCausalLM",
            "qwen35": "Qwen3_5ForConditionalGeneration",
            "mistral3": "Mistral3ForConditionalGeneration",
        }[model["loader"]]
        self.model = getattr(transformers, klass).from_pretrained(
            path,
            dtype=torch.bfloat16,
            local_files_only=True,
            trust_remote_code=False,
            device_map="balanced",
            max_memory={i: "34GiB" for i in range(self.count)},
            attn_implementation="sdpa",
        )
        self.model.eval()
        # Some Transformers loading paths omit this optional dispatch metadata.
        # Verify actual parameter residency whether or not a map is available.
        raw_device_map = getattr(self.model, "hf_device_map", None)
        device_map = (
            {k: str(v) for k, v in raw_device_map.items()}
            if raw_device_map is not None
            else None
        )
        if device_map is not None and any(
            v in ("cpu", "disk", "meta") for v in device_map.values()
        ):
            raise RuntimeError(f"CPU/disk offload forbidden: {device_map}")
        devices = {
            p.device.index for p in self.model.parameters() if p.device.type == "cuda"
        }
        if devices != set(range(self.count)) or any(
            p.device.type != "cuda" for p in self.model.parameters()
        ):
            raise RuntimeError(
                "Parameters are not distributed over exactly the requested GPUs"
            )
        dtypes, parameter_devices = {}, {}
        for param in self.model.parameters():
            dtypes[str(param.dtype)] = dtypes.get(str(param.dtype), 0) + param.numel()
            device = str(param.device)
            parameter_devices[device] = parameter_devices.get(device, 0) + param.numel()
        # Preserve architecture-declared FP32 numerical parameters rather than downcasting them.
        if dtypes.get("torch.bfloat16", 0) < sum(dtypes.values()) * 0.999:
            raise RuntimeError(f"Model weights are not predominantly BF16: {dtypes}")
        torch.manual_seed(protocol()["seed"])
        torch.cuda.manual_seed_all(protocol()["seed"])
        self.sync()
        self.load_seconds = time.perf_counter() - started
        self.details = {
            "gpus": self.gpus,
            "device_map": device_map,
            "parameter_devices": parameter_devices,
            "attention": "sdpa",
            "parameter_dtypes": dtypes,
            "generation_config_from_repository": self.model.generation_config.to_dict(),
            "qwen_thinking": False if model["loader"] == "qwen35" else "not_applicable",
        }

    def sync(self):
        for i in range(self.count):
            self.torch.cuda.synchronize(i)

    def generate(self, chat, max_tokens, timeout):
        import transformers

        torch = self.torch
        ids = self.tokenizer.encode(chat)
        device = self.model.get_input_embeddings().weight.device
        inputs = torch.tensor([ids], dtype=torch.long, device=device)
        self.sync()
        for i in range(self.count):
            torch.cuda.reset_peak_memory_stats(i)
        started = time.perf_counter()
        eos = self.model.generation_config.eos_token_id
        pad = self.model.generation_config.pad_token_id
        if pad is None:
            pad = eos[0] if isinstance(eos, list) else eos
        config = transformers.GenerationConfig(
            do_sample=False,
            num_beams=1,
            max_new_tokens=max_tokens,
            max_time=timeout,
            use_cache=True,
            repetition_penalty=1.0,
            eos_token_id=eos,
            pad_token_id=pad,
        )
        with torch.inference_mode():
            output = self.model.generate(
                input_ids=inputs,
                attention_mask=torch.ones_like(inputs),
                generation_config=config,
            )
        self.sync()
        elapsed = time.perf_counter() - started
        generated = output[0, len(ids) :].tolist()
        eos_ids = eos if isinstance(eos, list) else [eos]
        reason = (
            "eos"
            if generated and generated[-1] in eos_ids
            else "length"
            if len(generated) >= max_tokens
            else "timeout"
            if elapsed >= timeout
            else "other"
        )
        text = self.tokenizer.decode(generated)
        return {
            "response": text,
            "finish_reason": reason,
            "input_tokens": len(ids),
            "output_tokens": len(generated),
            "generation_seconds": elapsed,
            "tokens_per_second": len(generated) / elapsed,
            "gpu_seconds": elapsed * self.count,
            "thinking_leak": "<think>" in text,
            "peak_allocated_bytes": [
                torch.cuda.max_memory_allocated(i) for i in range(self.count)
            ],
            "peak_reserved_bytes": [
                torch.cuda.max_memory_reserved(i) for i in range(self.count)
            ],
        }


def run(
    key,
    cache,
    output,
    selection,
    preflight_path=None,
    smoke=False,
    limit=None,
    environment_lock=None,
):
    p = protocol()
    model = dict(models()[key], key=key)
    if smoke:
        items = [
            {"id": "smoke", "kind": "smoke", "language": "en"},
            {"id": "smoke-throughput", "kind": "smoke", "language": "en"},
        ]
    else:
        items = load_items(selection)
        proof = read_json(preflight_path)
        if (
            proof["source_sha256"] != source_fingerprint()
            or proof["suite_sha256"] != digest(load_items("all"))
            or proof["failures"]
            or proof["models"][key]["revision"] != model["revision"]
        ):
            raise ValueError("Missing or stale all-model tokenization preflight")
    output = Path(output)
    software = None
    if not smoke:
        software = read_json(environment_lock)
        current = {
            "python": platform.python_version(),
            "packages": environment()["packages"],
            "pip_freeze": sorted(
                subprocess.check_output(
                    [__import__("sys").executable, "-m", "pip", "freeze"], text=True
                ).splitlines()
            ),
        }
        if current != software:
            raise ValueError(
                "Runtime environment differs from frozen Narval environment"
            )
    metadata = {
        "model": model,
        "protocol": p,
        "source_sha256": source_fingerprint(),
        "items_sha256": digest(items),
        "software": software,
        "selection": "smoke" if smoke else selection,
        "scored": not smoke,
    }
    with exclusive_lock(output / "run.lock"):
        meta_path = output / "run.json"
        if meta_path.exists() and read_json(meta_path) != metadata:
            raise ValueError("Run identity changed; use another output directory")
        atomic_json(meta_path, metadata)
        rows = read_jsonl(output / "records.jsonl", repair_tail=True)
        valid_ids = {i["id"] for i in items}
        if len({r["id"] for r in rows}) != len(rows) or any(
            r["id"] not in valid_ids for r in rows
        ):
            raise ValueError("Duplicate or foreign records found")
        remaining = [i for i in items if i["id"] not in {r["id"] for r in rows}]
        if not remaining:
            print("Already complete; no model loaded.")
            return
        session = {
            "id": uuid.uuid4().hex,
            "started_utc": datetime.now(timezone.utc).isoformat(),
            "environment": environment(),
            "state": "starting",
            "gpu_count": model["gpus"],
        }
        session_path = output / "sessions" / (session["id"] + ".json")
        atomic_json(session_path, session)
        started = time.perf_counter()
        try:
            backend = Backend(model, cache)
            session.update(
                load_seconds=backend.load_seconds,
                backend=backend.details,
                state="running",
            )
            atomic_json(session_path, session)
            for index, item in enumerate(remaining):
                if limit is not None and index >= limit:
                    break
                chat = (
                    [
                        {
                            "role": "user",
                            "content": "Reply with READY."
                            if item["id"] == "smoke"
                            else "List the integers from 1 to 300 in increasing order, separated by commas.",
                        }
                    ]
                    if smoke
                    else messages(item)
                )
                cap = (
                    (16 if item["id"] == "smoke" else 256)
                    if smoke
                    else p["generation_max_new_tokens"]
                    if item["kind"] == "generation"
                    else p["solver_max_new_tokens"]
                )
                timeout = 300 if smoke else p[item["kind"] + "_timeout_seconds"]
                row = {
                    "id": item["id"],
                    "model_key": key,
                    "session_id": session["id"],
                    "item": item,
                    "messages": chat,
                    "attempt": 1,
                    "backend": "transformers",
                    "scored": not smoke,
                }
                try:
                    row.update(backend.generate(chat, cap, timeout), status="ok")
                    if (
                        not smoke
                        and row["input_tokens"]
                        != proof["models"][key]["input_tokens"][item["id"]]
                    ):
                        raise ValueError("Runtime tokenization differs from preflight")
                except Exception as error:
                    row.update(
                        status="error",
                        error_type=type(error).__name__,
                        error=str(error),
                    )
                    with (output / "records.jsonl").open("a", encoding="utf-8") as f:
                        f.write(canonical(row) + "\n")
                        f.flush()
                        os.fsync(f.fileno())
                    raise
                with (output / "records.jsonl").open("a", encoding="utf-8") as f:
                    f.write(canonical(row) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
                print(
                    f"{key}: {item['id']} {row['finish_reason']} {row['generation_seconds']:.2f}s",
                    flush=True,
                )
            session["state"] = "finished"
        except BaseException as error:
            session.update(
                state="failed", error_type=type(error).__name__, error=str(error)
            )
            raise
        finally:
            session["elapsed_seconds"] = time.perf_counter() - started
            session["measured_gpu_seconds"] = session["elapsed_seconds"] * model["gpus"]
            session["ended_utc"] = datetime.now(timezone.utc).isoformat()
            atomic_json(session_path, session)
