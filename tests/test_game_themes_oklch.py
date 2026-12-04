"""Temas Cyberpunk e Steins;Gate: tokens DaisyUI em canais oklch (não HSL)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAME = (ROOT / 'static/css/qapp_game_themes.css').read_text(encoding='utf-8')
# O Cyberpunk tem arquivo próprio (interface e glitches do jogo).
GAME += (ROOT / 'static/css/themes/cyberpunk_2077.css').read_text(encoding='utf-8')
GAME += (ROOT / 'static/css/themes/steinsgate.css').read_text(encoding='utf-8')
TOKENS = ('b1', 'b2', 'b3', 'bc', 'p', 'pc', 's', 'sc', 'a', 'ac', 'n', 'nc',
          'in', 'inc', 'su', 'suc', 'wa', 'wac', 'er', 'erc')
OKLCH = r'^\d{1,3}(\.\d+)?% 0\.\d{4} \d{1,3}(\.\d+)?$'


def theme_block(theme):
    start = GAME.index(f'html[data-theme="{theme}"]{{')
    return GAME[start:GAME.index('}', start)]


class GameThemesOklchTests(unittest.TestCase):
    def test_daisyui_tokens_use_oklch_channels(self):
        # DaisyUI 4 lê oklch(var(--p)); canais HSL deixavam as superfícies transparentes.
        for theme in ('cyberpunk', 'steinsgate'):
            block = theme_block(theme)
            for token in TOKENS:
                match = re.search(rf'--{token}:([^;]+);', block)
                self.assertIsNotNone(match, (theme, token))
                self.assertRegex(match.group(1).strip(), OKLCH, (theme, token))

    def test_fallback_hex_colors_are_kept(self):
        for theme in ('cyberpunk', 'steinsgate'):
            block = theme_block(theme)
            for token in TOKENS:
                self.assertRegex(block, rf'--fallback-{token}:#[0-9a-fA-F]{{6}};', (theme, token))


if __name__ == '__main__':
    unittest.main()
