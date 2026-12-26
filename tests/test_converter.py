"""Comprehensive test suite for word-number-converter v0.2.0 (stdlib unittest)."""

from __future__ import annotations

from decimal import Decimal
import io
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from word_number_converter import (
    WordNumberConverter,
    chinese_to_number,
    convert,
    convert_batch,
    convert_detailed,
    detect_language,
    execute_tool,
    extract_numbers,
    get_capabilities,
    get_tool_definitions,
    number_to_chinese,
    number_to_roman,
    number_to_words,
    replace_numbers_in_text,
    roman_to_number,
    supported_languages,
    words_to_number,
)
from word_number_converter import cli
from word_number_converter.mcp_server import run_mcp_server


ROUND_TRIP_NUMBERS: list[int] = (
    list(range(0, 106))
    + [
        100, 101, 110, 115, 120, 199, 200, 201, 300, 500, 600, 789, 800, 999,
        1000, 1001, 1024, 1200, 2000, 2024, 2500, 10_000, 15_000, 21_000, 31_000,
        50_005, 55_000, 80_000, 100_000, 101_000, 200_000, 200_005, 200_500, 205_000,
        999_999, 1_000_000, 1_000_500, 2_000_001, 10_000_000, 21_000_000, 100_000_500,
        10**9, 10**9 + 500, 2 * 10**9, 10**10, 10**12, 10**15,
        -1, -15, -1_000_000,
    ]
)


class TestBackwardsCompatibility(unittest.TestCase):
    def setUp(self) -> None:
        self.c = WordNumberConverter()

    def test_v010_readme_examples(self) -> None:
        self.assertEqual(self.c.number_to_words(123), "one hundred twenty-three")
        self.assertEqual(self.c.number_to_words(456, lang="es"), "cuatrocientos cincuenta y seis")
        self.assertEqual(self.c.number_to_words(789, lang="fr"), "sept cent quatre-vingt-neuf")
        self.assertEqual(self.c.number_to_words(2024, lang="zh", system="simplified"), "二千零二十四")
        self.assertEqual(self.c.number_to_words(-15, lang="de"), "minus fünfzehn")
        self.assertEqual(self.c.words_to_number("one hundred twenty three"), 123)
        self.assertEqual(self.c.words_to_number("一百二十三", lang="zh"), 123)
        self.assertEqual(self.c.words_to_number("MCMXCIV", lang="roman"), 1994)
        self.assertEqual(self.c.number_to_roman(1994), "MCMXCIV")
        self.assertEqual(self.c.roman_to_number("XLII"), 42)
        self.assertEqual(self.c.number_to_words(1024, lang="zh", system="simplified"), "一千零二十四")
        self.assertEqual(self.c.number_to_words(1024, lang="zh", system="traditional"), "一千零二十四")
        self.assertEqual(self.c.number_to_words(1024, lang="zh", system="financial"), "壹仟零贰拾肆")
        self.assertEqual(
            self.c.number_to_words(1024, lang="zh", system="financial_traditional"),
            "壹仟零貳拾肆",
        )

    def test_legacy_class_attributes_present(self) -> None:
        for attr in (
            "en_units", "en_tens", "en_scales", "en_word_map",
            "cn_systems", "cn_val_map", "es_units", "es_tens",
            "fr_units", "fr_tens", "de_units", "de_tens",
            "sw_units", "ja_nums", "ar_units", "ar_tens",
            "ar_teens", "ar_hundreds", "roman_map", "roman_char_map",
        ):
            self.assertTrue(hasattr(self.c, attr), f"Missing legacy attribute {attr}")

    def test_japanese_trailing_space_fixed(self) -> None:
        self.assertEqual(number_to_words(20, lang="ja"), "ni ju")
        self.assertEqual(number_to_words(12, lang="zh"), "十二")
        self.assertEqual(number_to_words(12, lang="zh", system="financial"), "壹拾贰")
        self.assertEqual(number_to_words(10, lang="ja", system="kanji"), "十")
        self.assertEqual(number_to_words(2024, lang="ja", system="kanji"), "二千二十四")


