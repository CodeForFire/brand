import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT
from build import build, check


class CheckTests(unittest.TestCase):
    """Each test spoils a fresh copy of the repository in one way."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.copy = Path(folder.name, "brand")
        skip = shutil.ignore_patterns(".git", ".superpowers", "__pycache__", "docs")
        shutil.copytree(ROOT, self.copy, ignore=skip)

    def only_problem(self) -> str:
        problems = check(self.copy)
        self.assertEqual(len(problems), 1, problems)
        return problems[0]

    def test_committed_dist_is_current(self):
        self.assertEqual(check(self.copy), [])

    def test_edited_text_is_found(self):
        with (self.copy / "dist/avalonia/Palette.Dark.axaml").open("a") as file:
            file.write(" ")
        self.assertIn("dist/avalonia/Palette.Dark.axaml", self.only_problem())

    def test_edited_png_is_found(self):
        path = self.copy / "dist/icons/lagebuch/tile-512.png"
        data = bytearray(path.read_bytes())
        data[-20] ^= 1
        path.write_bytes(data)
        self.assertIn("dist/icons/lagebuch/tile-512.png", self.only_problem())

    def test_changed_master_makes_its_images_stale(self):
        with (self.copy / "icons/freizeichen/desktop-16.svg").open("a") as file:
            file.write("\n")
        problems = check(self.copy)
        self.assertEqual(len(problems), 2, problems)
        self.assertTrue(any("freizeichen/icon.ico" in p for p in problems))
        self.assertTrue(any("freizeichen/icon-16.png" in p for p in problems))

    def test_unknown_file_is_found(self):
        (self.copy / "dist/extra.txt").write_text("x")
        self.assertIn("dist/extra.txt", self.only_problem())

    def test_deleted_file_is_found(self):
        (self.copy / "dist/web/brand.css").unlink()
        self.assertIn("dist/web/brand.css", self.only_problem())

    def test_missing_manifest_is_a_problem_not_a_crash(self):
        (self.copy / "dist/manifest.json").unlink()
        self.assertTrue(check(self.copy))

    def test_build_repairs_everything_and_removes_leftovers(self):
        (self.copy / "dist/extra.txt").write_text("x")
        (self.copy / "dist/web/brand.css").unlink()
        build(self.copy)
        self.assertEqual(check(self.copy), [])


if __name__ == "__main__":
    unittest.main()
