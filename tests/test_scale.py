import unittest

from helpers import ROOT, fixture, parse
from render_text import scale_axaml
from tokens import load_scale

S = load_scale(ROOT / "tokens/scale.json")


class ScaleTests(unittest.TestCase):
    def test_matches_fwassist(self):
        ours, theirs = parse(scale_axaml(S)), parse(fixture("Tokens.axaml"))
        for key in ours.keys() - {"ControlHeightDesktop", "ControlHeightTouch"}:
            with self.subTest(key):
                self.assertEqual(ours[key], theirs[key])

    def test_has_every_step(self):
        keys = parse(scale_axaml(S)).keys()
        self.assertEqual(sum(k.startswith("FontSize") for k in keys), 12)
        self.assertLessEqual({"RadiusSm", "RadiusMd", "RadiusLg", "PanelShadow", "OverlayShadow"}, keys)

    def test_control_heights(self):
        self.assertEqual(S["controlHeights"], {"ControlHeightDesktop": 36, "ControlHeightTouch": 48})


if __name__ == "__main__":
    unittest.main()
