"""오모잇 엔진 v0 검수 뷰어 (Streamlit).

쓰는 법:
    pip install -r requirements-dev.txt
    streamlit run tools/viewer/app.py

왼쪽에서 조건을 바꾸면 바로 recommend()를 돌리고, 오른쪽에 코디 3개를 착장 그림으로
보여준다. 그림은 tools/viewer/look_template.html을 그대로 재사용한다 (tools/viewer/page.py).
'이상함'과 메모는 review/notes.csv에 쌓인다.

**클라우드(Streamlit Community Cloud)에서는 파일 저장이 남지 않는다** — 앱이 쉬거나
다시 뜨면 사라진다 (`on_cloud()`가 판정한다). 그래서 메모를 남기는 길이 셋이다.

1. **토큰이 있으면** (앱 Secrets의 `github_token` 또는 환경변수 `GITHUB_TOKEN`) —
   저장을 누르면 **GitHub '검수' 이슈가 바로 올라간다.** 사람이 GitHub에서 'Submit'을
   다시 누르지 않아도 된다.
2. 토큰이 없고 클라우드면 — 칸이 채워진 **이슈 작성 화면 링크**를 준다 (지금까지의 방식).
3. 토큰이 없고 로컬이면 — `review/notes.csv`에 쌓고,
   `python scripts/review_notes.py --from-viewer`로 `review/case_notes.csv`에 모은다.
"""

from __future__ import annotations

import csv
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import adapter                                        # noqa: E402
import page                                           # noqa: E402
from engine import config, load                       # noqa: E402
from engine.recommend import Request, recommend       # noqa: E402
from make_review_sheet import SITUATIONS, _request, situations  # noqa: E402

NOTES = ROOT / "review" / "notes.csv"
REPO = "kth530/omoit"            # 이슈 링크를 만들 저장소
ISSUE_TEMPLATE = "review-note.yml"   # .github/ISSUE_TEMPLATE/
NOTE_FIELDS = ["시각", "모드", "상황 번호", "아침 최저℃", "낮 최고℃", "비 · 눈", "성별",
               "피부 밝기", "퍼스널컬러", "고정 스타일", "자리", "스타일", "조합 ID",
               "아이템 · 색", "이상함", "메모"]

SKINS = ("밝은 피부", "중간 피부", "어두운 피부")
SEASONS = ("모름", "봄웜", "여름쿨", "가을웜", "겨울쿨")


def on_cloud() -> bool:
    """Streamlit Community Cloud에서 돌고 있나 (= 파일로 메모를 남길 수 없는 환경).

    클라우드는 저장소를 /mount/src/<저장소>에 올려 두고 앱이 쉬면 파일이 사라진다.
    환경변수 · Secrets에 OMOIT_CLOUD=1을 넣어 강제로 켤 수도 있다.
    """
    if os.environ.get("OMOIT_CLOUD") == "1":
        return True
    return str(ROOT).startswith("/mount/src")


def github_token() -> str | None:
    """이슈를 자동으로 올릴 때 쓰는 토큰. 없으면 None (그럼 수동 링크로 안내한다).

    클라우드는 앱 Settings → Secrets에, 로컬은 `.streamlit/secrets.toml`이나
    환경변수 `GITHUB_TOKEN`에 둔다. 저장소에는 넣지 않는다 (.gitignore).
    """
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        return token
    # secrets.toml이 없는데 st.secrets를 건드리면 화면에 빨간 안내가 뜬다 — 먼저 확인한다
    places = [Path.home() / ".streamlit" / "secrets.toml",
              ROOT / ".streamlit" / "secrets.toml"]
    if not any(place.exists() for place in places):
        return None
    try:
        value = st.secrets.get("github_token")
    except Exception:                                    # noqa: BLE001
        return None
    return str(value) if value else None


