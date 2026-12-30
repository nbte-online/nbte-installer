#!/usr/bin/env python3
"""test_web_lang.py - the three languages of the web installer (English, Ukrainian, Russian).

Ukrainian is the source language of nbt_web.py; nbt_web_texts.py holds English and Russian. Checked here: no text
of the code is missing there, the %-places agree, and the page (apps/web) has every text it shows in all three.

    python3 installer/tests/test_web_lang.py -v
"""
import ast
import os
import re
import sys
import tempfile
import unittest

INST = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(INST, "web")
sys.path.insert(0, INST)
import nbt_eco  # noqa: E402
import nbt_web  # noqa: E402
import nbt_web_texts  # noqa: E402

CYRILLIC = re.compile("[Ѐ-ӿ]")
PLACES = re.compile(r"%[sdr]")
UKRAINIAN_ONLY = re.compile("[іїєґІЇЄҐ]")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def worded_calls(path, name):
    """the constant first arguments of every NAME("...") call in a source file"""
    for node in ast.walk(ast.parse(read(path))):
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == name and node.args \
                and isinstance(node.args[0], ast.Constant):
            yield node.args[0].value


def source_texts():
    """every Ukrainian text the installer can show: the T()/tr() calls and the module-level tables"""
    first = lambda item: item[0] if isinstance(item, tuple) else item      # noqa: E731
    texts = list(worded_calls(os.path.join(INST, "nbt_web.py"), "T"))
    texts += worded_calls(os.path.join(INST, "nbt_eco.py"), "tr")
    texts += worded_calls(os.path.join(INST, "nbt_themes.py"), "tr")
    texts += worded_calls(os.path.join(INST, "nbt_mytheme.py"), "tr")
    texts += list(nbt_web.ACTION_UA.values())
    texts += nbt_eco.ENV.values()
    for step in nbt_web.STEPS:
        texts += [step["title"]] + [first(t) for t in step["todo"]] + [label for _a, label in step.get("actions", [])]
    texts += [first(why) for why in nbt_web.EMULATOR_UNAVAILABLE.values()]
    for todo in nbt_web.EMULATOR_TODO.values():
        texts += [first(t) for t in todo]
    return sorted(set(texts))


class ServerTextsTest(unittest.TestCase):
    def test_every_text_of_the_code_has_english_and_russian(self):
        for lang in ("en", "ru"):
            missing = [t for t in source_texts() if CYRILLIC.search(t) and t not in nbt_web_texts.TEXTS[lang]]
            self.assertEqual(missing, [], lang)

    def test_no_translation_is_left_without_its_text_in_the_code(self):
        known = set(source_texts())
        self.assertEqual([t for t in nbt_web_texts.TEXTS["en"] if t not in known], [])

    def test_places_to_fill_in_keep_their_order(self):
        for lang in ("en", "ru"):
            for source, text in nbt_web_texts.TEXTS[lang].items():
                self.assertEqual(PLACES.findall(text), PLACES.findall(source), (lang, source))

    def test_english_has_no_cyrillic_and_russian_no_ukrainian_letters(self):
        self.assertEqual([t for t in nbt_web_texts.TEXTS["en"].values() if CYRILLIC.search(t)], [])
        self.assertEqual([t for t in nbt_web_texts.TEXTS["ru"].values() if UKRAINIAN_ONLY.search(t)], [])

    def test_no_text_is_worded_outside_a_function(self):
        # a T() call at module level would freeze the language the program started with
        tree = ast.parse(read(os.path.join(INST, "nbt_web.py")))
        inside = {id(n) for fn in ast.walk(tree) if isinstance(fn, (ast.FunctionDef, ast.Lambda)) for n in ast.walk(fn)}
        frozen = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "T"
                  and id(n) not in inside]
        self.assertEqual(frozen, [])


class WordingTest(unittest.TestCase):
    def setUp(self):
        self.saved = nbt_web.S
        self.scratch = tempfile.TemporaryDirectory()
        nbt_web.S = nbt_web.State(self.scratch.name, os.path.join(self.scratch.name, "my-themes"))

    def tearDown(self):
        nbt_web.S = self.saved
        self.scratch.cleanup()

    def test_a_text_follows_the_language_of_the_page(self):
        seen = {}
        for lang in nbt_web.LANGS:
            nbt_web.S.lang = lang
            seen[lang] = nbt_web.T("блок знайдено: %s %s", "169.254.199.119", "SSH-2.0")
        self.assertEqual(seen, {"en": "head unit found: 169.254.199.119 SSH-2.0",
                                "uk": "блок знайдено: 169.254.199.119 SSH-2.0",
                                "ru": "блок найден: 169.254.199.119 SSH-2.0"})

    def test_english_is_the_language_before_the_page_speaks(self):
        self.assertEqual(nbt_web.S.lang, "en")

    def test_an_unknown_text_is_shown_as_it_is(self):
        self.assertEqual(nbt_web.T("RCDash 1.2"), "RCDash 1.2")

    def test_steps_are_worded_per_language_with_their_values_filled_in(self):
        for lang, title, check in (("en", "Cable to the unit", '"Check": App Installer has to answer at'),
                                   ("uk", "Кабель до блоку", "«Перевірити»: App Installer має відповісти на"),
                                   ("ru", "Кабель к блоку", "«Проверить»: App Installer должен ответить на")):
            nbt_web.S.lang = lang
            steps = {step["id"]: step for step in nbt_web.steps_view()}
            self.assertEqual(steps["enet"]["title"], title)
            self.assertTrue(steps["laptop_wifi"]["todo"][2].startswith(check), steps["laptop_wifi"]["todo"][2])
            self.assertIn("%s:%d" % (nbt_web.WIFI_HOST, nbt_web.dc.PORT), steps["laptop_wifi"]["todo"][2])
        self.assertEqual(steps["base"]["actions"], [["setup", "Установить"]])

    def test_the_emulator_reasons_are_worded_too(self):
        nbt_web.aim_at_emulator(nbt_web.S)
        nbt_web.S.lang = "en"
        self.assertTrue(nbt_web.unavailable("laptop_wifi").startswith("the emulator has no Wi-Fi"))
        self.assertIn("127.0.0.1:2222", nbt_web.unavailable("enet"))
        self.assertIsNone(nbt_web.unavailable("ssh"))

    def test_the_app_table_hints_use_the_installer_language(self):
        saved, nbt_eco.tr = nbt_eco.tr, nbt_web.T
        try:
            nbt_web.S.lang = "en"
            self.assertEqual(nbt_eco._label("internet"), "internet in the head unit")
        finally:
            nbt_eco.tr = saved
        self.assertEqual(nbt_eco._label("internet"), "інтернет у блоці")


