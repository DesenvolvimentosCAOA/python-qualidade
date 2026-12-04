"""Tema Steins;Gate (Future Gadget Lab): arquivo próprio, divergence meter, efeitos e salvaguardas."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / 'static/css/themes/steinsgate.css').read_text(encoding='utf-8')
FX = (ROOT / 'static/js/themes/steinsgate_fx.js').read_text(encoding='utf-8')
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


class SteinsGateThemeTests(unittest.TestCase):
    def test_loaded_from_own_files(self):
        self.assertIn("filename='css/themes/steinsgate.css'", BASE)
        self.assertIn("filename='js/themes/steinsgate_fx.js'", BASE)
        self.assertIn('family=Nixie+One', BASE)
        self.assertNotIn('steinsgate"]', GAME)
        self.assertIn('Future Gadget Lab', BASE)

    def test_every_rule_is_scoped_and_valid(self):
        body = re.sub(r'/\*.*?\*/', '', CSS, flags=re.S)
        body = re.sub(r'@keyframes[^{]+\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}', '', body)
        for selector in re.findall(r'(?:^|\})\s*([^{}@]+)\{', body):
            for part in split_top_level(selector):
                if re.match(r'^(\d|from|to)', part):
                    continue
                self.assertTrue(part.startswith(('html[data-theme="steinsgate"]', '.theme-option[data-theme="steinsgate"]')), part)
                # Pseudo-elemento dentro de :is() invalida a regra inteira.
                self.assertNotRegex(part, r':is\([^)]*::', part)

    def test_gears_stay_behind_content(self):
        self.assertIn('.sg-gears{position:fixed;inset:0;z-index:-1;overflow:hidden;pointer-events:none}', CSS)
        self.assertNotIn('#tw-sidenav{position:relative', CSS)

    def test_effects_respect_reduced_motion_and_theme(self):
        self.assertIn('@media (prefers-reduced-motion:reduce)', CSS)
        self.assertIn(':is(.sg-shift,#sg-boot){display:none!important}', CSS)
        self.assertIn('if (!isSteinsGate() || reduceMotion() || document.hidden) return;', FX)
        self.assertIn('window.sessionStorage.getItem(BOOT_KEY)', FX)
        self.assertIn("const WORLDLINE = '1.048596';", FX)
        self.assertIn('scrambleMeter(meter, WORLDLINE, 600);', FX)  # volta à linha de mundo após o efeito
        self.assertIn('60000 + Math.random() * 60000', FX)
        self.assertIn("'EL PSY KONGROO.'", FX)

    def test_evidence_photos_are_not_filtered(self):
        rules_only = re.sub(r'@keyframes[^{]+\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}', '', CSS)  # o filtro do efeito de tela é animação, não imagem
        for rule in re.findall(r'([^{}]+)\{[^{}]*filter:sepia', rules_only):
            rule = re.sub(r'/\*.*?\*/', '', rule, flags=re.S)
            for part in split_top_level(rule):
                inner = re.findall(r':is\((.*)\)', part)
                for candidate in (split_top_level(inner[0]) if inner else [part]):
                    self.assertRegex(candidate, r'[.#]', candidate)


if __name__ == '__main__':
    unittest.main()
