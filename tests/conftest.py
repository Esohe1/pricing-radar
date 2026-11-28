import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from radar import paths  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "sources"


@pytest.fixture
def data_dir(tmp_path):
    """Isolated data directory with the approved baselines and manual records only."""
    d = tmp_path / "data"
    for sub in ("baselines", "manual"):
        shutil.copytree(paths.DATA / sub, d / sub)
    return d


@pytest.fixture
def fixtures_dir(tmp_path):
    d = tmp_path / "fixtures"
    shutil.copytree(FIX, d)
    return d
