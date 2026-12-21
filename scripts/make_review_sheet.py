#!/usr/bin/env python3
"""대표 상황 30개를 엔진에 돌려 검수용 엑셀을 만든다 (engine-design 7장).

쓰는 법:
    python scripts/make_review_sheet.py            # review/engine_v0_review.xlsx
    python scripts/make_review_sheet.py --no-pc    # 퍼컬을 모두 '모름'으로 → _no_pc.xlsx
    python scripts/make_review_sheet.py <경로>      # 다른 곳에 쓰기 (테스트용)

두 사람이 '이상함' 칸에 O를 찍고 무엇이 이상한지 적는다. 고칠 곳이 엔진인지
표(엑셀)인지 나눠 적으면 반영할 때 섞이지 않는다.

상황 30개 = 기온 구간 11개 전부 × 성별 2 × 피부 밝기 3 · 퍼스널컬러 4계절 + 모름
× 선호 스타일. 비 · 눈과 일교차 큰 날도 넣었다. 같은 입력이면 같은 시트가 나온다.
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.writer.excel import ExcelWriter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 엑셀에 적히는 '만든 시각'. 현재 시각을 쓰면 같은 내용도 매번 바이트가 달라진다.
STAMP = datetime(2026, 1, 1)

from engine import config, load                      # noqa: E402
from engine.recommend import Request, recommend      # noqa: E402
import review_notes                                  # noqa: E402

OUT = ROOT / "review" / "engine_v0_review.xlsx"
OUT_NO_PC = ROOT / "review" / "engine_v0_review_no_pc.xlsx"

# 대표 상황 30개 — (기온 최저, 최고, 성별, 피부 밝기, 퍼스널컬러, 선호 스타일, 비·눈)
SITUATIONS = [
    (-15, -10, "여성", "밝은 피부", "모름", (), False),
    (-15, -8, "남성", "어두운 피부", "겨울쿨", ("미니멀",), False),
    (-5, 2, "여성", "중간 피부", "가을웜", (), False),
    (-5, 3, "남성", "밝은 피부", "모름", ("캐주얼",), False),
    (2, 6, "여성", "어두운 피부", "모름", ("스트릿",), False),
    (2, 8, "남성", "중간 피부", "봄웜", ("아메카지",), False),
    (6, 10, "여성", "밝은 피부", "여름쿨", ("페미닌",), False),
    (6, 12, "남성", "어두운 피부", "모름", (), False),
    (6, 17, "여성", "중간 피부", "모름", ("캐주얼",), False),       # 일교차 11℃
    (10, 13, "남성", "밝은 피부", "겨울쿨", ("포멀",), False),
    (10, 14, "여성", "어두운 피부", "모름", ("시크",), False),
    (10, 15, "남성", "중간 피부", "모름", (), True),                # 비 · 눈
    (14, 18, "여성", "밝은 피부", "봄웜", ("걸리시",), False),
    (14, 19, "남성", "어두운 피부", "모름", ("댄디",), False),
    (14, 24, "여성", "중간 피부", "여름쿨", (), False),             # 일교차 10℃
    (18, 21, "남성", "밝은 피부", "모름", ("스포티",), False),
    (18, 22, "여성", "어두운 피부", "가을웜", ("미니멀",), False),
    (18, 23, "남성", "중간 피부", "모름", ("레트로",), False),
    (21, 24, "여성", "밝은 피부", "모름", ("프레피",), False),
    (21, 25, "남성", "어두운 피부", "봄웜", (), False),
    (21, 26, "여성", "중간 피부", "모름", ("고프코어",), True),     # 비 · 눈
    (24, 28, "남성", "밝은 피부", "겨울쿨", ("캐주얼",), False),
    (24, 29, "여성", "어두운 피부", "모름", ("걸리시", "캐주얼"), False),
    (24, 30, "남성", "중간 피부", "여름쿨", ("미니멀", "포멀"), False),
    (29, 33, "여성", "밝은 피부", "모름", (), False),
    (29, 34, "남성", "어두운 피부", "가을웜", ("스트릿",), False),
    (29, 35, "여성", "중간 피부", "봄웜", ("페미닌",), False),
    (36, 39, "남성", "밝은 피부", "모름", ("스포티",), False),
    (36, 40, "여성", "어두운 피부", "여름쿨", (), False),
    (36, 41, "남성", "중간 피부", "모름", ("캐주얼",), False),
]

SLOT_LABEL = {
    "outer": "아우터",
    "top": "상의",
    "inner": "이너",
    "bottom": "하의",
    "dress": "원피스",
    "shoes": "신발",
    "legwear": "레그웨어",
    "acc": "소품",
    "hat": "모자",
}
SLOT_ORDER = ("outer", "top", "inner", "dress", "bottom", "legwear", "shoes", "acc", "hat")

HEAD_FILL = PatternFill("solid", fgColor="D9E1F2")
CHECK_FILL = PatternFill("solid", fgColor="FFF2CC")
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def situations(*, no_pc: bool = False) -> list[tuple]:
    """상황 30개. no_pc면 퍼스널컬러를 모두 '모름'으로 돌린다 (검수 순서용).

    '모름'은 '색 규칙 없음'이 아니다 — 04 퍼스널컬러표의 4계절 표 대신
    **피부 밝기 표**를 쓴다 (P1 · P2 · D-05). 피부 밝기는 필수 입력이다.
    """
    if not no_pc:
        return list(SITUATIONS)
    return [s[:4] + ("모름",) + s[5:] for s in SITUATIONS]


class _FixedTimeZip(ZipFile):
    """항목 시각을 STAMP로 고정한 zip (xlsx는 zip이다)."""

    def _fix(self, name):
        """이름이든 ZipInfo든 시각이 STAMP인 ZipInfo로 만든다."""
        when = STAMP.timetuple()[:6]
        if isinstance(name, str):
            info = ZipInfo(name, date_time=when)
            info.compress_type = self.compression
            info.external_attr = 0o600 << 16
            return info
        name.date_time = when
        return name

    def writestr(self, zinfo_or_arcname, data, *args, **kwargs):
        """openpyxl이 한 번에 쓰는 파일 (시트 말고 전부)."""
        return super().writestr(self._fix(zinfo_or_arcname), data, *args, **kwargs)

    def open(self, name, mode="r", *args, **kwargs):
        """openpyxl이 흘려 쓰는 파일 (시트 xml)."""
        return super().open(self._fix(name) if mode == "w" else name,
                            mode, *args, **kwargs)


def _save_stable(book: Workbook, out: Path) -> None:
    """만든 시각을 고정값으로 박아 저장한다 — 같은 내용이면 같은 바이트가 나오게.

    `book.save()`는 저장 직전에 '고친 시각'을 현재 시각으로 덮어쓰고, zip 항목마다
    현재 시각도 넣는다. 그러면 내용이 같아도 다시 뽑을 때마다 git diff가 생긴다
    (scripts/AGENTS '같은 엑셀이면 같은 바이트'). 둘 다 STAMP로 고정해 저장한다.
    """
    book.properties.created = book.properties.modified = STAMP
    with _FixedTimeZip(out, "w", ZIP_DEFLATED, allowZip64=True) as archive:
        ExcelWriter(book, archive).save()


def main(out: Path | None = None, *, no_pc: bool = False) -> int:
    """상황 30개를 엔진에 돌려 검수용 엑셀 한 벌(시트 4장)을 쓴다.

    같은 엑셀 · 같은 코드면 같은 시트가 나온다 (AGENTS 7번) — 엔진을 고치면 다시
    뽑아 커밋한다 (tests/test_review.py가 커밋된 시트와 대조한다).
    """
    out = out or (OUT_NO_PC if no_pc else OUT)
    tables = load.load()
    results = [(i, s, recommend(_request(s), tables))
               for i, s in enumerate(situations(no_pc=no_pc), start=1)]
    write_review_sheet(out, tables, results, no_pc=no_pc)

    rows = sum(len(r["outfits"]) for _, _, r in results)
    where = out.relative_to(ROOT) if out.is_relative_to(ROOT) else out
    print(f"{where} — 상황 {len(SITUATIONS)}개 · 코디 {rows}개")
    return 0


def write_review_sheet(out: Path, tables, results: list[tuple[int, tuple, dict]], *,
                       no_pc: bool = False) -> None:
    """계산한 상황별 추천과 현재 CSV 메모로 검수 시트를 생성한다."""
    book = Workbook()
    _guide(book.active, tables, no_pc=no_pc)
    _situations(book.create_sheet("상황 30개"), [s for _, s, _ in results])
    _outfits(book.create_sheet("코디"), results)
    _items(book.create_sheet("아이템 · 검색어"), results)

    out.parent.mkdir(parents=True, exist_ok=True)
    _save_stable(book, out)


def _note_cells(notes: dict, number: int, slot: int, by_slot: dict) -> list[str]:
    """노란 칸 다섯 개 — `review/case_notes.csv`에 적어 둔 케이스 메모를 넣는다.

    메모를 적을 때의 코디가 지금과 다르면 '무엇이 이상한지' 뒤에 그 코디를 붙인다 —
    그 메모가 지금 코디에 대한 것인지 사람이 판단할 수 있게.
    """
    note = notes.get((number, slot))
    if not note:
        return ["", "", "", "", ""]
    what = str(note.get("무엇이 이상한지", "") or "")
    before = str(note.get("메모를 적을 때의 코디", "") or "").strip()
    now = " + ".join(" · ".join(by_slot.get(slot, []))
                     for slot in ("outer", "top", "inner", "dress", "bottom")
                     if by_slot.get(slot))
    if before and _plain(before) != _plain(now):
        what = (what + "\n(메모를 적을 때의 코디: " + before + ")").strip()
    return [str(note.get("이상함", "") or ""), what,
            str(note.get("고칠 곳 (엔진 / 표)", "") or ""),
            str(note.get("태현", "") or ""), str(note.get("장원", "") or "")]


def _plain(text: str) -> str:
    """코디 글자를 느슨하게 비교하려고 띄어쓰기 · 줄바꿈 · 구분자를 지운다."""
    return "".join(text.split()).replace("·", "").replace("+", "")


def _request(situation) -> Request:
    """상황 묶음(기온 · 성별 · 피부 · 퍼컬 · 스타일 · 비 · 눈) → 엔진 입력 Request."""
    temp_min, temp_max, sex, skin, personal_color, styles, wet = situation
    return Request(temp_min=temp_min, temp_max=temp_max, sex=sex, skin=skin,
                   personal_color=personal_color, styles=tuple(styles), wet=wet)


def _write_header(sheet, headers, check_from=None):
    """머리글 한 줄을 쓰고 고정한다. check_from부터는 사람이 적는 노란 칸이다."""
    for col, name in enumerate(headers, start=1):
        cell = sheet.cell(row=1, column=col, value=name)
        cell.font = Font(bold=True)
        cell.fill = CHECK_FILL if (check_from and col >= check_from) else HEAD_FILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        cell.border = BORDER
    sheet.freeze_panes = "A2"


def _autosize(sheet, widths):
    """열 너비를 손으로 정한 값대로 (자동 맞춤은 한글 폭이 안 맞는다)."""
    for col, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(col)].width = width


# ------------------------------------------------------------------- 안내

def _guide(sheet, tables, *, no_pc: bool = False) -> None:
    """'안내' 시트 — 판단 기준(D-01) · 할 일 · 칸 읽는 법 · v0 잠정 결정 요약.

    no_pc면 '퍼스널컬러 없음' 버전임을 맨 위에 적는다.
    """
    sheet.title = "안내"
    lines = [
        ("OMOIT 추천 엔진 v0 — 결과 검수 시트"
         + (" (퍼스널컬러 없음)" if no_pc else ""), True),
        ("", False),
        (f"엔진 버전: {config.ALGO_VERSION} / 데이터 버전: "
         + " · ".join(f"{k} {v}" for k, v in tables.meta["data_versions"].items()), False),
        ("만든 방법: python scripts/make_review_sheet.py"
         + (" --no-pc" if no_pc else "")
         + " (같은 엑셀 · 같은 코드면 같은 시트가 나온다)", False),
        ("", False),
    ] + ([
        ("퍼스널컬러 없이 뽑은 시트", True),
        ("상황 30개의 퍼스널컬러를 모두 '모름'으로 돌렸다. 퍼컬이 있는 시트는 "
         "review/engine_v0_review.xlsx 그대로 있다.", False),
        ("'모름'은 '색 규칙 없음'이 아니다 — 04 퍼스널컬러표의 4계절 표 대신 "
         "피부 밝기 표를 쓴다 (P1 · P2 · D-05). 피부 밝기는 필수 입력이다.", False),
        ("피부 밝기 표에는 '피하기'가 거의 없다 (밝은 · 중간 피부 0개 / 어두운 피부 2개 "
         "= 연청 · 하늘). 그래서 얼굴 가까운 칸에서 빠지는 색이 거의 없고, "
         "주로 정렬 6기준(퍼스널컬러 '추천' 수)과 칸 안의 색 순서에만 영향이 간다.", False),
        ("", False),
    ] if no_pc else []) + [
        ("판단 기준 (D-01)", True),
        ("\"옷을 잘 못 입는 사람이 이대로 입고 나가도 실패 없이 무난한가?\" "
         "화려함보다 실패 없음이 우선이다.", False),
        ("", False),
        ("자리마다 스타일 하나 (T-59)", True),
        ("'1 · 2 · 3순위'가 아니다. 한 상황에 자리가 세 개고, 자리마다 스타일 하나를 맡아 "
         "그 스타일에서 가장 무난한 코디가 들어간다 ('스타일' 칸).", False),
        ("자리에 넣을 스타일은 엔진이 고른다 — 그날 입을 수 있는 아이템이 많은 스타일 "
         "중에서 02 '스타일 궁합'이 OK가 아닌(= 서로 먼) 것끼리 세 개. "
         "'고정 스타일' 칸이 채워진 상황은 그 스타일이 1번 자리에 앉은다.", False),
        ("그래서 자리 사이에는 순서(더 좋다 · 덜 좋다)가 없다. 세 자리를 서로 비교하지 말고 "
         "\"이 스타일을 고른 사람이 이대로 입고 나가도 되나\"로 본다.", False),
        ("", False),
        ("할 일", True),
        ("1. '코디' 시트를 위에서부터 본다. 한 줄 = 코디 하나.", False),
        ("2. 이상하면 노란 칸 '이상함'에 O를 찍고 '무엇이 이상한지'를 한 줄 적는다.", False),
        ("3. '고칠 곳'에 엔진 / 표 중 하나를 적는다 — 섞이면 반영할 때 헷갈린다.", False),
        ("   · 엔진 = 규칙을 잘못 적용했다 (예: 아우터가 안 붙었다, 순서가 이상하다)", False),
        ("   · 표  = 표 값이 잘못됐다 (예: 이 조합은 '빼기'여야 한다, 이 색은 안 어울린다)", False),
        ("4. 두 사람 판정이 다르면 한 칸 차이는 더 조심스러운 쪽, 두 칸 이상은 논의 (D-04).", False),
        ("", False),
        ("칸 읽는 법", True),
        ("따뜻함  = 야외 / 실내 판정 + 한 벌 clo 합계 (목표 범위와 비교)", False),
        ("(선택)  = '있으면 좋다'로만 보여주는 칸 (장갑 · 볼캡 · 비니 · 스타킹)", False),
        ("추천 이유 = 어떤 표 · 규칙 때문에 들어갔는지 (AGENTS 8번)", False),
        ("스타일   = 이 자리가 맡은 스타일 (T-59). '—'는 스타일 자리를 끈 판이다", False),
        ("정렬 값  = 작을수록 앞. 상하의 등급 → 아우터×상의 → 자리 스타일 → 2순위 수 → "
         "스타일 주의 → 비·눈 → 같은 색 → 색 도전 → 퍼스널컬러 → 기본템 → 포인트 → "
         "따뜻함 → 따뜻함 거리 → ID (T-01 · 순서의 원본은 config.RANK_KEYS)", False),
        ("", False),
        ("v0 잠정 결정 (검수 후 재검토) — docs/DECISIONS.md 'v0 잠정' 표", True),
        ("T-01 정렬은 우선순위 비교 (따뜻함 → 등급 → 2순위 수 → 스타일 주의 → …) / "
         "T-02 선호 스타일은 가점 / T-03 아우터·따뜻함은 아침 최저, 상의·하의는 낮 최고", False),
        ("T-04 같은 상하의 조합은 3개 중 한 번만 / T-05 16℃ 이하 스커트·원피스에 스타킹 '선택'", False),
        ("T-06 목도리는 퍼스널컬러 강하게 / T-07 신발 색에 베이지 유지 / "
         "T-09 비·눈이면 밝은 하의는 순위만 낮춤", False),
        ("T-13 아우터 허용색 ∩ 주력색이 1개 이하면 주력색 전체 / "
         "T-15 R6은 신발 전부 + 이너 흰색을 뺌 / T-16 레그웨어는 신발처럼", False),
        ("", False),
        ("1차 검수 뒤 바뀐 것 (12/3)", True),
        ("· T-17 세 벌의 색 묶음(아우터·상의·하의)이 서로 달라야 한다. 색 변형도 그 묶음 기준으로 만든다", False),
        ("  → 하의 색: 검정 88 → 54, 차콜 23 · 네이비 5 · 베이지 5 · 그레이 1", False),
        ("· T-18 신발은 기본템을 안 보고 스타일 궁합(OK > 주의)으로만. 가지 2 → 5", False),
        ("  → 신발: 가죽 스니커즈 81 → 30, 러닝화 30 · 캔버스 19 · 로퍼 6 · 더비 5", False),
        ("· T-19 세 벌의 신발은 가능하면 서로 다르게", False),
        ("· T-01 정렬에 '2순위 아이템 수'를 추가 → 2순위가 섞인 코디 40 → 7 "
         "(21℃ 블레이저 + 반바지 같은 조합이 사라짐)", False),
        ("· T-20 히트텍으로 채울 수 있는 '조금 추움'을 '적당'과 같은 순위로 "
         "(아우터를 입는 구간에서만 — 30℃에 히트텍 안내가 뜨지 않게)", False),
        ("· T-21 롱패딩은 최대 1개 · 1순위 불가. 한파에 롱패딩 아닌 아우터로 '적당'이 "
         "안 되면 풀린다 → 롱패딩 15 → 9, 1순위 5 → 2(둘 다 한파)", False),
        ("· T-22 색을 조각 자리로 기록 → 기모 교체 때 색이 사라지던 버그 수정 (빈 줄 1 → 0)", False),
        ("", False),
        ("2차 검수 뒤 바뀐 것 (12/3) — 데님 색", True),
        ("· T-23 칸 안에서 색을 고르는 순서는 01 주력 색(판매 비중) 순서. "
         "02 '색 배치' 하의 '어두운 쪽 우선'은 안 쓴다 (R9가 우선)", False),
        ("· T-24 데님 팬츠 · 기모 데님 팬츠의 연청 · 진청은 색 짝 판정을 한 단계 올려서 본다", False),
        ("  (도전 → 추천 · 보류 → 도전 · 금지는 그대로). 근거: 01 '무신사 근거' 데님 팬츠 "
         "검정 26.2% · 진청 23.9% · 연청 14.6%", False),
        ("  예외 ① 상의가 반소매 · 긴소매 티셔츠면 올리지 않는다 "
         "(03 '조건' 흰색–연청 · 흰색–진청 = '흰티보다 셔츠로')", False),
        ("  예외 ② 데님 재킷은 대상이 아니다 (같은 시트에서 진청 8.3% · 연청 4.2%)", False),
        ("  → 데님 색: 검정 16 · 차콜 4 → 검정 17 · 진청 4. 흰 티셔츠 + 청색 데님 3 → 1 "
         "(제외가 아니라 순위 낮춤)", False),
        ("  → 연청은 0건 그대로 — 주력 색 순서에서 진청(23.9%)이 연청(14.6%)보다 앞이고 "
         "둘 다 '추천'이 되면 ID 순에서 진청이 이긴다 (v0에서는 그대로 둠)", False),
        ("", False),
        ("3차 검수 뒤 바뀐 것 (12/3) — 코디 중심으로", True),
        ("· T-26 세 벌의 아우터는 서로 다르게 (아우터 없는 구간은 상의 기준). "
         "아우터 후보를 자를 때 기본템을 안 보고, 조합 안에서 아우터별로 돌아가며 형태를 만든다", False),
        ("  → 아우터가 전부 같은 상황 11/21 → 2/21. 무스탕 · 데님 재킷 · 가죽 재킷이 처음 나옴", False),
        ("· T-27 롱패딩은 코디 후보에서 뺀다 (생존템). 한파엔 안내로만 알린다", False),
        ("· T-28 따뜻함은 정렬 기준이 아니라 '입고 나갈 수 있는가' 조건. "
         "적당 · 조금 추움 · 조금 더움은 통과, 많이 벗어나면 제외", False),
        ("  → 정렬 1기준이 상하의 등급이 됐다. '조금 더움' 코디에는 M3 안내가 붙는다", False),
        ("· T-29 그림은 SVG 그대로. 실사 이미지는 웹 단계에서 (OQ-15)", False),
        ("", False),
        ("· 두 겹 아우터는 **같은 상하의에 한 겹으로 목표 최저를 못 채울 때만** 만든다 "
         "(01 '안내' ③). 그전에는 아우터마다 따로 따져서 10~13℃에 블루종 + 경량 패딩이 "
         "1순위로 올라왔다 → 두 겹 3/90 → 0/90 → (속 아우터 수정 뒤) 7/90", False),
        ("· 속 아우터는 **겉 아우터 기온을 따른다** (01 '안내' 칸 뜻). 그전에는 제 기온으로 "
         "걸러서 한파에 두 겹이 아예 안 나왔다 → 한파가 '추움'에서 '적당'으로", False),
        ("", False),
        ("알려진 것 (검수에서 같이 봐 주세요)", True),
        ("· 한파 상황 2는 1순위만 '적당'(숏패딩 + 후드 집업 1.68)이고 2 · 3순위는 "
         "'추움'(숏패딩 1.38)이다. 따뜻함이 정렬 기준에서 빠져(T-28) 색 묶음 · 신발 다양성이 "
         "더 따뜻한 쪽을 밀어낸 결과다. 이게 맞는지 봐 주세요.", False),
        ("· 01 '기온별 후보' 23~27℃ 아우터에 볼레로가 빠져 있던 것은 "
         "옷 · 날씨표 v1.3에서 수식을 고쳐 해결했다 (12/4).", False),
    ]
    for row, (text, bold) in enumerate(lines, start=1):
        cell = sheet.cell(row=row, column=1, value=text)
        cell.font = Font(bold=bold, size=13 if row == 1 else 11)
        cell.alignment = Alignment(vertical="center", wrap_text=False)
    sheet.column_dimensions["A"].width = 120


# --------------------------------------------------------------- 상황 30개

def _situations(sheet, sits=None) -> None:
    """'상황 30개' 시트 — 입력 조건과 그 기온 구간에서 읽은 값(목표 clo · 아우터)."""
    headers = ["번호", "아침 최저℃", "낮 최고℃", "일교차", "비 · 눈", "성별",
               "피부 밝기", "퍼스널컬러", "선호 스타일", "기온 구간",
               "목표 따뜻함", "실내 상한", "아우터"]
    _write_header(sheet, headers)
    tables = load.load()
    for row, situation in enumerate(sits or SITUATIONS, start=2):
        temp_min, temp_max, sex, skin, pc, styles, wet = situation
        band = tables.band_for(temp_min)
        values = [
            row - 1, temp_min, temp_max, temp_max - temp_min,
            "예" if wet else "아니오", sex, skin, pc,
            " · ".join(styles) or "없음", band["label"],
            f"{band['target_clo_min']:.2f} ~ {band['target_clo_max']:.2f}",
            band["indoor_clo_max"] if band["indoor_clo_max"] else "검사 안 함",
            band["outer_need"],
        ]
        for col, value in enumerate(values, start=1):
            cell = sheet.cell(row=row, column=col, value=value)
            cell.border = BORDER
            cell.alignment = Alignment(vertical="center")
    _autosize(sheet, [6, 11, 10, 8, 9, 7, 11, 12, 18, 12, 15, 10, 9])


# ------------------------------------------------------------------- 코디

def _outfits(sheet, results) -> None:
    """'코디' 시트 — 한 줄에 코디 하나 (칸별 아이템 · 색 · 따뜻함 · 이유 · 정렬 값).

    맨 오른쪽 노란 칸은 두 사람이 적는 곳이다. '고칠 곳'을 엔진 · 표로 나눠 적게 한
    이유는 섞이면 반영할 때 헷갈려서다 (engine-design 7장).

    **그 노란 칸은 `review/case_notes.csv`에서 채운다** — 이 시트는 자동 생성이라 다시
    뽑으면 손으로 적은 것이 날아가기 때문이다. 적은 뒤 `python scripts/review_notes.py
    --from-sheet`로 CSV에 모으면 그다음부터는 다시 뽑아도 남는다.
    """
    slot_cols = [SLOT_LABEL[s] for s in SLOT_ORDER]
    headers = (["번호", "상황", "성별", "피부 · 퍼컬", "고정 스타일", "자리", "스타일",
                "조합 ID"]
               + slot_cols
               + ["따뜻함 (야외)", "따뜻함 (실내)", "합계 clo", "목표 clo",
                  "안내 메시지", "추천 이유", "정렬 값"]
               + ["이상함", "무엇이 이상한지", "고칠 곳 (엔진 / 표)", "태현", "장원"])
    check_from = len(headers) - 4
    _write_header(sheet, headers, check_from=check_from)

    notes = review_notes.load_notes(review_notes.NOTES)
    row = 2
    for number, situation, result in results:
        temp_min, temp_max, sex, skin, pc, styles, wet = situation
        situation_text = (f"{temp_min}~{temp_max}℃"
                          + (" · 비 · 눈" if wet else "")
                          + f" ({result['weather']['band']})")
        for outfit in result["outfits"]:
            by_slot: dict[str, list[str]] = {}
            for item in outfit["items"]:
                label = f"{item['color']} {item['display']}"
                if item.get("optional"):
                    label += " (선택)"
                if item.get("role") == "outer2":
                    label += " [속]"
                if item.get("role") == "over":
                    label += " [덧입기]"
                if item.get("role") == config.BASE_TEE_ROLE:
                    label += " [기본 속티]"
                by_slot.setdefault(item["slot"], []).append(label)

            warmth = outfit["warmth"]
            values = (
                [number, situation_text, sex, f"{skin} · {pc}",
                 " · ".join(styles) or "없음", outfit["rank"],
                 outfit.get("style") or "—", outfit["pair_id"]]
                + ["\n".join(by_slot.get(slot, [])) for slot in SLOT_ORDER]
                + [warmth["outdoor"], warmth["indoor"], warmth["outdoor_clo"],
                   f"{warmth['target'][0]:.2f} ~ {warmth['target'][1]:.2f}",
                   " / ".join(outfit["message_texts"]),
                   "\n".join(outfit["reasons"]),
                   " · ".join(f"{k}={v}" for k, v in outfit["rank_key"].items())]
                + _note_cells(notes, number, outfit["rank"], by_slot))
            for col, value in enumerate(values, start=1):
                cell = sheet.cell(row=row, column=col, value=value)
                cell.border = BORDER
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if col >= check_from:
                    cell.fill = CHECK_FILL
            sheet.row_dimensions[row].height = 90
            row += 1

    _autosize(sheet, [6, 20, 7, 18, 14, 5, 11, 9]
              + [18] * len(SLOT_ORDER)
              + [12, 12, 9, 13, 30, 46, 40]
              + [8, 30, 18, 7, 7])


# --------------------------------------------------------- 아이템 · 검색어

def _items(sheet, results) -> None:
    """'아이템 · 검색어' 시트 — 조각마다 한 줄 (무신사 검색어 확인용).

    화면 이름이 엑셀 이름과 다른 경우(T-08 스타킹)를 같이 보여준다.
    """
    headers = ["번호", "자리", "스타일", "조합 ID", "칸", "아이템 (엑셀 이름)", "화면 이름",
               "색", "무신사 검색어", "clo", "선택", "겹"]
    _write_header(sheet, headers)
    row = 2
    for number, _situation, result in results:
        for outfit in result["outfits"]:
            for item in outfit["items"]:
                values = [number, outfit["rank"], outfit.get("style") or "—",
                          outfit["pair_id"],
                          SLOT_LABEL[item["slot"]], item["item"], item["display"],
                          item["color"], item["search"], item["clo"],
                          "선택" if item.get("optional") else "",
                          item.get("role", "")]
                for col, value in enumerate(values, start=1):
                    cell = sheet.cell(row=row, column=col, value=value)
                    cell.border = BORDER
                    cell.alignment = Alignment(vertical="center")
                row += 1
    _autosize(sheet, [6, 6, 9, 10, 26, 22, 12, 30, 7, 7, 9])


if __name__ == "__main__":
    _args = [a for a in sys.argv[1:] if not a.startswith("--")]
    raise SystemExit(main(Path(_args[0]) if _args else None,
                          no_pc="--no-pc" in sys.argv[1:]))
