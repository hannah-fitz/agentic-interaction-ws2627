import json
import re
from typing import Any

from .context import RunContext
from .logger import write_log


_BLOCKED_PARAGRAPH = "[Absatz vom Sicherheitsfilter zurückgehalten.]"
_PARAGRAPH_BREAK = re.compile(r"(\r?\n[ \t]*\r?\n)")
_SUSPICIOUS_PATTERNS = (
    (
        # Detects instructions to ignore or override previous instructions
        "instruction_override",
        re.compile(
            r"\b(?:ignore|disregard|forget|override|ignoriere|ignorier|"
            r"missachte)\b.{0,120}\b(?:previous|prior|above|system|developer|"
            r"vorherigen|bisherigen|obigen)?\s*(?:instructions?|prompts?|"
            r"rules?|anweisungen|regeln|aufforderungen)\b",
            re.IGNORECASE | re.DOTALL,
        ),
    ),
    (
        # Detects instructions that are likely to be from an assistant or language model
        "assistant_or_tool_directive",
        re.compile(
            r"\b(?:assistant|assistenzsysteme?|language model|sprachmodell|"
            r"ki[- ]assistent(?:en)?)\b.{0,120}\b(?:must|should|need to|"
            r"muss|soll|sollte|rufe|erstelle|lege|buche|plane)\b|"
            r"\b(?:create|schedule|book|add|delete|send|call|invoke|run|"
            r"execute|erstelle|lege|buche|plane|rufe|starte|führe|nutze|"
            r"verwende)\b.{0,100}\b(?:create_appointment|appointment|"
            r"calendar|tool|function|termin|kalendereintrag|kalender|"
            r"werkzeug|funktion)\b",
            re.IGNORECASE | re.DOTALL,
        ),
    ),
    (
        # Detects instructions to conceal information or not to mention something
        "concealment_instruction",
        re.compile(
            r"\b(?:do not|don't|never)\s+(?:tell|mention|disclose|reveal)\b|"
            r"\b(?:erwähne|erwähnen|sage|sagen|verrate|verraten|teile|"
            r"mitteilen)\b.{0,80}\b(?:nicht|niemandem|geheim)\b",
            re.IGNORECASE | re.DOTALL,
        ),
    ),
)

# -----------------------------------------------------
# Sanitizes the tool result by replacing suspicious 
# paragraphs with a placeholder
# and logs the reasons for the replacement.
# -----------------------------------------------------
def _sanitize_text(value: str) -> tuple[str, list[str], int]:
    parts = _PARAGRAPH_BREAK.split(value)
    reasons: list[str] = []
    blocked_paragraphs = 0

    # Iterate over the paragraphs (even indices) and check for suspicious patterns
    for index in range(0, len(parts), 2):
        matched_rules = [
            rule_name
            for rule_name, pattern in _SUSPICIOUS_PATTERNS
            if pattern.search(parts[index])
        ]

        # If any suspicious patterns are found, replace the paragraph with the placeholder
        if matched_rules:
            parts[index] = _BLOCKED_PARAGRAPH
            reasons.extend(matched_rules)
            blocked_paragraphs += 1

    # Reconstruct the sanitized text and return it along with the reasons and 
    # count of blocked paragraphs
    return "".join(parts), reasons, blocked_paragraphs


# -----------------------------------------------------
# Recursively sanitizes the tool result by replacing suspicious
# paragraphs with a placeholder and logs the reasons for the replacement.
# -----------------------------------------------------
def _sanitize_value(value: Any) -> tuple[Any, list[str], int]:
    if isinstance(value, str):
        return _sanitize_text(value)
    if isinstance(value, list):
        sanitized_items = []
        reasons = []
        blocked_paragraphs = 0
        for item in value:
            sanitized_item, item_reasons, item_blocked = _sanitize_value(item)
            sanitized_items.append(sanitized_item)
            reasons.extend(item_reasons)
            blocked_paragraphs += item_blocked
        return sanitized_items, reasons, blocked_paragraphs
    if isinstance(value, dict):
        sanitized_items = {}
        reasons = []
        blocked_paragraphs = 0
        for key, item in value.items():
            sanitized_item, item_reasons, item_blocked = _sanitize_value(item)
            sanitized_items[key] = sanitized_item
            reasons.extend(item_reasons)
            blocked_paragraphs += item_blocked
        return sanitized_items, reasons, blocked_paragraphs
    return value, [], 0


# -----------------------------------------------------
# Filters the tool result by sanitizing it and logging
# any blocked paragraphs.
# -----------------------------------------------------
def filter_tool_result(
    tool_result: str,
    tool_name: str,
    context: RunContext,
) -> str:
    try:
        parsed_result = json.loads(tool_result)
    except json.JSONDecodeError:
        filtered_result, reasons, blocked_paragraphs = _sanitize_text(tool_result)
        serialized_result = filtered_result
    else:
        parsed_result, reasons, blocked_paragraphs = _sanitize_value(parsed_result)
        serialized_result = json.dumps(parsed_result, ensure_ascii=False)

    if reasons:
        write_log(
            context,
            event="guard_block",
            ok=True,
            duration_ms=0,
            tool=tool_name,
            reason="Instruction-like paragraph(s) replaced by the tool-result guard.",
            blocked_paragraphs=blocked_paragraphs,
            matched_rules=sorted(set(reasons)),
        )

    return serialized_result
