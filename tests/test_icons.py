import struct
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

from helpers import ROOT
import render_icons
from overview import overview
from render_icons import app_master, make_ico, raster_jobs, render_png, text_jobs, tile_svg, vector_drawable

ANDROID = "{http://schemas.android.com/apk/res/android}"
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{}</svg>'
SQUARE = SVG.format('<rect width="24" height="24" fill="#FFFFFF"/>')


def glyph(app: str) -> str:
    return (ROOT / "icons" / app / "glyph.svg").read_text(encoding="utf-8")


def size(png: bytes) -> tuple[int, int]:
    return struct.unpack(">II", png[16:24])


class RasterTests(unittest.TestCase):
    def test_png_has_the_size_asked_for(self):
        self.assertEqual(size(render_png(SQUARE, 48)), (48, 48))

    def test_ico_lists_every_frame(self):
        frames = {s: render_png(SQUARE, s) for s in (16, 32, 256)}
        ico = make_ico(frames)
        self.assertEqual(struct.unpack("<HHH", ico[:6]), (0, 1, 3))
        self.assertEqual([ico[6 + 16 * i] for i in range(3)], [16, 32, 0])  # 0 means 256
        for i, png in enumerate(frames.values()):
            length, offset = struct.unpack("<II", ico[6 + 16 * i + 8:6 + 16 * i + 16])
            self.assertEqual(ico[offset:offset + length], png)

    def test_small_sizes_use_the_small_drawings(self):
        names = {(a, s): app_master(a, s).name for a in ("lagebuch", "freizeichen") for s in (16, 24, 32, 48, 64)}
        self.assertEqual({names[a, 16] for a in ("lagebuch", "freizeichen")}, {"desktop-16.svg"})
        self.assertEqual({names["lagebuch", s] for s in (24, 32, 48)}, {"desktop-small.svg"})
        self.assertEqual(names["freizeichen", 24], "desktop-small.svg")
        self.assertEqual({names["freizeichen", 32], names["lagebuch", 64]}, {"desktop.svg"})

    def test_every_job_renders(self):
        for path, (sources, produce) in raster_jobs().items():
            with self.subTest(path):
                self.assertTrue(sources and all(s.is_file() for s in sources))
                self.assertIn(produce()[:4], (b"\x89PNG", b"\0\0\1\0"))

    def test_fwassist_has_no_desktop_icon(self):
        self.assertIn("dist/icons/fwassist/tile-512.png", raster_jobs())
        self.assertNotIn("dist/icons/fwassist/icon.ico", raster_jobs())
        self.assertIn("dist/icons/lagebuch/icon.ico", raster_jobs())


class TileTests(unittest.TestCase):
    def test_square_tile_reaches_the_edge_and_macos_does_not(self):
        flat, mac = ET.fromstring(tile_svg(SQUARE, False, 0.625)), ET.fromstring(tile_svg(SQUARE, True, 0.625))
        self.assertEqual((flat[0].get("width"), flat[0].get("rx"), flat[0].get("fill")), ("1024", None, "#C71E12"))
        self.assertEqual((mac[0].get("x"), mac[0].get("width"), mac[0].get("rx")), ("100", "824", "185"))

    def test_each_app_keeps_the_size_of_its_symbol(self):
        """FwAssist's symbol fills 0.75 of the tile, as in the icon it had before, the others 0.625."""
        larger = ("translate(128 128) scale(32)", "translate(203 203) scale(25.75)")
        smaller = ("translate(192 192) scale(26.6667)", "translate(254.5 254.5) scale(21.4583)")
        jobs = raster_jobs()
        with mock.patch.object(render_icons, "render_png", lambda svg, size: svg.encode()):
            for app, (flat, mac) in (("fwassist", larger), ("lagebuch", smaller), ("freizeichen", smaller)):
                for file, transform in (("tile-512", flat), ("tile-1024", flat), ("macos-1024", mac)):
                    with self.subTest(app=app, file=file):
                        svg = jobs[f"dist/icons/{app}/{file}.png"][1]().decode()
                        self.assertIn(f'<g transform="{transform}">', svg)

    def test_the_overview_shows_the_same_tiles(self):
        picture = overview()
        self.assertEqual(picture.count('<g transform="translate(128 128) scale(32)">'), 1)
        self.assertEqual(picture.count('<g transform="translate(192 192) scale(26.6667)">'), 2)


