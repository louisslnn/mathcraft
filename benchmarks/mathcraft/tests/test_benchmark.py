import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from benchmarks.mathcraft.common import (
    atomic_json,
    audit_briefs,
    digest,
    models,
    protocol,
    read_jsonl,
    write_jsonl,
)
from benchmarks.mathcraft.inference import run
from benchmarks.mathcraft.report import analyse
from benchmarks.mathcraft.review import collect_runs, load_reviews, make_review
from benchmarks.mathcraft.scoring import (
    legacy_check,
    parse_question,
    safe_expression,
    solver_score,
    usable,
)
from benchmarks.mathcraft.suite import (
    generation_items,
    load_items,
    messages,
    normalized_question,
)


def question(item):
    b = item["brief"]
    return dict(
        prompt="Compute $2+3$.",
        answer="$5$",
        solution="$2+3=5$.",
        hint="Add.",
        teacherTip="Check the sum.",
        format=b["format"],
        topic=b["topic"],
        subtopic=b["subtopic"],
        prepLevel=b["level"],
        difficulty=b["difficulty"],
        verification_expression="2+3",
    )


def record(key, item):
    return {
        "id": item["id"],
        "model_key": key,
        "item": item,
        "backend": "transformers",
        "scored": True,
        "status": "ok",
        "response": json.dumps({"questions": [question(item)]})
        if item["kind"] == "generation"
        else r"\boxed{" + item["gold"] + "}",
        "finish_reason": "eos",
        "generation_seconds": 1.0,
        "tokens_per_second": 20.0,
        "peak_allocated_bytes": [100] * models()[key]["gpus"],
    }


def fixture_runs(root, selection="generation"):
    # Only temporary unit-test fixtures. Never write fabricated predictions to benchmark results.
    for key, spec in models().items():
        folder = root / selection / key
        items = load_items(selection)
        atomic_json(
            folder / "run.json",
            {
                "model": dict(spec, key=key),
                "protocol": protocol(),
                "source_sha256": "test-fixture",
                "items_sha256": digest(items),
                "selection": selection,
                "scored": True,
                "software": {},
            },
        )
        write_jsonl(folder / "records.jsonl", [record(key, item) for item in items])


class SuiteTests(unittest.TestCase):
    def test_frozen_counts_pairing_and_audit(self):
        self.assertEqual(len(load_items("all")), 425)
        items = generation_items()
        self.assertEqual(sum(not r["robustness"] for r in items), 24)
        self.assertEqual(sum(r["robustness"] for r in items), 1)
        self.assertEqual(len(audit_briefs()), 3)
        self.assertEqual(
            {b["brief"]["level"] for b in items},
            {
                "Sec I",
                "Sec II",
                "Sec III",
                "Sec IV (CST)",
                "Sec IV (TS)",
                "Sec IV (SN)",
                "Sec V (CST)",
                "Sec V (TS)",
                "Sec V (SN)",
            },
        )
        self.assertEqual(
            {lang: sum(r["language"] == lang for r in items) for lang in ("en", "fr")},
            {"en": 12, "fr": 13},
        )

    def test_no_overlap_and_no_gold_in_messages(self):
        items = load_items("solver")
        mgsm = {
            normalized_question(r["question"])
            for r in items
            if r["dataset"] == "mgsm" and r["language"] == "en"
        }
        gsm = {
            normalized_question(r["question"]) for r in items if r["dataset"] == "gsm8k"
        }
        self.assertFalse(mgsm & gsm)
        for row in items:
            altered = dict(row, gold="SECRET_GOLD_MUST_NEVER_BE_SENT")
            self.assertNotIn("SECRET_GOLD", json.dumps(messages(altered)))

    def test_translations_paired_by_source_index(self):
        pairs = {}
        for row in load_items("solver"):
            if row["dataset"] == "mgsm":
                pairs.setdefault(row["pair_id"], []).append(row)
        self.assertEqual(len(pairs), 100)
        for rows in pairs.values():
            self.assertEqual({r["language"] for r in rows}, {"en", "fr"})
            self.assertEqual(len({r["gold"] for r in rows}), 1)


