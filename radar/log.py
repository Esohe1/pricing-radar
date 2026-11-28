"""Structured JSON-lines logging."""
from __future__ import annotations

import json
import sys
import time

_EVENTS: list = []


def log(event: str, level: str = "info", **fields) -> dict:
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "level": level, "event": event}
    rec.update(fields)
    _EVENTS.append(rec)
    try:
        sys.stderr.write(json.dumps(rec, default=str, ensure_ascii=False) + "\n")
    except Exception:  # pragma: no cover - logging must never break a run
        pass
    return rec


def events() -> list:
    return list(_EVENTS)


def reset() -> None:
    _EVENTS.clear()