def post_issue(title: str, body: str, *, token: str) -> str:
    """GitHub에 '검수' 이슈 하나를 만들고 주소를 돌려준다 (실패하면 예외).

    뷰어에서 저장을 누르면 바로 올라가게 하려고 API를 직접 부른다 — 사람이 GitHub에서
    'Submit'을 다시 누르지 않아도 된다.
    """
    payload = json.dumps({"title": title, "body": body,
                          "labels": ["검수"]}).encode("utf-8")
    request = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}/issues", data=payload,
        headers={"Authorization": f"Bearer {token}",
                 "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json",
                 "User-Agent": "omoit-viewer"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read())["html_url"]


def slot_name(outfit) -> str:
    """자리 이름 — 그 자리가 맡은 스타일 (T-59). 스타일 자리를 끈 판이면 'N순위'."""
    name = outfit.get("style") or f"{outfit['rank']}순위"
    return (f"{name} · {adapter.option_name(outfit)}"
            if outfit.get("alternative_index") else name)


def issue_title(request, rows, *, situation: int | None) -> str:
    """이슈 제목 — 어느 상황인지 + 첫 메모 앞머리."""
    where = f"상황 {situation}" if situation else "직접 입력"
    slots = " · ".join(slot_name(outfit) for outfit, _ in rows)
    first = next((memo for _, memo in rows if memo), "이상함")
    return f"[검수] {where} {slots} — {first[:40]}"


def issue_body(request, rows, *, situation: int | None, note_mode: str) -> str:
    """'검수 메모' 이슈 본문 — 템플릿(.github/ISSUE_TEMPLATE)의 칸 이름을 그대로 쓴다.

    `rows`는 `[(코디, 메모)]`다. 코디마다 이슈를 따로 만들면 "이하 동문" 같은 메모가
    혼자 읽히지 않아서, **상황 하나를 이슈 하나로 묶는다** (2026-12-07 검수에서 정함).
    """
    where = f"상황 {situation}" if situation else "직접 입력"
    slots = ("세 자리 모두" if len({o["rank"] for o, _ in rows}) == 3
             else " · ".join(slot_name(outfit) for outfit, _ in rows))
    blank = "(뷰어에서 '이상함'만 찍음)"
    return "\n\n".join([
        "### 상황",
        f"{where} · 아침 {request.temp_min}℃ / 낮 {request.temp_max}℃ · "
        f"{request.sex} · {request.skin} · 퍼컬 {request.personal_color}"
        + (" · 비 · 눈" if request.wet else ""),
        "### 자리 (스타일)", slots,
        "### 코디",
        "\n".join(f"- **{slot_name(outfit)}** `{outfit['pair_id']}` — "
                  f"{adapter.summary(outfit)}" for outfit, _ in rows),
        "### 무엇이 어색한지",
        "\n\n".join(f"**{slot_name(outfit)}** — {memo or blank}"
                     for outfit, memo in rows),
        "### 고칠 곳", "모르겠다 — 같이 봐 주세요",
        "### 어디서 봤는지", f"뷰어 · {note_mode}",
    ])


def issue_url(request, outfit, *, situation: int | None, note_mode: str) -> str:
    """'검수 메모' 이슈를 칸이 채워진 상태로 여는 링크 (클라우드에서 메모 대신 쓴다)."""
    fields = {
        "template": ISSUE_TEMPLATE,
        "title": f"[검수] {situation or request.temp_min}번 "
                 f"{slot_name(outfit)} — ",
        "situation": (f"상황 {situation}" if situation else "직접 입력")
                     + f" · 아침 {request.temp_min}℃ / 낮 {request.temp_max}℃"
                     + f" · {request.sex} · {request.skin}"
                     + f" · 퍼컬 {request.personal_color}"
                     + (" · 비 · 눈" if request.wet else ""),
        "rank": slot_name(outfit),
        "outfit": f"{outfit['pair_id']} — {adapter.summary(outfit)}",
        "mode": note_mode,
    }
    return (f"https://github.com/{REPO}/issues/new?"
            + urllib.parse.urlencode(fields))


