"""Turns the SVG masters into PNG, ICO and Android vector drawables."""

import re
import struct
import subprocess
import xml.etree.ElementTree as ET
import zlib
from collections.abc import Callable
from functools import partial
from pathlib import Path

from render_text import GENERATED

ROOT = Path(__file__).resolve().parent.parent

RED = "#C71E12"
APPS = ("fwassist", "lagebuch", "freizeichen")

# The largest size, in px, drawn from an app's desktop-small.svg. Lagebuch's rings and tabs need
# its grey edge up to 48 px to hold on a light taskbar.
DESKTOP_SMALL_UP_TO = {"lagebuch": 48, "freizeichen": 24}

# How much of the tile's edge the 24-unit grid of an app's glyph.svg takes. FwAssist's is larger, as in
# the icon it had before this repository.
GLYPH_SHARE = {"fwassist": 0.75, "lagebuch": 0.625, "freizeichen": 0.625}

ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
PNG_SIZES = (16, 24, 32, 48, 64, 128, 256, 512, 1024)


def render_png(svg: str, size: int) -> bytes:
    command = ["rsvg-convert", "--width", str(size), "--height", str(size), "--keep-aspect-ratio"]
    return subprocess.run(command, input=svg.encode(), capture_output=True, check=True).stdout


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def with_alpha(png: bytes) -> bytes:
    """The same image as RGBA, fully opaque. rsvg-convert leaves the alpha out where nothing is transparent.

    Each filter of PNG treats every channel on its own. So the filtered colours stay as they are, and
    only the filtered value of an alpha of 255 goes in after each pixel.
    """
    width, height, *rest = struct.unpack(">IIBBBBB", png[16:29])
    if rest == [8, 6, 0, 0, 0]:
        return png
    if rest != [8, 2, 0, 0, 0]:
        raise ValueError("Only an RGB image with 8 bits per channel can be given an alpha channel")

    chunks, at = [], 33  # after the signature and the header
    while at < len(png):
        length, kind = struct.unpack(">I4s", png[at:at + 8])
        chunks.append((kind, png[at + 8:at + 8 + length]))
        at += 12 + length
    filtered = zlib.decompress(b"".join(data for kind, data in chunks if kind == b"IDAT"))

    rows, stride = bytearray(), 1 + 3 * width
    for y in range(height):
        row, above = filtered[y * stride:(y + 1) * stride], 255 if y else 0
        first, others = ((255 - (0, left, above, (left + above) // 2, max(left, above))[row[0]]) for left in (0, 255))
        pixels = bytearray(4 * width)
        for channel in range(3):
            pixels[channel::4] = row[1 + channel::3]
        pixels[3::4] = bytes([first]) + bytes([others]) * (width - 1)
        rows += row[:1] + pixels

    result = png[:8] + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
    result += b"".join(_chunk(*c) for c in chunks if c[0] not in (b"IDAT", b"IEND"))
    return result + _chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + _chunk(b"IEND", b"")


def make_ico(frames: dict[int, bytes]) -> bytes:
    """An icon file whose frames are PNGs, by their size in px."""
    offset = 6 + 16 * len(frames)
    directory, data = struct.pack("<HHH", 0, 1, len(frames)), b""
    for size, png in frames.items():
        edge = size % 256  # one byte per edge; 0 stands for 256
        directory += struct.pack("<BBBBHHII", edge, edge, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    return directory + data


def _checked_root(glyph: str) -> ET.Element:
    """The glyph's <svg>, which is replaced in tiles and on Android: what it sets would be lost."""
    root = ET.fromstring(glyph)
    if lost := root.attrib.keys() - {"viewBox", "width", "height"}:
        raise ValueError(f"<svg> sets {sorted(lost)}: put colour, fill-rule and the like on each shape instead")
    return root


def _content(svg: str) -> str:
    _checked_root(svg)
    return re.search(r"<svg[^>]*>(.*)</svg>", svg, re.DOTALL)[1].strip()


def tile_svg(glyph: str, macos: bool, glyph_share: float) -> str:
    """The white glyph on red: full-bleed, or as the rounded tile macOS expects ready-made."""
    edge = 824 if macos else 1024
    glyph_edge = edge * glyph_share
    offset = (1024 - glyph_edge) / 2
    tile = (f'<rect x="100" y="100" width="824" height="824" rx="185" fill="{RED}"/>' if macos
            else f'<rect width="1024" height="1024" fill="{RED}"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">{tile}'
            f'<g transform="translate({offset:g} {offset:g}) scale({glyph_edge / 24:.6g})">{_content(glyph)}</g></svg>')


# --- Android -------------------------------------------------------------------------------------

_PAINT = {"fill": "fillColor", "stroke": "strokeColor", "stroke-width": "strokeWidth",
          "stroke-linecap": "strokeLineCap"}
_GEOMETRY = {"path": {"d"}, "rect": {"x", "y", "width", "height", "rx"}, "circle": {"cx", "cy", "r"}, "g": set()}


def _path_data(kind: str, element: ET.Element) -> str:
    if kind == "path":
        return element.get("d", "")
    number = lambda name: float(element.get(name, 0))  # noqa: E731
    if kind == "circle":
        x, y, r = number("cx"), number("cy"), number("r")
        return f"M{x - r:g},{y:g} a{r:g},{r:g} 0 1 0 {2 * r:g},0 a{r:g},{r:g} 0 1 0 {-2 * r:g},0 Z"
    x, y, width, height, r = (number(n) for n in ("x", "y", "width", "height", "rx"))
    if not r:
        return f"M{x:g},{y:g} h{width:g} v{height:g} h{-width:g} Z"
    r = min(r, width / 2, height / 2)
    across, down, arc = width - 2 * r, height - 2 * r, f"a{r:g},{r:g} 0 0 1"
    return (f"M{x + r:g},{y:g} h{across:g} {arc} {r:g},{r:g} v{down:g} {arc} {-r:g},{r:g} "
            f"h{-across:g} {arc} {-r:g},{-r:g} v{-down:g} {arc} {r:g},{-r:g} Z")


def _groups(transform: str) -> list[str]:
    """One group per function: Android applies the parts of a single group in an order of its own."""
    groups = []
    for name, arguments in re.findall(r"(\w+)\(([^)]*)\)", transform):
        values = re.split(r"[\s,]+", arguments.strip())
        if name == "translate":
            parts = {"translateX": values[0], "translateY": values[1] if len(values) > 1 else "0"}
        elif name == "scale":
            parts = {"scaleX": values[0], "scaleY": values[-1]}
        elif name == "rotate":
            parts = {"rotation": values[0]}
            if len(values) == 3:
                parts |= {"pivotX": values[1], "pivotY": values[2]}
        else:
            raise ValueError(f"Android cannot draw the transform {name}")
        groups.append("<group " + " ".join(f'android:{k}="{v}"' for k, v in parts.items()) + ">")
    return groups


def _drawable(element: ET.Element, depth: int) -> list[str]:
    kind = element.tag.rpartition("}")[2]
    if kind not in _GEOMETRY:
        raise ValueError(f"Android cannot draw <{kind}>")
    unknown = element.attrib.keys() - _GEOMETRY[kind] - _PAINT.keys() - {"transform", "fill-rule"}
    if unknown or (kind == "g" and element.attrib.keys() - {"transform"}):
        raise ValueError(f"<{kind}> has attributes that are not converted: {sorted(element.attrib)}")

    groups = _groups(element.get("transform", ""))
    lines = [f"{'  ' * (depth + i)}{group}" for i, group in enumerate(groups)]
    inner = depth + len(groups)
    if kind == "g":
        for child in element:
            lines += _drawable(child, inner)
    else:
        paint = {_PAINT[k]: v for k, v in element.attrib.items() if k in _PAINT and v != "none"}
        if not paint.keys() & {"fillColor", "strokeColor"}:
            raise ValueError(f"<{kind}> needs a fill or stroke colour of its own")
        if "strokeColor" in paint:
            paint.setdefault("strokeWidth", "1")  # the default in SVG; Android's is 0
        if element.get("fill-rule") == "evenodd":
            paint["fillType"] = "evenOdd"
        paint["pathData"] = _path_data(kind, element)
        lines.append("  " * inner + "<path " + " ".join(f'android:{k}="{v}"' for k, v in paint.items()) + " />")
    lines += [f"{'  ' * (depth + i)}</group>" for i in reversed(range(len(groups)))]
    return lines


def _vector(body: list[str]) -> str:
    return "\n".join(['<?xml version="1.0" encoding="utf-8"?>', f"<!-- {GENERATED} -->",
                      '<vector xmlns:android="http://schemas.android.com/apk/res/android"',
                      '        android:width="108dp" android:height="108dp"',
                      '        android:viewportWidth="108" android:viewportHeight="108">',
                      *body, "</vector>", ""])


def vector_drawable(glyph: str) -> str:
    """The glyph on Android's 108 dp canvas, 54 dp wide, so that every launcher mask keeps it."""
    body = ['  <group android:translateX="27" android:translateY="27" android:scaleX="2.25" android:scaleY="2.25">']
    for child in _checked_root(glyph):
        body += _drawable(child, 2)
    return _vector([*body, "  </group>"])


# --- What goes into dist -------------------------------------------------------------------------

def app_master(app: str, size: int, root: Path = ROOT) -> Path:
    name = "desktop-16" if size == 16 else "desktop-small" if size <= DESKTOP_SMALL_UP_TO[app] else "desktop"
    return root / "icons" / app / f"{name}.svg"


def _logo_master(size: int, root: Path) -> Path:
    return root / "logo" / ("helmet-16.svg" if size == 16 else "helmet-small.svg")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def raster_jobs(root: Path = ROOT) -> dict[str, tuple[list[Path], Callable[[], bytes]]]:
    """Every PNG and ICO in dist: the masters it is made from, and what makes it."""
    jobs: dict[str, tuple[list[Path], Callable[[], bytes]]] = {}

    def png(target: str, master: Path, size: int) -> None:
        jobs[target] = ([master], lambda: render_png(_read(master), size))

    def ico(target: str, choose: Callable[[int], Path], sizes: tuple[int, ...]) -> None:
        jobs[target] = (sorted({choose(s) for s in sizes}),
                        lambda: make_ico({s: render_png(_read(choose(s)), s) for s in sizes}))

    def tile(target: str, app: str, macos: bool, size: int, finish: Callable[[bytes], bytes] = bytes) -> None:
        glyph = root / "icons" / app / "glyph.svg"
        jobs[target] = ([glyph], lambda: finish(render_png(tile_svg(_read(glyph), macos, GLYPH_SHARE[app]), size)))

    for app in APPS:
        folder = f"dist/icons/{app}"
        tile(f"{folder}/tile-512.png", app, False, 512, with_alpha)  # Google Play asks for 32 bits
        tile(f"{folder}/tile-1024.png", app, False, 1024)
        tile(f"{folder}/macos-1024.png", app, True, 1024)
        if app in DESKTOP_SMALL_UP_TO:
            ico(f"{folder}/icon.ico", partial(app_master, app, root=root), ICO_SIZES)
            for size in PNG_SIZES:
                png(f"{folder}/icon-{size}.png", app_master(app, size, root), size)

    for size in (512, 1024):
        png(f"dist/logo/badge-{size}.png", root / "logo/helmet-badge.svg", size)
    for ground in ("on-dark", "on-light"):
        png(f"dist/logo/{ground}-256.png", root / f"logo/helmet-{ground}.svg", 256)
    ico("dist/logo/favicon.ico", partial(_logo_master, root=root), (16, 32, 48))
    png("dist/logo/favicon-180.png", _logo_master(180, root), 180)
    return jobs


def text_jobs(root: Path = ROOT) -> dict[str, str]:
    """Every SVG and Android drawable in dist, with its content."""
    jobs = {f"dist/logo/{path.name}": _read(path) for path in sorted((root / "logo").glob("*.svg"))}
    background = _vector([f'  <path android:fillColor="{RED}" android:pathData="M0,0 h108 v108 h-108 Z" />'])
    for app in APPS:
        folder, glyph = f"dist/icons/{app}", _read(root / "icons" / app / "glyph.svg")
        layer = vector_drawable(glyph)
        jobs |= {f"{folder}/glyph.svg": glyph,
                 f"{folder}/android/icon_foreground.xml": layer,
                 f"{folder}/android/icon_monochrome.xml": layer,
                 f"{folder}/android/icon_background.xml": background}
        if app in DESKTOP_SMALL_UP_TO:
            jobs[f"{folder}/icon.svg"] = _read(root / "icons" / app / "desktop.svg")
    return jobs
