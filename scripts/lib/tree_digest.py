"""Order-independent digest over a directory tree.

Per website-portability/10: for each file hash `<relative-path>\\0<sha256-hex>`,
sort those lines, then hash the concatenation. Two builds producing identical
bytes yield identical digests regardless of filesystem walk order — a digest that
depends on traversal order manufactures false mismatches across platforms.

One implementation, used by both the stamper (scripts/build) and the checker
(scripts/verify), so the two can never drift.
"""

from __future__ import annotations

import hashlib
import pathlib
from typing import Iterable


def file_sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def files(root: pathlib.Path, exclude: Iterable[str] = ()) -> list[pathlib.Path]:
    skip = {str(s) for s in exclude}
    found = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if rel in skip:
            continue
        found.append(path)
    return sorted(found, key=lambda p: p.relative_to(root).as_posix())


def tree_digest(root: pathlib.Path, exclude: Iterable[str] = ()) -> tuple[str, int, int]:
    """Return (sha256-hex, file_count, byte_count) for the tree."""
    lines = []
    total = 0
    paths = files(root, exclude)
    for path in paths:
        rel = path.relative_to(root).as_posix()
        total += path.stat().st_size
        lines.append(f"{rel}\0{file_sha256(path)}\n")
    lines.sort()
    return hashlib.sha256("".join(lines).encode("utf-8")).hexdigest(), len(paths), total
