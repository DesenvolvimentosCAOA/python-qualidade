"""Tema Cyberpunk (Night City 2077): arquivo próprio, efeitos de glitch e salvaguardas."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / 'static/css/themes/cyberpunk_2077.css').read_text(encoding='utf-8')
FX = (ROOT / 'static/js/themes/cyberpunk_fx.js').read_text(encoding='utf-8')
GAME = (ROOT / 'static/css/qapp_game_themes.css').read_text(encoding='utf-8')
BASE = (ROOT / 'templates/base.html').read_text(encoding='utf-8')


def split_top_level(selector):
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


class CyberpunkThemeTests(unittest.TestCase):
    def test_loaded_from_own_files(self):
        self.assertIn("filename='css/themes/cyberpunk_2077.css'", BASE)
        self.assertIn("filename='js/themes/cyberpunk_fx.js'", BASE)
        self.assertIn('family=Rajdhani', BASE)
        self.assertNotIn('data-theme="cyberpunk"', GAME)
        self.assertLess(BASE.index('qapp_game_themes.css'), BASE.index('cyberpunk_2077.css'))

    def test_every_rule_is_scoped_to_the_theme(self):
        body = re.sub(r'/\*.*?\*/', '', CSS, flags=re.S)
        body = re.sub(r'@keyframes[^{]+\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}', '', body)
        for selector in re.findall(r'(?:^|\})\s*([^{}@]+)\{', body):
            for part in split_top_level(selector):
                if re.match(r'^(\d|from|to)', part):
                    continue
                self.assertTrue(part.startswith(('html[data-theme="cyberpunk"]', '.theme-option[data-theme="cyberpunk"]')), part)

    def test_glitch_effects_respect_reduced_motion_and_theme(self):
        self.assertIn('@media (prefers-reduced-motion:reduce)', CSS)
        self.assertIn(':is(.cp-screen-glitch,#cp-boot){display:none!important}', CSS)
        self.assertIn('if (!isCyberpunk() || reduceMotion() || document.hidden) return;', FX)
        self.assertIn('window.sessionStorage.getItem(BOOT_KEY)', FX)
        self.assertIn("setAttribute('aria-hidden', 'true')", FX)
        self.assertIn('45000 + Math.random() * 45000', FX)  # falha rara, não contínua
        self.assertIn('@keyframes cp-title-a', CSS)
        self.assertIn("title.dataset.text = text;", FX)

    def test_focus_is_visible_on_chamfered_buttons(self):
        # clip-path corta o outline; o foco usa sombra interna.
        self.assertIn('.btn:focus-visible{outline:none!important;box-shadow:inset 0 0 0 2px var(--cp-cyan)!important}', CSS)

    def test_evidence_photos_are_not_filtered(self):
        for rule in re.findall(r'([^{}]+)\{[^{}]*filter:drop-shadow', CSS):
            rule = re.sub(r'/\*.*?\*/', '', rule, flags=re.S)
            for part in split_top_level(rule):
                inner = re.findall(r':is\((.*)\)', part)
                for candidate in (split_top_level(inner[0]) if inner else [part]):
                    self.assertRegex(candidate, r'[.#]', candidate)


if __name__ == '__main__':
    unittest.main()