@st.cache_resource
def tables():
    """data/build를 읽은 표 묶음 (한 번만 읽어 둔다)."""
    return load.load()


POINT_SLOT_LABELS = {
    "hat": "모자",
    "scarf": "목도리",
    "shoes": "신발",
    "top": "상의",
    "bottom": "하의",
    "outer": "아우터",
}


@st.cache_data(show_spinner=False)
def run(temp_min: int, temp_max: int, wet: bool, sex: str, skin: str,
        personal_color: str, styles: tuple[str, ...],
        point_where: str = "always", wear_hat: bool = True,
        wear_scarf: bool = True,
        enable_point: bool = False,
        point_slots: tuple[str, ...] | None = ()) -> dict:
    """같은 입력이면 같은 결과다 (AGENTS 7번) — 캐시해도 안전하다.

    `point_where`는 포인트 색을 어디에 넣을지다 (T-40, `config.POINT_WHERE`).
    `enable_point` 및 `point_slots`는 포인트 사용 여부 및 위치 지정이다 (T-115 · T-116).
    엔진 설정이라 인자로 받아 **캐시 키에 들어가게** 한다 — 안 그러면 토글을 바꿔도
    예전 결과가 그대로 나온다.
    """
    config.POINT_WHERE = point_where.split('-')[0]
    config.POINT_ENABLED = True
    request = Request(temp_min=temp_min, temp_max=temp_max, wet=wet, sex=sex,
                      skin=skin, personal_color=personal_color, styles=styles,
                      enable_point=enable_point,
                      point_slots=point_slots,
                      wear_hat=wear_hat, wear_scarf=wear_scarf)
    return {"request": request, "result": recommend(
        request, tables(), alternatives_per_card=config.MAX_ALTERNATIVES_PER_CARD)}


def save_notes(rows: list[dict]) -> int:
    """메모 줄들을 review/notes.csv에 덧붙이고 쓴 줄 수를 돌려준다.

    엑셀에서 열어도 한글이 깨지지 않게 utf-8-sig로 쓴다. 이 파일은 커밋하지 않는다
    (사람마다 다른 메모 — .gitignore).
    """
    NOTES.parent.mkdir(parents=True, exist_ok=True)
    new = not NOTES.exists()
    with NOTES.open("a", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=NOTE_FIELDS)
        if new:
            writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return len(rows)


