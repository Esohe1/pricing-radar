"""JSON-file persistence for the historical database.

Layout (under data/):
  baselines/approved_baselines.json   approved provider-supplied baselines (hand-maintained)
  manual/manual_records.json          manual verification records (hand-maintained)
  state/latest.json                   latest successful observation per comparison key + source
  state/history.json                  chronological distinct observations (deduplicated)
  state/events.json                   pricing change events (stable ids)
  state/discrepancies.json            source discrepancies
  state/scan_failures.json            failed source retrievals / extractions
  state/scan_runs.json                run log (attempted / successful)
  state/alerts_sent.json              alert de-duplication ledger
  state/source_registry.json          per-source last attempt / last success / failure streak
  reports/daily/*.json|md, reports/weekly/*.json|md
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from . import paths

STATE_FILES = {
    "latest": ("state/latest.json", dict),
    "history": ("state/history.json", list),
    "events": ("state/events.json", list),
    "discrepancies": ("state/discrepancies.json", list),
    "failures": ("state/scan_failures.json", list),
    "runs": ("state/scan_runs.json", list),
    "alerts": ("state/alerts_sent.json", dict),
    "sources": ("state/source_registry.json", dict),
}

MAX_FAILURES = 2000
MAX_RUNS = 1000


def read_json(path: Path, default: Any) -> Any:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default() if callable(default) else default


def write_json(path: Path, obj: Any) -> None:
    """Atomic write: never leaves a half-written JSON file in the repository."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, indent=2, ensure_ascii=False, sort_keys=False, default=str)
            fh.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class State:
    def __init__(self, data_dir=None):
        self.dir = paths.data_dir(data_dir)
        for name, (rel, typ) in STATE_FILES.items():
            setattr(self, name, read_json(self.dir / rel, typ))

    def save(self) -> None:
        self.failures = self.failures[-MAX_FAILURES:]
        self.runs = self.runs[-MAX_RUNS:]
        self.history.sort(key=lambda o: (o["observed_at"], o["key"]))
        self.events.sort(key=lambda e: (e["observed_at"], e["id"]))
        for name, (rel, _) in STATE_FILES.items():
            write_json(self.dir / rel, getattr(self, name))

    def write(self, rel: str, obj: Any) -> Path:
        p = self.dir / rel
        if isinstance(obj, str):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(obj, encoding="utf-8")
        else:
            write_json(p, obj)
        return p