class TestBidirectionalRoundTrips(unittest.TestCase):
    def test_en_round_trip(self) -> None:
        for n in ROUND_TRIP_NUMBERS + [10**18, 10**21 - 1]:
            w = number_to_words(n, lang="en")
            self.assertEqual(words_to_number(w, lang="en"), n, f"en failed for {n}: {w!r}")

    def test_zh_all_systems_round_trip(self) -> None:
        for sys_name in ("simplified", "traditional", "financial", "financial_traditional"):
            for n in ROUND_TRIP_NUMBERS + [10**16, -(10**12 + 345)]:
                w = number_to_words(n, lang="zh", system=sys_name)
                self.assertEqual(
                    words_to_number(w, lang="zh"),
                    n,
                    f"zh/{sys_name} failed for {n}: {w!r}",
                )

    def test_es_round_trip(self) -> None:
        for n in ROUND_TRIP_NUMBERS:
            w = number_to_words(n, lang="es")
            self.assertEqual(words_to_number(w, lang="es"), n, f"es failed for {n}: {w!r}")

    def test_es_rules_and_variants(self) -> None:
        self.assertEqual(number_to_words(21_000, lang="es"), "veintiún mil")
        self.assertEqual(number_to_words(31_000, lang="es"), "treinta y un mil")
        self.assertEqual(number_to_words(101_000, lang="es"), "ciento un mil")
        self.assertEqual(words_to_number("veintidos", lang="es"), 22)
        self.assertEqual(words_to_number("doscientas una", lang="es"), 201)
        self.assertEqual(words_to_number("un billon", lang="es"), 10**12)

    def test_fr_round_trip(self) -> None:
        for n in ROUND_TRIP_NUMBERS:
            w = number_to_words(n, lang="fr")
            self.assertEqual(words_to_number(w, lang="fr"), n, f"fr failed for {n}: {w!r}")

    def test_fr_agreement_and_variants(self) -> None:
        self.assertEqual(number_to_words(80, lang="fr"), "quatre-vingts")
        self.assertEqual(number_to_words(81, lang="fr"), "quatre-vingt-un")
        self.assertEqual(number_to_words(80_000, lang="fr"), "quatre-vingt mille")
        self.assertEqual(number_to_words(200_000, lang="fr"), "deux cent mille")
        self.assertEqual(number_to_words(200_000_000, lang="fr"), "deux cents millions")
        self.assertEqual(words_to_number("quatre vingts", lang="fr"), 80)
        self.assertEqual(words_to_number("septante-deux", lang="fr"), 72)
        self.assertEqual(words_to_number("nonante et un", lang="fr"), 91)

    def test_de_round_trip(self) -> None:
        for n in ROUND_TRIP_NUMBERS:
            w = number_to_words(n, lang="de")
            self.assertEqual(words_to_number(w, lang="de"), n, f"de failed for {n}: {w!r}")

    def test_de_rules_and_variants(self) -> None:
        self.assertEqual(number_to_words(100, lang="de"), "einhundert")
        self.assertEqual(number_to_words(21, lang="de"), "einundzwanzig")
        self.assertEqual(number_to_words(1000, lang="de"), "eintausend")
        self.assertEqual(number_to_words(2024, lang="de"), "zweitausendvierundzwanzig")
        self.assertEqual(number_to_words(101_000, lang="de"), "einhunderteintausend")
        self.assertEqual(words_to_number("EINUNDZWANZIG", lang="de"), 21)
        self.assertEqual(words_to_number("dreissig", lang="de"), 30)

    def test_sw_round_trip(self) -> None:
        for n in ROUND_TRIP_NUMBERS:
            w = number_to_words(n, lang="sw")
            self.assertEqual(words_to_number(w, lang="sw"), n, f"sw failed for {n}: {w!r}")

    def test_sw_disambiguation(self) -> None:
        self.assertEqual(number_to_words(55_000, lang="sw"), "elfu hamsini na tano")
        self.assertEqual(number_to_words(50_005, lang="sw"), "elfu hamsini, tano")
        self.assertEqual(number_to_words(1_005, lang="sw"), "elfu moja, tano")
        self.assertEqual(number_to_words(2_500, lang="sw"), "elfu mbili mia tano")
        self.assertEqual(number_to_words(200_000, lang="sw"), "laki mbili")
        self.assertEqual(number_to_words(205_000, lang="sw"), "laki mbili elfu tano")

    def test_ja_round_trip(self) -> None:
        for n in ROUND_TRIP_NUMBERS:
            w_r = number_to_words(n, lang="ja", system="romaji")
            self.assertEqual(words_to_number(w_r, lang="ja"), n, f"ja/romaji failed for {n}: {w_r!r}")
            w_k = number_to_words(n, lang="ja", system="kanji")
            self.assertEqual(words_to_number(w_k, lang="ja"), n, f"ja/kanji failed for {n}: {w_k!r}")

    def test_ja_euphonic_aliases(self) -> None:
        self.assertEqual(words_to_number("sanbyaku", lang="ja"), 300)
        self.assertEqual(words_to_number("roppyaku", lang="ja"), 600)
        self.assertEqual(words_to_number("happyaku", lang="ja"), 800)
        self.assertEqual(words_to_number("sanzen", lang="ja"), 3000)
        self.assertEqual(words_to_number("hassen", lang="ja"), 8000)
        self.assertEqual(words_to_number("issen", lang="ja"), 1000)

    def test_ar_round_trip(self) -> None:
        for n in ROUND_TRIP_NUMBERS:
            w = number_to_words(n, lang="ar")
            self.assertEqual(words_to_number(w, lang="ar"), n, f"ar failed for {n}: {w!r}")

    def test_ar_normalization_variants(self) -> None:
        self.assertEqual(words_to_number("واحد وعشرون", lang="ar"), 21)
        self.assertEqual(words_to_number("الفان", lang="ar"), 2000)
        self.assertEqual(words_to_number("ثلاثة آلاف", lang="ar"), 3000)
        self.assertEqual(words_to_number("مليونان", lang="ar"), 2_000_000)

    def test_roman_exhaustive_round_trip(self) -> None:
        for n in range(1, 4000):
            r = number_to_words(n, lang="roman")
            self.assertEqual(r, number_to_roman(n))
            self.assertEqual(words_to_number(r, lang="roman"), n, f"roman failed for {n}: {r!r}")
            self.assertEqual(roman_to_number(r), n)


