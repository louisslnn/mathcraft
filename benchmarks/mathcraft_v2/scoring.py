"""Structure and LaTeX diagnostics, never an automatic mathematics verdict."""

from __future__ import annotations

import json
import re

from benchmarks.mathcraft.scoring import parse_question, unique_object

from .protocol import CONTENT_FIELDS, FIELDS


def math_spans(text):
    spans, errors = [], []
    opened = None
    start = 0
    cursor = 0
    while cursor < len(text):
        if text[cursor] != "$":
            cursor += 1
            continue
        delimiter = "$$" if text[cursor : cursor + 2] == "$$" else "$"
        if opened is None:
            opened, start = delimiter, cursor + len(delimiter)
        elif opened != delimiter:
            errors.append("mismatched_math_delimiter")
            opened = None
        else:
            spans.append(
                {
                    "start": start,
                    "end": cursor,
                    "delimiter": delimiter,
                    "latex": text[start:cursor],
                }
            )
            opened = None
        cursor += len(delimiter)
    if opened is not None:
        errors.append("unclosed_math_delimiter")
    return spans, errors


def latex_errors(text):
    spans, errors = math_spans(text)
    if re.search(r"[\x00-\x09\x0b-\x1f]", text):
        errors.append("control_character_or_bad_json_latex_escape")
    for match in re.finditer(r"\\[nt]", text):
        if not any(s["start"] <= match.start() < s["end"] for s in spans):
            errors.append("visible_newline_or_tab_escape")
    if re.search(r"\\\\[A-Za-z]", text):
        errors.append("double_backslash_in_decoded_latex")
    if re.search(r"\\[\[\]()]", text):
        errors.append("unsupported_math_delimiter")
    for match in re.finditer(r"\\[A-Za-z]+", text):
        if not any(s["start"] <= match.start() < s["end"] for s in spans):
            errors.append("latex_command_outside_math")
    for span in spans:
        if r"\frac" in span["latex"] and span["delimiter"] != "$$":
            errors.append("fraction_requires_display_math")
        depth = 0
        for match in re.finditer(r"(?<!\\)[{}]", span["latex"]):
            depth += 1 if match.group() == "{" else -1
            if depth < 0:
                errors.append("unbalanced_latex_braces")
                break
        if depth:
            errors.append("unbalanced_latex_braces")
    return sorted(set(errors)), spans


def assess(row):
    text = row.get("response", "")
    q, errors = parse_question(text, row["item"])
    # The inherited parser validates content keys but not their emitted order.
    try:
        json.loads(
            text,
            object_pairs_hook=unique_object,
            parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)),
        )
        json_valid = True
    except (ValueError, TypeError):
        json_valid = False
    if q is not None and tuple(q) != FIELDS:
        errors.append("wrong_field_order")
    latex = {}
    if q is not None:
        for key in CONTENT_FIELDS:
            if isinstance(q.get(key), str):
                issues, spans = latex_errors(q[key])
                latex[key] = {"errors": issues, "spans": spans}
    latex_ok = (
        q is not None
        and len(latex) == len(CONTENT_FIELDS)
        and not any(v["errors"] for v in latex.values())
    )
    complete = (
        row.get("status") == "ok"
        and row.get("finish_reason") == "eos"
        and row.get("final_response_status") == "ok"
    )
    return {
        "id": row["id"],
        "language": row["item"]["language"],
        "robustness": row["item"].get("robustness", False),
        "json_valid": json_valid,
        "contract_pass": not errors,
        "contract_errors": errors,
        "complete_response": complete,
        "latex_syntax_pass": latex_ok,
        "latex": latex,
        "question": q,
        "mathematics": "unassessed",
        "hint_quality": "unassessed",
        "solution_answer_agreement": "unassessed",
        "rendering": "unassessed",
    }