def render_notes(result: dict, request: Request, t, *, picked: int, mode: str,
                 use_pc: bool, selection_context: str) -> None:
    """표시 중인 실제 코디들의 검수 메모·이슈 저장 폼을 그린다."""
    cold = [code for code in result["messages"]
            if str((t.messages.get(code) or {}).get("case", "")).startswith("한파")]
    other = [code for code in result["messages"] if code not in cold]
    st.markdown(f"### 검수 메모 — 상황 {picked}"
                if mode == "검수 시트 상황 30개" else "### 검수 메모")
    weather = result["weather"]
    st.caption(f"{request.temp_min}~{request.temp_max}℃ · {weather['band']} · "
               f"아우터 {weather['outer_need']} · 목표 "
               f"{weather['target_clo'][0]:.2f}~{weather['target_clo'][1]:.2f}")
    if other:
        st.info(" / ".join(t.messages[code]["text"] for code in other
                           if code in t.messages))
    if cold:
        st.caption("한파 안내는 위쪽 노란 줄에 띄웠다 (M8 · M9)")

    note_mode = mode + (("" if mode != "검수 시트 상황 30개"
                         else (" · 퍼컬 켬" if use_pc else " · 퍼컬 끔")))
    situation_no = picked if mode == "검수 시트 상황 30개" else None
    token = github_token()

    if token:
        # 토큰이 있으면 저장을 누르는 것만으로 GitHub 이슈가 올라간다
        st.caption("표시된 코디들을 이슈 **하나**로 올립니다 "
                   "('검수' 라벨). 메모를 적었거나 '이상함'을 켠 자리만 들어갑니다. "
                   "**필요한 메모를 적고 한 번에 올리세요** — 올린 뒤 칸이 비워집니다.")
        with st.form(f"issue-{selection_context}", clear_on_submit=True):
            rows = []
            for outfit in result["outfits"]:
                st.markdown(f"**{slot_name(outfit)} · {outfit['pair_id']}**")
                st.caption(adapter.summary(outfit))
                flagged = st.checkbox("이상함",
                                      key=f"gf{selection_context}-{adapter.note_key(outfit)}")
                memo = st.text_area(
                    "메모", key=f"gm{selection_context}-{adapter.note_key(outfit)}", height=68,
                    placeholder="무엇이 어색한지 (예: 신발이 늘 스니커즈)",
                    label_visibility="collapsed")
                rows.append((outfit, flagged, memo))
                st.divider()
            if st.form_submit_button("GitHub 이슈로 올리기", type="primary",
                                     use_container_width=True):
                keep = [(o, m.strip()) for o, f, m in rows if f or m.strip()]
                if not keep:
                    st.warning("'이상함'을 켜거나 메모를 적은 코디가 없다")
                else:
                    try:
                        link = post_issue(
                            issue_title(request, keep, situation=situation_no),
                            issue_body(request, keep, situation=situation_no,
                                       note_mode=note_mode),
                            token=token)
                    except Exception as error:            # noqa: BLE001
                        st.error(f"이슈를 못 올렸다: {error}")
                        st.link_button(
                            "대신 이슈 작성 화면 열기",
                            issue_url(request, keep[0][0], situation=situation_no,
                                      note_mode=note_mode))
                    else:
                        went = " · ".join(slot_name(o) for o, _m in keep)
                        missed = [slot_name(o) for o, f, m in rows
                                  if not (f or m.strip())]
                        st.success(f"**{went}** {len(keep)}개 자리를 이슈 하나로 "
                                   f"올렸다 → {link}")
                        if missed:
                            st.warning("이 자리는 **안 들어갔다** (칸이 비어 있었다): "
                                       + " · ".join(missed)
                                       + "  — 빠진 게 있으면 다시 적어 올리면 "
                                         "같은 상황에 이슈가 하나 더 생긴다.")
        return

    if on_cloud():
        # 토큰이 없고 클라우드면 파일이 안 남는다 → 이슈 작성 화면으로 안내
        st.info("여기(클라우드)에서는 메모가 저장되지 않아요. 아래 **'검수 메모 이슈 열기'**"
                "로 남겨 주세요 — 칸이 채워진 채로 열립니다. (앱 Secrets에 "
                "`github_token`을 넣으면 저장만 눌러도 바로 올라갑니다.)")
        for outfit in result["outfits"]:
            st.markdown(f"**{slot_name(outfit)} · {outfit['pair_id']}**")
            st.code(adapter.summary(outfit), language=None)
            st.link_button(
                "검수 메모 이슈 열기",
                issue_url(request, outfit, situation=situation_no,
                          note_mode=note_mode),
                use_container_width=True)
            st.divider()
        st.caption("로컬에서 돌리면 메모가 review/notes.csv에 쌓인다 "
                   "(README '같이 작업하기').")
        return

    with st.form(f"notes-{selection_context}", clear_on_submit=True):
        rows = []
        for outfit in result["outfits"]:
            st.markdown(f"**{slot_name(outfit)} · {outfit['pair_id']}**")
            st.caption(adapter.summary(outfit))
            flagged = st.checkbox("이상함",
                                  key=f"f{selection_context}-{adapter.note_key(outfit)}")
            memo = st.text_area(
                "메모", key=f"m{selection_context}-{adapter.note_key(outfit)}", height=68,
                placeholder="무엇이 이상한지 (예: 신발이 늘 스니커즈)",
                label_visibility="collapsed")
            rows.append((outfit, flagged, memo))
            st.divider()
        if st.form_submit_button("review/notes.csv에 저장", type="primary",
                                 use_container_width=True):
            stamp = datetime.now().isoformat(timespec="seconds")
            keep = [{
                "시각": stamp,
                "모드": mode + ("" if mode != "검수 시트 상황 30개"
                                 else (" · 퍼컬 켬" if use_pc else " · 퍼컬 끔"))
                        + (" · 다른 조합" if outfit.get("alternative_index") else ""),
                "상황 번호": picked if mode == "검수 시트 상황 30개" else "",
                "아침 최저℃": request.temp_min,
                "낮 최고℃": request.temp_max,
                "비 · 눈": "예" if request.wet else "아니오",
                "성별": request.sex,
                "피부 밝기": request.skin,
                "퍼스널컬러": request.personal_color,
                "고정 스타일": " · ".join(request.styles) or "없음",
                "자리": outfit["rank"],
                "스타일": outfit.get("style") or "",
                "조합 ID": outfit["pair_id"],
                "아이템 · 색": adapter.summary(outfit),
                "이상함": "O" if flagged else "",
                "메모": ((f"[{adapter.option_name(outfit)}] "
                          if outfit.get("alternative_index") else "") + memo.strip()),
            } for outfit, flagged, memo in rows if flagged or memo.strip()]
            if keep:
                st.success(f"{save_notes(keep)}줄 저장했다 → review/notes.csv")
            else:
                st.warning("'이상함'을 켜거나 메모를 적은 코디가 없다")

    if NOTES.exists():
        st.caption("케이스별로 남기려면: `python scripts/review_notes.py --from-viewer` "
                   "→ review/case_notes.csv (커밋하면 검수 시트를 다시 뽑아도 남는다)")
        with st.expander(f"지금까지 쌓인 메모 ({NOTES.name})"):
            with NOTES.open(encoding="utf-8-sig") as handle:
                saved = list(csv.DictReader(handle))
            st.caption(f"{len(saved)}줄")
            st.dataframe(saved[::-1], use_container_width=True, hide_index=True)