class TestDecimalsOrdinalsHybridAndValidation(unittest.TestCase):
    def test_decimals_and_scientific_notation(self) -> None:
        self.assertEqual(number_to_words(3.14), "three point one four")
        self.assertEqual(words_to_number("three point one four"), 3.14)
        self.assertEqual(number_to_words(-0.5), "minus zero point five")
        self.assertEqual(words_to_number("minus zero point five"), -0.5)
        self.assertEqual(number_to_words(1e-5), "zero point zero zero zero zero one")
        self.assertAlmostEqual(words_to_number("zero point zero zero zero zero one"), 1e-5)
        self.assertEqual(number_to_words(Decimal("12.34")), "twelve point three four")
        self.assertEqual(words_to_number("三点一四", lang="zh"), 3.14)
        self.assertEqual(number_to_words(3.14, lang="fr"), "trois virgule un quatre")
        self.assertEqual(words_to_number("trois virgule un quatre", lang="fr"), 3.14)
        self.assertEqual(number_to_words(3.14, lang="de"), "drei komma eins vier")
        self.assertEqual(words_to_number("drei komma eins vier", lang="de"), 3.14)
        self.assertEqual(number_to_words(3.14, lang="es"), "tres punto uno cuatro")
        self.assertEqual(words_to_number("tres punto uno cuatro", lang="es"), 3.14)
        self.assertEqual(number_to_words(3.14, lang="sw"), "tatu nukta moja nne")
        self.assertEqual(words_to_number("tatu nukta moja nne", lang="sw"), 3.14)
        self.assertEqual(number_to_words(3.14, lang="ja"), "san ten ichi yon")
        self.assertEqual(words_to_number("san ten ichi yon", lang="ja"), 3.14)
        self.assertEqual(number_to_words(3.14, lang="ar"), "ثلاثة فاصلة واحد أربعة")
        self.assertEqual(words_to_number("ثلاثة فاصلة واحد أربعة", lang="ar"), 3.14)

    def test_ordinals(self) -> None:
        cases = {
            0: "zeroth",
            1: "first",
            2: "second",
            3: "third",
            5: "fifth",
            8: "eighth",
            9: "ninth",
            12: "twelfth",
            20: "twentieth",
            21: "twenty-first",
            30: "thirtieth",
            100: "one hundredth",
            123: "one hundred twenty-third",
        }
        for n, expected in cases.items():
            w = number_to_words(n, lang="en", ordinal=True)
            self.assertEqual(w, expected)
            self.assertEqual(words_to_number(w, lang="en"), n)
        for n in range(0, 101):
            self.assertEqual(words_to_number(number_to_words(n, ordinal=True), lang="en"), n)
        self.assertEqual(words_to_number("1st"), 1)
        self.assertEqual(words_to_number("22nd"), 22)
        self.assertEqual(words_to_number("103rd"), 103)

    def test_hybrid_and_chinese_variants(self) -> None:
        self.assertEqual(words_to_number("2.5 million"), 2_500_000)
        self.assertEqual(words_to_number("-1.25 billion"), -1_250_000_000)
        self.assertEqual(words_to_number("3.5万", lang="zh"), 35_000)
        self.assertEqual(words_to_number("2.5亿", lang="zh"), 250_000_000)
        self.assertEqual(chinese_to_number("负廿三"), -23)
        self.assertEqual(chinese_to_number("一万亿"), 10**12)
        self.assertEqual(chinese_to_number("負兩佰"), -200)
        self.assertEqual(number_to_chinese(1024, "financial"), "壹仟零贰拾肆")
        self.assertEqual(words_to_number("a hundred"), 100)
        self.assertEqual(words_to_number("a thousand"), 1000)

    def test_validation_and_errors(self) -> None:
        with self.assertRaises(TypeError):
            number_to_words(True)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            number_to_words(False)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            number_to_words(float("nan"))
        with self.assertRaises(ValueError):
            number_to_words(float("inf"))
        with self.assertRaises(ValueError):
            number_to_words(0, lang="roman")
        with self.assertRaises(ValueError):
            number_to_words(-5, lang="roman")
        with self.assertRaises(ValueError):
            number_to_words(3.5, lang="roman")
        with self.assertRaises(ValueError):
            words_to_number("", lang="en")
        with self.assertRaises(ValueError):
            words_to_number("", lang="zh")
        with self.assertRaises(ValueError):
            roman_to_number("")
        with self.assertRaises(ValueError):
            roman_to_number("IIII", strict=True)
        self.assertEqual(roman_to_number("IIII", strict=False), 4)
        with self.assertRaises(ValueError):
            roman_to_number("IC", strict=True)
        with self.assertRaises(ValueError) as ctx:
            number_to_words(1, lang="englsh")
        self.assertIn("english", str(ctx.exception).lower())

    def test_aliases_auto_detection_and_cross_language(self) -> None:
        self.assertEqual(number_to_words(10000, lang="zh-TW"), "一萬")
        self.assertEqual(number_to_words(42, lang="en-US"), "forty-two")
        self.assertEqual(detect_language("one hundred"), "en")
        self.assertEqual(detect_language("一百二十三"), "zh")
        self.assertEqual(detect_language("MCMXCIV"), "roman")
        self.assertEqual(detect_language("cuatrocientos"), "es")
        self.assertEqual(detect_language("quatre-vingts"), "fr")
        self.assertEqual(detect_language("einhundert"), "de")
        self.assertEqual(detect_language("mia moja"), "sw")
        self.assertEqual(detect_language("hyaku"), "ja")
        self.assertEqual(detect_language("مائة"), "ar")
        self.assertEqual(words_to_number("一百二十三"), 123)
        self.assertEqual(words_to_number("MCMXCIV"), 1994)
        self.assertEqual(convert(123), "one hundred twenty-three")
        self.assertEqual(convert("123", to="words", lang="es"), "ciento veintitrés")
        self.assertEqual(convert("one hundred twenty-three"), 123)
        self.assertEqual(convert("forty-two", target_lang="roman"), "XLII")
        self.assertEqual(convert("MCMXCIV", target_lang="zh"), "一千九百九十四")
        self.assertEqual(convert_batch([1, 2, 3], target_lang="es"), ["uno", "dos", "tres"])
        detail = convert_detailed("forty-two", target_lang="roman").to_dict()
        self.assertEqual(detail["output"], "XLII")
        self.assertEqual(detail["detected_lang"], "en")
        self.assertEqual(detail["target_lang"], "roman")
        self.assertEqual(len(supported_languages()), 9)
        self.assertIn("en", get_capabilities()["languages"])


