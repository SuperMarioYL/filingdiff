from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "eval" / "fixtures"))

from make_fixtures import build_all  # noqa: E402


@pytest.fixture(scope="session")
def fixture_paths(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Generate fresh fixture PDFs once per test session."""
    out_dir = tmp_path_factory.mktemp("filingdiff-fixtures")
    return build_all(out_dir)
