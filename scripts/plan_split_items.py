#!/usr/bin/env python3
"""T-124 세분화 아이템을 01 · 05에 넣는 `edit_excel.py` 계획 JSON을 만든다 (엑셀은 읽기만 한다).

왜 JSON을 손으로 안 쓰고 만드나: 셀 주소를 적어 두면 01이 바뀔 때 조용히 어긋난다.
이 스크립트는 **원형 행과 마지막 행을 표에서 찾아** 주소를 그때그때 계산하고,
찾던 것이 없으면 멈춘다.

쓰는 법 (**장원의 13개 아이템 작업이 머지된 뒤에** 돌린다)
    python scripts/plan_split_items.py > /tmp/split.json
    python scripts/edit_excel.py /tmp/split.json --dry-run    # 계획 확인
    python scripts/edit_excel.py /tmp/split.json              # 실제 적용
    python scripts/convert_tables.py                          # 다시 변환하고 커밋

넣는 것은 `docs/clothing-split-design.md` 6-A · 6-C의 확정안 **7종**이다 — 니트 3종(헨리넥 ·
하프집업 · 카라) · 와이드 데님과 기모 짝 · 긴 카고와 기모 짝을 원형에서 복사하고,
`얇은 니트`는 이름 · 검색어만 고친다. **스타일 태그와 조합은 02에 있다**
(이 스크립트는 01과 05만 만든다).

후속 T-133 · T-134의 와이드 슬랙스 · 코듀로이 팬츠와 T-135의 기모 2종도 같은 방식으로
넣는다. 기모 2종의 02 태그는 비기모 짝에서 읽어 적용한다 (T-129).

**7종 모두 '일반' 후보다** (2026-12-18 회의 2번): 6-A는 T-105 선례를 따라 `대안 전용 카드` ·
`별도 후보 예산` · `추가 코디 전용`으로 묶자고 했는데, 회의에서 **대표 코디에도 섞여 나오게**
하기로 정했다. 그래서 그 세 칸을 쓰지 않는다 — 대신 **02에 모든 짝을 복제해야** 후보로
올라온다 (상하의 · 아우터 × 상의 · 상의 두 겹 · 하의 × 신발 · 기모 짝). 대안 전용일 때처럼
"그 카드의 짝만" 넣는 것으로는 모자란다.

**01과 05를 같이 고친다** (T-125): 주력 색 · 보조 색은 01에서 갈라져 나가 `05_item_colors.xlsx`에
있으므로, 아이템을 더하면 05에도 같은 ID로 줄을 만들어야 한다 (한쪽에만 있으면
`convert/checks.py`의 `_check_item_colors`가 변환을 멈춘다). 색 값은 01에서와 같은 방식으로
**원형 줄을 통째로 복사해** 가져온다. 이름을 고칠 때도 05의 `종류`를 같이 고친다 —
05의 이름이 01과 다르면 역시 변환이 멈춘다.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
BOOK = ROOT / "data" / "source" / "01_weather_items.xlsx"
SHEET = "아이템 속성"
BOOK_COLORS = ROOT / "data" / "source" / "05_item_colors.xlsx"      # T-125
SHEET_COLORS = "아이템 색"

#: 원형에서 복사한 뒤 덮어쓸 칸. 열은 이름으로 찾는다 (주소를 적지 않는다).
#: 기온 · clo · 성별 · 묶음 · 기본템은 **원형 값을 그대로 쓴다** (T-105 선례) — 복사로 끝난다.
#: 색도 마찬가지인데, 05 '아이템 색'의 원형 줄을 복사하는 것으로 따라온다 (T-125).
#: `대안 전용 카드` 계열 세 칸은 **덮어쓰지 않는다** — 7종 모두 일반 후보다 (12/18 회의 2번).
NEW_ITEMS = [
    {
        "prototype": "얇은 니트",
        "cells": {
            "종류": "헨리넥 니트",
            "표시 이름": "헨리넥 니트",
            "검색어": "헨리넥 니트",
            "점수 출처": "추정(T-124 · T-105 방식): 얇은 니트의 기온 · clo 차용. "
                     "넥 모양별 보온력 실측 아님",
            "메모": "무신사 '헨리넥 니트' 1,769건 (12/17 확인)",
        },
    },
    {
        "prototype": "얇은 니트",
        "cells": {
            "종류": "하프집업 니트",
            "표시 이름": "하프집업 니트",
            "검색어": "하프집업 니트",
            "점수 출처": "추정(T-124 · T-105 방식): 얇은 니트의 기온 · clo 차용. "
                     "최고 19℃ — 하프집업 맨투맨(T-95)의 지퍼 근거는 빌리지 않는다 "
                     "(니트는 도톰한 편직이 많다). 검수에서 봄이 부족하면 재검토",
            "메모": "무신사 '하프집업 니트' 2,025건 (12/17 확인)",
        },
    },
    {
        "prototype": "얇은 니트",
        "cells": {
            "종류": "카라 니트",
            "표시 이름": "카라 니트",
            "검색어": "카라 니트",
            "점수 출처": "추정(T-124 · T-105 방식): 얇은 니트의 기온 · clo 차용. "
                     "깃 모양별 보온력 실측 아님",
            "메모": "무신사 '카라 니트' 19,860건 (12/18 확인). "
                    "프레피 상의와 가을 · 겨울 깃 있는 상의 공백을 메운다 (6-C)",
        },
    },
    {
        "prototype": "데님 팬츠",
        "cells": {
            "종류": "와이드 데님 팬츠",
            "표시 이름": "와이드 데님 팬츠",
            "검색어": "와이드 데님 팬츠",
            "점수 출처": "추정(T-124 · T-105 방식): 데님 팬츠의 기온 · clo · 묶음 차용. "
                     "핏별 보온력 실측 아님",
            "메모": "무신사 '와이드 데님 팬츠' 18,380건 (12/17 확인). "
                    "'와이드 데님'(19,218)보다 비(非)데님 잡음이 적다",
        },
    },
    {
        "prototype": "코튼 팬츠 · 치노",
        "cells": {
            "종류": "코듀로이 팬츠",
            "표시 이름": "코듀로이 팬츠",
            "검색어": "코듀로이 팬츠",
            "최고℃": 22,
            "점수 출처": "추정(T-134 · T-105 방식): 코튼 팬츠 · 치노의 clo · 묶음 차용. "
                     "**최고 기온만 33 → 22℃로 낮췄다** — 골덴은 겨울 소재라 원형의 "
                     "33℃를 물려받으면 한여름에 나온다 (T-132와 같은 이유). 실측 아님",
            "메모": "T-134 (12/20 결정). 프레피 하의가 치노 6줄 1종뿐이라 그 칸을 "
                    "건드리는 유일한 후보였다 (후보 8개 측정). "
                    "태그는 원형 복사가 아니라 레트로 · 캐주얼 · 프레피 (T-129 원칙)",
        },
    },
    {
        "prototype": "슬랙스",
        "cells": {
            "종류": "와이드 슬랙스",
            "표시 이름": "와이드 슬랙스",
            "검색어": "와이드 슬랙스",
            "점수 출처": "추정(T-124 · T-105 방식): 슬랙스의 기온 · clo · 묶음 차용. "
                     "핏별 보온력 실측 아님",
            "메모": "T-133 (12/20 결정). '깔끔' 하의가 슬랙스 24 · 롱스커트 3 · 큐롯 1로 "
                    "슬랙스에 쏠려 있어 그 칸을 나눈다 — 후보 8개를 잰 결과 대표 11줄로 "
                    "가장 셌고 카드 × 칸 5종을 6 → 8로 올렸다. "
                    "태그는 원형 복사가 아니라 미니멀 · 시크 · 캐주얼 (T-129 원칙)",
        },
    },
    {
        "prototype": "기모 데님 팬츠",
        "cells": {
            "종류": "기모 와이드 데님 팬츠",
            "표시 이름": "기모 와이드 데님 팬츠",
            "검색어": "기모 와이드 데님 팬츠",
            "점수 출처": "추정(T-124 · T-105 방식): 기모 데님 팬츠의 기온 · clo · 묶음 차용. "
                     "핏별 보온력 실측 아님",
            "메모": "'와이드 데님 팬츠'의 기모 짝 (2026-12-18 회의 확정). "
                    "02 '기모 짝'도 원형과 같은 수로 더한다",
        },
    },
    {
        "prototype": "코튼 팬츠 · 치노",
        "cells": {
            "종류": "긴 카고 팬츠",
            "표시 이름": "긴 카고 팬츠",
            "검색어": "카고 팬츠",
            "점수 출처": "추정(T-124 · T-105 방식): 코튼 팬츠 · 치노의 기온 · clo · 묶음 차용. "
                     "주머니 · 원단별 보온력 실측 아님",
            "메모": "무신사 '카고 팬츠' 17,891건 (12/18 확인). 이름에 '긴'을 붙여 "
                    "'카고 반바지'(I108)와 가른다 — 검색어는 건수가 정확한 '카고 팬츠'를 쓴다",
        },
    },
    {
        "prototype": "기모 코튼 팬츠 · 치노",
        "cells": {
            "종류": "기모 카고 팬츠",
            "표시 이름": "기모 카고 팬츠",
            "검색어": "기모 카고 팬츠",
            "점수 출처": "추정(T-124 · T-105 방식): 기모 코튼 팬츠 · 치노의 기온 · clo · 묶음 차용. "
                     "주머니 · 원단별 보온력 실측 아님",
            "메모": "'긴 카고 팬츠'의 기모 짝 (2026-12-18 회의 확정). "
                    "02 '기모 짝'도 원형과 같은 수로 더한다",
        },
    },
    {
        "prototype": "기모 슬랙스",
        "cells": {
            "종류": "기모 와이드 슬랙스",
            "표시 이름": "기모 와이드 슬랙스",
            "검색어": "기모 와이드 슬랙스",
            "점수 출처": "추정(T-135 · T-105 방식): 기모 슬랙스의 기온 · clo · 묶음 차용. "
                     "핏별 보온력 실측 아님",
            "메모": "T-135: 와이드 슬랙스의 기모 짝. 02 기존 세분화 행의 기모 참조도 갱신한다. "
                    "태그는 비기모 짝과 같은 미니멀 · 시크 · 캐주얼 (T-129 원칙)",
        },
    },
    {
        "prototype": "기모 코튼 팬츠 · 치노",
        "cells": {
            "종류": "기모 코듀로이 팬츠",
            "표시 이름": "기모 코듀로이 팬츠",
            "검색어": "기모 코듀로이 팬츠",
            "점수 출처": "추정(T-135 · T-105 방식): 기모 코튼 팬츠 · 치노의 기온 · clo · 묶음 차용. "
                     "원단별 보온력 실측 아님",
            "메모": "T-135: 코듀로이 팬츠의 기모 짝. 02 기존 세분화 행의 기모 참조도 갱신한다. "
                    "태그는 비기모 짝과 같은 레트로 · 캐주얼 · 프레피 (T-129 원칙)",
        },
    },
]

#: 아이템을 더하지 않고 **'표시 이름'만 채우는 것** (6-E · T-100). 표 이름(`종류`)은 그대로 둔다 —
#: 02 조합 · 테스트의 키라 함부로 못 바꾼다 (AGENTS 4번). 대표 0/90이다: 결과 비교는
#: `칸:이름:색`으로 하고, `표시 이름`을 채워도 `search_text()`가 쓰는 값은 그대로다
#: (`load.py` — `display_label`이 없을 때 쓰는 `config.DISPLAY_NAME`에 이 아이템들이 없어서다).
#:
#: **`스타킹 · 타이츠` · `기모 스타킹 · 타이츠`는 뺐다** — 그 둘은 `config.DISPLAY_NAME`에 있어서
#: 표시 이름을 채우면 검색어가 '스타킹' → '타이츠'로 바뀐다 (`load.py`의 같은 줄). 결정 필요.
#: **`두꺼운 니트`도 뺐다** — `케이블 니트`는 꽈배기 무늬라 범위가 좁아진다 (12/19 태현).
DISPLAY_NAMES = {
    "반소매 · 민소매 원피스": "반팔 원피스",
    "긴소매 원피스": "롱슬리브 원피스",
    "민소매 · 나시 (남성)": "나시",          # 성별은 01 '성별' 칸이 가른다
    "민소매 · 나시 (여성)": "나시",
    "카라 · 피케 티셔츠": "피케 티셔츠",
    "코튼 팬츠 · 치노": "치노 팬츠",
    "트레이닝 · 조거 팬츠": "조거 팬츠",
    "미디 · 플리츠 스커트": "플리츠 스커트",
    "샌들 · 슬라이드": "샌들",
    "플랫 · 메리제인": "메리제인",
    "펌프스 · 뮬": "펌프스",
    "바람막이 · 아노락": "바람막이",         # 분리는 미뤘고 표시만 맞춘다
    "오버셔츠 · 셔츠 재킷": "셔츠 재킷",
    "히트텍 · 발열 내의": "발열 내의",        # '히트텍'은 유니클로 상표다
    "클래식 로우 스니커즈": "로우탑 스니커즈",   # 6-E ㉠ (나) — I105는 그대로 둔다
}

#: 검색어만 바꾸는 것 (6-E '바꿀 것 — 검색어'). 무신사 건수는 2026-12-17~18에 확인했다.
#: `바시티 재킷`의 `단색`과 `겨울 미니 스커트`의 `울`, `로우 프로파일 스니커즈`는 **그대로 둔다**.
SEARCH_TERMS = {
    "테니스 스커트": "테니스 스커트",         # 속바지 6건 → 765건
    "퍼프 반팔 블라우스": "퍼프 블라우스",      # 367 → 963
    "치노 반바지": "코튼 반바지",            # 348 → 2,402 (확신 중간 — 형태 확인 필요)
    "카고 반바지": "카고 반바지",            # 나일론 631 → 3,779
    "숏 더플 코트": "더플 코트",            # 46 → 748, 성별은 01 '성별' 칸이 막는다
    "오버셔츠 · 셔츠 재킷": "셔츠 자켓",      # 셔켓 1,722 → 3,500
    "카라 · 피케 티셔츠": "폴로 티셔츠",       # 14,625 → 15,077 (확신 낮음 — 이득이 작다)
    "클래식 로우 스니커즈": "로우탑 스니커즈",   # 코트 318 → 9,697
}

#: 아이템을 더하지 않고 이름 · 검색어만 고치는 것 (7장 ①-(가) — 대표 0/90).
RENAMES = [
    {"prototype": "얇은 니트",
     "cells": {"종류": "라운드넥 니트", "표시 이름": "라운드넥 니트",
               "검색어": "라운드넥 니트",
               "메모": "T-124: 검색어가 '니트'라 어떤 니트인지 안 알려 줬다. "
                       "무신사 '라운드넥 니트' 15,480건 · '크루넥 니트' 3,150건 (12/17 확인)"}},
]


def _fail(msg: str) -> None:
    sys.exit(f"plan_split_items: {msg}\n  01 · 05가 바뀌었으면 이 스크립트를 지금 표에 맞춘다.")


def _read(book: Path, sheet: str, key_col: int
          ) -> tuple[dict[str, int], dict[str, int], dict[str, str], int,
                     dict[tuple[str, int], object]]:
    """표를 열어 (열 이름 → 열 번호, `key_col` 값 → 행 번호, `key_col` 값 → ID, 마지막 행,
    (열 이름, 행) → 지금 값)을 준다.

    01 '아이템 속성'과 05 '아이템 색'은 둘 다 1행 묶음 제목 · **2행 열 이름 ·
    3행 설명 줄 · 4행부터 데이터**라 같은 방식으로 읽는다. `key_col`은 0부터 센다.
    """
    ws = load_workbook(book, read_only=True, data_only=True)[sheet]
    grid = [list(r) for r in ws.iter_rows(values_only=True)]

    col: dict[str, int] = {}
    for j, name in enumerate(grid[1], 1):
        if name:
            col.setdefault(str(name).replace("\n", " ").strip(), j)

    rows: dict[str, int] = {}
    ids: dict[str, str] = {}
    last = 3
    for i, row in enumerate(grid[3:], start=4):
        if not row[0]:
            break
        rows[str(row[key_col])] = i
        ids[str(row[key_col])] = str(row[0])
        last = i
    if len(rows) < 100:
        _fail(f"'{sheet}'에서 아이템을 {len(rows)}개만 읽었다 (109개 안팎이어야 한다)")
    vals = {(name, i): grid[i - 1][j - 1]
            for name, j in col.items() for i in range(4, last + 1)}
    return col, rows, ids, last, vals


def _addr(col: dict[str, int], sheet: str, name: str, row: int) -> str:
    if name not in col:
        _fail(f"'{sheet}'에 '{name}' 열이 없다")
    return f"{get_column_letter(col[name])}{row}"


def main() -> None:
    col, rows, ids, last, grid = _read(BOOK, SHEET, key_col=2)   # 01: 종류(C)로 찾는다
    # 05는 ID가 연결 키다 (T-125). 줄 순서는 01과 달라도 된다
    col5, rows5, _, last5, _vals5 = _read(BOOK_COLORS, SHEET_COLORS, key_col=0)

    last_col = max(col.values())
    last_col5 = max(col5.values())
    next_id = max(int(v[1:]) for v in ids.values()) + 1
    ops: list[dict] = []
    ops5: list[dict] = []

    # 개명을 이미 적용했으면 원형을 새 이름으로 찾는다 ('얇은 니트' → '라운드넥 니트')
    renamed = {spec["prototype"]: spec["cells"]["종류"] for spec in RENAMES}

    def prototype(spec: dict) -> tuple[int, int]:
        """원형의 01 행 · 05 행. 둘 중 하나라도 없으면 멈춘다."""
        name = spec["prototype"]
        if name not in rows and renamed.get(name) in rows:
            name = renamed[name]
        src = rows.get(name) or _fail(f"원형 '{name}'을 '{SHEET}'에서 못 찾았다")
        item_id = ids.get(name) or _fail(f"원형 '{name}'의 ID를 못 읽었다")
        src5 = rows5.get(item_id) or _fail(
            f"원형 '{name}'({item_id})이 '{SHEET_COLORS}'에 없다 (01과 05를 같이 고치세요)")
        return src, src5

    # 6-E 이름 정리 — 아이템을 더하지 않으므로 05는 건드리지 않는다 ('종류'가 안 바뀐다)
    for table, column in ((DISPLAY_NAMES, "표시 이름"), (SEARCH_TERMS, "검색어")):
        for name, value in table.items():
            if name not in rows and renamed.get(name) in rows:
                name = renamed[name]
            row = rows.get(name) or _fail(f"'{name}'을 '{SHEET}'에서 못 찾았다")
            if (grid.get((column, row)) or None) == value:
                continue                     # 이미 들어가 있다 — 다시 돌려도 쌓이지 않게
            ops.append({"op": "set", "sheet": SHEET,
                        "cell": _addr(col, SHEET, column, row), "value": value})

    for spec in [s for s in RENAMES if s["cells"]["종류"] not in rows]:
        src, src5 = prototype(spec)
        for name, value in spec["cells"].items():
            ops.append({"op": "set", "sheet": SHEET,
                        "cell": _addr(col, SHEET, name, src), "value": value})
        # 05의 '종류'도 같이 고친다 — 01과 다르면 변환이 멈춘다 (T-125)
        ops5.append({"op": "set", "sheet": SHEET_COLORS,
                     "cell": _addr(col5, SHEET_COLORS, "종류", src5),
                     "value": spec["cells"]["종류"]})

    todo = [spec for spec in NEW_ITEMS if spec["cells"]["종류"] not in rows]
    for n, spec in enumerate(todo):
        src, src5 = prototype(spec)
        new_id = f"I{next_id + n}"
        dst = last + 1 + n
        # 줄마다 서식이 다르므로 원형 행을 통째로 복사한 뒤 다른 칸만 덮어쓴다
        ops.append({"op": "copy_row", "sheet": SHEET, "src": src, "dst": dst,
                    "last_col": last_col})
        ops.append({"op": "set", "sheet": SHEET,
                    "cell": _addr(col, SHEET, "ID", dst), "value": new_id})
        # T-128: 가문 키 — **원형의 아이템 ID**를 적는다. 이 칸이 비어 있으면 7단계가
        # 가문을 못 찾아 동점에서 늘 짝 ID 순서로 져, 새 아이템이 영영 안 나온다.
        # (이 스크립트는 T-128보다 먼저 만들어져서 T-124 7종은 손으로 채웠다.)
        ops.append({"op": "set", "sheet": SHEET,
                    "cell": _addr(col, SHEET, "세분화 원형", dst),
                    "value": grid.get(("ID", src)) or _fail(
                        f"원형 '{spec['prototype']}'의 ID를 못 찾았다")})
        for name, value in spec["cells"].items():
            # 숫자 칸은 숫자로 넣는다 — 문자열로 들어가면 수식 · 정렬이 조용히 틀린다
            op = {"op": "set", "sheet": SHEET,
                  "cell": _addr(col, SHEET, name, dst), "value": value}
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                op["kind"] = "n"
            ops.append(op)

        # 05: 같은 ID로 줄을 만든다. 주력 색 · 보조 색은 원형 복사로 따라온다
        dst5 = last5 + 1 + n
        ops5.append({"op": "copy_row", "sheet": SHEET_COLORS, "src": src5, "dst": dst5,
                     "last_col": last_col5})
        ops5.append({"op": "set", "sheet": SHEET_COLORS,
                     "cell": _addr(col5, SHEET_COLORS, "ID", dst5), "value": new_id})
        ops5.append({"op": "set", "sheet": SHEET_COLORS,
                     "cell": _addr(col5, SHEET_COLORS, "종류", dst5),
                     "value": spec["cells"]["종류"]})

    json.dump([{"file": str(BOOK.relative_to(ROOT)), "ops": ops},
               {"file": str(BOOK_COLORS.relative_to(ROOT)), "ops": ops5}],
              sys.stdout, ensure_ascii=False, indent=2)
    print()
    protos = sorted({renamed.get(s['prototype'], s['prototype']) for s in todo} & set(rows))
    print(f"# 원형 행: "
          f"{', '.join(f'{k}={rows[k]}(01) · {rows5[ids[k]]}(05)' for k in protos)}"
          f" · 마지막 행 01 {last} · 05 {last5}"
          f" · 더할 아이템 {len(todo)}개"
          + (f" · 새 ID I{next_id}~I{next_id + len(todo) - 1}" if todo else ""),
          file=sys.stderr)


if __name__ == "__main__":
    main()
