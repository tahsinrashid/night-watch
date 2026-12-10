from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class ProtectedText:
    """Text with double-quoted strings and parentheticals masked to prevent mis-splitting."""

    masked: str
    quotes: list[str]
    parens: list[str]

    def restore(self, s: str) -> str:
        def _repl_paren(m: re.Match[str]) -> str:
            idx = int(m.group(1))
            return self.parens[idx]

        def _repl_quote(m: re.Match[str]) -> str:
            idx = int(m.group(1))
            return f'"{self.quotes[idx]}"'

        out = re.sub(r"__PAREN_(\d+)__", _repl_paren, s)
        out = re.sub(r"__QUOTE_(\d+)__", _repl_quote, out)
        return out


def normalize_english(text: str) -> str:
    """Normalize curly quotes/apostrophes and whitespace without altering quoted content."""
    result: list[str] = []
    in_quote = False
    for ch in text:
        if ch in ('"', "\u201c", "\u201d"):
            in_quote = not in_quote
            result.append('"')
        elif not in_quote and ch in ("\u2018", "\u2019"):
            result.append("'")
        else:
            result.append(ch)
    cleaned = "".join(result)
    # Collapse runs of whitespace outside quotes
    out_parts: list[str] = []
    last = 0
    for m in re.finditer(r'"[^"]*"', cleaned):
        before = re.sub(r"\s+", " ", cleaned[last : m.start()])
        out_parts.append(before)
        out_parts.append(m.group(0))
        last = m.end()
    out_parts.append(re.sub(r"\s+", " ", cleaned[last:]))
    return "".join(out_parts).strip()


def protect_text(text: str) -> ProtectedText:
    """Mask double-quoted literals and parenthetical explanations."""
    quotes: list[str] = []
    parens: list[str] = []

    def _mask_quote(m: re.Match[str]) -> str:
        idx = len(quotes)
        quotes.append(m.group(1))
        return f"__QUOTE_{idx}__"

    s = re.sub(r'"([^"]*)"', _mask_quote, text)

    def _mask_paren(m: re.Match[str]) -> str:
        idx = len(parens)
        parens.append(m.group(0))
        return f"__PAREN_{idx}__"

    # Protect parentheticals like "(transfers, MFS cash-outs, card payments or bill payments)"
    s = re.sub(r"\([^()]*\)", _mask_paren, s)

    return ProtectedText(masked=s, quotes=quotes, parens=parens)


def extract_quoted_strings(text: str) -> list[str]:
    """Extract all double-quoted string literals preserving exact case, spacing, and Unicode."""
    return re.findall(r'"([^"]*)"', text)
