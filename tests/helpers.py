"""What several test files share."""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

KEY = "{http://schemas.microsoft.com/winfx/2006/xaml}Key"


def fixture(name: str) -> str:
    return (ROOT / "tests/fixtures/fwassist" / name).read_text(encoding="utf-8")


def _shape(element: ET.Element) -> tuple:
    attributes = tuple(sorted((k, v) for k, v in element.attrib.items() if k != KEY))
    return element.tag, attributes, (element.text or "").strip(), tuple(_shape(c) for c in element)


def parse(axaml: str) -> dict[str, tuple]:
    """Every keyed resource with its element, attributes, text and children; no comments."""
    return {e.get(KEY): _shape(e) for e in ET.fromstring(axaml) if e.get(KEY)}
