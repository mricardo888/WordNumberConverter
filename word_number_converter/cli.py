"""Agent-friendly command-line interface for word-number-converter."""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Optional, Sequence

from .agent_tools import get_tool_definitions
from .core import convert_detailed, get_capabilities
from .mcp_server import run_mcp_server
from .text import extract_numbers, replace_numbers_in_text

_NEGATIVE_NUMBER_ARG_RE = re.compile(r"^-(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?$")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="word-number-converter",
        description=(
            "Convert numbers to words, words to numbers, extract/normalize numbers in text, "
            "emit LLM tool schemas, or run as a zero-dependency MCP stdio server."
        ),
    )
    parser.add_argument(
        "value",
        nargs="?",
        help="Number, word phrase, text to analyze, or '-' to read lines from stdin in batch mode.",
    )
    parser.add_argument(
        "--lang",
        default="auto",
        help="Source language for words, or target language for numbers (default: auto). Supports en, zh, es, fr, de, sw, ja, ar, roman and aliases.",
    )
    parser.add_argument(
        "--to",
        dest="to_mode",
        help="Target mode ('words' or 'number') or target language code for cross-language conversion.",
    )
    parser.add_argument(
        "--system",
        help="Numeral system for Chinese (simplified, traditional, financial, financial_traditional) or Japanese (romaji, kanji).",
    )
    parser.add_argument(
        "--ordinal",
        action="store_true",
        help="Format English integer output as ordinal words (e.g. 21 -> 'twenty-first').",
    )
    parser.add_argument(
        "--no-strict",
        action="store_true",
        help="Relax canonical Roman numeral validation (e.g. accept 'IIII').",
    )
    parser.add_argument(
        "--extract",
        action="store_true",
        help="Extract all number mentions from the input text.",
    )
    parser.add_argument(
        "--normalize",
        choices=("digits", "words"),
        help="Normalize numbers inside the input text to 'digits' or 'words'.",
    )
    parser.add_argument(
        "--batch",
        action="store_true",
        help="Read one value per line from stdin and convert each line.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit structured JSON (or JSONL in --batch mode).",
    )
    parser.add_argument(
        "--mcp",
        action="store_true",
        help="Start the zero-dependency MCP stdio server.",
    )
    parser.add_argument(
        "--tools",
        nargs="?",
        const="openai",
        choices=("openai", "anthropic", "gemini", "mcp"),
        help="Print JSON tool definitions for OpenAI, Anthropic, Gemini, or MCP.",
    )
    parser.add_argument(
        "--capabilities",
        action="store_true",
        help="Print machine-readable package capabilities as JSON.",
    )
    return parser


def _split_negative_numeric_args(argv: list[str]) -> tuple[list[str], list[str]]:
    """Extract standalone negative numeric positionals so argparse won't treat '-15' as a flag."""
    cleaned: list[str] = []
    neg_nums: list[str] = []
    after_double_dash = False
    value_flags = {"--lang", "--to", "--system", "--normalize", "--tools"}
    i = 0
    while i < len(argv):
        tok = argv[i]
        if after_double_dash:
            cleaned.append(tok)
            i += 1
            continue
        if tok == "--":
            after_double_dash = True
            cleaned.append(tok)
            i += 1
            continue
        if tok in value_flags and i + 1 < len(argv):
            cleaned.append(tok)
            cleaned.append(argv[i + 1])
            i += 2
            continue
        if _NEGATIVE_NUMBER_ARG_RE.match(tok):
            neg_nums.append(tok)
            i += 1
            continue
        cleaned.append(tok)
        i += 1
    return cleaned, neg_nums


def _emit_error(message: str, *, as_json: bool) -> int:
    if as_json:
        print(json.dumps({"ok": False, "error": message}, ensure_ascii=False))
    else:
        print(f"error: {message}", file=sys.stderr)
    return 1


def main(argv: Optional[Sequence[str]] = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    cleaned_argv, neg_nums = _split_negative_numeric_args(raw_argv)
    parser = _build_parser()
    args = parser.parse_args(cleaned_argv)

    if args.value is None and neg_nums:
        args.value = neg_nums.pop(0)
    if neg_nums:
        return _emit_error(f"Unexpected extra argument: {neg_nums[0]!r}", as_json=args.json)

    if args.mcp:
        run_mcp_server()
        return 0

    if args.tools is not None:
        print(json.dumps(get_tool_definitions(format=args.tools), ensure_ascii=False, indent=2))
        return 0

    if args.capabilities:
        print(json.dumps(get_capabilities(), ensure_ascii=False, indent=2))
        return 0

    strict = not args.no_strict

    if args.batch or args.value == "-":
        lines = [line.rstrip("\r\n") for line in sys.stdin]
        had_error = False
        for line in lines:
            if not line.strip():
                continue
            try:
                res = convert_detailed(
                    line,
                    to=args.to_mode,
                    lang=args.lang,
                    ordinal=args.ordinal,
                    system=args.system,
                    strict=strict,
                )
                if args.json:
                    print(json.dumps({"ok": True, **res.to_dict()}, ensure_ascii=False))
                else:
                    print(res.output)
            except (ValueError, TypeError) as exc:
                had_error = True
                if args.json:
                    print(json.dumps({"ok": False, "input": line, "error": str(exc)}, ensure_ascii=False))
                else:
                    print(f"error ({line!r}): {exc}", file=sys.stderr)
        return 1 if had_error else 0

    if args.value is None:
        if sys.stdin.isatty():
            parser.print_usage(sys.stderr)
            return _emit_error("Missing input value.", as_json=args.json)
        stdin_text = sys.stdin.read().strip()
        if not stdin_text:
            return _emit_error("Missing input value.", as_json=args.json)
        args.value = stdin_text

    if args.extract:
        eff_lang = "en" if args.lang.strip().lower() == "auto" else args.lang
        try:
            matches = extract_numbers(args.value, lang=eff_lang)
        except (ValueError, TypeError) as exc:
            return _emit_error(str(exc), as_json=args.json)
        if args.json:
            print(json.dumps([m.to_dict() for m in matches], ensure_ascii=False))
        else:
            for m in matches:
                print(f"{m.text} -> {m.value} [{m.start}:{m.end}] ({m.kind})")
        return 0

    if args.normalize:
        eff_lang = "en" if args.lang.strip().lower() == "auto" else args.lang
        try:
            normalized = replace_numbers_in_text(
                args.value,
                to=args.normalize,
                lang=eff_lang,
                system=args.system,
            )
        except (ValueError, TypeError) as exc:
            return _emit_error(str(exc), as_json=args.json)
        if args.json:
            print(
                json.dumps(
                    {
                        "ok": True,
                        "mode": args.normalize,
                        "lang": eff_lang,
                        "input": args.value,
                        "output": normalized,
                    },
                    ensure_ascii=False,
                )
            )
        else:
            print(normalized)
        return 0

    try:
        res = convert_detailed(
            args.value,
            to=args.to_mode,
            lang=args.lang,
            ordinal=args.ordinal,
            system=args.system,
            strict=strict,
        )
    except (ValueError, TypeError) as exc:
        return _emit_error(str(exc), as_json=args.json)

    if args.json:
        print(json.dumps({"ok": True, **res.to_dict()}, ensure_ascii=False))
    else:
        print(res.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
