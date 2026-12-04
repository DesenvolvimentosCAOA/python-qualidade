"""Tema Fallout (terminal RobCo): tokens válidos, carga no layout e salvaguardas."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / 'static/css/themes/fallout_terminal.css').read_text(encoding='utf-8')
GAME = (ROOT / 'static/css/qapp_game_themes.css').read_text(encoding='utf-8')
BASE = (ROOT / 'templates/base.html').read_text(encoding='utf-8')
BASE_JS = (ROOT / 'static/js/base.js').read_text(encoding='utf-8')
CHART_JS = (ROOT / 'static/js/qapp_chart_theme.js').read_text(encoding='utf-8')


def split_top_level(selector):
    """Divide uma lista de seletores pelas vírgulas fora de parênteses."""
    parts, depth, current = [], 0, ''
    for char in selector:
        depth += char == '('
        depth -= char == ')'
        if char == ',' and depth == 0:
            parts.append(current)
            current = ''
        else:
            current += char
    parts.append(current)
    return [part.strip() for part in parts if part.strip()]


class FalloutThemeTests(unittest.TestCase):
    def test_daisyui_tokens_use_oklch_channels(self):
        # DaisyUI 4 lê oklch(var(--p)); canais HSL ("132 88% 67%") deixavam as superfícies transparentes.
        block = CSS[CSS.index('html[data-theme="fallout"]{'):CSS.index('}', CSS.index('html[data-theme="fallout"]{'))]
        for token in ('b1', 'b2', 'b3', 'bc', 'p', 'pc', 's', 'a', 'n', 'in', 'su', 'wa', 'er'):
            match = re.search(rf'--{token}:([^;]+);', block)
            self.assertIsNotNone(match, token)
            self.assertRegex(match.group(1).strip(), r'^\d{1,3}(\.\d+)?% 0\.\d{4} \d{1,3}(\.\d+)?$', token)

    def test_theme_is_loaded_once_and_old_rules_removed(self):
        self.assertIn("filename='css/themes/fallout_terminal.css'", BASE)
        self.assertIn('family=VT323', BASE)
        self.assertNotIn('data-theme="fallout"', GAME)
        self.assertLess(BASE.index('qapp_game_themes.css'), BASE.index('fallout_terminal.css'))
        self.assertIn('Terminal RobCo', BASE)

    def test_every_rule_is_scoped_to_the_theme(self):
        body = re.sub(r'/\*.*?\*/', '', CSS, flags=re.S)
        body = re.sub(r'@keyframes[^{]+\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}', '', body)
        for selector in re.findall(r'(?:^|\})\s*([^{}@]+)\{', body):
            for part in split_top_level(selector):
                if not part or part.startswith(('from', 'to', '0%')) or re.match(r'^\d', part):
                    continue
                self.assertTrue(part.startswith(('html[data-theme="fallout"]', '.theme-option[data-theme="fallout"]')), part)

    def test_accessibility_and_evidence_safeguards(self):
        self.assertIn('@media (prefers-reduced-motion:reduce)', CSS)
        self.assertIn('#robco-boot{display:none!important}', CSS)
        self.assertIn('@media (prefers-contrast:more)', CSS)
        # Filtro verde só em imagens decorativas, nunca em <img> genérico (fotos de evidência).
        for rule in re.findall(r'([^{}]+)\{[^{}]*filter:grayscale', CSS):
            rule = re.sub(r'/\*.*?\*/', '', rule, flags=re.S)
            for part in split_top_level(rule):
                inner = re.findall(r':is\((.*)\)', part)
                candidates = split_top_level(inner[0]) if inner else [part]
                for candidate in candidates:
                    # Só seletores com classe/id antes do img (ícones, logos); nunca "img" sozinho.
                    self.assertRegex(candidate, r'[.#]', candidate)
        self.assertIn('if (!isFalloutTheme() || reduceMotion()) return;', BASE_JS)
        self.assertIn("window.sessionStorage.getItem(BOOT_KEY)", BASE_JS)
        self.assertIn('ROBCO INDUSTRIES (TM) TERMLINK PROTOCOL', BASE_JS)

    def test_chart_palette_matches_terminal(self):
        self.assertIn("text: '#3df57a'", CHART_JS)
        self.assertIn("series: ['#4dff88'", CHART_JS)


if __name__ == '__main__':
    unittest.main()
