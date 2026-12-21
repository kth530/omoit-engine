"""테스트 공통 자료 — 변환 JSON과 0~7단계 기본 추천의 반복 계산을 공유한다."""

import json
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from engine import config

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "data" / "build"
sys.path.insert(0, str(ROOT / "scripts"))


def _configuration():
    """엔진 설정의 현재 값을 복사해 기본 설정과 비교할 수 있게 돌려준다."""
    return deepcopy({key: value for key, value in vars(config).items() if key.isupper()})


_BASELINE_CONFIG = _configuration()


def _baseline_recommender(tables, run):
    """고정 표·기본 설정에서 Request 전체로 결과를 공유하되 반환값은 매번 복사한다."""
    cached = {}

    def get(request):
        """기본 옵션의 추천을 필요할 때 한 번 계산하고 독립된 결과를 돌려준다."""
        # AGENTS 7번: 같은 입력·표·설정만 공유한다. monkeypatch 검사는 실제 엔진을 부른다.
        if _configuration() != _BASELINE_CONFIG:
            raise ValueError("기본 추천 fixture는 변경한 엔진 설정에서 사용할 수 없다")
        if request not in cached:
            cached[request] = run(request, tables)
        return deepcopy(cached[request])

    return get


@pytest.fixture(scope="session")
def baseline_recommend():
    """기본 설정의 속성 검사만 사용하는 추천 함수. 옵션·표·엔진 패치 검사에는 쓰지 않는다."""
    from engine.load import load
    from engine.recommend import recommend

    return _baseline_recommender(deepcopy(load()), recommend)


@pytest.fixture(scope="session")
def build():
    """data/build의 JSON 전부. 없으면 먼저 변환 스크립트를 돌리라고 알린다."""
    if not BUILD.exists() or not any(BUILD.glob("*.json")):
        pytest.fail("data/build가 비어 있다 — python scripts/convert_tables.py 먼저")
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(BUILD.glob("*.json"))}
