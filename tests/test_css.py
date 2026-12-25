import re
import unittest

from helpers import ROOT
from render_text import brand_css, css_colour
from tokens import load_palette, load_scale

CSS = brand_css(load_palette(ROOT / "tokens/palette.json"), load_scale(ROOT / "tokens/scale.json"))


class CssTests(unittest.TestCase):
    def test_alpha_moves_to_the_end(self):
        self.assertEqual(css_colour("#40FF3D2E"), "#FF3D2E40")
        self.assertEqual(css_colour("#C71E12"), "#C71E12")

    def test_shadow_colours_are_converted_too(self):
        self.assertIn("--cff-panel-shadow: 0 8px 28px -8px #00000099;", CSS)

    def test_has_both_themes(self):
        dark, light = CSS.split(":root[data-theme='light']")
        self.assertIn("--cff-signal: #FF3D2E;", dark)
        self.assertIn("--cff-signal: #C71E12;", light)
        self.assertIn("--cff-app-bg-2:", dark)
        self.assertIn("--cff-font-size-body: 0.875rem;", dark)
        self.assertIn("--cff-radius-md: 8px;", dark)

    def test_every_font_file_exists(self):
        urls = re.findall(r"url\('\./fonts/([^']+)'\)", CSS)
        self.assertEqual(len(urls), 7)
        for name in urls:
            with self.subTest(name):
                self.assertTrue((ROOT / "fonts" / name).is_file())


if __name__ == "__main__":
    unittest.main()
