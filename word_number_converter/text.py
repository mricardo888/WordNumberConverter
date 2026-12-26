"""Natural language number extraction and text normalization (zero dependencies)."""

from __future__ import annotations

from dataclasses import dataclass
import re
import sys
from typing import Any, Optional, Union

from .core import (
    _AR_LEXICON,
    _DE_SCALE_MAP,
    _EN_ALL_WORDS,
    _EN_ORDINAL_WORD_MAP,
    _EN_SUFFIX_ORDINAL_RE,
    _ES_WORD_MAP,
    _FR_LEXICON_TOKENS,
    _JA_ROMAJI_MAP,
    _SW_SCALE_MAP,
    _SW_WORD_MAP,
    _ar_split_waw,
    _de_parse_compound,
    _format_ordinal_suffix,
    _normalize_ar,
    _strip_accents,
    normalize_lang,
    number_to_words,
    words_to_number,
)

NumberValue = Union[int, float]

_EN_HYBRID_TEXT_RE = re.compile(
    r"(?<![\w.,])([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s+"
    r"(hundred|thousand|million|billion|trillion|quadrillion|quintillion)\b",
    re.IGNORECASE,
)
_EN_SUFFIX_ORD_TEXT_RE = re.compile(r"(?<!\w)(\d+)(st|nd|rd|th)\b", re.IGNORECASE)
_DIGIT_TEXT_RE = re.compile(
    r"(?<![A-Za-z0-9_.])([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)(?![A-Za-z0-9_])"
)
_LATIN_WORD_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+(?:-[A-Za-zÀ-ÖØ-öø-ÿ]+)*")
_AR_WORD_RE = re.compile(r"[\u0600-\u06FF]+")
_ZH_HYBRID_TEXT_RE = re.compile(
    r"(?<![\d.,])([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*([十百千万萬亿億兆京])"
)
_ZH_NUMERAL_SPAN_RE = re.compile(
    r"[负負]?[零〇一二两兩三四五六七八九十百千万萬亿億兆京壹贰貳叁參肆伍陆陸柒捌玖拾佰仟点點廿卅]+"
)
_SPACE_ONLY_RE = re.compile(r"^\s+$")
_SW_COMMA_SEP_RE = re.compile(r"^\s*,\s*$")

_EN_SKIP_STANDALONE: frozenset[str] = frozenset({"a", "and", "point", "minus", "negative", "oh"})
_EN_CONNECTORS: frozenset[str] = frozenset({"and", "point", "minus", "negative", "a"})
_EN_LEXICON_FULL: frozenset[str] = frozenset(_EN_ALL_WORDS.keys()) | _EN_CONNECTORS

_GENERIC_LEXICONS: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "es": (
        frozenset(_ES_WORD_MAP.keys()) | {"menos", "punto", "y"},
        frozenset({"menos", "punto", "y"}),
    ),
    "fr": (
        _FR_LEXICON_TOKENS,
        frozenset({"moins", "virgule", "et"}),
    ),
    "sw": (
        frozenset(_SW_WORD_MAP.keys()) | frozenset(_SW_SCALE_MAP.keys()) | {"mia", "na", "hasi", "nukta"},
        frozenset({"hasi", "nukta", "na"}),
    ),
    "ja": (
        frozenset(_JA_ROMAJI_MAP.keys()) | {"mainasu", "minus", "ten"},
        frozenset({"mainasu", "minus", "ten"}),
    ),
}


_DC_KWARGS: dict[str, Any] = {"frozen": True, "slots": True} if sys.version_info >= (3, 10) else {"frozen": True}


@dataclass(**_DC_KWARGS)
class ExtractedNumber:
    """A single number mention extracted from natural language text."""

    text: str
    value: NumberValue
    start: int
    end: int
    kind: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "value": self.value,
            "start": self.start,
            "end": self.end,
            "kind": self.kind,
        }


def _select_non_overlapping(candidates: list[ExtractedNumber]) -> list[ExtractedNumber]:
    if not candidates:
        return []
    # Prefer earlier start; on tie, prefer longer span; on tie, prefer hybrid > ordinal > word > digit
    kind_rank = {"hybrid": 0, "ordinal": 1, "word": 2, "digit": 3}
    ordered = sorted(
        candidates,
        key=lambda m: (m.start, -(m.end - m.start), kind_rank.get(m.kind, 9)),
    )
    selected: list[ExtractedNumber] = []
    last_end = -1
    for item in ordered:
        if item.start >= last_end:
            selected.append(item)
            last_end = item.end
    return selected


