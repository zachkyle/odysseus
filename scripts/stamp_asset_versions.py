#!/usr/bin/env python3
"""Stamp static JS import query strings with content hashes.

Every `?v=<token>` on a local JS import (in index.html and in static/js/*.js)
is rewritten to `?v=<sha1 of the target file, first 10 hex chars>`.
Imports without a version query are left alone.
Stale cache-busting tokens are the main cause of "my fix did not load".

Usage:
    stamp_asset_versions.py            # rewrite files
    stamp_asset_versions.py --check    # exit 1 if anything is stale
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
STATIC = REPO / "static"
HTML = STATIC / "index.html"

# matches  'path.js?v=token'  or  "path.js?v=token"  or  ./dir/path.js?v=token
IMPORT_RE = re.compile(
    r"(?P<path>(?:\.{0,2}/)?(?:[\w.-]+/)*[\w.-]+\.js)\?v=(?P<ver>[\w.-]+)"
)


def short_hash(path: Path) -> str:
    """Hash the file's own code, ignoring the version tokens it carries.

    Circular imports (A imports B, B imports A) would otherwise make the
    hashes oscillate forever: rewriting A changes A's hash, which makes B's
    token stale, and so on. Normalizing the tokens first gives a fixed point.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return hashlib.sha1(path.read_bytes()).hexdigest()[:10]
    normalized = IMPORT_RE.sub(lambda m: m.group("path") + "?v=X", text)
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()[:10]


def resolve(base: Path, spec: str) -> Path | None:
    if spec.startswith("/static/"):
        return STATIC / spec[len("/static/"):]
    if spec.startswith("/"):
        return None
    return (base / spec).resolve()


def stamp_file(path: Path, hashes: dict[Path, str], check: bool) -> list[str]:
    text = path.read_text(encoding="utf-8")
    changes: list[str] = []

    def repl(match: re.Match) -> str:
        target = resolve(path.parent if path != HTML else STATIC, match.group("path"))
        if target is None or not target.exists() or target.suffix != ".js":
            return match.group(0)
        if target not in hashes:
            hashes[target] = short_hash(target)
        want = hashes[target]
        if match.group("ver") == want:
            return match.group(0)
        changes.append(f"{path.name}: {match.group('path')} {match.group('ver')} -> {want}")
        return f"{match.group('path')}?v={want}"

    new_text = IMPORT_RE.sub(repl, text)
    if changes and not check:
        path.write_text(new_text, encoding="utf-8")
    return changes


def main() -> int:
    check = "--check" in sys.argv
    js_files = sorted((STATIC / "js").rglob("*.js")) + [STATIC / "app.js"]
    js_files = [p for p in js_files if p.exists()]

    # Rewriting an import changes its file's hash, which invalidates the
    # tokens pointing at that file. Iterate until nothing changes.
    all_changes: list[str] = []
    for _ in range(10):
        hashes = {p.resolve(): short_hash(p) for p in js_files}
        round_changes: list[str] = []
        for path in js_files + [HTML]:
            round_changes.extend(stamp_file(path, hashes, check))
        all_changes.extend(round_changes)
        if not round_changes or check:
            break

    for line in all_changes:
        print(line)
    if check and all_changes:
        print(f"FAIL: {len(all_changes)} stale version token(s)")
        return 1
    print(("checked" if check else "stamped") + f": {len(hashes)} js files, {len(all_changes)} token(s) updated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
