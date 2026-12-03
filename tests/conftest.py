import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "data" / "build"
sys.path.insert(0, str(ROOT / "scripts"))


@pytest.fixture(scope="session")
def build():
    """data/build의 JSON 전부. 없으면 먼저 변환 스크립트를 돌리라고 알린다."""
    if not BUILD.exists() or not any(BUILD.glob("*.json")):
        pytest.fail("data/build가 비어 있다 — python scripts/convert_tables.py 먼저")
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(BUILD.glob("*.json"))}
