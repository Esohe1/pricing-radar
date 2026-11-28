"""Repository paths. All state lives in JSON files inside the repository."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
DATA = Path(os.environ.get("RADAR_DATA_DIR", ROOT / "data"))
SITE_SRC = ROOT / "site"
SITE_OUT = Path(os.environ.get("RADAR_SITE_OUT", ROOT / "_site"))
FIXTURES = ROOT / "tests" / "fixtures"


def data_dir(override: str | os.PathLike | None = None) -> Path:
    return Path(override) if override else DATA