class ScoringTests(unittest.TestCase):
    def test_malformed_final_box_does_not_fall_back_to_an_earlier_answer(self):
        self.assertEqual(
            solver_score(r"Intermediate $5$, final \boxed{", "5")["outcome"],
            "extraction_error",
        )
        self.assertEqual(
            solver_score(r"\boxed{5} but final \boxed{", "5")["outcome"],
            "extraction_error",
        )

    def setUp(self):
        self.item = generation_items()[0]

    def test_malformed_json_and_duplicate_keys_fail(self):
        for text in [
            "```json\n{}\n```",
            '{"questions":[],"questions":[]}',
            '{"questions":NaN}',
        ]:
            self.assertTrue(parse_question(text, self.item)[1])

    def test_contract_pass_does_not_mean_math_is_correct(self):
        q = question(self.item)
        q.update(
            prompt="Compute $2+3$.",
            answer="$4$",
            solution="$2+3=4$.",
            verification_expression="2+2",
        )
        _, errors = parse_question(json.dumps({"questions": [q]}), self.item)
        self.assertEqual(errors, [])
        self.assertEqual(legacy_check(q)["status"], "verified")
        row = record("qwen-9b", self.item)
        self.assertFalse(
            usable(row, {"contract_pass": True, "complete_response": True}, None)
        )

    def test_multiple_choice_contract_and_drift(self):
        item = next(
            r for r in generation_items() if r["brief"]["format"] == "Multiple Choice"
        )
        q = question(item)
        q.update(
            prompt="Compute $2+3$.\n- A) $3$\n- B) $4$\n- C) $5$\n- D) $6$",
            answer="C) $5$",
        )
        self.assertEqual(parse_question(json.dumps({"questions": [q]}), item)[1], [])
        q["prompt"] = q["prompt"].replace("D) $6$", "D) $5$")
        self.assertIn(
            "duplicate_or_missing_options",
            parse_question(json.dumps({"questions": [q]}), item)[1],
        )
        q = question(self.item)
        q["prompt"] += "\n- A) $1$\n- B) $2$\n- C) $3$\n- D) $4$"
        self.assertIn(
            "unexpected_multiple_choice_options",
            parse_question(json.dumps({"questions": [q]}), self.item)[1],
        )

    def test_incomplete_roots_wrong_arithmetic_and_equivalence(self):
        self.assertFalse(solver_score(r"\boxed{2}", r"\{-2,2\}")["correct"])
        self.assertFalse(solver_score(r"\boxed{4}", "5")["correct"])
        self.assertTrue(solver_score(r"\boxed{\frac{1}{2}}", "0.5")["correct"])
        self.assertTrue(solver_score(r"\boxed{\{-2,2\}}", r"\{2,-2\}")["correct"])

    def test_intermediate_numbers_not_accepted_as_final(self):
        self.assertEqual(
            solver_score("Earlier I computed 5, but cannot finish.", "5")["outcome"],
            "extraction_error",
        )
        self.assertFalse(
            solver_score(r"\boxed{5} then final \boxed{6}", "5")["correct"]
        )

    def test_legacy_evaluator_rejects_python_code(self):
        for value in [
            "__import__('os').system('whoami')",
            "x.__class__",
            "open(1)",
            "[x for x in range(3)]",
            "x[0]",
        ]:
            self.assertFalse(safe_expression(value))
        self.assertTrue(safe_expression("2*x+3-7"))

    def test_units_and_named_answers_remain_unsupported(self):
        q = question(self.item)
        q.update(answer="x = 5 hours", verification_expression="2*x-10")
        self.assertEqual(legacy_check(q)["status"], "unsupported")

    def test_uncertainty_and_truncation_never_pass_usability(self):
        row = record("qwen-9b", self.item)
        review = dict(
            reviewed="yes",
            mathematics="pass",
            curriculum="pass",
            language="pass",
            presentation="pass",
            teaching="pass",
        )
        score = {"contract_pass": True, "complete_response": True}
        self.assertTrue(usable(row, score, review))
        self.assertFalse(usable(row, dict(score, complete_response=False), review))
        self.assertFalse(usable(row, score, dict(review, language="uncertain")))


