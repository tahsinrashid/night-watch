from __future__ import annotations

import re

from app.core.errors import CompilationFailedError
from app.rule_engine.ast_nodes import RuleOutcome

_DECISION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bdecline\b", re.IGNORECASE), "DECLINE"),
    (re.compile(r"\bhold\b", re.IGNORECASE), "HOLD"),
    (re.compile(r"\bapprove\b", re.IGNORECASE), "APPROVE"),
]

_FORBIDDEN_DECISION_PATTERN = re.compile(r"\b(block|reject|flag|allow)\b", re.IGNORECASE)

_REASON_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\baccount\s+takeover\b", re.IGNORECASE), "ACCOUNT_TAKEOVER"),
    (re.compile(r"\bmule\s+activity\b", re.IGNORECASE), "MULE_ACTIVITY"),
    (re.compile(r"\bsocial\s+engineering\s+scam\b", re.IGNORECASE), "SOCIAL_ENGINEERING_SCAM"),
    (re.compile(r"\bcard\s+testing\b", re.IGNORECASE), "CARD_TESTING"),
    (re.compile(r"\bdormant\s+reactivation\b", re.IGNORECASE), "DORMANT_REACTIVATION"),
    (re.compile(r"\bno\s+fraud\s+reason\b", re.IGNORECASE), "NONE"),
]

_FREEZE_PATTERN = re.compile(r"\bfreeze\s+the\s+account\b", re.IGNORECASE)

_STOP_TRUE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\bdon['’]?t\s+check\s+any\s+further\s+rules\b", re.IGNORECASE),
    re.compile(r"\bdo\s+not\s+check\s+any\s+further\s+rules\b", re.IGNORECASE),
]

_STOP_FALSE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\bkeep\s+checking\s+the\s+rest\b", re.IGNORECASE),
]


def _normalize_quotes(text: str) -> str:
    return (
        text.replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .strip()
    )


def _find_stop_flag(text: str) -> bool:
    for pat in _STOP_TRUE_PATTERNS:
        if pat.search(text):
            return True
    for pat in _STOP_FALSE_PATTERNS:
        if pat.search(text):
            return False
    raise CompilationFailedError("Missing stop/continue instruction in rule text")


def _parse_outcome_clause(outcome_text: str) -> RuleOutcome:
    decision: str | None = None
    for pat, val in _DECISION_PATTERNS:
        if pat.search(outcome_text):
            decision = val
            break
    if decision is None:
        if _FORBIDDEN_DECISION_PATTERN.search(outcome_text):
            raise CompilationFailedError("Forbidden outcome synonym used")
        raise CompilationFailedError(f"Could not parse decision from: {outcome_text!r}")

    reason: str | None = None
    for pat, val in _REASON_PATTERNS:
        if pat.search(outcome_text):
            reason = val
            break
    if reason is None:
        raise CompilationFailedError(f"Could not parse reason from: {outcome_text!r}")

    freeze = bool(_FREEZE_PATTERN.search(outcome_text))
    if freeze and decision != "DECLINE":
        raise CompilationFailedError("Freeze is only valid on DECLINE rules")

    return RuleOutcome(decision=decision, reason=reason, freeze=freeze)


def split_rule_text(raw_text: str) -> tuple[str, RuleOutcome, bool]:
    """Split a natural-English rule into (condition_text, RuleOutcome, stop_bool).

    Supports:
    - Condition-first: "If <cond>, then <outcome>, and <stop>."
    - Condition-first without 'then': "If <cond>, <outcome>, and <stop>."
    - Outcome-first: "<outcome> when/if <cond>. Once that matches, <stop>."
    - Two-sentence forms with stop instruction in sentence 2.
    """
    text = _normalize_quotes(raw_text)
    if not text:
        raise CompilationFailedError("Empty rule text")

    stop = _find_stop_flag(text)

    # Strip trailing stop sentence if separate (e.g. ". Once that matches, don't check any further rules.")
    stop_sentence_re = re.compile(
        r"\.\s*(?:once\s+that\s+matches,\s*|if\s+(?:it|that)\s+matches,\s*|after\s+that,\s*)?"
        r"(?:and\s+)?(?:don't\s+check\s+any\s+further\s+rules|do\s+not\s+check\s+any\s+further\s+rules|keep\s+checking\s+the\s+rest)\.?\s*$",
        re.IGNORECASE,
    )
    body = stop_sentence_re.sub("", text).strip()
    if body.endswith("."):
        body = body[:-1].strip()

    # Case 1: Condition-first starting with If / When
    if re.match(r"^(?:if|when)\b", body, re.IGNORECASE):
        # Find the outcome split point: ", then <outcome>" or ", <decision_word> it ..."
        then_match = re.search(
            r",\s*then\s+(?=(?:approve|hold|decline)\b)",
            body,
            re.IGNORECASE,
        )
        if then_match:
            cond_part = body[: then_match.start()].strip()
            outcome_part = body[then_match.end() :].strip()
        else:
            # Find the last comma before the outcome verb
            outcome_verb_match = re.search(
                r",\s*(?=(?:approve|hold|decline)\s+(?:it|the\s+(?:transaction|event|payment|transfer))\b)",
                body,
                re.IGNORECASE,
            )
            if not outcome_verb_match:
                # Fallback: comma followed by approve/hold/decline
                outcome_verb_match = re.search(
                    r",\s*(?=(?:approve|hold|decline)\b)",
                    body,
                    re.IGNORECASE,
                )
            if not outcome_verb_match:
                raise CompilationFailedError(f"Could not separate condition and outcome in: {raw_text!r}")
            cond_part = body[: outcome_verb_match.start()].strip()
            outcome_part = body[outcome_verb_match.end() :].strip()

        # Strip leading If / When
        cond_part = re.sub(r"^(?:if|when)\s+", "", cond_part, flags=re.IGNORECASE).strip()
        outcome = _parse_outcome_clause(outcome_part)
        return cond_part, outcome, stop

    # Case 2: Outcome-first ("Decline it as ... when/if <cond>")
    split_match = re.search(r"\b(?:when|if)\b", body, re.IGNORECASE)
    if split_match:
        outcome_part = body[: split_match.start()].strip()
        cond_part = body[split_match.end() :].strip()
        # Strip inline stop clause if it was attached at the end of cond_part
        inline_stop_re = re.compile(
            r",?\s*(?:and\s+)?(?:don't\s+check\s+any\s+further\s+rules|do\s+not\s+check\s+any\s+further\s+rules|keep\s+checking\s+the\s+rest)\s*$",
            re.IGNORECASE,
        )
        cond_part = inline_stop_re.sub("", cond_part).strip()
        outcome = _parse_outcome_clause(outcome_part)
        return cond_part, outcome, stop

    raise CompilationFailedError(f"Unrecognized rule sentence structure: {raw_text!r}")
