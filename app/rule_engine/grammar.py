from __future__ import annotations

import re

# Group prefix patterns (Rule Language Section 1.7)
ALL_COLON_RE = re.compile(
    r"^(?:all\s+(?:of\s+)?(?:these|the\s+following|those)|"
    r"(?:two|three|four|five|six|seven|eight|nine|ten|\d+)\s+things(?:\s+come\s+together|\s+are\s+true|\s+hold|\s+happen)?|"
    r"every\s+one\s+of\s+(?:these|the\s+following))\s*:\s*(.+)$",
    re.IGNORECASE,
)

ANY_COLON_RE = re.compile(
    r"^(?:any\s+(?:one\s+)?of\s+(?:these|the\s+following|those)|"
    r"at\s+least\s+one\s+of\s+(?:these|the\s+following|those)|"
    r"either\s+of\s+(?:these|the\s+following))\s*:\s*(.+)$",
    re.IGNORECASE,
)

NOT_PREFIX_RE = re.compile(
    r"^it\s+is\s+not\s+the\s+case\s+that\s+(.+)$",
    re.IGNORECASE,
)

EMPTY_ALL_RE = re.compile(
    r"^(?:all\s+of\s+an\s+empty\s+list\s+of\s+conditions(?:\s+are\s+met)?(?:,\s*which\s+is\s+always\s+true)?)$",
    re.IGNORECASE,
)

EMPTY_ANY_RE = re.compile(
    r"^(?:(?:any|one|any\s+one)\s+of\s+an\s+empty\s+list\s+of\s+conditions(?:\s+(?:is|are)\s+met)?(?:,\s*which\s+is\s+(?:never\s+true|always\s+false))?)$",
    re.IGNORECASE,
)

# Phrases containing 'and'/'or' that are NOT logical group splitters
_PROTECTED_IDIOM_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bor\s+less\b", re.IGNORECASE), "__IDIOM_OR_LESS__"),
    (re.compile(r"\bor\s+more\b", re.IGNORECASE), "__IDIOM_OR_MORE__"),
    (re.compile(r"\bor\s+older\b", re.IGNORECASE), "__IDIOM_OR_OLDER__"),
    (re.compile(r"\bmissing\s+or\s+null\b", re.IGNORECASE), "__IDIOM_MISSING_OR_NULL__"),
    (re.compile(r"\btransfers\s+or\s+mfs\s+cash-outs\b", re.IGNORECASE), "__IDIOM_TR_OR_MFS__"),
    (re.compile(r"\btransfers\s+or\s+logins\b", re.IGNORECASE), "__IDIOM_TR_OR_LOGIN__"),
    (re.compile(r"\blogins\s+or\s+transfers\b", re.IGNORECASE), "__IDIOM_LOGIN_OR_TR__"),
    (re.compile(r"\btransfers,\s*mfs\s+cash-outs,\s*card\s+payments\s+or\s+bill\s+payments\b", re.IGNORECASE), "__IDIOM_OUT4__"),
    (re.compile(r"\ba\s+transfer,\s*mfs\s+cash-out,\s*card\s+payment\s+or\s+bill\s+payment\b", re.IGNORECASE), "__IDIOM_OUT4S__"),
]


def mask_idioms(masked_text: str) -> tuple[str, dict[str, str]]:
    """Temporarily replace fixed English idioms containing 'or'/'and' before splitting."""
    replacements: dict[str, str] = {}
    out = masked_text
    for idx, (pat, token) in enumerate(_PROTECTED_IDIOM_PATTERNS):
        def _repl(m: re.Match[str], tok: str = token, i: int = idx) -> str:
            key = f"{tok}_{len(replacements)}__"
            replacements[key] = m.group(0)
            return key

        out = pat.sub(_repl, out)
    return out, replacements


def unmask_idioms(text: str, replacements: dict[str, str]) -> str:
    out = text
    for key, val in replacements.items():
        out = out.replace(key, val)
    return out


