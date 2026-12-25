import re
import subprocess
import unittest
import xml.etree.ElementTree as ET

from helpers import ROOT

APPS = ("fwassist", "lagebuch", "freizeichen")
DESKTOP = ("lagebuch", "freizeichen")
MASTERS = [ROOT / "logo" / f"helmet-{n}.svg" for n in ("badge", "on-dark", "on-light", "small", "16")]
MASTERS += [ROOT / "icons" / a / "glyph.svg" for a in APPS]
MASTERS += [ROOT / "icons" / a / f"{n}.svg" for a in DESKTOP for n in ("desktop", "desktop-small", "desktop-16")]

# 24 units become 54 dp on Android; every launcher mask keeps a circle of 66 dp.
SAFE_RADIUS = 33 / 2.25


def read(path) -> ET.Element:
    return ET.fromstring(path.read_text(encoding="utf-8"))


def render(svg: str) -> bytes:
    return subprocess.run(["rsvg-convert", "-w", "360"], input=svg.encode(), capture_output=True, check=True).stdout


def outside_circle(content: str) -> str:
    """Shows only what lies outside the safe circle."""
    r = SAFE_RADIUS
    ring = f"M-6,-6 H30 V30 H-6 Z M{12 - r},12 a{r},{r} 0 1 0 {2 * r},0 a{r},{r} 0 1 0 {-2 * r},0 Z"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-6 -6 36 36"><clipPath id="c">'
            f'<path clip-rule="evenodd" d="{ring}"/></clipPath><g clip-path="url(#c)">{content}</g></svg>')


class MasterTests(unittest.TestCase):
    def test_uses_only_what_the_converters_understand(self):
        for path in MASTERS:
            with self.subTest(path.relative_to(ROOT)):
                for element in read(path).iter():
                    self.assertIn(element.tag.split("}")[1], {"svg", "g", "path", "rect", "circle"})
                    functions = re.findall(r"([a-zA-Z]+)\(", element.get("transform", ""))
                    self.assertLessEqual(set(functions), {"translate", "scale", "rotate"})

    def test_glyphs_are_white_on_a_24_grid(self):
        for app in APPS:
            with self.subTest(app):
                root = read(ROOT / "icons" / app / "glyph.svg")
                self.assertEqual(root.get("viewBox"), "0 0 24 24")
                colours = {e.get(a) for e in root.iter() for a in ("fill", "stroke")} - {None, "none"}
                self.assertEqual(colours, {"#FFFFFF"})

    def test_no_yellow(self):
        for path in MASTERS:
            with self.subTest(path.relative_to(ROOT)):
                self.assertNotRegex(path.read_text(encoding="utf-8").upper(), "#FFB23E|#FFD27A")

    def test_glyphs_fit_androids_safe_zone(self):
        empty = render(outside_circle(""))
        self.assertNotEqual(render(outside_circle('<rect width="24" height="24"/>')), empty)
        for app in APPS:
            with self.subTest(app):
                svg = (ROOT / "icons" / app / "glyph.svg").read_text(encoding="utf-8")
                content = re.search(r"<svg[^>]*>(.*)</svg>", svg, re.S)[1]
                self.assertEqual(render(outside_circle(content)), empty)


if __name__ == "__main__":
    unittest.main()
