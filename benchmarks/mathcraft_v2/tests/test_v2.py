"""Local-only fixtures and tiny CPU generation. Never produce benchmark predictions."""

import json
import os
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.mathcraft.common import atomic_json
from benchmarks.mathcraft_v2 import operations
from benchmarks.mathcraft_v2.protocol import (
    FIELDS,
    ROOT,
    config,
    example,
    items,
    messages,
    models,
    profile,
    request_seed,
)
from benchmarks.mathcraft_v2.review import prepare
from benchmarks.mathcraft_v2.runner import Backend, PresencePenalty, Tokenizer, run
from benchmarks.mathcraft_v2.scoring import assess, latex_errors


def record(key, item, session="fixture"):
    q = deepcopy(example(item["language"])["questions"][0])
    q.update(
        format=item["brief"]["format"],
        topic=item["brief"]["topic"],
        subtopic=item["brief"]["subtopic"],
        prepLevel=item["brief"]["level"],
        difficulty=item["brief"]["difficulty"],
    )
    return {
        "id": item["id"],
        "item": item,
        "messages": messages(item),
        "model_key": key,
        "session_id": session,
        "seed": request_seed(item["id"]),
        "attempt": 1,
        "backend": "transformers",
        "scored": True,
        "campaign": "v2",
        "effective_profile": profile(key),
        "status": "ok",
        "finish_reason": "eos",
        "final_response_status": "ok",
        "response": json.dumps({"questions": [q]}),
        "response_raw": "[SYNTHETIC UNIT TEST ONLY]",
        "generation_seconds": 1,
        "output_tokens": 3,
        "reasoning_tokens": 1,
        "final_output_tokens": 1,
        "peak_allocated_bytes": [100] * models()[key]["gpus"],
    }


