#!/usr/bin/env python3
"""Build the manifest for the restricted staged-deploy archive."""
import argparse
import hashlib
import json
from pathlib import Path

def build(root):
    root = root.resolve()
    manifest = root / "deploy/release-manifest.json"
    files = [root / "compose.yaml"]
    for directory in ("site", "deploy"):
        for path in (root / directory).rglob("*"):
            if path.is_symlink() or not (path.is_dir() or path.is_file()):
                raise ValueError("Unsupported package entry")
            if path.is_file() and path != manifest:
                files.append(path)
    result = {}
    for path in sorted(files):
        if path.is_symlink() or not path.is_file():
            raise ValueError("Unsupported package file")
        with path.open("rb") as stream:
            result[path.relative_to(root).as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
    manifest.write_text(json.dumps(result, sort_keys=True) + "\n", encoding="utf-8")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    build(parser.parse_args().root)
