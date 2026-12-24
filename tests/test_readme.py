import re
import unittest

from helpers import ROOT
from tokens import load_palette

README = (ROOT / "README.md").read_text(encoding="utf-8")


class ReadmeTests(unittest.TestCase):
    def test_every_link_and_image_exists(self):
        targets = re.findall(r"\]\(([^)#]+)[^)]*\)", README) + re.findall(r'(?:src|href)="([^"]+)"', README)
        local = [t for t in targets if not t.startswith("https://")]
        self.assertIn("docs/overview.png", local)
        for target in local:
            with self.subTest(target):
                self.assertTrue((ROOT / target).exists())

    def test_every_path_it_names_exists(self):
        paths = re.findall(r"`((?:dist|tokens|logo|icons|fonts|scripts|templates)/[\w./-]*)`", README)
        self.assertGreater(len(paths), 10)
        for path in paths:
            with self.subTest(path):
                self.assertTrue((ROOT / path).exists())

    def test_every_colour_is_in_the_palette(self):
        palette = load_palette(ROOT / "tokens/palette.json")
        known = {entry[theme] for entry in palette.values() for theme in ("dark", "light")} | {"#FFFFFF"}
        colours = set(re.findall(r"#[0-9A-F]{6}\b", README))
        self.assertTrue(colours)
        self.assertLessEqual(colours, known)


if __name__ == "__main__":
    unittest.main()
