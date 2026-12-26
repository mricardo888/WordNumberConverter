# Word Number Converter

[![PyPI version](https://img.shields.io/pypi/v/word-number-converter.svg)](https://pypi.org/project/word-number-converter/)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://pypi.org/project/word-number-converter/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)
[![MCP Server](https://img.shields.io/badge/MCP-stdio%20server-purple.svg)](#-for-ai-agents-mcp-server-llm-tool-calling--cli)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

A fast, **zero-dependency**, fully **bidirectional** multi-language Python library, CLI, LLM tool-calling package, and **MCP stdio server** for converting between numbers and words across 9 languages and numeral systems.

---

## ✨ Features

- **100% Bidirectional** across all 9 languages and numeral systems (no silent truncation to digits)
- **Zero-allocation & cached** (`__slots__ = ()` + immutable tables + `lru_cache`)
- **Functional & OO APIs** (`number_to_words`, `words_to_number`, `convert`, `convert_batch`, and backwards-compatible `WordNumberConverter`)
- **Language auto-detection** & **cross-language conversion** (`"forty-two"` → `"XLII"`, `"MCMXCIV"` → `"一千九百九十四"`)
- **Decimals, floats, `Decimal`, negatives, and English ordinals** (`3.14` → `"three point one four"`, `21` → `"twenty-first"`)
- **Hybrid multiplier parsing** (`"2.5 million"` → `2500000`, `"3.5万"` → `35000`, `"21st"` → `21`)
- **Natural language extraction & normalization** (`extract_numbers`, `replace_numbers_in_text` for ASR/RAG/TTS pipelines)
- **Built for AI Agents**: zero-dependency MCP stdio server (`--mcp`), OpenAI/Anthropic/Gemini/MCP tool schemas, structured JSON CLI (`--json`), and [`llms.txt`](llms.txt)
- **PEP 561 typed** (`py.typed` included) and **zero runtime dependencies**

---

## 🌍 Supported Languages & Numeral Systems

| Code | Language | Num → Words | Words → Num | Systems / Notes | Range |
| --- | --- | :---: | :---: | --- | --- |
| `en` | English | ✅ | ✅ | Cardinals, `ordinal=True`, decimals, hybrid (`"2.5 million"`), suffix ordinals (`"21st"`) | `±(10²¹ − 1)` |
| `zh` | Chinese | ✅ | ✅ | `simplified`, `traditional`, `financial`, `financial_traditional`, hybrid (`"3.5万"`, `"2.5亿"`) | `±(10²⁰ − 1)` |
| `es` | Spanish | ✅ | ✅ | Apocope (`un`/`veintiún`), accent-insensitive parsing, decimals | `±(10¹⁸ − 1)` |
| `fr` | French | ✅ | ✅ | `cent`/`quatre-vingts` agreement, Belgian/Swiss aliases (`septante`/`nonante`), decimals | `±(10¹⁸ − 1)` |
| `de` | German | ✅ | ✅ | Compound words up to thousands, long scale (`millionen`/`milliarden`+), decimals | `±(10¹⁸ − 1)` |
| `sw` | Swahili | ✅ | ✅ | Head-first scales (`elfu`, `laki`, `milioni`, `bilioni`, `trilioni`, `kwadrilioni`), decimals | `±(10¹⁸ − 1)` |
| `ja` | Japanese | ✅ | ✅ | `romaji` (default) & `kanji`, Hepburn euphonic parsing (`sanbyaku`, `sanzen`), decimals | `±(10¹⁶ − 1)` |
| `ar` | Arabic | ✅ | ✅ | Singular/dual/plural scales, diacritic & alef normalization, decimals | `±(10¹⁸ − 1)` |
| `roman` | Roman | ✅ | ✅ | Canonical validation (`strict=True`), additive mode (`strict=False`) | `1–3999` |

Common BCP-47 and full-name aliases are normalized automatically (`en-US`, `en-GB`, `zh-CN`, `zh-TW`, `zh-HK`, `es-ES`, `fr-FR`, `de-DE`, `sw-KE`, `ja-JP`, `ar-SA`, `latin`, etc.).

---

## 📦 Installation

```bash
pip install word-number-converter
```

Or run the CLI / MCP server directly with `uvx`:

```bash
uvx word-number-converter --mcp
```

---

## 🚀 Quick Start

### Functional API (Recommended)

```python
from word_number_converter import (
    number_to_words,
    words_to_number,
    convert,
    convert_detailed,
    convert_batch,
    detect_language,
    extract_numbers,
    replace_numbers_in_text,
)

# Number -> Words
number_to_words(123)                                   # "one hundred twenty-three"
number_to_words(21, lang="en", ordinal=True)           # "twenty-first"
number_to_words(-3.14, lang="en")                      # "minus three point one four"
number_to_words(456, lang="es")                        # "cuatrocientos cincuenta y seis"
number_to_words(789, lang="fr")                        # "sept cent quatre-vingt-neuf"
number_to_words(-15, lang="de")                        # "minus fünfzehn"
number_to_words(2024, lang="zh", system="simplified")  # "二千零二十四"
number_to_words(2024, lang="ja", system="kanji")       # "二千二十四"
number_to_words(1994, lang="roman")                    # "MCMXCIV"

# Words -> Number (auto-detects language by default)
words_to_number("one hundred twenty three")            # 123
words_to_number("2.5 million")                         # 2500000
words_to_number("一百二十三")                           # 123
words_to_number("壹仟零贰拾肆")                         # 1024
words_to_number("MCMXCIV")                             # 1994
words_to_number("quatre-vingt-douze")                  # 92
words_to_number("eintausendzweiundvierzig")            # 1042
words_to_number("مائة وخمسة وعشرون")                   # 125

# Cross-language conversion & batching
convert("forty-two", target_lang="roman")              # "XLII"
convert("MCMXCIV", target_lang="zh")                   # "一千九百九十四"
convert_batch([1, 2, 3], target_lang="es")             # ["uno", "dos", "tres"]
convert_detailed("2.5 million").to_dict()              # JSON-serializable result dict

# In-text extraction & normalization
extract_numbers("Send twenty-five dollars to room 304")
# [ExtractedNumber(text='twenty-five', value=25, start=5, end=16, kind='word'),
#  ExtractedNumber(text='304', value=304, start=33, end=36, kind='digit')]

replace_numbers_in_text("Send twenty-five dollars to room three hundred four", to="digits")
# "Send 25 dollars to room 304"

replace_numbers_in_text("Meet at 3 on May 21st", to="words")
# "Meet at three on May twenty-first"
```

### Class API (v0.1.0 Compatible)

```python
from word_number_converter import WordNumberConverter

converter = WordNumberConverter()
converter.number_to_words(123)             # "one hundred twenty-three"
converter.words_to_number("MCMXCIV", lang="roman")  # 1994
converter.number_to_roman(1994)            # "MCMXCIV"
converter.roman_to_number("XLII")          # 42
```

---

## 🀄 Chinese Number Systems

```python
number_to_words(1024, lang="zh", system="simplified")             # 一千零二十四
number_to_words(1024, lang="zh", system="traditional")            # 一千零二十四
number_to_words(1024, lang="zh", system="financial")              # 壹仟零贰拾肆
number_to_words(1024, lang="zh", system="financial_traditional")  # 壹仟零貳拾肆
```

All four systems round-trip cleanly via `words_to_number` / `chinese_to_number` (along with variants `〇`, `两`/`兩`, `参`/`參`, `廿`, `卅`, `兆`, `京`, `負`/`负`, `点`/`點`).

---

## 🤖 For AI Agents (MCP Server, LLM Tool Calling & CLI)

See [`llms.txt`](llms.txt) for a compact agent-ready reference.

### MCP Server (Claude Desktop, Cursor, Antigravity)

Runs over stdio using only the Python standard library:

```json
{
  "mcpServers": {
    "word-number-converter": {
      "command": "uvx",
      "args": ["word-number-converter", "--mcp"]
    }
  }
}
```

Or invoke directly:

```bash
python -m word_number_converter --mcp
```

Exposed tools:
- `convert_number` — numbers ↔ words ↔ cross-language/system conversion
- `extract_and_normalize_numbers` — structured extraction or `digits`/`words` text normalization
- `list_supported_languages` — machine-readable language, alias, and range catalog

### OpenAI / Anthropic / Gemini Tool Calling

```python
from word_number_converter import get_tool_definitions, execute_tool

# Generate schemas for your provider: "openai", "anthropic", "gemini", or "mcp"
tools = get_tool_definitions(format="openai")

# Safe dispatcher accepts dicts or JSON strings and never raises on invalid LLM inputs
result = execute_tool("convert_number", '{"value": 1994, "target_lang": "roman"}')
# {"ok": True, "input": 1994, "output": "MCMXCIV", "input_type": "number", ...}

bad = execute_tool("convert_number", {"value": 5000, "target_lang": "roman"})
# {"ok": False, "error": "Roman numeral range is 1-3999.", "error_type": "ValueError", "hint": "..."}
```

### CLI (`word-number-converter` / `wnc`)

```bash
word-number-converter -15 --lang de --json
word-number-converter "2.5 million" --json
word-number-converter "forty-two" --to roman
word-number-converter --extract --json "Bought twenty-one apples for 3.5 million"
word-number-converter --normalize digits "Send twenty-five dollars to room three hundred four"
word-number-converter --batch --json < inputs.txt
word-number-converter --tools openai
word-number-converter --capabilities
```

---

## 🧠 Design Notes

- Zero third-party runtime dependencies
- Python ≥ 3.9 with PEP 561 `py.typed` marker
- Module-level immutable lookup tables + `__slots__ = ()` + bounded `@lru_cache`
- Strict input validation (`bool` rejected with `TypeError`, non-finite floats rejected with `ValueError`, strict Roman numeral validation by default)

---

## 📄 License

[MIT License](LICENSE)

---

## 👤 Author

**Ricardo**  
📧 [ricardo.devstudio@gmail.com](mailto:ricardo.devstudio@gmail.com)

---

## 🔗 Links

- PyPI: [https://pypi.org/project/word-number-converter/](https://pypi.org/project/word-number-converter/)
- Homepage: [https://github.com/mricardo888/WordNumberConverter](https://github.com/mricardo888/WordNumberConverter)
- Issues: [https://github.com/mricardo888/WordNumberConverter/issues](https://github.com/mricardo888/WordNumberConverter/issues)