class PersistenceTests(unittest.TestCase):
    def test_partial_tail_recovery_preserves_complete_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "records.jsonl"
            path.write_bytes(b'{"id":"one"}\n{"id":')
            self.assertEqual(read_jsonl(path, repair_tail=True), [{"id": "one"}])
            self.assertEqual(path.with_suffix(".jsonl.partial").read_bytes(), b'{"id":')
            self.assertEqual(read_jsonl(path), [{"id": "one"}])

    def test_full_final_line_is_kept_and_newline_repaired(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "records.jsonl"
            path.write_bytes(b'{"id":"one"}')
            self.assertEqual(read_jsonl(path, repair_tail=True), [{"id": "one"}])
            self.assertTrue(path.read_bytes().endswith(b"\n"))

    def test_corrupt_middle_or_terminated_line_is_not_discarded(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "records.jsonl"
            path.write_bytes(b"{broken}\n")
            with self.assertRaises(ValueError):
                read_jsonl(path, repair_tail=True)

    def test_resume_keeps_first_attempt_including_errors(self):
        class FakeBackend:
            calls = 0
            load_seconds, details = 0.0, {}

            def __init__(self, *args):
                pass

            def generate(self, *args):
                FakeBackend.calls += 1
                if FakeBackend.calls == 2:
                    raise RuntimeError("test interrupted second attempt")
                return {
                    "response": "READY",
                    "input_tokens": 4,
                    "output_tokens": 1,
                    "finish_reason": "eos",
                    "generation_seconds": 0.1,
                }

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("benchmarks.mathcraft.inference.Backend", FakeBackend),
        ):
            with self.assertRaises(RuntimeError):
                run("qwen-9b", tmp, tmp, "generation", smoke=True)
            before = (Path(tmp) / "records.jsonl").read_bytes()
            run("qwen-9b", tmp, tmp, "generation", smoke=True)
            self.assertEqual(FakeBackend.calls, 2)
            self.assertEqual((Path(tmp) / "records.jsonl").read_bytes(), before)
            self.assertEqual(
                [r["status"] for r in read_jsonl(Path(tmp) / "records.jsonl")],
                ["ok", "error"],
            )


class ReviewReportTests(unittest.TestCase):
    def test_blinded_audit_and_no_fabricated_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture_runs(root / "runs")
            result = make_review(root / "runs", root / "review")
            self.assertEqual(result, {"assistant_rows": 100, "team_rows": 24})
            with (root / "review/team_statements_first.csv").open(
                encoding="utf-8-sig"
            ) as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 24)
            self.assertNotIn("model_key", rows[0])
            self.assertNotIn("raw_response", rows[0])
            result = analyse(root / "runs", root / "report", root / "review")
            self.assertEqual(result["status"], "incomplete")
            summary = json.loads((root / "report/summary.json").read_text())
            self.assertTrue(
                all(
                    m["assistant"]["reviewed"] == 0 and m["assistant"]["usable"] == 0
                    for m in summary["models"].values()
                )
            )
            with self.assertRaises(ValueError):
                make_review(root / "runs", root / "review")

    def test_stale_review_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture_runs(root / "runs")
            make_review(root / "runs", root / "review")
            path = root / "runs/generation/qwen-9b/records.jsonl"
            rows = read_jsonl(path)
            rows[0]["response"] = "changed"
            write_jsonl(path, rows)
            with self.assertRaises(ValueError):
                load_reviews(root / "review", collect_runs(root / "runs"))

    def test_campaigns_merge_without_double_counting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture_runs(root, "generation")
            fixture_runs(root, "solver")
            runs = collect_runs(root)
            self.assertEqual(len(runs["qwen-9b"]["records"]), 425)
            self.assertEqual(len(runs["qwen-9b"]["paths"]), 2)
            result = analyse(root, root / "report")
            self.assertEqual(result["records_analysed"], 1700)
            summary = json.loads((root / "report/summary.json").read_text())
            self.assertTrue(
                all(
                    sum(s["correct"] for s in m["solver"].values()) == 400
                    for m in summary["models"].values()
                )
            )
            extra = root / "duplicate/qwen-9b"
            extra.mkdir(parents=True)
            original = root / "generation/qwen-9b"
            for name in ("run.json", "records.jsonl"):
                (extra / name).write_bytes((original / name).read_bytes())
            with self.assertRaises(ValueError):
                collect_runs(root)


if __name__ == "__main__":
    unittest.main()
