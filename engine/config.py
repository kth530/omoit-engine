"""구조에 관한 상수. 규칙 값은 여기 두지 않는다.

기온 폭 · 점수 · 정렬 순서 · 색 계수는 모두 `sample_data/settings.json`에서 읽는다.
실제 서비스의 값과 공식은 비공개이고, 저장소에 있는 값은 임의로 정한 샘플이다.
"""

from __future__ import annotations

from pathlib import Path

#: 엔진이 읽는 표 폴더 (다른 폴더를 쓰려면 `load.load(경로)`)
DATA_DIR = Path(__file__).resolve().parent.parent / "sample_data"

#: 한 벌을 이루는 칸 (화면에 보여주는 순서)
SLOTS = ("outer", "top", "bottom", "shoes")

#: 실내에서 벗는 칸
OFF_INDOORS = ("outer",)

#: 낮 최고 기온으로 거르는 칸. 나머지는 아침 최저로 거른다
BY_DAY_HIGH = ("top", "bottom", "shoes")
