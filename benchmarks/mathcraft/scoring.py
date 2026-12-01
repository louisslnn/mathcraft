from __future__ import annotations

import ast
from contextlib import contextmanager
import importlib.util
import json
import re
import signal

from .common import REPO

FIELDS = {
    "prompt",
    "answer",
    "solution",
    "hint",
    "teacherTip",
    "format",
    "topic",
    "subtopic",
    "prepLevel",
    "difficulty",
    "verification_expression",
}
DIMENSIONS = ("mathematics", "curriculum", "language", "presentation", "teaching")


@contextmanager
def deadline(seconds):
    def expired(*_):
        raise TimeoutError("Symbolic evaluation exceeded its time budget")

    previous = signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"Duplicate JSON key: {key}")
        obj[key] = value
    return obj


def parse_question(text, item):
    errors = []
    try:
        data = json.loads(
            text,
            object_pairs_hook=unique_object,
            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
        )
    except (ValueError, TypeError) as error:
        return None, ["invalid_json: " + str(error)]
    if (
        not isinstance(data, dict)
        or set(data) != {"questions"}
        or not isinstance(data.get("questions"), list)
        or len(data["questions"]) != 1
    ):
        return None, ["expected_exactly_one_question_in_questions_array"]
    q = data["questions"][0]
    if not isinstance(q, dict):
        return None, ["question_not_object"]
    if set(q) != FIELDS:
        errors.append("question_keys_do_not_match_contract")
    for key in FIELDS - {"verification_expression"}:
        if not isinstance(q.get(key), str) or not q[key].strip():
            errors.append("missing_or_empty_string:" + key)
    expression = q.get("verification_expression")
    if expression is not None and not isinstance(expression, str):
        errors.append("invalid_verification_expression_type")
    b = item["brief"]
    for key, expected in [
        ("format", b["format"]),
        ("topic", b["topic"]),
        ("subtopic", b["subtopic"]),
        ("prepLevel", b["level"]),
        ("difficulty", b["difficulty"]),
    ]:
        if q.get(key) != expected:
            errors.append("metadata_mismatch:" + key)
    prompt = q.get("prompt", "")
    if isinstance(prompt, str):
        options = re.findall(r"(?:^|\n)\s*[-*]?\s*([ABCD])\)\s*([^\n]+)", prompt)
        if b["format"] == "Multiple Choice":
            if [letter for letter, _ in options] != list("ABCD"):
                errors.append("expected_four_vertical_options_A_to_D")
            if len({re.sub(r"\s", "", text) for _, text in options}) != 4:
                errors.append("duplicate_or_missing_options")
            answer = q.get("answer", "")
            if not isinstance(answer, str) or not re.match(
                r"^\s*[ABCD](?:\)|[.:\s-]|$)", answer
            ):
                errors.append("missing_multiple_choice_answer_key")
        elif options:
            errors.append("unexpected_multiple_choice_options")
    for key in ("prompt", "answer", "solution", "hint", "teacherTip"):
        value = q.get(key)
        if isinstance(value, str) and value.count("$") % 2:
            errors.append("unbalanced_math_delimiters:" + key)
    return q, errors