class PageTextsTest(unittest.TestCase):
    """apps/web: English is the source of the page, TEXTS in app.js maps it to Ukrainian and Russian."""

    @classmethod
    def setUpClass(cls):
        cls.script = read(os.path.join(WEB, "app.js"))
        cls.markup = read(os.path.join(WEB, "index.html"))
        cls.texts = {}
        for lang in ("uk", "ru"):
            block = re.search(r"^    %s: \{\n(.*?)^    \},$" % lang, cls.script, re.S | re.M).group(1)
            pairs = re.findall(r'^        "((?:[^"\\]|\\.)*)": "((?:[^"\\]|\\.)*)",$', block, re.M)
            cls.texts[lang] = {source.replace('\\"', '"'): text.replace('\\"', '"') for source, text in pairs}

    def used(self):
        """the texts the script words with t("...") and the texts of the markup"""
        used = {text.replace('\\"', '"') for text in re.findall(r'\bt\("((?:[^"\\]|\\.)*)"', self.script)}
        body = re.search(r"<body>(.*)<script", self.markup, re.S).group(1)
        for text in re.findall(r">([^<>]+)<", body):
            if re.search(r"[A-Za-z]", text):
                used.add(" ".join(text.split()))
        used.update(re.findall(r'(?:title|placeholder)="([^"]+)"', body))
        return used - {"NBT App Installer", "EN", "UK", "RU"}

    def test_the_page_source_has_no_cyrillic(self):
        self.assertIsNone(CYRILLIC.search(self.markup))

    def test_every_text_of_the_page_has_ukrainian_and_russian(self):
        for lang in ("uk", "ru"):
            self.assertGreater(len(self.texts[lang]), 30)
            self.assertEqual(sorted(t for t in self.used() if t not in self.texts[lang]), [], lang)

    def test_both_languages_hold_the_same_texts_with_the_same_places(self):
        self.assertEqual(sorted(self.texts["uk"]), sorted(self.texts["ru"]))
        for lang in ("uk", "ru"):
            for source, text in self.texts[lang].items():
                self.assertEqual(sorted(re.findall(r"\{\w+\}", text)), sorted(re.findall(r"\{\w+\}", source)), source)

    def test_the_page_tells_the_backend_its_language_and_shares_the_choice(self):
        self.assertIn('"X-Lang": lang', self.script)
        self.assertIn('"idrive-lang"', self.script)
        for lang in ("en", "uk", "ru"):
            self.assertIn('data-lang="%s"' % lang, self.markup)

    def test_every_text_of_the_theme_page_has_both_languages(self):
        script = read(os.path.join(WEB, "theme_editor.js"))
        word = r'"((?:[^"\\]|\\.)*)"'
        table, rest = script.split("const ROLES = [", 1)
        texts = {source: (uk, ru) for source, uk, ru in
                 re.findall(r"%s:\s*\[\s*%s,\s*%s\]" % (word, word, word), table)}
        self.assertGreater(len(texts), 60)
        used = set(re.findall(r"\bt\(" + word, rest)) | set(re.findall(r'\[\s*"(?:ok|warn|bad|)",\s*' + word, rest))
        used |= set(re.findall(r'"[a-z]+\.[a-z.]+": ' + word, rest))
        self.assertEqual(sorted(used - set(texts) - {""}), [])
        self.assertEqual([source for source in texts if '"%s"' % source not in rest], [])
        for source, (uk, ru) in texts.items():
            self.assertIsNone(CYRILLIC.search(source))
            self.assertIsNone(UKRAINIAN_ONLY.search(ru), ru)
            for text in (uk, ru):
                self.assertEqual(sorted(re.findall(r"\{\w+\}", text)), sorted(re.findall(r"\{\w+\}", source)), source)

    def test_the_theme_page_offers_every_picture_of_a_theme(self):
        script = read(os.path.join(WEB, "theme_editor.js"))
        self.assertEqual([role for role in nbt_web.theme_editor.theme_package.ROLES if '"%s"' % role not in script], [])


if __name__ == "__main__":
    unittest.main()