class TestTextExtractionAndNormalization(unittest.TestCase):
    def test_extract_numbers_en(self) -> None:
        matches = extract_numbers("I bought two and left, saw a cat, paid 2.5 million on the 21st.")
        self.assertEqual(
            [(m.text, m.value, m.kind) for m in matches],
            [("two", 2, "word"), ("2.5 million", 2_500_000, "hybrid"), ("21st", 21, "ordinal")],
        )
        self.assertEqual(extract_numbers("I saw a cat"), [])

    def test_replace_numbers_in_text_en(self) -> None:
        self.assertEqual(
            replace_numbers_in_text(
                "Send twenty-five dollars to room three hundred four",
                to="digits",
            ),
            "Send 25 dollars to room 304",
        )
        self.assertEqual(
            replace_numbers_in_text("I bought two and left", to="digits"),
            "I bought 2 and left",
        )
        self.assertEqual(
            replace_numbers_in_text("Meet at 3 on May 21st", to="words"),
            "Meet at three on May twenty-first",
        )
        self.assertEqual(
            replace_numbers_in_text("Finish twenty-first in line", to="digits"),
            "Finish 21st in line",
        )

    def test_extract_and_normalize_zh(self) -> None:
        matches = extract_numbers("买了二十三个苹果，花了3.5万。", lang="zh")
        self.assertEqual([m.value for m in matches], [23, 35_000])
        self.assertEqual(
            replace_numbers_in_text("编号1024", to="words", lang="zh"),
            "编号一千零二十四",
        )