class ProtocolTests(unittest.TestCase):
    def test_scope_profiles_seed_and_examples(self):
        self.assertEqual(list(models()), ["qwen-9b", "qwen-27b", "mistral-24b"])
        suite = items()
        self.assertEqual(len(suite), 25)
        self.assertEqual(sum(not r["robustness"] for r in suite), 24)
        self.assertEqual(
            sum(r["language"] == "fr" and not r["robustness"] for r in suite), 12
        )
        self.assertEqual(request_seed("a"), request_seed("a"))
        self.assertNotEqual(request_seed("a"), request_seed("b"))
        self.assertEqual(profile("qwen-9b")["temperature"], 1.0)
        self.assertEqual(profile("mistral-24b")["temperature"], 0.15)
        for lang in ("fr", "en"):
            q = example(lang)["questions"][0]
            self.assertEqual(tuple(q), FIELDS)
            self.assertIn(r"\frac", q["answer"])
            self.assertNotIn(r"\\frac", q["answer"])
            row = record("qwen-9b", next(i for i in suite if i["language"] == lang))
            score = assess(row)
            self.assertTrue(score["contract_pass"], score)
            self.assertTrue(score["latex_syntax_pass"], score)
            self.assertIn(
                "prompt, solution, answer, hint", messages(row["item"])[0]["content"]
            )
        self.assertEqual(3 / 4 - 1 / 4, 1 / 2)

    def test_strict_original_json_and_order(self):
        row = record("qwen-9b", items()[0])
        fence = chr(96) * 3
        row["response"] = fence + "json\n" + row["response"] + "\n" + fence
        self.assertFalse(assess(row)["contract_pass"])
        row = record("qwen-9b", items()[0])
        q = json.loads(row["response"])["questions"][0]
        q = {"answer": q["answer"], **q}
        row["response"] = json.dumps({"questions": [q]})
        self.assertIn("wrong_field_order", assess(row)["contract_errors"])
        row["response"] = '{"questions":[],"questions":[]}'
        self.assertFalse(assess(row)["json_valid"])

    def test_latex_errors_and_safe_commands(self):
        cases = {
            r"$\frac{1}{2}$": "fraction_requires_display_math",
            r"\frac{1}{2}": "latex_command_outside_math",
            r"$\\frac{1}{2}$": "double_backslash_in_decoded_latex",
            r"$\sqrt{2$": "unbalanced_latex_braces",
            r"$x$$": "mismatched_math_delimiter",
            "bad \x0c rac": "control_character_or_bad_json_latex_escape",
            r"text\ntext": "visible_newline_or_tab_escape",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertIn(expected, latex_errors(text)[0])
        self.assertEqual(latex_errors(r"$\theta \neq 0$")[0], [])
        self.assertEqual(latex_errors("$$\n\\frac{1}{2}\n$$")[0], [])


class ResponseTests(unittest.TestCase):
    def tokenizer(self):
        t = object.__new__(Tokenizer)
        t.model = {"loader": "qwen35"}

        class Fake:
            def convert_tokens_to_ids(self, text):
                return 9

            def decode(self, tokens, skip_special_tokens=False):
                return "".join(
                    {
                        1: "reason ",
                        9: "</think>",
                        10: '{"questions":[]}',
                        2: "<|im_end|>",
                    }[x]
                    for x in tokens
                    if not (skip_special_tokens and x == 2)
                )

        t.tokenizer = Fake()
        return t

    def test_thinking_boundary_is_not_stripped_before_extraction(self):
        t = self.tokenizer()
        r = t.split_response([1, 9, 10, 2], [2])
        self.assertEqual(r["response"], '{"questions":[]}')
        self.assertIn("</think>", r["response_raw"])
        self.assertEqual(r["reasoning_tokens"], 1)
        self.assertEqual(r["final_output_tokens"], 1)
        missing = t.split_response([1, 10, 2], [2])
        self.assertEqual(missing["response"], "")
        self.assertEqual(missing["final_response_status"], "missing_thinking_boundary")
        truncated = t.split_response([1, 9, 10], [2])
        self.assertEqual(truncated["response"], '{"questions":[]}')

    def test_mistral_fences_are_not_repaired(self):
        t = self.tokenizer()
        t.model = {"loader": "mistral3"}
        fenced = chr(96) * 3 + "json\n{}\n" + chr(96) * 3
        t.tokenizer.decode = lambda tokens: fenced
        self.assertEqual(t.split_response([3, 2], [2])["response"], fenced)


class GenerationTests(unittest.TestCase):
    def test_presence_penalty_generated_only_and_once(self):
        import torch

        processor = PresencePenalty(2, 1.5)
        scores = torch.zeros((1, 8))
        result = processor(torch.tensor([[1, 2, 3, 3, 4]]), scores)
        self.assertEqual(result[0, 1].item(), 0)
        self.assertEqual(result[0, 2].item(), 0)
        self.assertEqual(result[0, 3].item(), -1.5)
        self.assertEqual(result[0, 4].item(), -1.5)
        self.assertEqual(scores.sum().item(), 0)

    def test_real_cpu_generate_uses_sampling_profile_and_seed(self):
        import torch
        from transformers import GPT2Config, GPT2LMHeadModel

        backend = object.__new__(Backend)
        backend.torch = torch
        backend.count = 0
        backend.sync = lambda: None
        backend.profile = profile("qwen-9b")
        backend.model = GPT2LMHeadModel(
            GPT2Config(
                vocab_size=16,
                n_layer=1,
                n_head=1,
                n_embd=16,
                bos_token_id=1,
                eos_token_id=2,
            )
        ).eval()
        backend.tokenizer = SimpleNamespace(
            encode=lambda chat: [1, 4, 7],
            split_response=lambda tokens, eos: {
                "response_raw": "tiny CPU fixture",
                "response": "tiny CPU fixture",
                "reasoning_tokens": 0,
                "final_output_tokens": len(tokens),
                "final_response_status": "ok",
            },
        )
        tiny = dict(config(), max_new_tokens=8, timeout_seconds=20)
        with patch("benchmarks.mathcraft_v2.runner.config", return_value=tiny):
            a = backend.generate([], 1234)
            b = backend.generate([], 1234)
        self.assertEqual(a["generated_token_ids"], b["generated_token_ids"])
        self.assertGreater(a["output_tokens"], 0)
        self.assertLessEqual(a["output_tokens"], 8)
        self.assertEqual(a["gpu_seconds"], 0)

    def test_pinned_templates_and_input_caps_for_three_models(self):
        from benchmarks.mathcraft_v2.runner import preflight

        cache = ROOT.parent / "mathcraft/cache/tokenizers"
        if any(not (cache / key / "mathcraft-stage.json").exists() for key in models()):
            self.skipTest("Pinned local tokenizers unavailable")
        for key in models():
            proof = preflight(key, cache)
            self.assertEqual(len(proof["input_tokens"]), 25)
            self.assertLessEqual(proof["max_input_tokens"], 4096)
            tokenizer = Tokenizer(cache / key, models()[key])
            ids = tokenizer.encode(messages(items()[0]))
            if key.startswith("qwen"):
                decoded = tokenizer.tokenizer.decode(ids, skip_special_tokens=False)
                self.assertTrue(decoded.endswith("<think>\n"))


class OperationsTests(unittest.TestCase):
    def test_records_reject_different_request_and_excluded_model(self):
        row = record("qwen-9b", items()[0])
        operations.validate_records("qwen-9b", [row])
        with self.assertRaises(ValueError):
            operations.validate_records("qwen-9b", [row, row])
        row["seed"] += 1
        with self.assertRaises(ValueError):
            operations.validate_records("qwen-9b", [row])
        with self.assertRaises(KeyError):
            profile("qwen-math-7b")

    def test_completed_attempts_skip_gpu_load_and_keep_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            lock = out / "environment.json"
            atomic_json(lock, {})
            meta = {"fixture": True}
            rows = [record("qwen-9b", i) for i in items()]
            rows[0]["status"] = "error"
            (out / "records.jsonl").write_text(
                "".join(json.dumps(r) + "\n" for r in rows)
            )
            atomic_json(out / "run.json", meta)
            with (
                patch.dict(os.environ, {"SLURM_JOB_ID": "fixture"}),
                patch("benchmarks.mathcraft_v2.runner.identity", return_value=meta),
                patch("benchmarks.mathcraft_v2.runner.Backend") as backend,
            ):
                result = run("qwen-9b", out, out, lock)
            self.assertTrue(result["already_complete"])
            backend.assert_not_called()
            self.assertEqual(len((out / "records.jsonl").read_text().splitlines()), 25)

    def test_login_inference_is_rejected(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            self.assertRaisesRegex(RuntimeError, "Slurm"),
        ):
            run("qwen-9b", "/unused", "/unused", "/unused")

    def test_partial_resume_keeps_error_and_uses_case_seeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            lock = out / "environment.json"
            atomic_json(lock, {})
            first = record("qwen-9b", items()[0])
            first["status"] = "error"
            (out / "records.jsonl").write_text(json.dumps(first) + "\n")
            atomic_json(out / "run.json", {"fixture": True, "software": {}})
            called = []

            def generate(chat, seed):
                called.append(seed)
                return {
                    "response": json.dumps(example("en")),
                    "response_raw": "SYNTHETIC RESUME FIXTURE",
                    "finish_reason": "eos",
                    "final_response_status": "ok",
                    "generation_seconds": 1,
                    "input_tokens": 1,
                    "reasoning_tokens": 0,
                    "final_output_tokens": 1,
                }

            backend = SimpleNamespace(load_seconds=0, details={}, generate=generate)
            with (
                patch.dict(os.environ, {"SLURM_JOB_ID": "fixture"}),
                patch(
                    "benchmarks.mathcraft_v2.runner.identity",
                    return_value={"fixture": True, "software": {}},
                ),
                patch("benchmarks.mathcraft_v2.runner.software", return_value={}),
                patch("benchmarks.mathcraft_v2.runner.environment", return_value={}),
                patch(
                    "benchmarks.mathcraft_v2.runner.preflight",
                    return_value={
                        "max_input_tokens": 1,
                        "input_tokens": {i["id"]: 1 for i in items()},
                    },
                ),
                patch("benchmarks.mathcraft_v2.runner.Backend", return_value=backend),
            ):
                result = run("qwen-9b", out, out, lock)
            rows = [
                json.loads(s) for s in (out / "records.jsonl").read_text().splitlines()
            ]
            self.assertEqual(result["new_records"], 24)
            self.assertEqual(rows[0], first)
            self.assertEqual(called, [request_seed(i["id"]) for i in items()[1:]])
            self.assertEqual(len({r["id"] for r in rows}), 25)

    def test_submission_and_export_then_blinded_three_model_review(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, {"SCRATCH": tmp, "USER": "fixture"}),
        ):
            work = Path(tmp) / "mathcraft/benchmark-v2"
            old = Path(tmp) / "mathcraft/benchmark-v1"
            (old / "bootstrap/bin").mkdir(parents=True)
            (old / "bootstrap/bin/activate").touch()
            atomic_json(old / "environment.narval.json", {})
            for key, spec in models().items():
                d = old / "models" / key
                atomic_json(
                    d / "mathcraft-stage.json",
                    {
                        "repo": spec["repo"],
                        "revision": spec["revision"],
                        "weights_present": True,
                    },
                )
                atomic_json(
                    d / "model.safetensors.index.json",
                    {"weight_map": {"x": "fixture.safetensors"}},
                )
                (d / "fixture.safetensors").write_text(
                    "SYNTHETIC TEST FILE; NEVER A REAL WEIGHT"
                )
            submitted = []

            def fake_submit(command, **kwargs):
                if command[0] == "squeue":
                    return ""
                submitted.append(command)
                return str(900 + len(submitted))

            with patch("subprocess.check_output", side_effect=fake_submit):
                result = operations.submit(work)
            self.assertEqual(len(submitted), 3)
            self.assertEqual(len(result), 3)
            self.assertNotIn("qwen-math-7b", json.dumps(submitted))
            with patch("subprocess.check_output", return_value="901\n") as call:
                self.assertTrue(
                    all(
                        r["state"] == "already_queued_or_running"
                        for r in operations.submit(work)
                    )
                )
                self.assertEqual(call.call_count, 3)
            for key in models():
                d = work / "results/generation" / key
                atomic_json(
                    d / "run.json",
                    operations.identity(key, old / "environment.narval.json"),
                )
                atomic_json(
                    d / "sessions/fixture.json",
                    {
                        "id": "fixture",
                        "state": "finished",
                        "environment": {"slurm_job_id": "901"},
                    },
                )
                rows = [record(key, i) for i in items()]
                (d / "records.jsonl").write_text(
                    "".join(json.dumps(r) + "\n" for r in rows)
                )
                running = "JobID|State|ExitCode|Elapsed|AllocTRES|Start|End\n901|RUNNING|0:0|00:01:00|gres/gpu=1||\n"
                with (
                    patch("subprocess.check_output", return_value=running),
                    self.assertRaisesRegex(ValueError, "incomplete"),
                ):
                    operations.export(work, key)
                finished = running.replace("RUNNING", "COMPLETED")
                # A process killed before its finally block leaves stale state.
                atomic_json(
                    d / "sessions/fixture.json",
                    {
                        "id": "fixture",
                        "state": "running",
                        "environment": {"slurm_job_id": "901"},
                    },
                )
                with patch("subprocess.check_output", return_value=finished):
                    self.assertTrue(operations.export(work, key)["attempts_complete"])
            report = prepare(work / "exports", work / "review-fixture")
            self.assertEqual(report["responses"], 75)
            summary = json.loads(
                (work / "review-fixture/automatic-summary.json").read_text()
            )
            self.assertEqual(set(summary["models"]), set(models()))
            self.assertTrue(
                all(
                    s["answer_correctness"] == "unassessed"
                    for s in summary["models"].values()
                )
            )
            with self.assertRaises(ValueError):
                prepare(work / "exports", work / "review-fixture")


if __name__ == "__main__":
    unittest.main()
