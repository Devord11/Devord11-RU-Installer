# -*- coding: utf-8 -*-
"""Оформление текста описания релиза GitHub для окна «Что нового»."""
from __future__ import annotations

import re

_HEADING_RE = re.compile(r"^#{1,6}\s+(.*)$")
_BULLET_RE = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")


def plain_text(body: str) -> str:
    """Превращает Markdown-описание релиза в аккуратный обычный текст."""
    text = str(body or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return ""
    text = _IMAGE_RE.sub(r"\1", text)
    text = _LINK_RE.sub(r"\1 (\2)", text)
    lines: list[str] = []
    for raw in text.split("\n"):
        line = raw.rstrip()
        stripped = line.strip()
        if stripped in ("---", "***", "___"):
            continue
        heading = _HEADING_RE.match(stripped)
        if heading:
            line = heading.group(1).strip()
        line = line.replace("**", "").replace("__", "").replace("`", "")
        bullet = _BULLET_RE.match(line)
        if bullet:
            line = f"{bullet.group(1)}• {bullet.group(2)}"
        lines.append(line)
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned
