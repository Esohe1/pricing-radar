"""Text extraction and value parsing helpers."""
from __future__ import annotations

import re
from typing import Optional

from bs4 import BeautifulSoup


def to_text(raw: str) -> str:
    """HTML (or markdown/plain text) to normalised newline-separated text."""
    if "<html" in raw[:2000].lower() or "<body" in raw[:4000].lower() or "<p>" in raw[:4000]:
        soup = BeautifulSoup(raw, "html.parser")
        for t in soup(["script", "style", "noscript", "svg", "template"]):
            t.decompose()
        raw = soup.get_text("\n")
    raw = raw.replace(" ", " ").replace(" ", " ").replace(" ", " ")
    lines = [" ".join(l.split()) for l in raw.split("\n")]
    return "\n".join(l for l in lines if l)


def flat(text: str) -> str:
    return " ".join(text.split())


def num(s: Optional[str]) -> Optional[float]:
    if s is None:
        return None
    s = s.replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def search(pattern: str, text: str, flags: int = re.I | re.S) -> Optional[re.Match]:
    return re.search(pattern, text, flags)


def snippet(text: str, m: re.Match, pad: int = 40) -> str:
    a, b = max(0, m.start() - pad), min(len(text), m.end() + pad)
    return flat(text[a:b])


def contains(text: str, phrase: str) -> Optional[str]:
    """Return a short evidence snippet if ``phrase`` (regex) appears, else None."""
    m = re.search(phrase, text, re.I)
    return snippet(text, m, 60) if m else None