def split_top_level_and(masked_text: str) -> list[str]:
    """Split a conjunction into top-level parts while preserving nested 'both...and' and 'either...or'."""
    idiom_masked, reps = mask_idioms(masked_text)

    # First handle explicit connector phrases like ", and on top of both of those " or ", and also "
    connector_re = re.compile(
        r",\s*and\s+(?:on\s+top\s+of\s+(?:both\s+of\s+those|all\s+of\s+(?:that|those)|that)\s+|also\s+)?",
        re.IGNORECASE,
    )

    parts = _split_respecting_groups(idiom_masked, connector_re)
    if len(parts) > 1:
        # Also split leading comma-separated items if this came from a colon list ("A, B, and C")
        expanded: list[str] = []
        for idx, p in enumerate(parts):
            if idx < len(parts) - 1 and _looks_like_comma_list_head(p):
                expanded.extend(_split_commas_outside_groups(p))
            else:
                expanded.append(p)
        return [unmask_idioms(x.strip(), reps) for x in expanded if x.strip()]

    # Try bare ' and ' outside nested both/either
    and_re = re.compile(r"\s+and\s+", re.IGNORECASE)
    parts = _split_respecting_groups(idiom_masked, and_re)
    if len(parts) > 1:
        return [unmask_idioms(x.strip(), reps) for x in parts if x.strip()]

    return [masked_text.strip()]


def split_top_level_or(masked_text: str) -> list[str]:
    """Split a disjunction into top-level parts while preserving nested 'both...and' and 'either...or'."""
    idiom_masked, reps = mask_idioms(masked_text)
    or_re = re.compile(r"(?:,\s*or\s+|\s+or\s+)", re.IGNORECASE)
    parts = _split_respecting_groups(idiom_masked, or_re)
    if len(parts) > 1:
        expanded: list[str] = []
        for idx, p in enumerate(parts):
            if idx < len(parts) - 1 and _looks_like_comma_list_head(p):
                expanded.extend(_split_commas_outside_groups(p))
            else:
                expanded.append(p)
        return [unmask_idioms(x.strip(), reps) for x in expanded if x.strip()]
    return [masked_text.strip()]


def _looks_like_comma_list_head(chunk: str) -> bool:
    """Detect 'A, B' before ', and C' in spoken lists (not 'contains any of these, ignoring case:')."""
    if "," not in chunk:
        return False
    lower = chunk.lower()
    if "ignoring case" in lower or "is one of" in lower or "is none of" in lower:
        return False
    return True


def _split_commas_outside_groups(text: str) -> list[str]:
    """Split comma-separated clauses outside 'either...or' / 'both...and' / list literals."""
    parts: list[str] = []
    start = 0
    in_either = False
    in_both = False
    lower = text.lower()
    i = 0
    while i < len(text):
        if lower.startswith("either ", i):
            in_either = True
        elif lower.startswith("both ", i):
            in_both = True
        elif text[i] == "," and not in_either and not in_both:
            seg = text[start:i].strip()
            if seg:
                parts.append(seg)
            start = i + 1
        i += 1
    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _split_respecting_groups(text: str, sep_re: re.Pattern[str]) -> list[str]:
    """Split text by sep_re only at positions not nested inside 'both ... and ...' or 'either ... or ...'."""
    parts: list[str] = []
    last = 0
    for m in sep_re.finditer(text):
        prefix = text[last : m.start()]
        # Check if prefix opened an unclosed 'either ' or 'both '
        if _has_unclosed_paired_group(prefix, m.group(0)):
            continue
        parts.append(prefix)
        last = m.end()
    parts.append(text[last:])
    return parts


def _has_unclosed_paired_group(prefix: str, sep: str) -> bool:
    """Return True if prefix starts an 'either ...' (and sep is 'or') or 'both ...' (and sep is 'and') not yet closed."""
    lower = prefix.lower()
    sep_lower = sep.lower()
    # If prefix contains 'either ' and hasn't seen ' or ' yet, and we're splitting on 'and', don't split inside?
    # Actually if we're splitting on 'and', 'either A or B' is complete if it has ' or '.
    if "and" in sep_lower:
        # Don't split inside 'both A and B' if prefix starts with 'both ' (unless prefix already has ' and ')
        if re.search(r"\bboth\s+", lower) and not re.search(r"\band\b", lower):
            return True
        # Don't split if 'either ' opened and no ' or ' yet
        if re.search(r"\beither\s+", lower) and not re.search(r"\bor\b", lower):
            return True
    if "or" in sep_lower:
        if re.search(r"\beither\s+", lower) and not re.search(r"\bor\b", lower):
            return False  # This 'or' closes 'either'
        if re.search(r"\bboth\s+", lower) and not re.search(r"\band\b", lower):
            return True
    return False
