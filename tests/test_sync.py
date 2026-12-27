import contextlib
import io
import json
import os
import signal
import tarfile
import tempfile
import unittest
from http.client import IncompleteRead
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError, URLError

from helpers import ROOT
import sync

COMMIT = "a" * 40
IGNORES_MODES = os.name == "nt" or os.geteuid() == 0  # Windows, or root
PALETTE, IMAGE = "dist/avalonia/Palette.Dark.axaml", "dist/icons/lagebuch/icon-16.png"


def release(*names: str, commit: str | None = COMMIT) -> io.BytesIO:
    """An archive as GitHub makes it: git writes the commit into the header."""
    archive = io.BytesIO()
    headers = {"comment": commit} if commit else {}
    with tarfile.open(fileobj=archive, mode="w:gz", format=tarfile.PAX_FORMAT, pax_headers=headers) as tar:
        for name in names:
            tar.add(ROOT / name, f"brand-1.0.0/{name}")
    archive.seek(0)
    return archive


class SyncTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name, "project")
        self.project.mkdir()
        self.configure((PALETTE, "Theme/Dark.axaml"), (IMAGE, "Assets/icon.png"))

    def configure(self, *files, commit=COMMIT, version="v1.0.0"):
        config = {"version": version, "commit": commit, "files": [{"from": f, "to": t} for f, t in files]}
        (self.project / "brand.json").write_text(json.dumps(config), encoding="utf-8")

    def run_sync(self, *arguments, source: Path | None = ROOT) -> tuple[int, str]:
        arguments = [*arguments, "--config", str(self.project / "brand.json")]
        if source:
            arguments += ["--source", str(source)]
        output = io.StringIO()
        with contextlib.redirect_stderr(output), contextlib.redirect_stdout(output):
            code = sync.main(arguments)
        return code, output.getvalue()

    def written(self) -> list[str]:
        return sorted(p.relative_to(self.project).as_posix()
                      for p in self.project.rglob("*") if p.is_file() and p.name != "brand.json")

    def test_copies_then_checks_clean(self):
        self.assertEqual(self.run_sync()[0], 0)
        self.assertEqual(self.written(), ["Assets/icon.png", "Theme/Dark.axaml"])
        self.assertEqual(self.run_sync("--check")[0], 0)

    def test_check_reports_a_hand_edit_and_leaves_it(self):
        self.run_sync()
        target = self.project / "Theme/Dark.axaml"
        target.write_text("mine", encoding="utf-8")
        code, output = self.run_sync("--check")
        self.assertEqual(code, 1)
        self.assertIn("Theme/Dark.axaml", output)
        self.assertEqual(target.read_text(encoding="utf-8"), "mine")

    def test_check_reports_a_missing_file(self):
        code, output = self.run_sync("--check")
        self.assertEqual(code, 1)
        self.assertIn("Assets/icon.png", output)
        self.assertEqual(self.written(), [])

    def test_check_accepts_crlf_in_text(self):
        self.run_sync()
        target = self.project / "Theme/Dark.axaml"
        target.write_bytes(target.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(self.run_sync("--check")[0], 0)

    def test_check_is_exact_for_images(self):
        self.run_sync()
        target = self.project / "Assets/icon.png"
        target.write_bytes(target.read_bytes().replace(b"\r\n", b"\n"))
        self.assertEqual(self.run_sync("--check")[0], 1)

    def test_target_outside_the_project_is_refused(self):
        outside = self.project.parent / "x"
        (self.project / "link").symlink_to(self.project.parent)
        for target in ("../x", str(outside), "Theme/../../x", "link/x"):
            with self.subTest(target):
                self.configure((IMAGE, "ok.png"), (PALETTE, target))
                self.assertEqual(self.run_sync()[0], 2)
                self.assertFalse(outside.exists())
                self.assertEqual(self.written(), [])

    def test_source_outside_the_release_is_refused(self):
        secret = self.project.parent / "secret"
        secret.write_text("s")
        self.configure(("../secret", "x"))
        self.assertEqual(self.run_sync(source=self.project)[0], 2)
        self.assertEqual(self.written(), [])

    def test_missing_source_writes_nothing(self):
        self.configure((PALETTE, "Theme/Dark.axaml"), ("dist/nothing.png", "x.png"))
        code, output = self.run_sync()
        self.assertEqual(code, 2)
        self.assertIn("dist/nothing.png", output)
        self.assertEqual(self.written(), [])

    def test_commit_has_to_be_a_full_hash(self):
        for commit in ("abc123", "v1.0.0", "main", "A" * 39 + "/"):
            with self.subTest(commit):
                self.configure((PALETTE, "x"), commit=commit)
                self.assertEqual(self.run_sync()[0], 2)

    def test_version_has_to_be_the_tag_of_a_release(self):
        for version in ("main", "1.0.0", "v1.0", "v1.0.0\n", "v1.0.0/../main", "refs/pull/1/head", COMMIT, "", 1,
                        None):
            with self.subTest(version), mock.patch.object(sync, "urlopen") as opened:
                self.configure((PALETTE, "x"), version=version)
                code, output = self.run_sync(source=None)
                self.assertEqual(code, 2)
                self.assertIn('"version"', output)
                opened.assert_not_called()

    def test_broken_config_is_explained(self):
        for text in ("{", "[]", "{}", '{"commit": "' + COMMIT + '", "files": []}',
                     '{"commit": "' + COMMIT + '", "files": [{"from": "x"}]}'):
            with self.subTest(text):
                (self.project / "brand.json").write_text(text, encoding="utf-8")
                code, output = self.run_sync()
                self.assertEqual(code, 2)
                self.assertIn("brand.json", output)

    def test_failed_download_writes_nothing(self):
        with mock.patch.object(sync, "urlopen", side_effect=URLError("offline")):
            code, output = self.run_sync(source=None)
        self.assertEqual(code, 2)
        self.assertIn("offline", output)
        self.assertEqual(self.written(), [])

    def test_downloads_the_tag_of_the_release(self):
        with mock.patch.object(sync, "urlopen", return_value=release(PALETTE, IMAGE)) as opened:
            self.assertEqual(self.run_sync(source=None), (0, ""))
        self.assertEqual(opened.call_args.args[0],
                         "https://codeload.github.com/CodeForFire/brand/tar.gz/refs/tags/v1.0.0")
        self.assertEqual((self.project / "Assets/icon.png").read_bytes(), (ROOT / IMAGE).read_bytes())

    def test_commit_that_is_not_the_release_is_refused(self):
        """GitHub serves commits of forks under this repository's address, so any commit can be pinned."""
        for arguments in ((), ("--check",)):
            for actual in ("b" * 40, None):
                with self.subTest(arguments=arguments, actual=actual), \
                        mock.patch.object(sync, "urlopen", return_value=release(PALETTE, IMAGE, commit=actual)):
                    code, output = self.run_sync(*arguments, source=None)
                    self.assertEqual(code, 2)
                    self.assertIn("v1.0.0", output)
                    self.assertIn(COMMIT, output)
                    self.assertEqual(self.written(), [])

    def test_version_without_a_release_is_explained(self):
        missing = HTTPError("https://codeload.github.com", 404, "Not Found", None, None)
        self.addCleanup(missing.close)
        with mock.patch.object(sync, "urlopen", side_effect=missing):
            code, output = self.run_sync(source=None)
        self.assertEqual(code, 2)
        self.assertIn("no release v1.0.0", output)
        self.assertEqual(self.written(), [])

    def test_damaged_download_writes_nothing(self):
        with mock.patch.object(sync, "urlopen", return_value=io.BytesIO(b"not an archive")):
            self.assertEqual(self.run_sync(source=None)[0], 2)
        self.assertEqual(self.written(), [])

    def test_target_that_cannot_be_a_file_writes_nothing(self):
        (self.project / "folder").mkdir()
        (self.project / "file").write_text("mine", encoding="utf-8")
        for target in ("folder", ".", "file/below", "brand.json"):
            with self.subTest(target):
                self.configure((IMAGE, "first.png"), (PALETTE, target))
                config = (self.project / "brand.json").read_bytes()
                code, output = self.run_sync()
                self.assertEqual(code, 2)
                self.assertIn(target, output)
                self.assertEqual(self.written(), ["file"])
                self.assertEqual((self.project / "brand.json").read_bytes(), config)

    def test_targets_that_collide_are_refused(self):
        for first, second in (("x", "x"), ("x", "x/y"), ("x/y", "x"), ("a/../x", "x"), ("./x", "x")):
            with self.subTest((first, second)):
                self.configure((IMAGE, first), (PALETTE, second))
                self.assertEqual(self.run_sync()[0], 2)
                self.assertEqual(self.written(), [])

    @unittest.skipIf(IGNORES_MODES, "file modes do not keep anybody out here")
    def test_folder_without_write_permission_leaves_everything(self):
        (self.project / "Assets").mkdir()
        (self.project / "Assets/icon.png").write_text("old", encoding="utf-8")
        locked = self.project / "locked"
        locked.mkdir(mode=0o500)
        self.addCleanup(locked.chmod, 0o700)
        self.configure((IMAGE, "Assets/icon.png"), (PALETTE, "new/Dark.axaml"), (PALETTE, "locked/Dark.axaml"))
        self.assertEqual(self.run_sync()[0], 2)
        self.assertEqual((self.project / "Assets/icon.png").read_text(encoding="utf-8"), "old")
        self.assertEqual(self.written(), ["Assets/icon.png"])
        self.assertFalse((self.project / "new").exists())

    def test_failure_halfway_restores_what_was_there(self):
        (self.project / "Assets").mkdir()
        (self.project / "Assets/icon.png").write_text("old", encoding="utf-8")
        self.configure((IMAGE, "Assets/icon.png"), (IMAGE, "Assets/new.png"), (PALETTE, "Theme/Dark.axaml"))
        replace, calls = os.replace, []

        def fails_the_third_time(source, target):
            calls.append(target)
            if len(calls) == 3:
                raise PermissionError("in use")
            replace(source, target)

        with mock.patch.object(os, "replace", fails_the_third_time):
            code, output = self.run_sync()
        self.assertEqual(code, 2)
        self.assertIn("in use", output)
        self.assertEqual((self.project / "Assets/icon.png").read_text(encoding="utf-8"), "old")
        self.assertEqual(self.written(), ["Assets/icon.png"])

    def test_link_in_place_of_the_temporary_file_is_not_followed(self):
        outside = self.project.parent / "outside"
        outside.write_text("theirs", encoding="utf-8")
        link = self.project / ".x.axaml.brand-sync"
        link.symlink_to(outside)
        self.configure((PALETTE, "x.axaml"))
        self.assertEqual(self.run_sync()[0], 2)
        self.assertEqual(outside.read_text(encoding="utf-8"), "theirs")
        self.assertTrue(link.is_symlink())
        self.assertFalse((self.project / "x.axaml").exists())

    def test_target_named_like_a_temporary_file_gets_its_own_content(self):
        for order in ((".x.brand-sync", "x"), ("x", ".x.brand-sync")):
            with self.subTest(order):
                sources = dict(zip(order, (IMAGE, PALETTE)))
                self.configure(*((source, target) for target, source in sources.items()))
                self.assertEqual(self.run_sync()[0], 0)
                self.assertEqual(self.written(), [".x.brand-sync", "x"])
                for target, source in sources.items():
                    self.assertEqual((self.project / target).read_bytes(), (ROOT / source).read_bytes())

    def test_failure_halfway_restores_a_read_only_file(self):
        first = self.project / "first.png"
        first.write_text("old", encoding="utf-8")
        first.chmod(0o444)
        self.configure((IMAGE, "first.png"), (PALETTE, "new/Dark.axaml"))
        replace, calls = os.replace, []

        def fails_the_second_time(source, target):
            calls.append(target)
            if len(calls) == 2:
                raise PermissionError("in use")
            replace(source, target)

        with mock.patch.object(os, "replace", fails_the_second_time):
            code, output = self.run_sync()
        self.assertEqual(code, 2)
        self.assertIn("nothing was changed", output)
        self.assertIn("in use", output)
        self.assertEqual(first.read_text(encoding="utf-8"), "old")
        self.assertEqual(first.stat().st_mode & 0o777, 0o444)
        self.assertEqual(self.written(), ["first.png"])
        self.assertFalse((self.project / "new").exists())

    # Windows refuses to delete a read-only file. Left behind, it would also block the next sync.
    def test_failure_leaves_no_temporary_file_of_a_read_only_target(self):
        target = self.project / "first.png"
        target.write_text("old", encoding="utf-8")
        target.chmod(0o444)
        self.configure((IMAGE, "first.png"))
        unlink = Path.unlink

        def like_windows(path, missing_ok=False):
            if path.exists() and not path.stat().st_mode & 0o200:
                raise PermissionError("read-only")
            unlink(path, missing_ok=missing_ok)

        with mock.patch.object(os, "replace", side_effect=PermissionError("in use")), \
                mock.patch.object(Path, "unlink", like_windows):
            code, output = self.run_sync()
        self.assertEqual(code, 2)
        self.assertIn("nothing was changed", output)
        self.assertEqual(self.written(), ["first.png"])
        self.assertEqual(target.read_text(encoding="utf-8"), "old")
        self.assertEqual(target.stat().st_mode & 0o777, 0o444)

    def test_target_below_a_folder_named_like_a_temporary_file(self):
        for order in (("x", ".x.brand-sync/child"), (".x.brand-sync/child", "x")):
            with self.subTest(order):
                self.configure((IMAGE, order[0]), (PALETTE, order[1]))
                self.assertEqual(self.run_sync()[0], 0)
                self.assertEqual(self.written(), [".x.brand-sync/child", "x"])
                self.assertEqual(self.run_sync("--check")[0], 0)

    def test_one_failed_restore_does_not_stop_the_others(self):
        for name in ("first.png", "second.png"):
            (self.project / name).write_text(f"old {name}", encoding="utf-8")
        self.configure((IMAGE, "first.png"), (IMAGE, "second.png"), (PALETTE, "new/Dark.axaml"))
        replace, calls = os.replace, []

        def fails_the_third_and_fourth_time(source, target):
            calls.append(target)
            if len(calls) in (3, 4):
                raise PermissionError("in use" if len(calls) == 3 else "locked")
            replace(source, target)

        with mock.patch.object(os, "replace", fails_the_third_and_fourth_time):
            code, output = self.run_sync()
        self.assertEqual(code, 2)
        for expected in ("in use", "locked", "first.png"):
            self.assertIn(expected, output)
        self.assertNotIn("nothing was changed", output)
        self.assertNotIn("second.png", output)
        self.assertEqual((self.project / "second.png").read_text(encoding="utf-8"), "old second.png")
        self.assertEqual((self.project / ".first.png.brand-sync").read_text(encoding="utf-8"), "old first.png")
        self.assertEqual(self.written(), [".first.png.brand-sync", "first.png", "second.png"])
        self.assertFalse((self.project / "new").exists())

    def test_ctrl_c_while_writing_waits_until_every_file_is_there(self):
        replace = os.replace

        def replaces_then_ctrl_c(source, target):
            replace(source, target)
            signal.raise_signal(signal.SIGINT)

        handler = signal.getsignal(signal.SIGINT)
        with mock.patch.object(os, "replace", replaces_then_ctrl_c), self.assertRaises(KeyboardInterrupt):
            self.run_sync()
        self.assertEqual(self.written(), ["Assets/icon.png", "Theme/Dark.axaml"])
        self.assertIs(signal.getsignal(signal.SIGINT), handler)

    def test_interrupt_halfway_restores_what_was_there(self):
        replace, calls = os.replace, []

        def interrupted_the_second_time(source, target):
            calls.append(target)
            if len(calls) == 2:
                raise KeyboardInterrupt
            replace(source, target)

        with mock.patch.object(os, "replace", interrupted_the_second_time), self.assertRaises(KeyboardInterrupt):
            self.run_sync()
        self.assertEqual(self.written(), [])

    @unittest.skipIf(IGNORES_MODES, "file modes do not keep anybody out here")
    def test_file_that_cannot_be_read_is_no_difference(self):
        self.run_sync()
        target = self.project / "Theme/Dark.axaml"
        target.chmod(0)
        code, output = self.run_sync("--check")
        self.assertEqual(code, 2)
        self.assertIn("Dark.axaml", output)

    @unittest.skipIf(IGNORES_MODES, "file modes do not keep anybody out here")
    def test_source_that_cannot_be_read_is_explained(self):
        source = self.project.parent / "source"
        (source / "dist").mkdir(parents=True)
        (source / "dist/a.xml").touch(mode=0)
        self.configure(("dist/a.xml", "a.xml"))
        for arguments in ((), ("--check",)):
            with self.subTest(arguments):
                code, output = self.run_sync(*arguments, source=source)
                self.assertEqual(code, 2)
                self.assertIn("a.xml", output)

    def test_connection_cut_during_the_download_is_explained(self):
        response = mock.MagicMock()
        response.__enter__.return_value.read.side_effect = IncompleteRead(b"half")
        with mock.patch.object(sync, "urlopen", return_value=response):
            self.assertEqual(self.run_sync(source=None)[0], 2)

    def test_the_brand_file_decides_what_is_text(self):
        self.configure(("fonts/OFL.txt", "LICENSE-fonts"), (PALETTE, "Dark.AXAML"))
        self.run_sync()
        for name in ("LICENSE-fonts", "Dark.AXAML"):
            path = self.project / name
            path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.assertEqual(self.run_sync("--check")[0], 0)

    def test_dot_slash_in_a_source_works_with_a_download_too(self):
        self.configure((f"./{PALETTE}", "x.axaml"))
        with mock.patch.object(sync, "urlopen", return_value=release(PALETTE)):
            self.assertEqual(self.run_sync(source=None)[0], 0)


if __name__ == "__main__":
    unittest.main()