def _extract_digits(text: str, lang: str) -> list[ExtractedNumber]:
    out: list[ExtractedNumber] = []
    for m in _DIGIT_TEXT_RE.finditer(text):
        raw = m.group(1)
        start, end = m.span(1)
        # Skip trailing decimal point attached to sentence punctuation (e.g. "3.")
        if end < len(text) and text[end] == "." and end + 1 < len(text) and text[end + 1].isdigit():
            continue
        try:
            val = words_to_number(raw, lang="en")
        except ValueError:
            continue
        out.append(ExtractedNumber(text=raw, value=val, start=start, end=end, kind="digit"))
    return out


def _is_en_num_token(raw_tok: str) -> bool:
    parts = raw_tok.lower().split("-")
    return all(p in _EN_LEXICON_FULL for p in parts if p)


def _en_has_ordinal(raw_text: str) -> bool:
    parts = raw_text.lower().replace("-", " ").split()
    return any(p in _EN_ORDINAL_WORD_MAP for p in parts)


def _en_try_span(text: str, tokens: list[tuple[int, int, str]]) -> Optional[ExtractedNumber]:
    left = 0
    right = len(tokens)
    while left < right:
        tok_l = tokens[left][2].lower()
        if tok_l in ("and", "point"):
            left += 1
        elif tok_l == "a":
            if left + 1 < right:
                nxt_parts = tokens[left + 1][2].lower().split("-")
                nxt_val = _EN_ALL_WORDS.get(nxt_parts[0], 0)
                if nxt_val >= 100:
                    break
            left += 1
        else:
            break
    while right > left:
        tok_r = tokens[right - 1][2].lower()
        if tok_r in ("and", "point", "minus", "negative", "a"):
            right -= 1
        else:
            break
    if left >= right:
        return None

    trimmed = tokens[left:right]
    if len(trimmed) == 1 and trimmed[0][2].lower() in _EN_SKIP_STANDALONE:
        return None

    start = trimmed[0][0]
    end = trimmed[-1][1]
    snippet = text[start:end]
    try:
        val = words_to_number(snippet, lang="en")
    except ValueError:
        return None
    kind = "ordinal" if _en_has_ordinal(snippet) else "word"
    return ExtractedNumber(text=snippet, value=val, start=start, end=end, kind=kind)


def _extract_english(text: str) -> list[ExtractedNumber]:
    candidates: list[ExtractedNumber] = []

    for m in _EN_HYBRID_TEXT_RE.finditer(text):
        snippet = m.group(0)
        try:
            val = words_to_number(snippet, lang="en")
            candidates.append(
                ExtractedNumber(text=snippet, value=val, start=m.start(), end=m.end(), kind="hybrid")
            )
        except ValueError:
            pass

    for m in _EN_SUFFIX_ORD_TEXT_RE.finditer(text):
        snippet = m.group(0)
        candidates.append(
            ExtractedNumber(text=snippet, value=int(m.group(1)), start=m.start(), end=m.end(), kind="ordinal")
        )

    candidates.extend(_extract_digits(text, "en"))

    # Group contiguous English number-word tokens separated only by whitespace
    raw_tokens = [(m.start(), m.end(), m.group(0)) for m in _LATIN_WORD_RE.finditer(text)]
    runs: list[list[tuple[int, int, str]]] = []
    cur: list[tuple[int, int, str]] = []
    for tok in raw_tokens:
        if _is_en_num_token(tok[2]):
            if cur and not _SPACE_ONLY_RE.match(text[cur[-1][1]:tok[0]]):
                runs.append(cur)
                cur = [tok]
            else:
                cur.append(tok)
        else:
            if cur:
                runs.append(cur)
                cur = []
    if cur:
        runs.append(cur)

    for run in runs:
        i = 0
        while i < len(run):
            found = None
            for j in range(len(run), i, -1):
                res = _en_try_span(text, run[i:j])
                if res is not None:
                    found = (j, res)
                    break
            if found is not None:
                candidates.append(found[1])
                # Advance past the tokens covered by the matched span
                match_end = found[1].end
                while i < len(run) and run[i][1] <= match_end:
                    i += 1
            else:
                i += 1

    return _select_non_overlapping(candidates)


