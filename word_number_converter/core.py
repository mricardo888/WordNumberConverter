"""High-performance, zero-dependency multi-language word/number conversion engine."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import difflib
from functools import lru_cache
import math
import re
import sys
from typing import Any, Iterable, Optional, Union
import unicodedata

NumberLike = Union[int, float, Decimal]
ParsedNumber = Union[int, float]

SUPPORTED_LANGUAGES: tuple[str, ...] = (
    "en",
    "zh",
    "es",
    "fr",
    "de",
    "sw",
    "ja",
    "ar",
    "roman",
)

# =============================================================================
# LANGUAGE ALIASES & METADATA
# =============================================================================

_LANG_ALIASES: dict[str, tuple[str, Optional[str]]] = {
    "en": ("en", None),
    "en-us": ("en", None),
    "en-gb": ("en", None),
    "eng": ("en", None),
    "english": ("en", None),
    "zh": ("zh", None),
    "zh-cn": ("zh", None),
    "zh-hans": ("zh", None),
    "cn": ("zh", None),
    "chinese": ("zh", None),
    "zh-tw": ("zh", "traditional"),
    "zh-hk": ("zh", "traditional"),
    "zh-hant": ("zh", "traditional"),
    "es": ("es", None),
    "es-es": ("es", None),
    "es-mx": ("es", None),
    "spa": ("es", None),
    "spanish": ("es", None),
    "fr": ("fr", None),
    "fr-fr": ("fr", None),
    "fr-ca": ("fr", None),
    "fra": ("fr", None),
    "french": ("fr", None),
    "de": ("de", None),
    "de-de": ("de", None),
    "deu": ("de", None),
    "ger": ("de", None),
    "german": ("de", None),
    "sw": ("sw", None),
    "sw-ke": ("sw", None),
    "sw-tz": ("sw", None),
    "swa": ("sw", None),
    "swahili": ("sw", None),
    "ja": ("ja", None),
    "ja-jp": ("ja", None),
    "jp": ("ja", None),
    "jpn": ("ja", None),
    "japanese": ("ja", None),
    "ar": ("ar", None),
    "ar-sa": ("ar", None),
    "ara": ("ar", None),
    "arabic": ("ar", None),
    "roman": ("roman", None),
    "rm": ("roman", None),
    "lat": ("roman", None),
    "latin": ("roman", None),
}

_NEGATIVE_PREFIX: dict[str, str] = {
    "en": "minus ",
    "es": "menos ",
    "fr": "moins ",
    "de": "minus ",
    "sw": "hasi ",
    "ja": "mainasu ",
    "zh": "负",
    "ar": "سالب ",
}

_DECIMAL_WORDS: dict[str, str] = {
    "en": "point",
    "es": "punto",
    "fr": "virgule",
    "de": "komma",
    "sw": "nukta",
    "ja": "ten",
    "zh": "点",
    "ar": "فاصلة",
}

_PLAIN_NUMBER_RE = re.compile(r"^[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?$")
_EN_SUFFIX_ORDINAL_RE = re.compile(r"^(\d+)(st|nd|rd|th)$", re.IGNORECASE)
_EN_HYBRID_RE = re.compile(
    r"^([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s+(hundred|thousand|million|billion|trillion|quadrillion|quintillion)$",
    re.IGNORECASE,
)
_ZH_HYBRID_RE = re.compile(
    r"^([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*([十百千万萬亿億兆京])$"
)
_ROMAN_STRICT_RE = re.compile(
    r"^M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$"
)
_AR_SCRIPT_RE = re.compile(r"[\u0600-\u06FF]")
_CJK_SCRIPT_RE = re.compile(r"[\u4E00-\u9FFF〇廿卅]")
_AR_DIACRITICS_RE = re.compile(r"[\u0640\u064B-\u065F\u0670]")
_WHITESPACE_RE = re.compile(r"\s+")

# =============================================================================
# ENGLISH TABLES
# =============================================================================

_EN_UNITS: tuple[str, ...] = (
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
    "seventeen", "eighteen", "nineteen",
)
_EN_TENS: tuple[str, ...] = (
    "", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety",
)
_EN_SCALES: dict[int, str] = {
    10**18: "quintillion",
    10**15: "quadrillion",
    10**12: "trillion",
    10**9: "billion",
    10**6: "million",
    10**3: "thousand",
    1: "",
}
_EN_SCALE_LIST: tuple[tuple[int, str], ...] = tuple(_EN_SCALES.items())

_EN_ORDINAL_EXCEPTIONS: dict[str, str] = {
    "zero": "zeroth",
    "one": "first",
    "two": "second",
    "three": "third",
    "five": "fifth",
    "eight": "eighth",
    "nine": "ninth",
    "twelve": "twelfth",
}

_EN_WORD_MAP: dict[str, int] = {w: i for i, w in enumerate(_EN_UNITS)}
_EN_WORD_MAP.update({w: i * 10 for i, w in enumerate(_EN_TENS) if w})
_EN_WORD_MAP.update({
    "oh": 0,
    "hundred": 100,
    "thousand": 10**3,
    "million": 10**6,
    "billion": 10**9,
    "trillion": 10**12,
    "quadrillion": 10**15,
    "quintillion": 10**18,
})

# Add ordinal word forms to the English parser map
_EN_ORDINAL_WORD_MAP: dict[str, int] = {
    "zeroth": 0,
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
    "eleventh": 11,
    "twelfth": 12,
    "thirteenth": 13,
    "fourteenth": 14,
    "fifteenth": 15,
    "sixteenth": 16,
    "seventeenth": 17,
    "eighteenth": 18,
    "nineteenth": 19,
    "twentieth": 20,
    "thirtieth": 30,
    "fortieth": 40,
    "fiftieth": 50,
    "sixtieth": 60,
    "seventieth": 70,
    "eightieth": 80,
    "ninetieth": 90,
    "hundredth": 100,
    "thousandth": 10**3,
    "millionth": 10**6,
    "billionth": 10**9,
    "trillionth": 10**12,
    "quadrillionth": 10**15,
    "quintillionth": 10**18,
}
_EN_ALL_WORDS: dict[str, int] = {**_EN_WORD_MAP, **_EN_ORDINAL_WORD_MAP}
_EN_DIGIT_WORDS: dict[str, int] = {
    **{w: i for i, w in enumerate(_EN_UNITS[:10])},
    "oh": 0,
}

# =============================================================================
# CHINESE TABLES
# =============================================================================

_CN_SYSTEMS: dict[str, dict[str, Any]] = {
    "simplified": {
        "nums": {0: "零", 1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八", 9: "九"},
        "units": ("", "十", "百", "千"),
        "groups": ("", "万", "亿", "兆", "京"),
        "neg": "负",
        "dec": "点",
        "omit_one_ten": True,
    },
    "traditional": {
        "nums": {0: "零", 1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八", 9: "九"},
        "units": ("", "十", "百", "千"),
        "groups": ("", "萬", "億", "兆", "京"),
        "neg": "負",
        "dec": "點",
        "omit_one_ten": True,
    },
    "financial": {
        "nums": {0: "零", 1: "壹", 2: "贰", 3: "叁", 4: "肆", 5: "伍", 6: "陆", 7: "柒", 8: "捌", 9: "玖"},
        "units": ("", "拾", "佰", "仟"),
        "groups": ("", "万", "亿", "兆", "京"),
        "neg": "负",
        "dec": "点",
        "omit_one_ten": False,
    },
    "financial_traditional": {
        "nums": {0: "零", 1: "壹", 2: "貳", 3: "參", 4: "肆", 5: "伍", 6: "陸", 7: "柒", 8: "捌", 9: "玖"},
        "units": ("", "拾", "佰", "仟"),
        "groups": ("", "萬", "億", "兆", "京"),
        "neg": "負",
        "dec": "點",
        "omit_one_ten": False,
    },
}

_CN_VAL_MAP: dict[str, int] = {}
for _cfg in _CN_SYSTEMS.values():
    for _n, _c in _cfg["nums"].items():
        _CN_VAL_MAP[_c] = _n
    _u = _cfg["units"]
    _g = _cfg["groups"]
    _CN_VAL_MAP[_u[1]] = 10
    _CN_VAL_MAP[_u[2]] = 100
    _CN_VAL_MAP[_u[3]] = 1000
    _CN_VAL_MAP[_g[1]] = 10**4
    _CN_VAL_MAP[_g[2]] = 10**8
    _CN_VAL_MAP[_g[3]] = 10**12
    _CN_VAL_MAP[_g[4]] = 10**16
_CN_VAL_MAP.update({
    "〇": 0,
    "两": 2,
    "兩": 2,
    "参": 3,
    "參": 3,
    "贰": 2,
    "貳": 2,
    "陆": 6,
    "陸": 6,
    "廿": 20,
    "卅": 30,
})
_CN_DIGIT_CHAR_MAP: dict[str, int] = {k: v for k, v in _CN_VAL_MAP.items() if 0 <= v <= 9}

# =============================================================================
# SPANISH TABLES
# =============================================================================

_ES_UNITS: tuple[str, ...] = (
    "cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve",
    "diez", "once", "doce", "trece", "catorce", "quince", "dieciséis", "diecisiete",
    "dieciocho", "diecinueve", "veinte", "veintiuno", "veintidós", "veintitrés",
    "veinticuatro", "veinticinco", "veintiséis", "veintisiete", "veintiocho", "veintinueve",
)
_ES_TENS: tuple[str, ...] = (
    "", "", "veinte", "treinta", "cuarenta", "cincuenta",
    "sesenta", "setenta", "ochenta", "noventa",
)
_ES_HUNDREDS: tuple[str, ...] = (
    "", "ciento", "doscientos", "trescientos", "cuatrocientos",
    "quinientos", "seiscientos", "setecientos", "ochocientos", "novecientos",
)


def _strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch)
    )


_ES_WORD_MAP: dict[str, int] = {_strip_accents(w): i for i, w in enumerate(_ES_UNITS)}
_ES_WORD_MAP.update({_strip_accents(w): i * 10 for i, w in enumerate(_ES_TENS) if w})
_ES_WORD_MAP.update({
    "un": 1,
    "una": 1,
    "veintiun": 21,
    "veintiuna": 21,
    "cien": 100,
    "ciento": 100,
    "doscientos": 200,
    "doscientas": 200,
    "trescientos": 300,
    "trescientas": 300,
    "cuatrocientos": 400,
    "cuatrocientas": 400,
    "quinientos": 500,
    "quinientas": 500,
    "seiscientos": 600,
    "seiscientas": 600,
    "setecientos": 700,
    "setecientas": 700,
    "ochocientos": 800,
    "ochocientas": 800,
    "novecientos": 900,
    "novecientas": 900,
    "mil": 10**3,
    "millon": 10**6,
    "millones": 10**6,
    "billon": 10**12,
    "billones": 10**12,
})
_ES_DIGIT_MAP: dict[str, int] = {_strip_accents(w): i for i, w in enumerate(_ES_UNITS[:10])}
_ES_DIGIT_MAP["un"] = 1
_ES_DIGIT_MAP["una"] = 1

# =============================================================================
# FRENCH TABLES
# =============================================================================

_FR_UNITS: tuple[str, ...] = (
    "zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf",
    "dix", "onze", "douze", "treize", "quatorze", "quinze", "seize",
    "dix-sept", "dix-huit", "dix-neuf",
)
_FR_TENS: tuple[str, ...] = (
    "", "", "vingt", "trente", "quarante", "cinquante",
    "soixante", "soixante-dix", "quatre-vingts", "quatre-vingt-dix",
)
_FR_SCALES: tuple[tuple[int, str, str], ...] = (
    (10**15, "billiard", "billiards"),
    (10**12, "billion", "billions"),
    (10**9, "milliard", "milliards"),
    (10**6, "million", "millions"),
)
_FR_WORD_MAP: dict[str, int] = {_strip_accents(w): i for i, w in enumerate(_FR_UNITS[:17])}
_FR_WORD_MAP.update({
    "__fr17__": 17,
    "__fr18__": 18,
    "__fr19__": 19,
    "__fr70__": 70,
    "__fr80__": 80,
    "__fr90__": 90,
    "vingt": 20,
    "vingts": 20,
    "trente": 30,
    "quarante": 40,
    "cinquante": 50,
    "soixante": 60,
    "septante": 70,
    "huitante": 80,
    "octante": 80,
    "nonante": 90,
    "une": 1,
    "cent": 100,
    "cents": 100,
    "mille": 10**3,
    "million": 10**6,
    "millions": 10**6,
    "milliard": 10**9,
    "milliards": 10**9,
    "billion": 10**12,
    "billions": 10**12,
    "billiard": 10**15,
    "billiards": 10**15,
})
_FR_COMPOUND_RE_PAIRS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bquatre[\s-]+vingt[\s-]+dix\b"), " __fr90__ "),
    (re.compile(r"\bquatre[\s-]+vingts?\b"), " __fr80__ "),
    (re.compile(r"\bsoixante[\s-]+dix\b"), " __fr70__ "),
    (re.compile(r"\bdix[\s-]+sept\b"), " __fr17__ "),
    (re.compile(r"\bdix[\s-]+huit\b"), " __fr18__ "),
    (re.compile(r"\bdix[\s-]+neuf\b"), " __fr19__ "),
)
_FR_LEXICON_TOKENS: frozenset[str] = frozenset({
    *(_strip_accents(w) for w in _FR_UNITS),
    "dix", "sept", "huit", "neuf",
    "vingt", "vingts", "trente", "quarante", "cinquante", "soixante",
    "quatre", "cent", "cents", "mille", "million", "millions",
    "milliard", "milliards", "billion", "billions", "billiard", "billiards",
    "septante", "huitante", "octante", "nonante", "et", "une", "moins", "virgule",
})
_FR_DIGIT_MAP: dict[str, int] = {_strip_accents(w): i for i, w in enumerate(_FR_UNITS[:10])}
_FR_DIGIT_MAP["une"] = 1

# =============================================================================
# GERMAN TABLES
# =============================================================================

_DE_UNITS: tuple[str, ...] = (
    "null", "eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun",
    "zehn", "elf", "zwölf", "dreizehn", "vierzehn", "fünfzehn", "sechzehn",
    "siebzehn", "achtzehn", "neunzehn",
)
_DE_TENS: tuple[str, ...] = (
    "", "", "zwanzig", "dreißig", "vierzig", "fünfzig",
    "sechzig", "siebzig", "achtzig", "neunzig",
)
_DE_SCALES: tuple[tuple[int, str, str], ...] = (
    (10**15, "eine billiarde", "billiarden"),
    (10**12, "eine billion", "billionen"),
    (10**9, "eine milliarde", "milliarden"),
    (10**6, "eine million", "millionen"),
)
_DE_WORDS: dict[str, int] = {w: i for i, w in enumerate(_DE_UNITS)}
_DE_WORDS.update({w: i * 10 for i, w in enumerate(_DE_TENS) if w})
_DE_WORDS.update({
    "ein": 1,
    "eine": 1,
    "einen": 1,
    "zwo": 2,
    "fuenf": 5,
    "zwoelf": 12,
    "fuenfzehn": 15,
    "dreissig": 30,
    "fuenfzig": 50,
})
_DE_SCALE_MAP: dict[str, int] = {
    "million": 10**6,
    "millionen": 10**6,
    "milliarde": 10**9,
    "milliarden": 10**9,
    "billion": 10**12,
    "billionen": 10**12,
    "billiarde": 10**15,
    "billiarden": 10**15,
}
_DE_DIGIT_MAP: dict[str, int] = {w: i for i, w in enumerate(_DE_UNITS[:10])}
_DE_DIGIT_MAP.update({"ein": 1, "eine": 1, "zwo": 2, "fuenf": 5})

# =============================================================================
# SWAHILI TABLES
# =============================================================================

_SW_UNITS: tuple[str, ...] = (
    "sifuri", "moja", "mbili", "tatu", "nne", "tano", "sita", "saba", "nane", "tisa",
)
_SW_TENS_MAP: dict[int, str] = {
    2: "ishirini",
    3: "thelathini",
    4: "arobaini",
    5: "hamsini",
    6: "sitini",
    7: "sabini",
    8: "themanini",
    9: "tisini",
}
_SW_WORD_MAP: dict[str, int] = {w: i for i, w in enumerate(_SW_UNITS)}
_SW_WORD_MAP.update({v: k * 10 for k, v in _SW_TENS_MAP.items()})
_SW_WORD_MAP["kumi"] = 10
_SW_SCALES: tuple[tuple[int, str], ...] = (
    (10**15, "kwadrilioni"),
    (10**12, "trilioni"),
    (10**9, "bilioni"),
    (10**6, "milioni"),
)
_SW_SCALE_MAP: dict[str, int] = {
    "elfu": 10**3,
    "laki": 10**5,
    "milioni": 10**6,
    "bilioni": 10**9,
    "trilioni": 10**12,
    "kwadrilioni": 10**15,
}
_SW_DIGIT_MAP: dict[str, int] = {w: i for i, w in enumerate(_SW_UNITS)}

# =============================================================================
# JAPANESE TABLES
# =============================================================================

_JA_NUMS: dict[int, str] = {
    0: "rei", 1: "ichi", 2: "ni", 3: "san", 4: "yon",
    5: "go", 6: "roku", 7: "nana", 8: "hachi", 9: "kyu", 10: "ju",
}
_JA_KANJI_DIGITS: tuple[str, ...] = (
    "零", "一", "二", "三", "四", "五", "六", "七", "八", "九",
)
_JA_KANJI_UNITS: tuple[str, ...] = ("", "十", "百", "千")
_JA_KANJI_GROUPS: tuple[str, ...] = ("", "万", "億", "兆")
_JA_ROMAJI_GROUPS: tuple[str, ...] = ("", "man", "oku", "cho")
_JA_ROMAJI_MAP: dict[str, int] = {
    "zero": 0,
    "rei": 0,
    "maru": 0,
    "ichi": 1,
    "ni": 2,
    "san": 3,
    "yon": 4,
    "shi": 4,
    "go": 5,
    "roku": 6,
    "nana": 7,
    "shichi": 7,
    "hachi": 8,
    "kyu": 9,
    "kyuu": 9,
    "ku": 9,
    "ju": 10,
    "juu": 10,
    "hyaku": 100,
    "sanbyaku": 300,
    "roppyaku": 600,
    "happyaku": 800,
    "sen": 1000,
    "issen": 1000,
    "sanzen": 3000,
    "hassen": 8000,
    "man": 10**4,
    "oku": 10**8,
    "cho": 10**12,
    "chou": 10**12,
}
_JA_ROMAJI_DIGIT_MAP: dict[str, int] = {
    k: v for k, v in _JA_ROMAJI_MAP.items() if 0 <= v <= 9
}

# =============================================================================
# ARABIC TABLES
# =============================================================================

_AR_UNITS: tuple[str, ...] = (
    "صفر", "واحد", "اثنان", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة",
)
_AR_TENS: tuple[str, ...] = (
    "", "عشرة", "عشرون", "ثلاثون", "أربعون", "خمسون", "ستون", "سبعون", "ثمانون", "تسعون",
)
_AR_TEENS: dict[int, str] = {
    11: "أحد عشر",
    12: "اثنا عشر",
    13: "ثلاثة عشر",
    14: "أربعة عشر",
    15: "خمسة عشر",
    16: "ستة عشر",
    17: "سبعة عشر",
    18: "ثمانية عشر",
    19: "تسعة عشر",
}
_AR_HUNDREDS: tuple[str, ...] = (
    "", "مائة", "مائتان", "ثلاثمائة", "أربعمائة", "خمسمائة",
    "ستمائة", "سبعمائة", "ثمانمائة", "تسعمائة",
)
# (scale, singular, dual, plural_3_to_10)
_AR_LARGE_SCALES: tuple[tuple[int, str, str, str], ...] = (
    (10**15, "كوادريليون", "كوادريليونان", "كوادريليونات"),
    (10**12, "تريليون", "تريليونان", "تريليونات"),
    (10**9, "مليار", "ملياران", "مليارات"),
    (10**6, "مليون", "مليونان", "ملايين"),
)


def _normalize_ar(text: str) -> str:
    text = _AR_DIACRITICS_RE.sub("", text)
    return (
        text.replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ٱ", "ا")
        .replace("ى", "ي")
    )


_AR_LEXICON: dict[str, int] = {}
for _i, _w in enumerate(_AR_UNITS):
    _AR_LEXICON[_normalize_ar(_w)] = _i
for _i, _w in enumerate(_AR_TENS):
    if _w:
        _AR_LEXICON[_normalize_ar(_w)] = _i * 10
for _i, _w in enumerate(_AR_HUNDREDS):
    if _w:
        _AR_LEXICON[_normalize_ar(_w)] = _i * 100

_AR_LEXICON.update({
    "واحدة": 1,
    "احد": 1,
    "احدي": 1,
    "اثنتان": 2,
    "اثنتين": 2,
    "اثنين": 2,
    "اثنا": 2,
    "اثني": 2,
    "ثلاث": 3,
    "اربع": 4,
    "خمس": 5,
    "ست": 6,
    "سبع": 7,
    "ثمان": 8,
    "ثماني": 8,
    "تسع": 9,
    "عشر": 10,
    "عشرة": 10,
    "عشرين": 20,
    "ثلاثين": 30,
    "اربعين": 40,
    "خمسين": 50,
    "ستين": 60,
    "سبعين": 70,
    "ثمانين": 80,
    "تسعين": 90,
    "مئة": 100,
    "مئتان": 200,
    "مئتين": 200,
    "مائتين": 200,
    "مائتا": 200,
    "مئتا": 200,
    "ثلاثمئة": 300,
    "اربعمئة": 400,
    "خمسمئة": 500,
    "ستمئة": 600,
    "سبعمئة": 700,
    "ثمانمئة": 800,
    "تسعمئة": 900,
    "الف": 10**3,
    "الاف": 10**3,
    "الفان": 2 * 10**3,
    "الفين": 2 * 10**3,
    "مليون": 10**6,
    "ملايين": 10**6,
    "مليونان": 2 * 10**6,
    "مليونين": 2 * 10**6,
    "مليار": 10**9,
    "مليارات": 10**9,
    "ملياران": 2 * 10**9,
    "مليارين": 2 * 10**9,
    "تريليون": 10**12,
    "تريليونات": 10**12,
    "تريليونان": 2 * 10**12,
    "تريليونين": 2 * 10**12,
    "كوادريليون": 10**15,
    "كوادريليونات": 10**15,
    "كوادريليونان": 2 * 10**15,
    "كوادريليونين": 2 * 10**15,
})
_AR_DUAL_SCALES: frozenset[str] = frozenset({
    "الفان", "الفين",
    "مليونان", "مليونين",
    "ملياران", "مليارين",
    "تريليونان", "تريليونين",
    "كوادريليونان", "كوادريليونين",
})
_AR_DIGIT_MAP: dict[str, int] = {_normalize_ar(w): i for i, w in enumerate(_AR_UNITS)}
_AR_DIGIT_MAP.update({
    "احد": 1, "واحدة": 1, "اثنين": 2, "اثنا": 2,
    "ثلاث": 3, "اربع": 4, "خمس": 5, "ست": 6, "سبع": 7, "ثمان": 8, "تسع": 9,
})

# =============================================================================
# ROMAN TABLES
# =============================================================================

_ROMAN_MAP: tuple[tuple[int, str], ...] = (
    (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
    (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
    (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
)
_ROMAN_CHAR_MAP: dict[str, int] = {
    "I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000,
}


# =============================================================================
# DATA STRUCTURES & VALIDATION HELPERS
# =============================================================================

_DC_KWARGS: dict[str, Any] = {"frozen": True, "slots": True} if sys.version_info >= (3, 10) else {"frozen": True}


@dataclass(**_DC_KWARGS)
class ConversionResult:
    """Structured result returned by :func:`convert_detailed`."""

    input: Union[int, float, str]
    output: Union[int, float, str]
    input_type: str
    output_type: str
    detected_lang: Optional[str]
    target_lang: Optional[str]
    system: Optional[str] = None
    ordinal: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "input": self.input,
            "output": self.output,
            "input_type": self.input_type,
            "output_type": self.output_type,
            "detected_lang": self.detected_lang,
            "target_lang": self.target_lang,
            "system": self.system,
            "ordinal": self.ordinal,
        }


def normalize_lang(lang: str) -> tuple[str, Optional[str]]:
    """Normalize a language code or alias into ``(canonical_code, default_system)``."""
    if not isinstance(lang, str) or not lang.strip():
        raise ValueError(
            f"Unsupported language: {lang!r}. Supported: {', '.join(SUPPORTED_LANGUAGES)}"
        )
    key = lang.strip().lower().replace("_", "-")
    if key in _LANG_ALIASES:
        return _LANG_ALIASES[key]
    suggestion = difflib.get_close_matches(key, sorted(_LANG_ALIASES.keys()), n=2, cutoff=0.6)
    hint = f" Did you mean {', '.join(repr(s) for s in suggestion)}?" if suggestion else ""
    raise ValueError(
        f"Unsupported language: {lang!r}.{hint} Supported: {', '.join(SUPPORTED_LANGUAGES)}"
    )


def _validate_numeric_input(n: NumberLike) -> None:
    if isinstance(n, bool):
        raise TypeError("Boolean values are not valid numbers; pass int, float, or Decimal.")
    if not isinstance(n, (int, float, Decimal)):
        raise TypeError(f"Expected int, float, or Decimal; got {type(n).__name__}.")
    if isinstance(n, float) and (math.isnan(n) or math.isinf(n)):
        raise ValueError(f"Cannot convert non-finite float: {n!r}")
    if isinstance(n, Decimal) and (n.is_nan() or n.is_infinite()):
        raise ValueError(f"Cannot convert non-finite Decimal: {n!r}")


def _split_numeric(n: NumberLike) -> tuple[bool, int, str]:
    """Return ``(is_negative, integer_part, fractional_digits)``."""
    _validate_numeric_input(n)
    if isinstance(n, int):
        return (n < 0, abs(n), "")
    d = n if isinstance(n, Decimal) else Decimal(str(n))
    if d == 0:
        return (False, 0, "")
    is_neg = d < 0
    abs_d = abs(d)
    fixed = format(abs_d, "f")
    if "." in fixed:
        int_s, frac_s = fixed.split(".", 1)
        frac_s = frac_s.rstrip("0")
        return (is_neg, int(int_s), frac_s)
    return (is_neg, int(fixed), "")


def _parse_plain_number(text: str) -> ParsedNumber:
    cleaned = text.replace(",", "")
    if "." in cleaned:
        d = Decimal(cleaned)
        if d == d.to_integral_value():
            return int(d)
        return float(d)
    return int(cleaned)


def _finalize_decimal(is_neg: bool, int_val: int, frac_digits: str) -> float:
    sign = "-" if is_neg else ""
    d = Decimal(f"{sign}{int_val}.{frac_digits}")
    return float(d)


def _format_ordinal_suffix(n: int) -> str:
    if n < 0:
        raise ValueError("Ordinal suffix is only defined for non-negative integers.")
    mod100 = n % 100
    if 11 <= mod100 <= 13:
        return f"{n}th"
    return f"{n}{('th', 'st', 'nd', 'rd')[n % 10] if n % 10 < 4 else 'th'}"


def _decimal_digits_to_words(frac_digits: str, lang: str, system: str) -> str:
    if lang == "en":
        return " ".join(_EN_UNITS[int(ch)] for ch in frac_digits)
    if lang == "es":
        return " ".join(_ES_UNITS[int(ch)] for ch in frac_digits)
    if lang == "fr":
        return " ".join(_FR_UNITS[int(ch)] for ch in frac_digits)
    if lang == "de":
        return " ".join(_DE_UNITS[int(ch)] for ch in frac_digits)
    if lang == "sw":
        return " ".join(_SW_UNITS[int(ch)] for ch in frac_digits)
    if lang == "ar":
        return " ".join(_AR_UNITS[int(ch)] for ch in frac_digits)
    if lang == "zh":
        nums = _CN_SYSTEMS[system]["nums"]
        return "".join(nums[int(ch)] for ch in frac_digits)
    if lang == "ja":
        if system == "kanji":
            return "".join(_JA_KANJI_DIGITS[int(ch)] for ch in frac_digits)
        return " ".join(_JA_NUMS[int(ch)] for ch in frac_digits)
    raise ValueError(f"Unsupported language for decimals: {lang}")


# =============================================================================
# CACHED PURE CONVERSION HELPERS
# =============================================================================

@lru_cache(maxsize=4096)
def _en_convert_cached(n: int) -> str:
    if n == 0:
        return "zero"
    if n >= 10**21:
        raise ValueError("English integer conversion supports values up to 10^21 - 1.")
    parts: list[str] = []
    for scale, name in _EN_SCALE_LIST:
        if n >= scale:
            count, n = divmod(n, scale)
            chunk: list[str] = []
            if count >= 100:
                chunk.append(_EN_UNITS[count // 100] + " hundred")
                count %= 100
            if count > 0:
                if count < 20:
                    chunk.append(_EN_UNITS[count])
                else:
                    t, u = divmod(count, 10)
                    chunk.append(_EN_TENS[t] + ("-" + _EN_UNITS[u] if u else ""))
            parts.append(" ".join(chunk) + (" " + name if name else ""))
    return " ".join(parts)


@lru_cache(maxsize=2048)
def _en_ordinal_cached(n: int) -> str:
    words = _en_convert_cached(n)
    if " " in words:
        prefix, last = words.rsplit(" ", 1)
        sep = " "
    else:
        prefix, last = "", words
        sep = ""
    if "-" in last:
        t_part, u_part = last.rsplit("-", 1)
        last_ord = f"{t_part}-{_ordinalize_token(u_part)}"
    else:
        last_ord = _ordinalize_token(last)
    return f"{prefix}{sep}{last_ord}"


def _ordinalize_token(token: str) -> str:
    if token in _EN_ORDINAL_EXCEPTIONS:
        return _EN_ORDINAL_EXCEPTIONS[token]
    if token.endswith("y"):
        return token[:-1] + "ieth"
    return token + "th"


def _cn_format_chunk(chunk: int, nums: dict[int, str], units: tuple[str, ...], omit_one_ten: bool, is_top: bool) -> str:
    if is_top and omit_one_ten and 10 <= chunk <= 19:
        return units[1] + (nums[chunk % 10] if chunk % 10 else "")
    parts: list[str] = []
    zero_pending = False
    temp = chunk
    for u in units:
        d = temp % 10
        temp //= 10
        if d > 0:
            if zero_pending:
                parts.append(nums[0])
                zero_pending = False
            parts.append(u)
            parts.append(nums[d])
        elif parts:
            zero_pending = True
    return "".join(reversed(parts))


@lru_cache(maxsize=4096)
def _cn_convert_cached(n: int, system: str) -> str:
    if system not in _CN_SYSTEMS:
        raise ValueError(
            f"Invalid Chinese system: {system!r}. Supported: {', '.join(_CN_SYSTEMS)}"
        )
    if n >= 10**20:
        raise ValueError("Chinese conversion supports values up to 10^20 - 1.")
    cfg = _CN_SYSTEMS[system]
    nums: dict[int, str] = cfg["nums"]
    units: tuple[str, ...] = cfg["units"]
    groups: tuple[str, ...] = cfg["groups"]
    omit_one_ten: bool = cfg["omit_one_ten"]
    zero_char = nums[0]
    if n == 0:
        return zero_char

    rev_parts: list[str] = []
    g_idx = 0
    while n > 0:
        n, chunk = divmod(n, 10000)
        if chunk > 0:
            c_str = _cn_format_chunk(chunk, nums, units, omit_one_ten, is_top=(n == 0))
            if n > 0 and chunk < 1000:
                c_str = zero_char + c_str
            rev_parts.append(c_str + groups[g_idx])
        elif n > 0 and rev_parts and not rev_parts[-1].startswith(zero_char):
            rev_parts.append(zero_char)
        g_idx += 1
    return "".join(reversed(rev_parts)).strip(zero_char)


def _es_apocope(text: str) -> str:
    if text == "uno":
        return "un"
    if text.endswith(" uno"):
        return text[:-1]
    if text == "veintiuno":
        return "veintiún"
    if text.endswith(" veintiuno"):
        return text[:-9] + "veintiún"
    return text


@lru_cache(maxsize=4096)
def _es_convert_cached(n: int) -> str:
    if n >= 10**18:
        raise ValueError("Spanish conversion supports values up to 10^18 - 1.")
    if n == 0:
        return "cero"
    if n < 30:
        return _ES_UNITS[n]
    if n < 100:
        t, u = divmod(n, 10)
        return _ES_TENS[t] + (" y " + _ES_UNITS[u] if u else "")
    if n == 100:
        return "cien"
    if n < 1000:
        h, rem = divmod(n, 100)
        return _ES_HUNDREDS[h] + (" " + _es_convert_cached(rem) if rem else "")
    if n < 10**6:
        k, rem = divmod(n, 1000)
        k_str = "mil" if k == 1 else _es_apocope(_es_convert_cached(k)) + " mil"
        return k_str + (" " + _es_convert_cached(rem) if rem else "")
    if n < 10**12:
        m, rem = divmod(n, 10**6)
        m_str = "un millón" if m == 1 else _es_apocope(_es_convert_cached(m)) + " millones"
        return m_str + (" " + _es_convert_cached(rem) if rem else "")
    b, rem = divmod(n, 10**12)
    b_str = "un billón" if b == 1 else _es_apocope(_es_convert_cached(b)) + " billones"
    return b_str + (" " + _es_convert_cached(rem) if rem else "")


def _fr_sub1000(n: int, *, before_mille: bool = False) -> str:
    if n == 0:
        return "zéro"
    if n < 20:
        return _FR_UNITS[n]
    if n < 70:
        t, u = divmod(n, 10)
        if u == 0:
            return _FR_TENS[t]
        sep = " et " if u == 1 else "-"
        return _FR_TENS[t] + sep + _FR_UNITS[u]
    if n < 80:
        sep = " et " if n == 71 else "-"
        return "soixante" + sep + _FR_UNITS[n - 60]
    if n < 100:
        rem = n - 80
        if rem == 0:
            return "quatre-vingt" if before_mille else "quatre-vingts"
        return "quatre-vingt-" + _FR_UNITS[rem]
    if n == 100:
        return "cent"
    h, rem = divmod(n, 100)
    if rem == 0:
        if h == 1:
            return "cent"
        return _FR_UNITS[h] + (" cent" if before_mille else " cents")
    base = "cent" if h == 1 else _FR_UNITS[h] + " cent"
    return base + " " + _fr_sub1000(rem, before_mille=before_mille)


@lru_cache(maxsize=4096)
def _fr_convert_cached(n: int) -> str:
    if n >= 10**18:
        raise ValueError("French conversion supports values up to 10^18 - 1.")
    if n < 1000:
        return _fr_sub1000(n)
    parts: list[str] = []
    for scale, singular, plural in _FR_SCALES:
        if n >= scale:
            count, n = divmod(n, scale)
            if count == 1:
                parts.append(f"un {singular}")
            else:
                parts.append(f"{_fr_convert_cached(count)} {plural}")
    if n >= 1000:
        k, n = divmod(n, 1000)
        if k == 1:
            parts.append("mille")
        else:
            parts.append(f"{_fr_sub1000(k, before_mille=True)} mille")
    if n > 0:
        parts.append(_fr_sub1000(n))
    return " ".join(parts)


def _de_sub1000(n: int, *, before_scale: bool = False) -> str:
    if n == 0:
        return "null"
    if n == 1 and before_scale:
        return "ein"
    if n < 20:
        return _DE_UNITS[n]
    if n < 100:
        t, u = divmod(n, 10)
        if u == 0:
            return _DE_TENS[t]
        unit_str = "ein" if u == 1 else _DE_UNITS[u]
        return unit_str + "und" + _DE_TENS[t]
    h, rem = divmod(n, 100)
    prefix = "ein" if h == 1 else _DE_UNITS[h]
    if rem == 0:
        return prefix + "hundert"
    return prefix + "hundert" + _de_sub1000(rem, before_scale=before_scale)


@lru_cache(maxsize=4096)
def _de_convert_cached(n: int) -> str:
    if n >= 10**18:
        raise ValueError("German conversion supports values up to 10^18 - 1.")
    if n == 0:
        return "null"
    parts: list[str] = []
    for scale, singular, plural in _DE_SCALES:
        if n >= scale:
            count, n = divmod(n, scale)
            if count == 1:
                parts.append(singular)
            else:
                parts.append(f"{_de_convert_cached(count)} {plural}")
    if n > 0:
        if n < 1000:
            parts.append(_de_sub1000(n))
        else:
            k, rem = divmod(n, 1000)
            k_str = _de_sub1000(k, before_scale=True)
            tail = _de_sub1000(rem) if rem else ""
            parts.append(k_str + "tausend" + tail)
    return " ".join(parts)


def _sw_sub1000(n: int) -> str:
    if n == 0:
        return "sifuri"
    if n < 10:
        return _SW_UNITS[n]
    if n < 20:
        rem = n % 10
        return "kumi" + (" na " + _SW_UNITS[rem] if rem else "")
    if n < 100:
        t, u = divmod(n, 10)
        return _SW_TENS_MAP[t] + (" na " + _SW_UNITS[u] if u else "")
    h, rem = divmod(n, 100)
    return "mia " + _SW_UNITS[h] + (" " + _sw_sub1000(rem) if rem else "")


@lru_cache(maxsize=4096)
def _sw_convert_cached(n: int) -> str:
    if n >= 10**18:
        raise ValueError("Swahili conversion supports values up to 10^18 - 1.")
    if n < 1000:
        return _sw_sub1000(n)
    parts: list[str] = []
    used_scale = False
    for scale, name in _SW_SCALES:
        if n >= scale:
            count, n = divmod(n, scale)
            parts.append(f"{name} {_sw_convert_cached(count)}")
            used_scale = True
    if n >= 10**5:
        laki, n = divmod(n, 10**5)
        parts.append(f"laki {_SW_UNITS[laki]}")
        used_scale = True
    if n >= 1000:
        elfu, n = divmod(n, 1000)
        parts.append(f"elfu {_sw_sub1000(elfu)}")
        used_scale = True
    if n > 0:
        if used_scale and n < 100:
            # Comma disambiguates e.g. 50,005 ("elfu hamsini, tano") from 55,000 ("elfu hamsini na tano")
            return " ".join(parts) + ", " + _sw_sub1000(n)
        parts.append(_sw_sub1000(n))
    return " ".join(parts)


def _ja_romaji_sub10000(n: int) -> str:
    parts: list[str] = []
    if n >= 1000:
        th, n = divmod(n, 1000)
        parts.append("sen" if th == 1 else f"{_JA_NUMS[th]} sen")
    if n >= 100:
        h, n = divmod(n, 100)
        parts.append("hyaku" if h == 1 else f"{_JA_NUMS[h]} hyaku")
    if n >= 10:
        t, n = divmod(n, 10)
        parts.append("ju" if t == 1 else f"{_JA_NUMS[t]} ju")
    if n > 0:
        parts.append(_JA_NUMS[n])
    return " ".join(parts)


def _ja_kanji_sub10000(n: int) -> str:
    parts: list[str] = []
    for idx in (3, 2, 1):
        base = 10**idx
        if n >= base:
            d, n = divmod(n, base)
            if d == 1:
                parts.append(_JA_KANJI_UNITS[idx])
            else:
                parts.append(_JA_KANJI_DIGITS[d] + _JA_KANJI_UNITS[idx])
    if n > 0:
        parts.append(_JA_KANJI_DIGITS[n])
    return "".join(parts)


@lru_cache(maxsize=4096)
def _ja_convert_cached(n: int, system: str) -> str:
    if system not in ("romaji", "kanji"):
        raise ValueError(f"Invalid Japanese system: {system!r}. Supported: romaji, kanji")
    if n >= 10**16:
        raise ValueError("Japanese conversion supports values up to 10^16 - 1.")
    if n == 0:
        return "零" if system == "kanji" else "rei"
    rev_parts: list[str] = []
    g_idx = 0
    if system == "kanji":
        while n > 0:
            n, chunk = divmod(n, 10000)
            if chunk > 0:
                rev_parts.append(_ja_kanji_sub10000(chunk) + _JA_KANJI_GROUPS[g_idx])
            g_idx += 1
        return "".join(reversed(rev_parts))
    while n > 0:
        n, chunk = divmod(n, 10000)
        if chunk > 0:
            suffix = " " + _JA_ROMAJI_GROUPS[g_idx] if g_idx > 0 else ""
            rev_parts.append(_ja_romaji_sub10000(chunk) + suffix)
        g_idx += 1
    return " ".join(reversed(rev_parts))


def _ar_sub1000(n: int) -> str:
    if n == 0:
        return _AR_UNITS[0]
    if n < 10:
        return _AR_UNITS[n]
    if n < 20:
        return _AR_TENS[1] if n == 10 else _AR_TEENS[n]
    if n < 100:
        t, u = divmod(n, 10)
        if u == 0:
            return _AR_TENS[t]
        return _AR_UNITS[u] + " و" + _AR_TENS[t]
    h, rem = divmod(n, 100)
    return _AR_HUNDREDS[h] + (" و" + _ar_sub1000(rem) if rem else "")


@lru_cache(maxsize=4096)
def _ar_convert_cached(n: int) -> str:
    if n >= 10**18:
        raise ValueError("Arabic conversion supports values up to 10^18 - 1.")
    if n < 1000:
        return _ar_sub1000(n)
    parts: list[str] = []
    for scale, singular, dual, plural in _AR_LARGE_SCALES:
        if n >= scale:
            count, n = divmod(n, scale)
            if count == 1:
                parts.append(singular)
            elif count == 2:
                parts.append(dual)
            elif 3 <= count <= 10:
                num_word = _AR_TENS[1] if count == 10 else _AR_UNITS[count]
                parts.append(f"{num_word} {plural}")
            else:
                parts.append(f"{_ar_convert_cached(count)} {singular}")
    if n >= 1000:
        k, n = divmod(n, 1000)
        if k == 1:
            parts.append("ألف")
        elif k == 2:
            parts.append("ألفان")
        elif 3 <= k <= 10:
            num_word = _AR_TENS[1] if k == 10 else _AR_UNITS[k]
            parts.append(f"{num_word} آلاف")
        else:
            parts.append(f"{_ar_sub1000(k)} ألف")
    if n > 0:
        parts.append(_ar_sub1000(n))
    return " و".join(parts)


@lru_cache(maxsize=4096)
def _roman_convert_cached(n: int) -> str:
    if not (0 < n < 4000):
        raise ValueError("Roman numeral range is 1-3999.")
    res: list[str] = []
    for v, s in _ROMAN_MAP:
        q, n = divmod(n, v)
        if q:
            res.append(s * q)
    return "".join(res)


# =============================================================================
# PARSERS (WORDS -> NUMBER)
# =============================================================================

def _en_parse_int_tokens(tokens: list[str]) -> int:
    if not tokens:
        raise ValueError("Empty English number phrase.")
    if tokens == ["a"] or tokens == ["and"]:
        raise ValueError(f"Incomplete English number phrase: {' '.join(tokens)!r}")
    total = 0
    current = 0
    seen_number = False
    for w in tokens:
        if w == "and":
            continue
        if w == "a":
            if current == 0:
                current = 1
                seen_number = True
            else:
                raise ValueError("Unexpected word 'a' inside English number.")
            continue
        val = _EN_ALL_WORDS.get(w)
        if val is None:
            raise ValueError(f"Unknown word: {w}")
        seen_number = True
        if val == 100:
            current = (current or 1) * 100
        elif val >= 1000:
            total += (current or 1) * val
            current = 0
        else:
            current += val
    if not seen_number:
        raise ValueError(f"No valid English number words found in {' '.join(tokens)!r}")
    return total + current


def _en_parse(text: str) -> ParsedNumber:
    if not isinstance(text, str):
        raise TypeError(f"Expected str; got {type(text).__name__}.")
    raw = text.strip()
    if not raw:
        raise ValueError("Cannot parse empty string as an English number.")
    if _PLAIN_NUMBER_RE.match(raw):
        return _parse_plain_number(raw)
    m_ord = _EN_SUFFIX_ORDINAL_RE.match(raw)
    if m_ord:
        return int(m_ord.group(1))
    m_hyb = _EN_HYBRID_RE.match(raw)
    if m_hyb:
        num = Decimal(m_hyb.group(1).replace(",", ""))
        mult = _EN_WORD_MAP[m_hyb.group(2).lower()]
        prod = num * mult
        return int(prod) if prod == prod.to_integral_value() else float(prod)

    cleaned = raw.lower().replace("-", " ").replace(",", "")
    words = cleaned.split()
    if not words:
        raise ValueError("Cannot parse empty string as an English number.")
    neg = False
    if words[0] in ("minus", "negative"):
        neg = True
        words = words[1:]
        if not words:
            raise ValueError(f"Missing number after {raw!r}.")
    if "point" in words:
        if words.count("point") > 1:
            raise ValueError(f"Multiple 'point' tokens in {text!r}.")
        p_idx = words.index("point")
        int_tokens = words[:p_idx]
        frac_tokens = words[p_idx + 1:]
        if not int_tokens or not frac_tokens:
            raise ValueError(f"Incomplete decimal number: {text!r}.")
        int_val = _en_parse_int_tokens(int_tokens)
        frac_chars: list[str] = []
        for ft in frac_tokens:
            dv = _EN_DIGIT_WORDS.get(ft)
            if dv is None:
                raise ValueError(f"Invalid fractional digit word: {ft!r}")
            frac_chars.append(str(dv))
        return _finalize_decimal(neg, int_val, "".join(frac_chars))

    val = _en_parse_int_tokens(words)
    return -val if neg else val


def _cn_parse_int(text: str) -> int:
    if not text:
        raise ValueError("Empty Chinese numeral segment.")
    # Hierarchical accumulator handles both "一亿二千万" and "一万亿"
    total = 0
    section = 0
    number = 0
    prev_group = 0
    for char in text:
        v = _CN_VAL_MAP.get(char)
        if v is None:
            raise ValueError(f"Unknown: {char}")
        if v >= 10000:
            section += number
            if section == 0 and total == 0:
                section = 1
            if v > prev_group and total > 0 and prev_group > 0:
                total = (total + section) * v
            elif section > 0:
                total += section * v
            else:
                total *= v
            section = 0
            number = 0
            prev_group = v
        elif v in (20, 30):
            section += v
            number = 0
        elif v >= 10:
            if number == 0:
                number = 1
            section += number * v
            number = 0
        else:
            number = v
    return total + section + number


def _cn_parse(text: str) -> ParsedNumber:
    if not isinstance(text, str):
        raise TypeError(f"Expected str; got {type(text).__name__}.")
    raw = text.strip()
    if not raw:
        raise ValueError("Cannot parse empty string as a Chinese number.")
    if _PLAIN_NUMBER_RE.match(raw):
        return _parse_plain_number(raw)
    m_hyb = _ZH_HYBRID_RE.match(raw)
    if m_hyb:
        num = Decimal(m_hyb.group(1).replace(",", ""))
        mult = _CN_VAL_MAP[m_hyb.group(2)]
        prod = num * mult
        return int(prod) if prod == prod.to_integral_value() else float(prod)

    neg = False
    if raw[0] in ("负", "負", "-"):
        neg = True
        raw = raw[1:].strip()
        if not raw:
            raise ValueError(f"Missing numeral after negative sign: {text!r}")

    for dec_sep in ("点", "點"):
        if dec_sep in raw:
            if raw.count(dec_sep) > 1:
                raise ValueError(f"Multiple decimal separators in {text!r}.")
            int_s, frac_s = raw.split(dec_sep, 1)
            if not int_s or not frac_s:
                raise ValueError(f"Incomplete decimal Chinese numeral: {text!r}")
            int_val = _cn_parse_int(int_s)
            frac_chars: list[str] = []
            for ch in frac_s:
                dv = _CN_DIGIT_CHAR_MAP.get(ch)
                if dv is None:
                    raise ValueError(f"Invalid Chinese decimal digit: {ch!r}")
                frac_chars.append(str(dv))
            return _finalize_decimal(neg, int_val, "".join(frac_chars))

    val = _cn_parse_int(raw)
    return -val if neg else val


def _es_parse_int(tokens: list[str]) -> int:
    if not tokens:
        raise ValueError("Empty Spanish number phrase.")
    total = 0
    current = 0
    seen = False
    for w in tokens:
        if w == "y":
            continue
        val = _ES_WORD_MAP.get(w)
        if val is None:
            raise ValueError(f"Unknown Spanish word: {w}")
        seen = True
        if val == 1000:
            current = (current or 1) * 1000
        elif val >= 10**6:
            total += (current or 1) * val
            current = 0
        else:
            current += val
    if not seen:
        raise ValueError(f"No valid Spanish number words found in {' '.join(tokens)!r}")
    return total + current


def _es_parse(text: str) -> ParsedNumber:
    if not isinstance(text, str):
        raise TypeError(f"Expected str; got {type(text).__name__}.")
    raw = text.strip()
    if not raw:
        raise ValueError("Cannot parse empty string as a Spanish number.")
    if _PLAIN_NUMBER_RE.match(raw):
        return _parse_plain_number(raw)
    words = _strip_accents(raw.lower()).replace(",", " ").split()
    neg = False
    if words[0] == "menos":
        neg = True
        words = words[1:]
        if not words:
            raise ValueError(f"Missing number after {raw!r}.")
    if "punto" in words:
        if words.count("punto") > 1:
            raise ValueError(f"Multiple 'punto' tokens in {text!r}.")
        p = words.index("punto")
        if p == 0 or p == len(words) - 1:
            raise ValueError(f"Incomplete Spanish decimal: {text!r}")
        int_val = _es_parse_int(words[:p])
        frac_chars: list[str] = []
        for ft in words[p + 1:]:
            dv = _ES_DIGIT_MAP.get(ft)
            if dv is None:
                raise ValueError(f"Invalid Spanish decimal digit word: {ft!r}")
            frac_chars.append(str(dv))
        return _finalize_decimal(neg, int_val, "".join(frac_chars))
    val = _es_parse_int(words)
    return -val if neg else val


def _fr_normalize_tokens(text: str) -> list[str]:
    s = _strip_accents(text.lower()).replace(",", " ")
    for pat, repl in _FR_COMPOUND_RE_PAIRS:
        s = pat.sub(repl, s)
    return s.replace("-", " ").split()


def _fr_parse_int(tokens: list[str]) -> int:
    if not tokens:
        raise ValueError("Empty French number phrase.")
    total = 0
    current = 0
    seen = False
    for w in tokens:
        if w == "et":
            continue
        val = _FR_WORD_MAP.get(w)
        if val is None:
            raise ValueError(f"Unknown French word: {w}")
        seen = True
        if val == 100:
            current = (current or 1) * 100
        elif val == 1000:
            total += (current or 1) * 1000
            current = 0
        elif val >= 10**6:
            total += (current or 1) * val
            current = 0
        else:
            current += val
    if not seen:
        raise ValueError(f"No valid French number words found in {' '.join(tokens)!r}")
    return total + current


def _fr_parse(text: str) -> ParsedNumber:
    if not isinstance(text, str):
        raise TypeError(f"Expected str; got {type(text).__name__}.")
    raw = text.strip()
    if not raw:
        raise ValueError("Cannot parse empty string as a French number.")
    if _PLAIN_NUMBER_RE.match(raw):
        return _parse_plain_number(raw)
    words = _fr_normalize_tokens(raw)
    if not words:
        raise ValueError("Cannot parse empty string as a French number.")
    neg = False
    if words[0] == "moins":
        neg = True
        words = words[1:]
        if not words:
            raise ValueError(f"Missing number after {raw!r}.")
    if "virgule" in words:
        if words.count("virgule") > 1:
            raise ValueError(f"Multiple 'virgule' tokens in {text!r}.")
        p = words.index("virgule")
        if p == 0 or p == len(words) - 1:
            raise ValueError(f"Incomplete French decimal: {text!r}")
        int_val = _fr_parse_int(words[:p])
        frac_chars: list[str] = []
        for ft in words[p + 1:]:
            dv = _FR_DIGIT_MAP.get(ft)
            if dv is None:
                raise ValueError(f"Invalid French decimal digit word: {ft!r}")
            frac_chars.append(str(dv))
        return _finalize_decimal(neg, int_val, "".join(frac_chars))
    val = _fr_parse_int(words)
    return -val if neg else val


def _de_parse_sub100(tok: str) -> int:
    if not tok:
        raise ValueError("Empty German sub-100 token.")
    if tok in _DE_WORDS:
        return _DE_WORDS[tok]
    if "und" in tok:
        parts = tok.split("und")
        if len(parts) != 2:
            raise ValueError(f"Unknown German word: {tok}")
        u_tok, t_tok = parts
        u_val = _DE_WORDS.get(u_tok)
        t_val = _DE_WORDS.get(t_tok)
        if u_val is None or t_val is None or not (1 <= u_val <= 9) or t_val < 20 or t_val > 90:
            raise ValueError(f"Unknown German compound number: {tok}")
        return u_val + t_val
    raise ValueError(f"Unknown German word: {tok}")


def _de_parse_sub1000(tok: str) -> int:
    if "hundert" in tok:
        parts = tok.split("hundert")
        if len(parts) != 2:
            raise ValueError(f"Unknown German hundreds token: {tok}")
        left, right = parts
        h = 1 if not left else _de_parse_sub100(left)
        r = 0 if not right else _de_parse_sub100(right)
        return h * 100 + r
    return _de_parse_sub100(tok)


def _de_parse_compound(tok: str) -> int:
    if "tausend" in tok:
        parts = tok.split("tausend")
        if len(parts) != 2:
            raise ValueError(f"Unknown German thousands token: {tok}")
        left, right = parts
        k = 1 if not left else _de_parse_sub1000(left)
        r = 0 if not right else _de_parse_sub1000(right)
        return k * 1000 + r
    return _de_parse_sub1000(tok)


def _de_parse_int(tokens: list[str]) -> int:
    if not tokens:
        raise ValueError("Empty German number phrase.")
    total = 0
    current = 0
    for w in tokens:
        scale = _DE_SCALE_MAP.get(w)
        if scale is not None:
            total += (current or 1) * scale
            current = 0
        else:
            current += _de_parse_compound(w)
    return total + current


def _de_parse(text: str) -> ParsedNumber:
    if not isinstance(text, str):
        raise TypeError(f"Expected str; got {type(text).__name__}.")
    raw = text.strip()
    if not raw:
        raise ValueError("Cannot parse empty string as a German number.")
    if _PLAIN_NUMBER_RE.match(raw):
        return _parse_plain_number(raw)
    words = raw.lower().replace(",", " ").split()
    neg = False
    if words[0] == "minus":
        neg = True
        words = words[1:]
        if not words:
            raise ValueError(f"Missing number after {raw!r}.")
    if "komma" in words:
        if words.count("komma") > 1:
            raise ValueError(f"Multiple 'komma' tokens in {text!r}.")
        p = words.index("komma")
        if p == 0 or p == len(words) - 1:
            raise ValueError(f"Incomplete German decimal: {text!r}")
        int_val = _de_parse_int(words[:p])
        frac_chars: list[str] = []
        for ft in words[p + 1:]:
            dv = _DE_DIGIT_MAP.get(ft)
            if dv is None:
                raise ValueError(f"Invalid German decimal digit word: {ft!r}")
            frac_chars.append(str(dv))
        return _finalize_decimal(neg, int_val, "".join(frac_chars))
    val = _de_parse_int(words)
    return -val if neg else val


def _sw_parse_sub1000(tokens: list[str]) -> int:
    if not tokens:
        raise ValueError("Empty Swahili number chunk.")
    val = 0
    i = 0
    n = len(tokens)
    while i < n:
        w = tokens[i]
        if w == "na":
            if i == 0 or i == n - 1:
                raise ValueError(f"Unexpected 'na' in Swahili number: {' '.join(tokens)!r}")
            i += 1
            continue
        if w == "mia":
            if i + 1 < n and tokens[i + 1] in _SW_DIGIT_MAP:
                val += 100 * _SW_DIGIT_MAP[tokens[i + 1]]
                i += 2
            else:
                val += 100
                i += 1
            continue
        wv = _SW_WORD_MAP.get(w)
        if wv is None:
            raise ValueError(f"Unknown Swahili word: {w}")
        val += wv
        i += 1
    return val


def _sw_parse_segment(seg_tokens: list[str]) -> int:
    if not seg_tokens:
        raise ValueError("Empty Swahili number segment.")
    total = 0
    i = 0
    n = len(seg_tokens)
    while i < n:
        w = seg_tokens[i]
        scale = _SW_SCALE_MAP.get(w)
        if scale is not None:
            i += 1
            j = i
            while j < n and seg_tokens[j] not in _SW_SCALE_MAP:
                j += 1
            mult_tokens = seg_tokens[i:j]
            if not mult_tokens:
                raise ValueError(f"Missing multiplier after Swahili scale word {w!r}.")
            # Split off a trailing "mia ..." hundreds remainder after the scale multiplier.
            # E.g. "milioni moja mia tano" -> 1_000_000 + 500,
            # "milioni mia moja mia tano" -> 100_000_000 + 500,
            # "elfu mbili mia tano" -> 2_000 + 500,
            # while "elfu mia mbili" -> 200_000.
            split_idx = None
            mia_positions = [k for k, tok in enumerate(mult_tokens) if tok == "mia"]
            if mia_positions:
                if mult_tokens[0] != "mia":
                    split_idx = mia_positions[0]
                elif len(mia_positions) >= 2:
                    split_idx = mia_positions[1]
            if split_idx is not None:
                mult_part = mult_tokens[:split_idx]
                rem_part = mult_tokens[split_idx:]
                mult = _sw_parse_sub1000(mult_part)
                total += mult * scale + _sw_parse_sub1000(rem_part)
                i = j
                continue
            mult = _sw_parse_sub1000(mult_tokens)
            total += mult * scale
            i = j
        else:
            j = i
            while j < n and seg_tokens[j] not in _SW_SCALE_MAP:
                j += 1
            total += _sw_parse_sub1000(seg_tokens[i:j])
            i = j
    return total


def _sw_parse_int_str(text: str) -> int:
    segments = [seg.strip().split() for seg in text.split(",") if seg.strip()]
    if not segments:
        raise ValueError("Empty Swahili number phrase.")
    return sum(_sw_parse_segment(seg) for seg in segments)


def _sw_parse(text: str) -> ParsedNumber:
    if not isinstance(text, str):
        raise TypeError(f"Expected str; got {type(text).__name__}.")
    raw = text.strip()
    if not raw:
        raise ValueError("Cannot parse empty string as a Swahili number.")
    if _PLAIN_NUMBER_RE.match(raw):
        return _parse_plain_number(raw)
    lowered = raw.lower()
    neg = False
    if lowered.startswith("hasi ") or lowered == "hasi":
        neg = True
        lowered = lowered[4:].strip()
        if not lowered:
            raise ValueError(f"Missing number after {raw!r}.")
    if "nukta" in lowered.split():
        parts = lowered.split("nukta")
        if len(parts) != 2:
            raise ValueError(f"Invalid Swahili decimal: {text!r}")
        int_s, frac_s = parts[0].strip(), parts[1].strip()
        if not int_s or not frac_s:
            raise ValueError(f"Incomplete Swahili decimal: {text!r}")
        int_val = _sw_parse_int_str(int_s)
        frac_chars: list[str] = []
        for ft in frac_s.replace(",", " ").split():
            dv = _SW_DIGIT_MAP.get(ft)
            if dv is None:
                raise ValueError(f"Invalid Swahili decimal digit word: {ft!r}")
            frac_chars.append(str(dv))
        return _finalize_decimal(neg, int_val, "".join(frac_chars))
    val = _sw_parse_int_str(lowered)
    return -val if neg else val


def _ja_parse_romaji_int(tokens: list[str]) -> int:
    if not tokens:
        raise ValueError("Empty Japanese romaji number phrase.")
    total = 0
    section = 0
    number = 0
    for w in tokens:
        v = _JA_ROMAJI_MAP.get(w)
        if v is None:
            raise ValueError(f"Unknown Japanese romaji word: {w}")
        if v >= 10**4:
            section += number
            if section == 0:
                section = 1
            total += section * v
            section = 0
            number = 0
        elif v in (10, 100, 1000):
            section += (number or 1) * v
            number = 0
        elif v in (300, 600, 800, 3000, 8000):
            section += v
            number = 0
        else:
            number = v
    return total + section + number


def _ja_parse(text: str) -> ParsedNumber:
    if not isinstance(text, str):
        raise TypeError(f"Expected str; got {type(text).__name__}.")
    raw = text.strip()
    if not raw:
        raise ValueError("Cannot parse empty string as a Japanese number.")
    if _PLAIN_NUMBER_RE.match(raw):
        return _parse_plain_number(raw)
    if _CJK_SCRIPT_RE.search(raw) or raw.startswith("マイナス"):
        neg = False
        if raw.startswith("マイナス"):
            neg = True
            raw = raw[4:].strip()
        elif raw[0] in ("负", "負", "-"):
            neg = True
            raw = raw[1:].strip()
        if not raw:
            raise ValueError(f"Missing numeral after negative prefix: {text!r}")
        if "点" in raw or "點" in raw:
            sep = "点" if "点" in raw else "點"
            if raw.count(sep) > 1:
                raise ValueError(f"Multiple decimal separators in {text!r}.")
            int_s, frac_s = raw.split(sep, 1)
            if not int_s or not frac_s:
                raise ValueError(f"Incomplete Japanese decimal: {text!r}")
            int_val = _cn_parse_int(int_s)
            frac_chars = []
            for ch in frac_s:
                dv = _CN_DIGIT_CHAR_MAP.get(ch)
                if dv is None:
                    raise ValueError(f"Invalid Japanese decimal digit: {ch!r}")
                frac_chars.append(str(dv))
            return _finalize_decimal(neg, int_val, "".join(frac_chars))
        val = _cn_parse_int(raw)
        return -val if neg else val

    words = raw.lower().replace("-", " ").replace(",", " ").split()
    neg = False
    if words[0] in ("mainasu", "minus"):
        neg = True
        words = words[1:]
        if not words:
            raise ValueError(f"Missing number after {raw!r}.")
    if "ten" in words:
        if words.count("ten") > 1:
            raise ValueError(f"Multiple 'ten' tokens in {text!r}.")
        p = words.index("ten")
        if p == 0 or p == len(words) - 1:
            raise ValueError(f"Incomplete Japanese decimal: {text!r}")
        int_val = _ja_parse_romaji_int(words[:p])
        frac_chars = []
        for ft in words[p + 1:]:
            dv = _JA_ROMAJI_DIGIT_MAP.get(ft)
            if dv is None:
                raise ValueError(f"Invalid Japanese decimal digit word: {ft!r}")
            frac_chars.append(str(dv))
        return _finalize_decimal(neg, int_val, "".join(frac_chars))
    val = _ja_parse_romaji_int(words)
    return -val if neg else val


def _ar_split_waw(tok: str) -> str:
    """Strip leading Arabic conjunction 'و' only when the full token is not a lexicon entry."""
    if tok in _AR_LEXICON:
        return tok
    if tok.startswith("و") and len(tok) > 1 and tok[1:] in _AR_LEXICON:
        return tok[1:]
    return tok


def _ar_parse_int(tokens: list[str]) -> int:
    if not tokens:
        raise ValueError("Empty Arabic number phrase.")
    total = 0
    current = 0
    seen = False
    for raw_tok in tokens:
        if raw_tok == "و":
            continue
        tok = _ar_split_waw(raw_tok)
        val = _AR_LEXICON.get(tok)
        if val is None:
            raise ValueError(f"Unknown Arabic word: {raw_tok}")
        seen = True
        if tok in _AR_DUAL_SCALES:
            total += val
            current = 0
        elif val >= 1000:
            total += (current or 1) * val
            current = 0
        else:
            current += val
    if not seen:
        raise ValueError(f"No valid Arabic number words found in {' '.join(tokens)!r}")
    return total + current


def _ar_parse(text: str) -> ParsedNumber:
    if not isinstance(text, str):
        raise TypeError(f"Expected str; got {type(text).__name__}.")
    raw = text.strip()
    if not raw:
        raise ValueError("Cannot parse empty string as an Arabic number.")
    if _PLAIN_NUMBER_RE.match(raw):
        return _parse_plain_number(raw)
    norm = _normalize_ar(raw).replace("،", " ").replace(",", " ")
    tokens = norm.split()
    if not tokens:
        raise ValueError("Cannot parse empty string as an Arabic number.")
    neg = False
    if tokens[0] in ("سالب", "ناقص"):
        neg = True
        tokens = tokens[1:]
        if not tokens:
            raise ValueError(f"Missing number after {raw!r}.")
    if "فاصلة" in tokens:
        if tokens.count("فاصلة") > 1:
            raise ValueError(f"Multiple 'فاصلة' tokens in {text!r}.")
        p = tokens.index("فاصلة")
        if p == 0 or p == len(tokens) - 1:
            raise ValueError(f"Incomplete Arabic decimal: {text!r}")
        int_val = _ar_parse_int(tokens[:p])
        frac_chars: list[str] = []
        for ft in tokens[p + 1:]:
            ft_clean = _ar_split_waw(ft)
            dv = _AR_DIGIT_MAP.get(ft_clean)
            if dv is None:
                raise ValueError(f"Invalid Arabic decimal digit word: {ft!r}")
            frac_chars.append(str(dv))
        return _finalize_decimal(neg, int_val, "".join(frac_chars))
    val = _ar_parse_int(tokens)
    return -val if neg else val


def _roman_parse(s: str, *, strict: bool = True) -> int:
    if not isinstance(s, str):
        raise TypeError(f"Expected str; got {type(s).__name__}.")
    cleaned = s.strip().upper()
    if not cleaned:
        raise ValueError("Cannot parse empty string as a Roman numeral.")
    if strict and not _ROMAN_STRICT_RE.match(cleaned):
        raise ValueError(f"Invalid Roman numeral: {s!r}")
    tot = 0
    prev = 0
    for c in reversed(cleaned):
        v = _ROMAN_CHAR_MAP.get(c)
        if v is None:
            raise ValueError(f"Invalid char: {c}")
        if v < prev:
            tot -= v
        else:
            tot += v
        prev = v
    return tot


# =============================================================================
# LANGUAGE AUTO-DETECTION & PUBLIC CONVERSION FUNCTIONS
# =============================================================================

_LATIN_DETECT_ORDER: tuple[str, ...] = ("en", "es", "fr", "de", "sw", "ja")


def detect_language(text: str) -> str:
    """Detect the language/numeral system of a number word string."""
    if not isinstance(text, str):
        raise TypeError(f"Expected str; got {type(text).__name__}.")
    raw = text.strip()
    if not raw:
        raise ValueError("Cannot detect language of an empty string.")
    if _AR_SCRIPT_RE.search(raw):
        return "ar"
    if raw.startswith("マイナス"):
        return "ja"
    if _CJK_SCRIPT_RE.search(raw):
        # Distinguish Chinese-specific indicators from Japanese Kanji
        if any(ch in raw for ch in ("零", "负", "負", "萬", "贰", "貳", "参", "參", "陆", "陸", "点", "點", "两", "兩", "万", "亿", "億", "廿", "卅")):
            if "億" in raw and not any(ch in raw for ch in ("零", "負", "萬", "貳", "參", "陸", "點", "兩", "廿", "卅")):
                return "ja"
            return "zh"
        return "ja" if "億" in raw else "zh"

    # Check canonical Roman numerals (uppercase or non-ambiguous lowercase strings)
    upper = raw.upper()
    if _ROMAN_STRICT_RE.match(upper) and len(raw) > 0:
        if raw.isupper() or raw.lower() not in ("a",):
            return "roman"

    # Check hybrid English/Chinese phrases
    if _EN_HYBRID_RE.match(raw):
        return "en"
    if _ZH_HYBRID_RE.match(raw):
        return "zh"
    if _EN_SUFFIX_ORDINAL_RE.match(raw):
        return "en"

    # Try exact parsing across Latin-script languages
    for lang in _LATIN_DETECT_ORDER:
        try:
            words_to_number(raw, lang=lang)
            return lang
        except (ValueError, NotImplementedError):
            continue

    # Fallback lexical scoring for partial/noisy inputs
    tokens = _WHITESPACE_RE.split(_strip_accents(raw.lower()).replace("-", " ").replace(",", " "))
    best_lang = "en"
    best_score = 0
    lexicons: dict[str, set[str]] = {
        "en": set(_EN_ALL_WORDS.keys()) | {"minus", "negative", "point", "and"},
        "es": set(_ES_WORD_MAP.keys()) | {"menos", "punto", "y"},
        "fr": set(_FR_LEXICON_TOKENS),
        "de": set(_DE_WORDS.keys()) | set(_DE_SCALE_MAP.keys()) | {"minus", "komma"},
        "sw": set(_SW_WORD_MAP.keys()) | set(_SW_SCALE_MAP.keys()) | {"mia", "na", "hasi", "nukta"},
        "ja": set(_JA_ROMAJI_MAP.keys()) | {"mainasu", "ten"},
    }
    for lang, lex in lexicons.items():
        score = sum(1 for t in tokens if t in lex)
        if score > best_score:
            best_score = score
            best_lang = lang
    return best_lang


# =============================================================================
# MAIN CONVERTER CLASS (ZERO-ALLOCATION)
# =============================================================================

class WordNumberConverter:
    """Zero-allocation multi-language converter between numbers and words."""

    __slots__ = ()

    # Backwards-compatible class attributes referencing module-level immutable tables
    en_units = _EN_UNITS
    en_tens = _EN_TENS
    en_scales = _EN_SCALES
    en_word_map = _EN_WORD_MAP
    cn_systems = _CN_SYSTEMS
    cn_val_map = _CN_VAL_MAP
    es_units = _ES_UNITS
    es_tens = _ES_TENS
    fr_units = _FR_UNITS
    fr_tens = _FR_TENS
    de_units = _DE_UNITS
    de_tens = _DE_TENS
    sw_units = _SW_UNITS
    ja_nums = _JA_NUMS
    ar_units = _AR_UNITS
    ar_tens = _AR_TENS
    ar_teens = _AR_TEENS
    ar_hundreds = _AR_HUNDREDS
    roman_map = _ROMAN_MAP
    roman_char_map = _ROMAN_CHAR_MAP

    def __init__(self) -> None:
        pass

    def number_to_words(
        self,
        n: NumberLike,
        lang: str = "en",
        *,
        ordinal: bool = False,
        system: Optional[str] = None,
        **kwargs: Any,
    ) -> str:
        """Convert an ``int``, ``float``, or ``Decimal`` to words in ``lang``.

        Supported languages: ``'en'``, ``'zh'``, ``'es'``, ``'fr'``, ``'de'``,
        ``'sw'``, ``'ja'``, ``'ar'``, ``'roman'`` (plus common BCP-47 aliases).
        """
        canon_lang, default_sys = normalize_lang(lang)
        if system is None and "system" in kwargs:
            system = kwargs["system"]
        is_neg, int_part, frac_digits = _split_numeric(n)

        if canon_lang == "roman":
            if ordinal:
                raise ValueError("Ordinal conversion is not supported for Roman numerals.")
            if is_neg or frac_digits:
                raise ValueError("Roman numerals only support positive integers (1-3999).")
            return _roman_convert_cached(int_part)

        if ordinal:
            if canon_lang != "en":
                raise ValueError(f"Ordinal conversion is currently only supported for 'en', not {canon_lang!r}.")
            if is_neg or frac_digits:
                raise ValueError("Ordinal conversion requires a non-negative integer.")
            return _en_ordinal_cached(int_part)

        if canon_lang == "zh":
            zh_sys = system or default_sys or "simplified"
            if zh_sys not in _CN_SYSTEMS:
                raise ValueError(
                    f"Invalid Chinese system: {zh_sys!r}. Supported: {', '.join(_CN_SYSTEMS)}"
                )
            int_words = _cn_convert_cached(int_part, zh_sys)
            if frac_digits:
                dec_sep = _CN_SYSTEMS[zh_sys]["dec"]
                frac_words = _decimal_digits_to_words(frac_digits, "zh", zh_sys)
                body = f"{int_words}{dec_sep}{frac_words}"
            else:
                body = int_words
            return (_CN_SYSTEMS[zh_sys]["neg"] + body) if is_neg else body

        if canon_lang == "ja":
            ja_sys = system or "romaji"
            int_words = _ja_convert_cached(int_part, ja_sys)
            if frac_digits:
                if ja_sys == "kanji":
                    body = f"{int_words}点{_decimal_digits_to_words(frac_digits, 'ja', 'kanji')}"
                else:
                    body = f"{int_words} ten {_decimal_digits_to_words(frac_digits, 'ja', 'romaji')}"
            else:
                body = int_words
            if is_neg:
                return ("マイナス" + body) if ja_sys == "kanji" else ("mainasu " + body)
            return body

        if canon_lang == "en":
            int_words = _en_convert_cached(int_part)
        elif canon_lang == "es":
            int_words = _es_convert_cached(int_part)
        elif canon_lang == "fr":
            int_words = _fr_convert_cached(int_part)
        elif canon_lang == "de":
            int_words = _de_convert_cached(int_part)
        elif canon_lang == "sw":
            int_words = _sw_convert_cached(int_part)
        elif canon_lang == "ar":
            int_words = _ar_convert_cached(int_part)
        else:
            raise ValueError(f"Unsupported language: {lang}")

        if frac_digits:
            dec_word = _DECIMAL_WORDS[canon_lang]
            frac_words = _decimal_digits_to_words(frac_digits, canon_lang, system or "")
            body = f"{int_words} {dec_word} {frac_words}"
        else:
            body = int_words

        return (_NEGATIVE_PREFIX[canon_lang] + body) if is_neg else body

    def words_to_number(
        self,
        text: str,
        lang: str = "en",
        *,
        strict: bool = True,
    ) -> ParsedNumber:
        """Convert number words in ``lang`` (or ``'auto'``) back to ``int`` or ``float``."""
        if not isinstance(text, str):
            raise TypeError(f"Expected str; got {type(text).__name__}.")
        if isinstance(lang, str) and lang.strip().lower() == "auto":
            canon_lang = detect_language(text)
        else:
            canon_lang, _ = normalize_lang(lang)

        if canon_lang == "en":
            return _en_parse(text)
        if canon_lang == "zh":
            return _cn_parse(text)
        if canon_lang == "es":
            return _es_parse(text)
        if canon_lang == "fr":
            return _fr_parse(text)
        if canon_lang == "de":
            return _de_parse(text)
        if canon_lang == "sw":
            return _sw_parse(text)
        if canon_lang == "ja":
            return _ja_parse(text)
        if canon_lang == "ar":
            return _ar_parse(text)
        if canon_lang == "roman":
            return _roman_parse(text, strict=strict)
        raise ValueError(f"Unsupported language: {lang}")

    def number_to_chinese(self, n: int, system: str = "simplified") -> str:
        """Convert an integer to Chinese numerals."""
        _validate_numeric_input(n)
        if not isinstance(n, int):
            return self.number_to_words(n, lang="zh", system=system)
        if system not in _CN_SYSTEMS:
            raise ValueError("Invalid system")
        if n < 0:
            return _CN_SYSTEMS[system]["neg"] + _cn_convert_cached(abs(n), system)
        return _cn_convert_cached(n, system)

    def chinese_to_number(self, text: str) -> ParsedNumber:
        """Convert Chinese numeral text back to a number."""
        return _cn_parse(text)

    def number_to_roman(self, n: int) -> str:
        """Convert an integer (1-3999) to a Roman numeral string."""
        _validate_numeric_input(n)
        if not isinstance(n, int):
            raise ValueError("Roman numerals only support integers (1-3999).")
        return _roman_convert_cached(n)

    def roman_to_number(self, s: str, *, strict: bool = True) -> int:
        """Convert a Roman numeral string to an integer."""
        return _roman_parse(s, strict=strict)


_DEFAULT_CONVERTER = WordNumberConverter()


def number_to_words(
    n: NumberLike,
    lang: str = "en",
    *,
    ordinal: bool = False,
    system: Optional[str] = None,
    **kwargs: Any,
) -> str:
    """Convert an ``int``, ``float``, or ``Decimal`` to words."""
    return _DEFAULT_CONVERTER.number_to_words(
        n, lang=lang, ordinal=ordinal, system=system, **kwargs
    )


def words_to_number(
    text: str,
    lang: str = "auto",
    *,
    strict: bool = True,
) -> ParsedNumber:
    """Convert number words to ``int`` or ``float`` (auto-detects language by default)."""
    return _DEFAULT_CONVERTER.words_to_number(text, lang=lang, strict=strict)


def number_to_chinese(n: int, system: str = "simplified") -> str:
    """Convert an integer to Chinese numerals."""
    return _DEFAULT_CONVERTER.number_to_chinese(n, system=system)


def chinese_to_number(text: str) -> ParsedNumber:
    """Convert Chinese numeral text to a number."""
    return _DEFAULT_CONVERTER.chinese_to_number(text)


def number_to_roman(n: int) -> str:
    """Convert an integer (1-3999) to a Roman numeral."""
    return _DEFAULT_CONVERTER.number_to_roman(n)


def roman_to_number(s: str, *, strict: bool = True) -> int:
    """Convert a Roman numeral to an integer."""
    return _DEFAULT_CONVERTER.roman_to_number(s, strict=strict)


def convert_detailed(
    value: Union[NumberLike, str],
    *,
    to: Optional[str] = None,
    lang: str = "auto",
    target_lang: Optional[str] = None,
    ordinal: bool = False,
    system: Optional[str] = None,
    strict: bool = True,
) -> ConversionResult:
    """Smart universal converter returning a structured :class:`ConversionResult`."""
    if isinstance(value, bool):
        raise TypeError("Boolean values are not valid numbers; pass int, float, Decimal, or str.")

    if isinstance(value, (int, float, Decimal)):
        _validate_numeric_input(value)
        resolved_target = target_lang if target_lang is not None else ("en" if lang.strip().lower() == "auto" else lang)
        canon_target, default_sys = normalize_lang(resolved_target)
        eff_system = system or (default_sys if canon_target == "zh" else None)
        out = _DEFAULT_CONVERTER.number_to_words(
            value, lang=canon_target, ordinal=ordinal, system=eff_system
        )
        in_val: Union[int, float, str] = float(value) if isinstance(value, Decimal) else value
        return ConversionResult(
            input=in_val,
            output=out,
            input_type="number",
            output_type="words",
            detected_lang=None,
            target_lang=canon_target,
            system=eff_system,
            ordinal=ordinal,
        )

    if not isinstance(value, str):
        raise TypeError(f"Expected int, float, Decimal, or str; got {type(value).__name__}.")

    raw = value.strip()
    if not raw:
        raise ValueError("Cannot convert an empty string.")

    to_mode = to.strip().lower() if isinstance(to, str) else None
    # Treat `to=<lang>` as shorthand for target_lang=<lang>
    if to_mode and to_mode not in ("words", "number"):
        if target_lang is None:
            target_lang = to_mode
        to_mode = "words"

    is_plain = bool(_PLAIN_NUMBER_RE.match(raw))
    if is_plain and to_mode != "number":
        num_val = _parse_plain_number(raw)
        if target_lang is not None or to_mode == "words" or (lang.strip().lower() != "auto"):
            resolved_target = target_lang or ("en" if lang.strip().lower() == "auto" else lang)
            canon_target, default_sys = normalize_lang(resolved_target)
            eff_system = system or (default_sys if canon_target == "zh" else None)
            out = _DEFAULT_CONVERTER.number_to_words(
                num_val, lang=canon_target, ordinal=ordinal, system=eff_system
            )
            return ConversionResult(
                input=value,
                output=out,
                input_type="digit_string",
                output_type="words",
                detected_lang=None,
                target_lang=canon_target,
                system=eff_system,
                ordinal=ordinal,
            )
        return ConversionResult(
            input=value,
            output=num_val,
            input_type="digit_string",
            output_type="number",
            detected_lang=None,
            target_lang=None,
            system=None,
            ordinal=False,
        )

    detected = detect_language(raw) if lang.strip().lower() == "auto" else normalize_lang(lang)[0]
    parsed = _DEFAULT_CONVERTER.words_to_number(raw, lang=detected, strict=strict)

    if target_lang is not None:
        canon_target, default_sys = normalize_lang(target_lang)
        eff_system = system or (default_sys if canon_target == "zh" else None)
        out_words = _DEFAULT_CONVERTER.number_to_words(
            parsed, lang=canon_target, ordinal=ordinal, system=eff_system
        )
        return ConversionResult(
            input=value,
            output=out_words,
            input_type="words",
            output_type="words",
            detected_lang=detected,
            target_lang=canon_target,
            system=eff_system,
            ordinal=ordinal,
        )

    if to_mode == "words":
        canon_target, default_sys = normalize_lang(detected)
        eff_system = system or (default_sys if canon_target == "zh" else None)
        out_words = _DEFAULT_CONVERTER.number_to_words(
            parsed, lang=canon_target, ordinal=ordinal, system=eff_system
        )
        return ConversionResult(
            input=value,
            output=out_words,
            input_type="words",
            output_type="words",
            detected_lang=detected,
            target_lang=canon_target,
            system=eff_system,
            ordinal=ordinal,
        )

    return ConversionResult(
        input=value,
        output=parsed,
        input_type="digit_string" if is_plain else "words",
        output_type="number",
        detected_lang=None if is_plain else detected,
        target_lang=None,
        system=None,
        ordinal=False,
    )


def convert(
    value: Union[NumberLike, str],
    *,
    to: Optional[str] = None,
    lang: str = "auto",
    target_lang: Optional[str] = None,
    ordinal: bool = False,
    system: Optional[str] = None,
    strict: bool = True,
) -> Union[int, float, str]:
    """Smart universal converter returning the converted value directly."""
    return convert_detailed(
        value,
        to=to,
        lang=lang,
        target_lang=target_lang,
        ordinal=ordinal,
        system=system,
        strict=strict,
    ).output


def convert_batch(
    values: Iterable[Union[NumberLike, str]],
    **kwargs: Any,
) -> list[Union[int, float, str]]:
    """Convert an iterable of numbers or word strings using :func:`convert`."""
    return [convert(v, **kwargs) for v in values]


def supported_languages() -> tuple[str, ...]:
    """Return the canonical supported language/numeral system codes."""
    return SUPPORTED_LANGUAGES


def get_capabilities() -> dict[str, Any]:
    """Return machine-readable metadata describing library capabilities."""
    return {
        "name": "word-number-converter",
        "languages": {
            "en": {
                "name": "English",
                "bidirectional": True,
                "max_abs": 10**21 - 1,
                "decimals": True,
                "negatives": True,
                "ordinals": True,
                "hybrid_parsing": True,
            },
            "zh": {
                "name": "Chinese",
                "bidirectional": True,
                "max_abs": 10**20 - 1,
                "decimals": True,
                "negatives": True,
                "systems": list(_CN_SYSTEMS.keys()),
                "hybrid_parsing": True,
            },
            "es": {
                "name": "Spanish",
                "bidirectional": True,
                "max_abs": 10**18 - 1,
                "decimals": True,
                "negatives": True,
            },
            "fr": {
                "name": "French",
                "bidirectional": True,
                "max_abs": 10**18 - 1,
                "decimals": True,
                "negatives": True,
            },
            "de": {
                "name": "German",
                "bidirectional": True,
                "max_abs": 10**18 - 1,
                "decimals": True,
                "negatives": True,
            },
            "sw": {
                "name": "Swahili",
                "bidirectional": True,
                "max_abs": 10**18 - 1,
                "decimals": True,
                "negatives": True,
            },
            "ja": {
                "name": "Japanese",
                "bidirectional": True,
                "max_abs": 10**16 - 1,
                "decimals": True,
                "negatives": True,
                "systems": ["romaji", "kanji"],
            },
            "ar": {
                "name": "Arabic",
                "bidirectional": True,
                "max_abs": 10**18 - 1,
                "decimals": True,
                "negatives": True,
            },
            "roman": {
                "name": "Roman Numerals",
                "bidirectional": True,
                "min": 1,
                "max": 3999,
                "decimals": False,
                "negatives": False,
                "strict_validation": True,
            },
        },
        "aliases": {k: v[0] for k, v in _LANG_ALIASES.items()},
        "features": [
            "bidirectional_all_languages",
            "auto_language_detection",
            "cross_language_conversion",
            "decimals_and_floats",
            "english_ordinals",
            "hybrid_multiplier_parsing",
            "text_extraction",
            "text_normalization",
            "batch_conversion",
            "openai_anthropic_gemini_mcp_schemas",
            "mcp_stdio_server",
            "cli_json_mode",
            "zero_dependencies",
            "pep561_typed",
        ],
    }