"""AI agent tool definitions (OpenAI, Anthropic, Gemini, MCP) and safe dispatcher."""

from __future__ import annotations

import json
from typing import Any, Optional, Union

from .core import (
    SUPPORTED_LANGUAGES,
    convert_detailed,
    get_capabilities,
)
from .text import extract_numbers, replace_numbers_in_text

_RAW_TOOLS: tuple[dict[str, Any], ...] = (
    {
        "name": "convert_number",
        "description": (
            "Convert numbers to words, words back to numbers (int/float), or number words "
            "between languages and numeral systems. Supports English (en), Chinese (zh: "
            "simplified, traditional, financial, financial_traditional), Spanish (es), "
            "French (fr), German (de), Swahili (sw), Japanese (ja: romaji, kanji), "
            "Arabic (ar), and Roman numerals (roman, 1-3999). Handles negatives, decimals, "
            "English ordinals, and hybrid phrases like '2.5 million' or '3.5万'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "value": {
                    "type": ["number", "string"],
                    "description": "Numeric value (e.g. 1994, -3.14) or word/hybrid phrase (e.g. 'twenty-one', '2.5 million', '壹仟零贰拾肆', 'MCMXCIV').",
                },
                "lang": {
                    "type": "string",
                    "default": "auto",
                    "description": f"Source language for word inputs, or output language for numeric inputs when target_lang is omitted. Supported: {', '.join(SUPPORTED_LANGUAGES)}, or 'auto' (plus BCP-47 aliases like 'en-US', 'zh-TW').",
                },
                "target_lang": {
                    "type": "string",
                    "description": "Optional target language to convert into words (enables cross-language conversion like 'forty-two' -> 'XLII').",
                },
                "to": {
                    "type": "string",
                    "enum": ["words", "number"],
                    "description": "Optional explicit output mode: 'words' or 'number'.",
                },
                "system": {
                    "type": "string",
                    "enum": ["simplified", "traditional", "financial", "financial_traditional", "romaji", "kanji"],
                    "description": "Numeral system for Chinese ('simplified', 'traditional', 'financial', 'financial_traditional') or Japanese ('romaji', 'kanji').",
                },
                "ordinal": {
                    "type": "boolean",
                    "default": False,
                    "description": "If true and target language is 'en', output English ordinal words (e.g. 21 -> 'twenty-first').",
                },
                "strict": {
                    "type": "boolean",
                    "default": True,
                    "description": "If true, enforce canonical Roman numeral syntax (rejects 'IIII', 'IC', etc.).",
                },
            },
            "required": ["value"],
            "additionalProperties": False,
        },
    },
    {
        "name": "extract_and_normalize_numbers",
        "description": (
            "Extract structured number mentions (with numeric values and character offsets) "
            "from natural-language text, or normalize all numbers in text to 'digits' "
            "(for ASR/RAG/structured extraction) or 'words' (for TTS/localization)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "Input natural-language text containing written or numeric numbers.",
                },
                "mode": {
                    "type": "string",
                    "enum": ["extract", "digits", "words"],
                    "default": "extract",
                    "description": "'extract' returns structured mentions; 'digits' normalizes words/hybrids to digits; 'words' normalizes digits/hybrids to words.",
                },
                "lang": {
                    "type": "string",
                    "default": "en",
                    "description": f"Language of the text. Supported: {', '.join(SUPPORTED_LANGUAGES)} (plus BCP-47 aliases).",
                },
                "system": {
                    "type": "string",
                    "enum": ["simplified", "traditional", "financial", "financial_traditional", "romaji", "kanji"],
                    "description": "Optional numeral system when mode='words' for Chinese or Japanese.",
                },
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_supported_languages",
        "description": (
            "Return supported language codes, locale aliases, numeral systems, "
            "numeric ranges, and library capabilities for word-number-converter."
        ),
        "parameters": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
)


