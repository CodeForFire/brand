#!/usr/bin/env python3
"""Copies the CodeForFire brand files into a project, or checks that nobody edited them.

    python3 brand-sync.py            copy the files that brand.json lists
    python3 brand-sync.py --check    change nothing; exit 1 and name every file that differs

This file comes from https://github.com/CodeForFire/brand and stands alone, so that a project can
list it in its own brand.json. Paths there are relative to the folder brand.json is in:

    { "version": "v1.0.0", "commit": "<40 hex digits>",
      "files": [ { "from": "dist/avalonia/Scale.axaml", "to": "src/App/Theme/Scale.axaml" } ] }

"commit" decides what is fetched; "version" is there for people. Exit code 2 means that nothing
was compared or written, and says why.
"""

import argparse
import io
import json
import re
import sys
import tarfile
from pathlib import Path, PurePosixPath
from urllib.request import urlopen

ARCHIVE = "https://codeload.github.com/CodeForFire/brand/tar.gz/{commit}"
MAX_ARCHIVE_BYTES = 100 * 1024 * 1024
TIMEOUT_SECONDS = 60

# Git may check these out with CRLF on Windows, which is not an edit.
TEXT = {".axaml", ".xml", ".css", ".svg", ".txt", ".py", ".json"}


class SyncError(Exception):
    """Nothing can be synced; the message says why."""


def _read_config(path: Path) -> tuple[str, list[tuple[str, str]]]:
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
        commit = config["commit"]
        files = [(entry["from"], entry["to"]) for entry in config["files"]]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SyncError(f"{path.name} cannot be used: {type(error).__name__}: {error}") from error
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise SyncError(f'{path.name}: "commit" has to be a full commit hash of 40 hex digits')
    for name in (name for pair in files for name in pair):
        if not isinstance(name, str) or not name or "\\" in name or ".." in PurePosixPath(name).parts \
                or PurePosixPath(name).is_absolute():
            raise SyncError(f"{path.name}: {name!r} is not a plain relative path")
    return commit, files


def _from_folder(folder: Path, names: list[str]) -> dict[str, bytes]:
    return {name: (folder / name).read_bytes() for name in names if (folder / name).is_file()}


def _from_github(commit: str, names: list[str]) -> dict[str, bytes]:
    try:
        with urlopen(ARCHIVE.format(commit=commit), timeout=TIMEOUT_SECONDS) as response:
            data = response.read(MAX_ARCHIVE_BYTES + 1)
        if len(data) > MAX_ARCHIVE_BYTES:
            raise SyncError("The brand archive is larger than expected")
        found = {}
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            for member in archive:
                name = member.name.partition("/")[2]  # the archive has one folder at the top
                if name in names and member.isfile():
                    found[name] = archive.extractfile(member).read()
        return found
    except (OSError, tarfile.TarError, EOFError) as error:
        raise SyncError(f"The brand files could not be downloaded: {error}") from error


def _targets(root: Path, files: list[tuple[str, str]]) -> dict[str, Path]:
    targets = {}
    for _, name in files:
        targets[name] = (root / name).resolve()
        if not targets[name].is_relative_to(root):  # a link inside the project can point out of it
            raise SyncError(f"{name} is outside the project")
    return targets


def _same(name: str, ours: bytes, theirs: bytes) -> bool:
    if PurePosixPath(name).suffix in TEXT:
        return ours.replace(b"\r\n", b"\n") == theirs.replace(b"\r\n", b"\n")
    return ours == theirs


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Copy the CodeForFire brand files into a project, or check them.")
    parser.add_argument("--check", action="store_true", help="change nothing; exit 1 if a file differs")
    parser.add_argument("--config", type=Path, default=Path("brand.json"), help="default: brand.json")
    parser.add_argument("--source", type=Path, help="a local copy of the brand repository, instead of GitHub")
    options = parser.parse_args(arguments)

    try:
        commit, files = _read_config(options.config)
        targets = _targets(options.config.resolve().parent, files)
        names = [source for source, _ in files]
        brand = _from_folder(options.source, names) if options.source else _from_github(commit, names)
        missing = [name for name in names if name not in brand]
        if missing:
            raise SyncError(f"The brand repository has no {', '.join(missing)} at this commit")
    except SyncError as error:
        print(error, file=sys.stderr)
        return 2

    if not options.check:
        for source, name in files:
            targets[name].parent.mkdir(parents=True, exist_ok=True)
            targets[name].write_bytes(brand[source])
        return 0

    different = [name for source, name in files
                 if not targets[name].is_file() or not _same(name, targets[name].read_bytes(), brand[source])]
    for name in different:
        print(f"{name} differs from the CodeForFire brand", file=sys.stderr)
    if different:
        print("Do not edit these files here: change them in CodeForFire/brand, or run this script "
              "without --check to restore them.", file=sys.stderr)
    return 1 if different else 0


if __name__ == "__main__":
    sys.exit(main())
