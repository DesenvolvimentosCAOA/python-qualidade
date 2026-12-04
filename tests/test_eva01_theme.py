"""Tema EVA-01: tokens oklch, escopo das regras e registro no layout/theme.js."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / 'static/css/themes/eva01.css').read_text(encoding='utf-8')
BASE = (ROOT / 'templates/base.html').read_text(encoding='utf-8')
THEME_JS = (ROOT / 'static/js/theme.js').read_text(encoding='utf-8')
TOKENS = ('b1', 'b2', 'b3', 'bc', 'p', 'pc', 's', 'sc', 'a', 'ac', 'n', 'nc',
          'in', 'inc', 'su', 'suc', 'wa', 'wac', 'er', 'erc')


class Eva01ThemeTests(unittest.TestCase):
    def test_daisyui_tokens_use_oklch_channels(self):
        start = CSS.index('html[data-theme="eva01"]{')
        block = CSS[start:CSS.index('}', start)]
        for token in TOKENS:
            match = re.search(rf'--{token}:([^;]+);', block)
            self.assertIsNotNone(match, token)
            self.assertRegex(match.group(1).strip(), r'^\d{1,3}(\.\d+)?% 0\.\d{4} \d{1,3}(\.\d+)?$', token)
            self.assertRegex(block, rf'--fallback-{token}:#[0-9a-fA-F]{{6}};', token)

    def test_every_rule_is_scoped_to_the_theme(self):
        body = re.sub(r'/\*.*?\*/', '', CSS, flags=re.S)
        body = re.sub(r'@media[^{]+\{', '', body)
        for selector in re.findall(r'(?:^|\})\s*([^{}@]+)\{', body):
            if 'data:image' in selector:
                continue
            self.assertTrue(selector.strip().startswith(('html[data-theme="eva01"]', '.theme-option[data-theme="eva01"]')), selector)

    def test_registered_in_layout_and_script(self):
        self.assertIn("filename='css/themes/eva01.css'", BASE)
        self.assertIn('data-theme="eva01"', BASE)
        self.assertIn('EVA-01', BASE)
        self.assertIn("'eva01'", THEME_JS)
        self.assertIn("eva01:'EVA-01'", THEME_JS)

    def test_evidence_photos_are_not_filtered(self):
        for rule in re.findall(r'([^{}]+)\{[^{}]*filter:', CSS):
            self.assertRegex(rule, r'[.#]')
            self.assertNotRegex(rule.strip().split(' ')[-1], r'^img$')


if __name__ == '__main__':
    unittest.main()