def main() -> None:
    """뷰어 한 화면 — 왼쪽 조건 · 가운데 코디 그림 · 오른쪽 검수 메모."""
    st.set_page_config(page_title="오모잇 코디 검수", layout="wide",
                       initial_sidebar_state="expanded")
    t = tables()

    with st.sidebar:
        st.markdown("### 조건")
        mode = st.radio("모드", ("직접 입력", "검수 시트 상황 30개"),
                        help="상황 30개는 scripts/make_review_sheet.py가 쓰는 것과 같다")

        pc_tag = ""
        use_pc = False
        if mode == "검수 시트 상황 30개":
            # T-113: ENABLE_PERSONAL_COLOR가 꺼져 있으면 퍼스널컬러 토글을 숨기고 모두 '모름'으로 돌린다.
            if config.ENABLE_PERSONAL_COLOR:
                use_pc = st.toggle(
                    "퍼스널컬러 쓰기", value=False,
                    help="끄면 상황 30개의 퍼컬을 모두 '모름'으로 돌린다 "
                         "(피부 밝기 표만 적용 — P1 · P2). 기본은 끄기.")
            else:
                use_pc = False
            sits = situations(no_pc=not use_pc)
            pc_tag = "pc" if use_pc else "nopc"
            if config.ENABLE_PERSONAL_COLOR:
                labels = [
                    f"{i}. {s[2]} · 아침 {s[0]}℃ / 낮 {s[1]}℃ · {s[3]} · {s[4]}"
                    + (" · 비 · 눈" if s[6] else "")
                    for i, s in enumerate(sits, start=1)
                ]
            else:
                labels = [
                    f"{i}. {s[2]} · 아침 {s[0]}℃ / 낮 {s[1]}℃"
                    + (" · 비 · 눈" if s[6] else "")
                    for i, s in enumerate(sits, start=1)
                ]
            # ← → 로 넘긴 값이 다음 리런에서도 남아야 하므로 session_state에 둔다.
            # (selectbox보다 먼저 고쳐야 widget 값으로 들어간다)
            st.session_state.setdefault("sit", 1)
            left, right = st.columns(2)
            if left.button("← 이전", use_container_width=True):
                st.session_state.sit = st.session_state.sit - 1 or len(SITUATIONS)
            if right.button("다음 →", use_container_width=True):
                st.session_state.sit = st.session_state.sit % len(SITUATIONS) + 1
            picked = st.selectbox("상황", range(1, len(sits) + 1), key="sit",
                                  format_func=lambda n: labels[n - 1])
            situation = sits[picked - 1]
            request = _request(situation)
            st.caption(f"고정 스타일: {' · '.join(situation[5]) or '없음'} "
                       "(나머지 자리는 엔진이 고른다 — T-59)")
            if config.ENABLE_PERSONAL_COLOR and not use_pc:
                st.caption("퍼스널컬러 끔 — 30개 모두 '모름' (피부 밝기 표만)")
            elif not config.ENABLE_PERSONAL_COLOR:
                st.caption("퍼스널컬러 기능 비활성화 상태 (T-113)")
        else:
            picked = 1
            temp_min = st.number_input("아침 최저 ℃", -30, 45, 8, 1)
            temp_max = st.number_input("낮 최고 ℃", -30, 45, 17, 1)
            if temp_max < temp_min:
                st.warning("낮 최고가 아침 최저보다 낮다 — 아침 최저로 맞춰 돌린다")
                temp_max = temp_min
            wet = st.toggle("비 · 눈")
            sex = st.radio("성별", ("여성", "남성"), horizontal=True)
            if config.ENABLE_PERSONAL_COLOR:
                skin = st.selectbox("피부 밝기", SKINS, index=1)
                personal_color = st.selectbox("퍼스널컬러", SEASONS)
            else:
                skin = "중간 피부"
                personal_color = "모름"
            # T-59: 스타일 드롭다운은 없다 — 자리마다 스타일 하나를 엔진이 고른다
            request = Request(temp_min=int(temp_min), temp_max=int(temp_max), wet=wet,
                              sex=sex, skin=skin, personal_color=personal_color)

        st.divider()
        st.markdown("##### 쓸까 말까 (T-59)")
        wear_hat = st.checkbox("모자 쓰기", value=config.WEAR_HAT_DEFAULT,
                               help="끄면 비니 · 볼캡을 붙이지 않는다 (12/08 회의).")
        wear_scarf = st.checkbox("목도리 하기", value=config.WEAR_SCARF_DEFAULT,
                                 help="끄면 목도리를 붙이지 않는다. 8℃ 이하에만 붙는 칸이다.")

        st.divider()
        st.markdown("##### 포인트 색 (T-38 ~ T-41 · T-115 · T-116)")
        enable_point = st.toggle(
            "포인트 컬러 사용",
            value=False,
            help="기본 OFF: 23색 기본 룩 + 신발 4대 법칙만 사용합니다. "
                 "ON 시 포인트 예산 1(자동 1칸) 또는 수동 슬롯에 14색 강조색을 적용합니다.",
            key="enable_point",
        )
        if not enable_point:
            point_where = "끔"
            point_mode = "always"
            selected_point_slots: tuple[str, ...] | None = ()
            point_slot_desc = "없음 (23색 기본 룩 · 신발 4대 법칙)"
        else:
            point_where = st.radio(
                "포인트 적용 자리", ("항상", "첫 자리 빼고"), index=0,
                help="기본은 항상 — 첫 자리에도 포인트를 넣는다 (T-40). "
                     "'첫 자리 빼고'는 2 · 3번째 자리만 포인트로 둔다.",
                horizontal=True, key="point_where")
            point_mode = {"첫 자리 빼고": "tail", "항상": "always"}[point_where]

            point_slot_mode = st.selectbox(
                "포인트 색 위치 선택 (T-115 · T-116)",
                ("자동 1칸 (포인트 예산 1)", "1칸 지정", "2칸 조합 지정"),
                index=0,
            )
            if point_slot_mode == "1칸 지정":
                one_slot = st.selectbox(
                    "포인트 1칸 슬롯",
                    config.POINT_ALLOWED_SLOTS,
                    format_func=lambda s: POINT_SLOT_LABELS.get(s, s),
                )
                selected_point_slots = (one_slot,)
                point_slot_desc = f"1칸({POINT_SLOT_LABELS.get(one_slot, one_slot)})"
            elif point_slot_mode == "2칸 조합 지정":
                two_combo = st.selectbox(
                    "포인트 2칸 호응 조합",
                    config.DEFAULT_POINT_2_COMBOS,
                    format_func=lambda c: " + ".join(POINT_SLOT_LABELS.get(s, s) for s in c),
                )
                selected_point_slots = tuple(two_combo)
                point_slot_desc = "2칸(" + "+".join(POINT_SLOT_LABELS.get(s, s) for s in two_combo) + ")"
            else:
                selected_point_slots = None
                point_slot_desc = "자동 1칸 (포인트 예산 1)"

        st.divider()
        st.caption(f"엔진 {config.ALGO_VERSION} · 자리 {config.OUTFIT_COUNT}개 · "
                   f"메모는 `review/notes.csv`")
        if mode == "검수 시트 상황 30개":
            st.caption("퍼컬 없는 검수 시트: `python scripts/make_review_sheet.py --no-pc`")

    got = run(request.temp_min, request.temp_max, request.wet, request.sex,
              request.skin, request.personal_color, tuple(request.styles),
              f"{point_mode}-{enable_point}", wear_hat, wear_scarf,
              enable_point, selected_point_slots)
    request = got["request"]
    result = got["result"]
    view_mode = st.radio("보기 방식", ("대표·대안 비교", "세 카드 보기"), horizontal=True,
                         key="outfit-view-mode")

    if mode == "검수 시트 상황 30개":
        entries = []
        for index, situation in (enumerate(sits, start=1) if view_mode == "세 카드 보기" else ()):
            each = _request(situation)
            one = run(each.temp_min, each.temp_max, each.wet, each.sex, each.skin,
                      each.personal_color, tuple(each.styles),
                      f"{point_mode}-{enable_point}", wear_hat, wear_scarf,
                      enable_point, selected_point_slots)
            entries.append((index, each, one["result"]))
        pc_status = (" · 퍼스널컬러 미적용" if not config.ENABLE_PERSONAL_COLOR
                     else (" · 퍼스널컬러 있음" if use_pc else " · 퍼스널컬러 끔(모두 '모름')"))
        subtitle = (f"상황 {picked} / {len(sits)}"
                    + pc_status
                    + f" · 포인트 {point_where} ({point_slot_desc})"
                    + ". 상황은 **왼쪽 ← 이전 / 다음 →** 으로 넘기세요.")
        # 그림 안의 ← → 는 iframe 안에서만 돌아서 왼쪽 메모 칸이 따라오지 않는다
        # (상황 5를 보면서 상황 1에 메모가 달린다) — 넘기는 길을 왼쪽 하나로 둔다.
        show_nav = False
        show_stats = True
    else:
        entries = [(1, request, result)]
        subtitle = ("왼쪽 조건으로 엔진이 방금 고른 자리 3개 (스타일 하나씩). "
                    "이상한 코디는 왼쪽에서 메모하세요.")
        show_nav = show_stats = False

    selection_context = f"{mode}-{picked}-{json.dumps(request.snapshot(), sort_keys=True)}"
    if view_mode == "대표·대안 비교":
        st.caption("스타일 탭에서 대표와 대안을 나란히 비교하세요. 메모는 아래 ‘이 스타일 검수 메모’에서 적어요.")
        cold = [code for code in result["messages"]
                if str((t.messages.get(code) or {}).get("case", "")).startswith("한파")]
        if cold:
            st.warning("**" + " ".join(t.messages[code]["text"] for code in cold) + "**")
        tabs = st.tabs([slot_name(o) for o in result["outfits"]])
        for tab, main in zip(tabs, result["outfits"]):
            with tab:
                options = adapter.outfit_options(result, main["rank"])
                if len(options) == 1:
                    st.caption("지금 조건에 맞는 다른 조합이 없어요.")
                comparison = adapter.comparison_result(result, main["rank"])
                data = adapter.to_page_data([(picked, request, comparison)], t)
                try:
                    html = page.build(data, start_no=picked, show_nav=False,
                                      show_stats=False, comparison=True,
                                      subtitle=f"{slot_name(main)} · 대표와 대안 비교")
                except page.TemplateChanged as error:
                    st.error(str(error))
                    return
                components.html(html, height=1050, scrolling=True)
                with st.expander("이 스타일 검수 메모"):
                    render_notes(dict(result, outfits=options), request, t, picked=picked,
                                 mode=mode, use_pc=use_pc,
                                 selection_context=f"{selection_context}-compare-{main['rank']}")
        return

    # T-87: 선택한 코디를 그림·검색·메모 모두에 같은 복사본으로 전달한다.
    choices = {}
    groups = {g["rank"]: g["outfits"] for g in result.get("alternatives", ())}
    selection_context = f"{mode}-{picked}-{json.dumps(request.snapshot(), sort_keys=True)}"
    st.markdown("#### 다른 조합 보기")
    for column, main in zip(st.columns(len(result["outfits"])), result["outfits"]):
        with column:
            options = [main] + groups.get(main["rank"], [])
            choices[main["rank"]] = st.radio(
                slot_name(main), range(len(options)),
                format_func=lambda index: "대표" if index == 0 else f"대안 {index}",
                horizontal=True,
                key=f"outfit-choice-{selection_context}-{main['rank']}")
            if len(options) == 1:
                st.caption("지금 조건에 맞는 다른 조합이 없어요.")
    result = adapter.select_outfits(result, choices)
    entries = [(no, each, result if no == picked else output)
               for no, each, output in entries]
    data = adapter.to_page_data(entries, t)
    try:
        html = page.build(data, start_no=picked, show_nav=show_nav,
                          show_stats=show_stats, subtitle=subtitle)
    except page.TemplateChanged as error:
        st.error(str(error))
        return

    # 한파 안내는 자리 위쪽에 띄운다 (T-59 ⑦) — 롱패딩을 코디에 넣지 않는 대신
    # "이 위에 걸쳐도 좋아요"를 알리는 줄이라, 오른쪽 메모 칸에 섞이면 안 읽힌다.
    # 어느 메시지가 한파 안내인지는 01 '안내 메시지'의 '상황' 칸에서 읽는다 (코드를 박지 않는다).
    cold = [code for code in result["messages"]
            if str((t.messages.get(code) or {}).get("case", "")).startswith("한파")]
    other = [code for code in result["messages"] if code not in cold]

    view, notes = st.columns([3, 1], gap="medium")
    with view:
        if cold:
            st.warning("**" + " ".join(t.messages[code]["text"] for code in cold) + "**")
        components.html(html, height=1500, scrolling=True)

    with notes:
        render_notes(result, request, t, picked=picked, mode=mode,
                     use_pc=use_pc, selection_context=selection_context)


if __name__ == "__main__":
    main()