def _extract_chinese(text: str) -> list[ExtractedNumber]:
    candidates: list[ExtractedNumber] = []
    for m in _ZH_HYBRID_TEXT_RE.finditer(text):
        snippet = m.group(0)
        try:
            val = words_to_number(snippet, lang="zh")
            candidates.append(
                ExtractedNumber(text=snippet, value=val, start=m.start(), end=m.end(), kind="hybrid")
            )
        except ValueError:
            pass

    for m in _ZH_NUMERAL_SPAN_RE.finditer(text):
        start, end = m.span()
        snippet = m.group(0)
        while snippet and snippet[0] in ("点", "點"):
            snippet = snippet[1:]
            start += 1
        while snippet and snippet[-1] in ("点", "點", "负", "負"):
            snippet = snippet[:-1]
            end -= 1
        if not snippet or snippet in ("负", "負"):
            continue
        try:
            val = words_to_number(snippet, lang="zh")
            candidates.append(
                ExtractedNumber(text=snippet, value=val, start=start, end=end, kind="word")
            )
        except ValueError:
            pass

    candidates.extend(_extract_digits(text, "zh"))
    return _select_non_overlapping(candidates)


def _extract_generic_latin(text: str, lang: str) -> list[ExtractedNumber]:
    candidates = _extract_digits(text, lang)
    raw_tokens = [(m.start(), m.end(), m.group(0)) for m in _LATIN_WORD_RE.finditer(text)]

    def is_num_tok(tok: str) -> bool:
        low = _strip_accents(tok.lower())
        if lang == "de":
            if low in ("minus", "komma") or low in _DE_SCALE_MAP:
                return True
            try:
                _de_parse_compound(low)
                return True
            except ValueError:
                return False
        lex, _ = _GENERIC_LEXICONS[lang]
        parts = low.split("-")
        return all(p in lex for p in parts if p)

    skip_single = {
        "es": frozenset({"menos", "punto", "y"}),
        "fr": frozenset({"moins", "virgule", "et"}),
        "de": frozenset({"minus", "komma"}),
        "sw": frozenset({"hasi", "nukta", "na"}),
        "ja": frozenset({"mainasu", "minus", "ten"}),
    }[lang]

    runs: list[list[tuple[int, int, str]]] = []
    cur: list[tuple[int, int, str]] = []
    for tok in raw_tokens:
        if is_num_tok(tok[2]):
            if cur:
                gap = text[cur[-1][1]:tok[0]]
                allowed_gap = bool(_SPACE_ONLY_RE.match(gap)) or (
                    lang == "sw" and bool(_SW_COMMA_SEP_RE.match(gap))
                )
                if not allowed_gap:
                    runs.append(cur)
                    cur = [tok]
                else:
                    cur.append(tok)
            else:
                cur.append(tok)
        else:
            if cur:
                runs.append(cur)
                cur = []
    if cur:
        runs.append(cur)

    for run in runs:
        i = 0
        while i < len(run):
            matched: Optional[ExtractedNumber] = None
            for j in range(len(run), i, -1):
                sub = run[i:j]
                left = 0
                right = len(sub)
                while left < right and _strip_accents(sub[left][2].lower()) in (skip_single - {"minus", "menos", "moins", "hasi", "mainasu"}):
                    left += 1
                while right > left and _strip_accents(sub[right - 1][2].lower()) in skip_single:
                    right -= 1
                if left >= right:
                    continue
                trimmed = sub[left:right]
                if len(trimmed) == 1 and _strip_accents(trimmed[0][2].lower()) in skip_single:
                    continue
                start, end = trimmed[0][0], trimmed[-1][1]
                snippet = text[start:end]
                try:
                    val = words_to_number(snippet, lang=lang)
                    matched = ExtractedNumber(text=snippet, value=val, start=start, end=end, kind="word")
                    break
                except ValueError:
                    continue
            if matched is not None:
                candidates.append(matched)
                while i < len(run) and run[i][1] <= matched.end:
                    i += 1
            else:
                i += 1

    return _select_non_overlapping(candidates)