class VectorDrawableTests(unittest.TestCase):
    def test_keeps_holes(self):
        root = ET.fromstring(vector_drawable(glyph("lagebuch")))
        self.assertEqual(root.get(ANDROID + "viewportWidth"), "108")
        self.assertIn("evenOdd", [p.get(ANDROID + "fillType") for p in root.iter("path")])
        self.assertEqual(len(list(root.iter("path"))), 5)

    def test_keeps_transforms_in_order(self):
        root = ET.fromstring(vector_drawable(SVG.format(
            '<g transform="translate(1 2) rotate(-135) scale(3)"><path fill="#FFFFFF" d="M0,0H1V1Z"/></g>')))
        groups = [{k.replace(ANDROID, ""): v for k, v in g.attrib.items()} for g in root.iter("group")]
        self.assertEqual(groups[1:], [{"translateX": "1", "translateY": "2"}, {"rotation": "-135"},
                                      {"scaleX": "3", "scaleY": "3"}])

    def test_rotation_keeps_its_pivot(self):
        xml = vector_drawable(SVG.format('<rect width="2" height="2" fill="#FFFFFF" transform="rotate(14 -260 75)"/>'))
        for expected in ('rotation="14"', 'pivotX="-260"', 'pivotY="75"'):
            self.assertIn(expected, xml)

    def test_strokes_stay_strokes(self):
        xml = vector_drawable(glyph("freizeichen"))
        for expected in ('strokeColor="#FFFFFF"', 'strokeWidth="130"', 'strokeLineCap="round"'):
            self.assertIn(expected, xml)

    def test_what_android_cannot_draw_is_refused(self):
        for bad in ("<text>x</text>", '<path fill="#FFFFFF" d="M0,0" transform="skewX(3)"/>',
                    '<path fill="#FFFFFF" d="M0,0" stroke-dasharray="1"/>'):
            with self.subTest(bad), self.assertRaises(ValueError):
                vector_drawable(SVG.format(bad))

    def test_a_shape_without_its_own_colour_is_refused(self):
        inherited = SVG.replace("<svg ", '<svg fill="#FFFFFF" ')
        for svg in (inherited.format('<path d="M0,0H1V1Z"/>'), SVG.format('<path d="M0,0H1V1Z"/>'),
                    SVG.format('<path fill="none" d="M0,0H1V1Z"/>')):
            with self.subTest(svg), self.assertRaisesRegex(ValueError, "colour"):
                vector_drawable(svg)

    def test_drawing_attributes_on_the_root_are_refused(self):
        shape = '<path fill="#FFFFFF" d="M0,0H9V9H0Z M3,3H6V6H3Z"/>'
        for attribute in ('fill-rule="evenodd"', 'transform="scale(2)"', 'style="fill-rule:evenodd"'):
            svg = SVG.format(shape).replace("<svg ", f"<svg {attribute} ")
            for convert in (vector_drawable, lambda s: tile_svg(s, False, 0.625)):
                with self.subTest(attribute), self.assertRaisesRegex(ValueError, attribute.partition("=")[0]):
                    convert(svg)

    def test_a_stroke_without_a_width_is_one_wide_as_in_svg(self):
        for given, expected in (("", "1"), ('stroke-width="0"', "0"), ('stroke-width="2.5"', "2.5")):
            with self.subTest(given):
                line = SVG.format(f'<path d="M2,12H22" fill="none" stroke="#FFFFFF" {given}/>')
                path = next(e for e in ET.fromstring(vector_drawable(line)).iter() if e.tag == "path")
                self.assertEqual(path.get(f"{ANDROID}strokeWidth"), expected)

    def test_every_app_gets_the_three_layers(self):
        jobs = text_jobs()
        for app in ("fwassist", "lagebuch", "freizeichen"):
            for layer in ("foreground", "monochrome", "background"):
                ET.fromstring(jobs[f"dist/icons/{app}/android/icon_{layer}.xml"])


if __name__ == "__main__":
    unittest.main()