def safe_expression(text):
    """Guard the legacy parser's Python-eval surface; rejected inputs stay unsupported."""
    if not isinstance(text, str) or len(text) > 1000 or "__" in text:
        return False
    if not re.fullmatch(r"[\w\s+*/().,^=\-\\${}]+", text, flags=re.ASCII):
        return False
    # Old LaTeX normalisation runs only after characters have been screened.
    spec = importlib.util.spec_from_file_location(
        "mathcraft_legacy", REPO / "backend/api/services/sympy_validator.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cleaned = module._clean_latex(text)
    try:
        for side in cleaned.split("="):
            tree = ast.parse(side.strip(), mode="eval")
            for node in ast.walk(tree):
                if isinstance(node, ast.Name) and not (
                    node.id in {"sqrt", "sin", "cos", "tan", "log", "exp", "pi", "E"}
                    or re.fullmatch(r"[a-zA-Z]", node.id)
                ):
                    return False
                if isinstance(node, ast.Call) and (
                    not isinstance(node.func, ast.Name)
                    or node.func.id not in {"sqrt", "sin", "cos", "tan", "log", "exp"}
                    or node.keywords
                ):
                    return False
                if not isinstance(
                    node,
                    (
                        ast.Expression,
                        ast.BinOp,
                        ast.UnaryOp,
                        ast.Name,
                        ast.Load,
                        ast.Constant,
                        ast.Add,
                        ast.Sub,
                        ast.Mult,
                        ast.Div,
                        ast.Pow,
                        ast.USub,
                        ast.UAdd,
                        ast.Call,
                    ),
                ):
                    return False
                if isinstance(node, ast.Constant) and (
                    type(node.value) not in (int, float) or abs(node.value) > 1e12
                ):
                    return False
    except (SyntaxError, ValueError, OverflowError):
        return False
    return True


def legacy_check(q):
    """Use the repository's unchanged local checker; never import the Wolfram/Gemini services."""
    if not q or not isinstance(q.get("format"), str):
        return {"status": "skipped", "detail": "No parseable question"}
    if q["format"].lower() not in {
        "word problem",
        "short answer",
        "situational (sit)",
    } or not q.get("verification_expression"):
        return {"status": "skipped", "detail": "Legacy format/expression gate"}
    expression, answer = q.get("verification_expression"), q.get("answer")
    if not safe_expression(expression) or not safe_expression(answer):
        return {
            "status": "unsupported",
            "detail": "Input guard rejected text before legacy evaluation",
        }
    try:
        with deadline(5):
            spec = importlib.util.spec_from_file_location(
                "mathcraft_legacy", REPO / "backend/api/services/sympy_validator.py"
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            status, detail = module.verify_with_sympy(expression, answer)
            return {"status": status, "detail": detail}
    except Exception as error:
        return {
            "status": "unsupported",
            "detail": type(error).__name__ + ": " + str(error),
        }


def final_boxed_answer(text):
    starts = list(re.finditer(r"\\boxed\s*\{", text))
    if not starts:
        return None
    start = starts[-1]
    depth = 1
    for index in range(start.end(), len(text)):
        char = text[index]
        previous, slashes = index - 1, 0
        while previous >= 0 and text[previous] == "\\":
            slashes += 1
            previous -= 1
        if slashes % 2:
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start.start() : index + 1]
    return None


def solver_score(text, gold):
    from math_verify import ExprExtractionConfig, LatexExtractionConfig, parse, verify

    try:
        with deadline(10):
            config = [LatexExtractionConfig(), ExprExtractionConfig()]
            reference = parse(
                r"\boxed{" + str(gold).strip().strip("$") + "}",
                extraction_config=config,
                fallback_mode="no_fallback",
            )
            if not reference:
                return {"outcome": "reference_error", "correct": False}
            # Require the final boxed answer, not an arbitrary intermediate number.
            boxed = final_boxed_answer(text)
            predicted = (
                parse(
                    boxed,
                    extraction_config=[
                        LatexExtractionConfig(
                            boxed_match_priority=0, try_extract_without_anchor=False
                        )
                    ],
                    fallback_mode="no_fallback",
                )
                if boxed
                else []
            )
            if not predicted:
                return {"outcome": "extraction_error", "correct": False}
            correct = bool(verify(reference, predicted))
            return {
                "outcome": "correct" if correct else "incorrect",
                "correct": correct,
                "reference_parsed": str(reference),
                "prediction_parsed": str(predicted),
            }
    except Exception as error:
        return {
            "outcome": "verification_error",
            "correct": False,
            "detail": type(error).__name__ + ": " + str(error),
        }


def score_record(row):
    if row["status"] != "ok":
        return {"id": row["id"], "outcome": "operational_error", "correct": False}
    if row["item"]["kind"] == "solver":
        return {"id": row["id"], **solver_score(row["response"], row["item"]["gold"])}
    q, errors = parse_question(row["response"], row["item"])
    return {
        "id": row["id"],
        "parsed": q,
        "contract_errors": errors,
        "contract_pass": not errors,
        "legacy_checker": legacy_check(q),
        "complete_response": row.get("finish_reason") == "eos",
        "requires_independent_review": True,
    }


def usable(row, score, review):
    return bool(
        row["status"] == "ok"
        and score.get("contract_pass")
        and score.get("complete_response")
        and not row.get("thinking_leak")
        and review
        and review.get("reviewed") == "yes"
        and all(review.get(d) == "pass" for d in DIMENSIONS)
    )
