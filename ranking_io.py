"""Parse ranking.txt-style numbered lists."""

from __future__ import annotations

import re
from pathlib import Path

_LINE_RE = re.compile(r"^\s*(?:\d+\.\s*)?(.+?)\s*$")


def parse_ranking_file(path: Path | str) -> list[str]:
    text = Path(path).read_text(encoding="utf-8")
    return parse_ranking_text(text)


def parse_ranking_text(text: str) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = _LINE_RE.match(line)
        if not match:
            continue
        name = match.group(1).strip()
        key = name.casefold()
        if not name or key in seen:
            continue
        seen.add(key)
        names.append(name)
    return names
