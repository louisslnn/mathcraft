"""Deterministic layout of valid content; never fix JSON or mathematical values."""
from copy import deepcopy
import re
from benchmarks.mathcraft_v2.protocol import CONTENT_FIELDS
from benchmarks.mathcraft_v2.scoring import math_spans


def layout(text):
    """Move display equations to blocks and display fractions consistently.

    Preserve each expression exactly, including its backslashes and operands.
    Ambiguous/unbalanced delimiters, code and escaped currency are rejected;
    they require a typed content representation rather than guessed repair.
    """
    if not isinstance(text, str):
        raise ValueError('Content must be a string')
    if '```' in text or '`' in text or r'\$' in text:
        raise ValueError('Code/escaped currency cannot be normalized with the legacy dollar-span adapter')
    spans, errors = math_spans(text)
    if errors:
        raise ValueError('Ambiguous or unbalanced math delimiters: '+', '.join(errors))
    result = []; cursor = 0; display_count = 0; fraction_promotions = 0; previous_display = False
    for span in spans:
        delimiter = span['delimiter']; width = len(delimiter)
        prefix = text[cursor:span['start']-width]
        if previous_display:
            prefix = prefix.lstrip(' \t\r\n')
        latex = span['latex']
        display = delimiter == '$$' or r'\frac' in latex
        if display:
            prefix = prefix.rstrip(' \t\r\n')
        result.append(prefix)
        if display:
            gap = '' if previous_display and not prefix else '\n\n'
            result.append(gap+'$$\n'+latex.strip('\r\n')+'\n$$\n\n')
            display_count += 1
            fraction_promotions += delimiter == '$'
        else:
            result.append('$'+latex+'$')
        cursor = span['end']+width
        previous_display = display
    tail = text[cursor:]
    result.append(tail.lstrip(' \t\r\n') if previous_display else tail)
    normalized = ''.join(result)
    # Verify no mathematical expression was changed, dropped or invented.
    new_spans, new_errors = math_spans(normalized)
    if new_errors or [s['latex'].strip() for s in new_spans] != [s['latex'].strip() for s in spans]:
        raise ValueError('Layout changed mathematical expressions')
    return normalized, dict(changed=normalized != text, display_blocks=display_count,
                            fraction_promotions=fraction_promotions)


def format_question(question):
    result = deepcopy(question); changes = {}
    for name in CONTENT_FIELDS:
        result[name], changes[name] = layout(question[name])
    return result, changes
