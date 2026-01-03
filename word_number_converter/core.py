class WordNumberConverter:
    def __init__(self):
        self._init_english()
        self._init_chinese()
        self._init_spanish()
        self._init_french()
        self._init_german()
        self._init_swahili()
        self._init_japanese()
        self._init_arabic()
        self._init_roman()

    def _init_english(self):
        self.en_units = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
                         "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen",
                         "eighteen", "nineteen"]
        self.en_tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
        self.en_scales = {10 ** 15: "quadrillion", 10 ** 12: "trillion", 10 ** 9: "billion", 10 ** 6: "million",
                          10 ** 3: "thousand", 1: ""}

        self.en_word_map = {w: i for i, w in enumerate(self.en_units)}
        self.en_word_map.update({w: i * 10 for i, w in enumerate(self.en_tens) if w})
        self.en_word_map.update({"hundred": 100, "thousand": 1000, "million": 10 ** 6, "billion": 10 ** 9})

    def _init_chinese(self):
        self.cn_systems = {
            'simplified': {
                'nums': {0: '零', 1: '一', 2: '二', 3: '三', 4: '四', 5: '五', 6: '六', 7: '七', 8: '八', 9: '九'},
                'units': ['', '十', '百', '千'], 'groups': ['', '万', '亿', '兆']},
            'traditional': {
                'nums': {0: '零', 1: '一', 2: '二', 3: '三', 4: '四', 5: '五', 6: '六', 7: '七', 8: '八', 9: '九'},
                'units': ['', '十', '百', '千'], 'groups': ['', '萬', '億', '兆']},
            'financial': {
                'nums': {0: '零', 1: '壹', 2: '貳', 3: '叁', 4: '肆', 5: '伍', 6: '陸', 7: '柒', 8: '捌', 9: '玖'},
                'units': ['', '拾', '佰', '仟'], 'groups': ['', '萬', '億', '兆']}
        }
        self.cn_val_map = {}
        for sys in self.cn_systems.values():
            for n, c in sys['nums'].items(): self.cn_val_map[c] = n
            u = sys['units'];
            g = sys['groups']
            if len(u) > 1: self.cn_val_map[u[1]] = 10; self.cn_val_map[u[2]] = 100; self.cn_val_map[u[3]] = 1000
            if len(g) > 1: self.cn_val_map[g[1]] = 10000; self.cn_val_map[g[2]] = 100000000
        self.cn_val_map.update({'〇': 0, '两': 2, '兩': 2, '參': 3})

    def _init_spanish(self):
        self.es_units = ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve",
                         "diez", "once", "doce", "trece", "catorce", "quince", "dieciséis", "diecisiete", "dieciocho",
                         "diecinueve",
                         "veinte", "veintiuno", "veintidós", "veintitrés", "veinticuatro", "veinticinco", "veintiséis",
                         "veintisiete", "veintiocho", "veintinueve"]
        self.es_tens = ["", "", "veinte", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta",
                        "noventa"]

    def _init_french(self):
        self.fr_units = ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf",
                         "dix", "onze", "douze", "treize", "quatorze", "quinze", "seize", "dix-sept", "dix-huit",
                         "dix-neuf"]
        self.fr_tens = ["", "", "vingt", "trente", "quarante", "cinquante", "soixante", "soixante-dix", "quatre-vingts",
                        "quatre-vingt-dix"]

    def _init_german(self):
        self.de_units = ["null", "eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun",
                         "zehn", "elf", "zwölf", "dreizehn", "vierzehn", "fünfzehn", "sechzehn", "siebzehn", "achtzehn",
                         "neunzehn"]
        self.de_tens = ["", "", "zwanzig", "dreißig", "vierzig", "fünfzig", "sechzig", "siebzig", "achtzig", "neunzig"]

    def _init_swahili(self):
        self.sw_units = ["sifuri", "moja", "mbili", "tatu", "nne", "tano", "sita", "saba", "nane", "tisa"]

    def _init_japanese(self):
        self.ja_nums = {0: "rei", 1: "ichi", 2: "ni", 3: "san", 4: "yon", 5: "go", 6: "roku", 7: "nana", 8: "hachi",
                        9: "kyu", 10: "ju"}

    def _init_arabic(self):
        self.ar_units = ["صفر", "واحد", "اثنان", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة"]
        self.ar_tens = ["", "عشرة", "عشرون", "ثلاثون", "أربعون", "خمسون", "ستون", "سبعون", "ثمانون", "تسعون"]
        # Teens 11-19
        self.ar_teens = {
            11: "أحد عشر", 12: "اثنا عشر", 13: "ثلاثة عشر", 14: "أربعة عشر",
            15: "خمسة عشر", 16: "ستة عشر", 17: "سبعة عشر", 18: "ثمانية عشر", 19: "تسعة عشر"
        }
        # Hundreds 100-900
        self.ar_hundreds = ["", "مائة", "مائتان", "ثلاثمائة", "أربعمائة", "خمسمائة", "ستمائة", "سبعمائة", "ثمانمائة",
                            "تسعمائة"]

    def _init_roman(self):
        self.roman_map = [(1000, 'M'), (900, 'CM'), (500, 'D'), (400, 'CD'), (100, 'C'), (90, 'XC'), (50, 'L'),
                          (40, 'XL'), (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')]
        self.roman_char_map = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100, 'D': 500, 'M': 1000}

    # =========================================================================
    # PUBLIC API
    # =========================================================================

    def number_to_words(self, n: int, lang: str = 'en', **kwargs) -> str:
        """
        Converts integer to words.
        Supported: 'en', 'es', 'fr', 'de', 'sw', 'ja', 'ar', 'zh'
        """
        if n < 0:
            prefix_map = {
                'en': "minus ", 'es': "menos ", 'fr': "moins ", 'de': "minus ",
                'sw': "hasi ", 'ja': "mainasu ", 'zh': "负", 'ar': "سالب "
            }
            prefix = prefix_map.get(lang, "minus ")
            return prefix + self.number_to_words(abs(n), lang, **kwargs)

        if lang == 'en':
            return self._en_convert(n)
        elif lang == 'zh':
            return self.number_to_chinese(n, kwargs.get('system', 'simplified'))
        elif lang == 'es':
            return self._es_convert(n)
        elif lang == 'fr':
            return self._fr_convert(n)
        elif lang == 'de':
            return self._de_convert(n)
        elif lang == 'sw':
            return self._sw_convert(n)
        elif lang == 'ja':
            return self._ja_convert(n)
        elif lang == 'ar':
            return self._ar_convert(n)
        else:
            raise ValueError(f"Unsupported language: {lang}")

    def words_to_number(self, text: str, lang: str = 'en') -> int:
        if lang == 'en':
            return self._en_parse(text)
        elif lang == 'zh':
            return self.chinese_to_number(text)
        elif lang == 'roman':
            return self.roman_to_number(text)
        else:
            raise NotImplementedError(f"Reverse conversion not yet implemented for {lang}")

    # =========================================================================
    # LANGUAGE IMPLEMENTATIONS
    # =========================================================================

    def _en_convert(self, n):
        if n == 0: return "zero"
        parts = []
        for scale, name in self.en_scales.items():
            if n >= scale:
                count = n // scale
                n %= scale
                if count > 0:
                    chunk = []
                    if count >= 100:
                        chunk.append(self.en_units[count // 100] + " hundred")
                        count %= 100
                    if count > 0:
                        if count < 20:
                            chunk.append(self.en_units[count])
                        else:
                            t, u = divmod(count, 10)
                            chunk.append(self.en_tens[t] + ("-" + self.en_units[u] if u else ""))
                    parts.append(" ".join(chunk) + (" " + name if name else ""))
        return " ".join(parts).strip()

    def _en_parse(self, text):
        text = text.lower().replace('-', ' ').replace(',', '')
        words = text.split()
        total = 0;
        current = 0
        neg = words[0] in ["minus", "negative"]
        if neg: words = words[1:]
        for w in words:
            if w == "and": continue
            val = self.en_word_map.get(w)
            if val is None: raise ValueError(f"Unknown word: {w}")
            if val == 100:
                current *= val
            elif val >= 1000:
                total += current * val; current = 0
            else:
                current += val
        return -1 * (total + current) if neg else total + current

    def _es_convert(self, n):
        if n == 0: return "cero"
        if n < 30: return self.es_units[n]
        if n < 100:
            t, u = divmod(n, 10)
            return self.es_tens[t] + (" y " + self.es_units[u] if u else "")
        if n == 100: return "cien"
        if n < 200: return "ciento " + self._es_convert(n % 100)
        if n < 1000:
            h, rem = divmod(n, 100)
            base = "quinientos" if h == 5 else (
                "setecientos" if h == 7 else ("novecientos" if h == 9 else self.es_units[h] + "cientos"))
            return base + (" " + self._es_convert(rem) if rem else "")
        if n == 1000: return "mil"
        if n < 2000: return "mil " + self._es_convert(n % 1000)
        if n < 1000000:
            k, rem = divmod(n, 1000)
            k_str = "mil" if k == 1 else self._es_convert(k) + " mil"
            return k_str + (" " + self._es_convert(rem) if rem else "")
        return str(n)

    def _fr_convert(self, n):
        if n == 0: return "zéro"
        if n < 20: return self.fr_units[n]
        if n < 70:
            t, u = divmod(n, 10)
            sep = "-" if u else ""
            if u == 1: sep = " et "
            return self.fr_tens[t] + sep + (self.fr_units[u] if u else "")
        if n < 80:
            sep = " et " if n == 71 else "-"
            return "soixante" + sep + self.fr_units[n - 60]
        if n < 100:
            base = "quatre-vingts" if n == 80 else "quatre-vingt"
            rem = n - 80
            return base + ("-" + self.fr_units[rem] if rem else "")
        if n == 100: return "cent"
        if n < 1000:
            h, rem = divmod(n, 100)
            base = "cent" if h == 1 else self.fr_units[h] + " cents"
            if rem > 0:
                base = "cent" if h == 1 else self.fr_units[h] + " cent"
                return base + " " + self._fr_convert(rem)
            return base
        return str(n)

    def _de_convert(self, n):
        if n == 0: return "null"
        if n < 20: return self.de_units[n]
        if n < 100:
            t, u = divmod(n, 10)
            if u == 0: return self.de_tens[t]
            # Fix: use "ein" instead of "eins" for 21, 31, etc.
            unit_str = "ein" if u == 1 else self.de_units[u]
            return unit_str + "und" + self.de_tens[t]
        if n < 1000:
            h, rem = divmod(n, 100)
            # Fix: use "ein" for 100 (einhundert) instead of "eins"
            hundred_prefix = "ein" if h == 1 else self.de_units[h]
            return hundred_prefix + "hundert" + (self._de_convert(rem) if rem else "")
        return str(n)

    def _sw_convert(self, n):
        if n == 0: return "sifuri"
        if n < 10: return self.sw_units[n]
        if n < 20: return "kumi" + (" na " + self.sw_units[n % 10] if n % 10 else "")
        if n < 100:
            t, u = divmod(n, 10)
            tens_map = {2: "ishirini", 3: "thelathini", 4: "arobaini", 5: "hamsini", 6: "sitini", 7: "sabini",
                        8: "themanini", 9: "tisini"}
            base = tens_map.get(t, "")
            return base + (" na " + self.sw_units[u] if u else "")
        if n < 1000:
            h, rem = divmod(n, 100)
            return "mia " + self.sw_units[h] + (" " + self._sw_convert(rem) if rem else "")
        return str(n)

    def _ja_convert(self, n):
        if n <= 10: return self.ja_nums[n]
        if n < 20: return "ju " + (self.ja_nums[n % 10] if n % 10 else "")
        if n < 100:
            t, u = divmod(n, 10)
            return self.ja_nums[t] + " ju " + (self.ja_nums[u] if u else "")
        if n < 1000:
            h, rem = divmod(n, 100)
            base = "hyaku" if h == 1 else self.ja_nums[h] + " hyaku"
            return base + (" " + self._ja_convert(rem) if rem else "")
        return str(n)

    def _ar_convert(self, n):
        if n == 0: return self.ar_units[0]
        if n < 10: return self.ar_units[n]
        if n < 20:
            return self.ar_tens[1] if n == 10 else self.ar_teens[n]
        if n < 100:
            t, u = divmod(n, 10)
            if u == 0: return self.ar_tens[t]
            return self.ar_units[u] + " و" + self.ar_tens[t]
        if n < 1000:
            h, rem = divmod(n, 100)
            base = self.ar_hundreds[h]
            return base + (" و" + self._ar_convert(rem) if rem else "")
        if n < 1000000:
            k, rem = divmod(n, 1000)
            if k == 1:
                k_str = "ألف"
            elif k == 2:
                k_str = "ألفان"
            elif 3 <= k <= 10:
                k_str = self.ar_units[k] + " آلاف"
            else:
                k_str = self._ar_convert(k) + " ألف"
            return k_str + (" و" + self._ar_convert(rem) if rem else "")
        return str(n)

    def number_to_chinese(self, n, system='simplified'):
        if system not in self.cn_systems: raise ValueError("Invalid system")
        cfg = self.cn_systems[system];
        nums = cfg['nums'];
        units = cfg['units'];
        groups = cfg['groups']
        if n == 0: return nums[0]
        res = [];
        g_idx = 0
        while n > 0:
            chunk = n % 10000;
            n //= 10000
            if chunk > 0:
                s = []
                zero = False
                temp_chunk = chunk
                for i, u in enumerate(units):
                    d = temp_chunk % 10;
                    temp_chunk //= 10
                    if d > 0:
                        if zero: s.append(nums[0]); zero = False
                        s.append(u);
                        s.append(nums[d])
                    elif s:
                        zero = True
                c_str = "".join(reversed(s))
                if n > 0 and chunk < 1000: c_str = nums[0] + c_str
                res.insert(0, c_str + groups[g_idx])
            elif n > 0 and res and not res[0].startswith(nums[0]):
                res.insert(0, nums[0])
            g_idx += 1
        return "".join(res).strip(nums[0])

    def chinese_to_number(self, text):
        if not text: return 0
        if text.startswith("负"): return -1 * self.chinese_to_number(text[1:])
        total = 0;
        g_val = 0;
        c_val = 0;
        tmp = 0
        for char in text:
            v = self.cn_val_map.get(char)
            if v is None: raise ValueError(f"Unknown: {char}")
            if v >= 10000:
                g_val += (c_val + tmp); total += g_val * v; g_val = 0; c_val = 0; tmp = 0
            elif v >= 10:
                if tmp == 0: tmp = 1
                c_val += tmp * v;
                tmp = 0
            else:
                tmp = v
        return total + g_val + c_val + tmp

    def number_to_roman(self, n):
        if not (0 < n < 4000): raise ValueError("Roman range: 1-3999")
        res = []
        for v, s in self.roman_map:
            while n >= v: res.append(s); n -= v
        return "".join(res)

    def roman_to_number(self, s):
        s = s.upper();
        tot = 0;
        prev = 0
        for c in reversed(s):
            v = self.roman_char_map.get(c)
            if not v: raise ValueError(f"Invalid char: {c}")
            if v < prev:
                tot -= v
            else:
                tot += v
            prev = v
        return tot