def get_tool_definitions(format: str = "openai") -> list[dict[str, Any]]:
    """Return tool schemas formatted for ``'openai'``, ``'anthropic'``, ``'gemini'``, or ``'mcp'``."""
    fmt = format.strip().lower()
    if fmt == "openai":
        return [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": t["parameters"],
                },
            }
            for t in _RAW_TOOLS
        ]
    if fmt == "anthropic":
        return [
            {
                "name": t["name"],
                "description": t["description"],
                "input_schema": t["parameters"],
            }
            for t in _RAW_TOOLS
        ]
    if fmt == "gemini":
        return [
            {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["parameters"],
            }
            for t in _RAW_TOOLS
        ]
    if fmt == "mcp":
        return [
            {
                "name": t["name"],
                "description": t["description"],
                "inputSchema": t["parameters"],
            }
            for t in _RAW_TOOLS
        ]
    raise ValueError(
        f"Unsupported tool schema format: {format!r}. Expected 'openai', 'anthropic', 'gemini', or 'mcp'."
    )


def _error_payload(exc: Exception, hint: str) -> dict[str, Any]:
    return {
        "ok": False,
        "error": str(exc),
        "error_type": type(exc).__name__,
        "hint": hint,
    }


def execute_tool(
    name: str,
    arguments: Optional[Union[dict[str, Any], str]] = None,
) -> dict[str, Any]:
    """Safely execute one of the agent tools and return a JSON-serializable dict."""
    if arguments is None:
        args: dict[str, Any] = {}
    elif isinstance(arguments, str):
        try:
            parsed_args = json.loads(arguments) if arguments.strip() else {}
        except json.JSONDecodeError as exc:
            return _error_payload(exc, "Pass valid JSON object arguments matching the tool schema.")
        if not isinstance(parsed_args, dict):
            return _error_payload(
                TypeError(f"Tool arguments JSON must decode to an object, got {type(parsed_args).__name__}."),
                "Provide arguments as a JSON object mapping parameter names to values.",
            )
        args = parsed_args
    elif isinstance(arguments, dict):
        args = arguments
    else:
        return _error_payload(
            TypeError(f"Tool arguments must be a dict, JSON str, or None; got {type(arguments).__name__}."),
            "Provide arguments as a dict or JSON object string.",
        )

    if name == "convert_number":
        if "value" not in args:
            return _error_payload(
                ValueError("Missing required parameter 'value'."),
                "Provide 'value' as a number (e.g. 1994) or word string (e.g. 'forty-two').",
            )
        try:
            result = convert_detailed(
                args["value"],
                to=args.get("to"),
                lang=args.get("lang", "auto"),
                target_lang=args.get("target_lang"),
                ordinal=bool(args.get("ordinal", False)),
                system=args.get("system"),
                strict=bool(args.get("strict", True)),
            )
            return {"ok": True, **result.to_dict()}
        except (ValueError, TypeError) as exc:
            return _error_payload(
                exc,
                "Check 'value', 'lang'/'target_lang', 'system', and numeric range via list_supported_languages.",
            )

    if name == "extract_and_normalize_numbers":
        if "text" not in args:
            return _error_payload(
                ValueError("Missing required parameter 'text'."),
                "Provide 'text' containing natural-language prose to analyze or normalize.",
            )
        text = args["text"]
        mode = str(args.get("mode", "extract")).strip().lower()
        lang = str(args.get("lang", "en"))
        system = args.get("system")
        try:
            if mode == "extract":
                matches = extract_numbers(text, lang=lang)
                return {
                    "ok": True,
                    "mode": "extract",
                    "lang": lang,
                    "count": len(matches),
                    "numbers": [m.to_dict() for m in matches],
                }
            if mode in ("digits", "words"):
                normalized = replace_numbers_in_text(
                    text, to=mode, lang=lang, system=system
                )
                return {
                    "ok": True,
                    "mode": mode,
                    "lang": lang,
                    "input": text,
                    "output": normalized,
                }
            raise ValueError(f"Invalid mode {mode!r}. Expected 'extract', 'digits', or 'words'.")
        except (ValueError, TypeError) as exc:
            return _error_payload(
                exc,
                "Use mode='extract', 'digits', or 'words' with a supported language code.",
            )

    if name == "list_supported_languages":
        return {"ok": True, **get_capabilities()}

    return _error_payload(
        ValueError(f"Unknown tool: {name!r}."),
        "Valid tool names: 'convert_number', 'extract_and_normalize_numbers', 'list_supported_languages'.",
    )