class TestAgentToolsCLIAndMCP(unittest.TestCase):
    def test_tool_definitions_formats(self) -> None:
        oa = get_tool_definitions("openai")
        an = get_tool_definitions("anthropic")
        gm = get_tool_definitions("gemini")
        mc = get_tool_definitions("mcp")
        self.assertEqual(len(oa), 3)
        self.assertIn("function", oa[0])
        self.assertIn("input_schema", an[0])
        self.assertIn("parameters", gm[0])
        self.assertIn("inputSchema", mc[0])
        with self.assertRaises(ValueError):
            get_tool_definitions("unknown")

    def test_execute_tool(self) -> None:
        ok_res = execute_tool("convert_number", '{"value": 1994, "target_lang": "roman"}')
        self.assertTrue(ok_res["ok"])
        self.assertEqual(ok_res["output"], "MCMXCIV")

        ext_res = execute_tool(
            "extract_and_normalize_numbers",
            {"text": "Room three hundred four", "mode": "digits"},
        )
        self.assertTrue(ext_res["ok"])
        self.assertEqual(ext_res["output"], "Room 304")

        list_res = execute_tool("list_supported_languages")
        self.assertTrue(list_res["ok"])
        self.assertIn("roman", list_res["languages"])

        err_res = execute_tool("convert_number", {"value": 5000, "target_lang": "roman"})
        self.assertFalse(err_res["ok"])
        self.assertIn("hint", err_res)

        bad_json = execute_tool("convert_number", "{not valid json")
        self.assertFalse(bad_json["ok"])
        self.assertEqual(bad_json["error_type"], "JSONDecodeError")

    def test_cli_in_process_and_subprocess(self) -> None:
        buf = io.StringIO()
        with patch("sys.stdout", buf):
            rc = cli.main(["-15", "--lang", "de", "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["output"], "minus fünfzehn")

        buf2 = io.StringIO()
        with patch("sys.stdout", buf2):
            rc2 = cli.main(["--tools", "anthropic"])
        self.assertEqual(rc2, 0)
        self.assertIn("input_schema", json.loads(buf2.getvalue())[0])

        proc = subprocess.run(
            [sys.executable, "-m", "word_number_converter", "--normalize", "digits", "Send twenty-five dollars to room three hundred four"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(proc.stdout.strip(), "Send 25 dollars to room 304")

        err_proc = subprocess.run(
            [sys.executable, "-m", "word_number_converter", "5000", "--to", "roman", "--json"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(err_proc.returncode, 1)
        self.assertFalse(json.loads(err_proc.stdout)["ok"])

    def test_mcp_server_in_process_and_subprocess(self) -> None:
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "convert_number", "arguments": {"value": 1994, "target_lang": "roman"}}},
            {"jsonrpc": "2.0", "id": 5, "method": "does/not_exist"},
        ]
        stdin_data = "\n".join(json.dumps(r) for r in requests) + "\n{bad json\n"
        out = io.StringIO()
        run_mcp_server(io.StringIO(stdin_data), out)
        lines = [json.loads(line) for line in out.getvalue().strip().splitlines()]
        self.assertEqual(len(lines), 6)  # notification emits no response
        self.assertEqual(lines[0]["result"]["protocolVersion"], "2024-11-05")
        self.assertEqual(lines[1]["result"], {})
        self.assertEqual(len(lines[2]["result"]["tools"]), 3)
        call_payload = json.loads(lines[3]["result"]["content"][0]["text"])
        self.assertTrue(call_payload["ok"])
        self.assertEqual(call_payload["output"], "MCMXCIV")
        self.assertEqual(lines[4]["error"]["code"], -32601)
        self.assertEqual(lines[5]["error"]["code"], -32700)

        proc = subprocess.run(
            [sys.executable, "-m", "word_number_converter", "--mcp"],
            input=stdin_data,
            capture_output=True,
            text=True,
            check=True,
        )
        sub_lines = [json.loads(line) for line in proc.stdout.strip().splitlines()]
        self.assertEqual(len(sub_lines), 6)


if __name__ == "__main__":
    unittest.main()