def _extract_arabic(text: str) -> list[ExtractedNumber]:
    candidates = _extract_digits(text, "ar")
    raw_tokens = [(m.start(), m.end(), m.group(0)) for m in _AR_WORD_RE.finditer(text)]

    def is_ar_num(tok: str) -> bool:
        norm = _normalize_ar(tok)
        if norm in ("سالب", "ناقص", "فاصلة", "و"):
            return True
        stripped = _ar_split_waw(norm)
        return stripped in _AR_LEXICON

    skip_single = frozenset({"سالب", "ناقص", "فاصلة", "و"})
    runs: list[list[tuple[int, int, str]]] = []
    cur: list[tuple[int, int, str]] = []
    for tok in raw_tokens:
        if is_ar_num(tok[2]):
            if cur and not _SPACE_ONLY_RE.match(text[cur[-1][1]:tok[0]]):
                runs.append(cur)
                cur = [tok]
            else:
                cur.append(tok)
        else:
            if cur:
                runs.append(cur)
                cur = []
    if cur:
        runs.append(cur)

    for run in runs:
        i = 0
        while i < len(run):
            matched: Optional[ExtractedNumber] = None
            for j in range(len(run), i, -1):
                sub = run[i:j]
                left = 0
                right = len(sub)
                while left < right and _normalize_ar(sub[left][2]) in ("و", "فاصلة"):
                    left += 1
                while right > left and _normalize_ar(sub[right - 1][2]) in skip_single:
                    right -= 1
                if left >= right:
                    continue
                trimmed = sub[left:right]
                if len(trimmed) == 1 and _normalize_ar(trimmed[0][2]) in skip_single:
                    continue
                start, end = trimmed[0][0], trimmed[-1][1]
                snippet = text[start:end]
                try:
                    val = words_to_number(snippet, lang="ar")
                    matched = ExtractedNumber(text=snippet, value=val, start=start, end=end, kind="word")
                    break
                except ValueError:
                    continue
            if matched is not None:
                candidates.append(matched)
                while i < len(run) and run[i][1] <= matched.end:
                    i += 1
            else:
                i += 1

    return _select_non_overlapping(candidates)


def extract_numbers(text: str, lang: str = "en") -> list[ExtractedNumber]:
    """Extract maximal non-overlapping number mentions from natural-language ``text``."""
    if not isinstance(text, str):
        raise TypeError(f"Expected str; got {type(text).__name__}.")
    if not text:
        return []
    canon_lang, _ = normalize_lang(lang)
    if canon_lang == "en":
        return _extract_english(text)
    if canon_lang == "zh":
        return _extract_chinese(text)
    if canon_lang == "ar":
        return _extract_arabic(text)
    if canon_lang == "roman":
        # Match standalone canonical uppercase Roman numerals in text
        candidates: list[ExtractedNumber] = []
        for m in re.finditer(r"\b[IVXLCDM]+\b", text):
            snippet = m.group(0)
            try:
                val = words_to_number(snippet, lang="roman", strict=True)
                candidates.append(
                    ExtractedNumber(text=snippet, value=val, start=m.start(), end=m.end(), kind="word")
                )
            except ValueError:
                pass
        candidates.extend(_extract_digits(text, "roman"))
        return _select_non_overlapping(candidates)
    return _extract_generic_latin(text, canon_lang)


def replace_numbers_in_text(
    text: str,
    *,
    to: str = "digits",
    lang: str = "en",
    system: Optional[str] = None,
) -> str:
    """Normalize number mentions inside ``text`` to ``'digits'`` or ``'words'``."""
    if not isinstance(text, str):
        raise TypeError(f"Expected str; got {type(text).__name__}.")
    mode = to.strip().lower()
    if mode not in ("digits", "words"):
        raise ValueError(f"Invalid target mode {to!r}. Expected 'digits' or 'words'.")
    canon_lang, default_sys = normalize_lang(lang)
    eff_sys = system or (default_sys if canon_lang == "zh" else None)

    matches = extract_numbers(text, lang=canon_lang)
    if not matches:
        return text

    parts: list[str] = []
    cursor = 0
    for m in matches:
        parts.append(text[cursor:m.start])
        if mode == "digits":
            if m.kind == "digit":
                parts.append(m.text)
            elif m.kind == "ordinal":
                if _EN_SUFFIX_ORDINAL_RE.match(m.text):
                    parts.append(m.text)
                elif canon_lang == "en" and isinstance(m.value, int) and m.value >= 0:
                    parts.append(_format_ordinal_suffix(m.value))
                else:
                    parts.append(str(m.value))
            else:
                parts.append(str(m.value))
        else:
            if m.kind == "word":
                parts.append(m.text)
            elif m.kind == "ordinal":
                if canon_lang == "en" and isinstance(m.value, int) and m.value >= 0 and _EN_SUFFIX_ORDINAL_RE.match(m.text):
                    parts.append(number_to_words(m.value, lang="en", ordinal=True))
                else:
                    parts.append(m.text)
            else:
                parts.append(number_to_words(m.value, lang=canon_lang, system=eff_sys))
        cursor = m.end
    parts.append(text[cursor:])
    return "".join(parts)
