"""1단계 — 후보 거르기.

아이템마다 1순위(적정 기온 안) / 2순위(설정값만큼 벗어남) / 제외를 정하고,
성별과 비 · 눈으로 거른다.

01 '기온별 후보' 시트의 후보 목록은 쓰지 않는다 (수식 결과라 23~27℃ 아우터에서
볼레로가 빠져 있다 — engine-design 6장). '아이템 속성'의 최저℃ · 최고℃와
`01_params.json`의 2순위 폭으로 직접 계산한다.

기준 기온 (T-03):
- 아우터 · 레그웨어 · 모자 · 소품 · 이너 = 아침 최저
- 상의 · 하의 · 원피스 · 신발 = 낮 최고
"""

from __future__ import annotations

from dataclasses import dataclass

from . import config
from .load import Item, Tables
from .weather import Weather

TIER_MAIN = 1
TIER_SECOND = 2

# 낮 최고로 거르는 칸 (나머지는 아침 최저) — T-03
BY_DAY_HIGH = ("상의", "하의", "원피스", "신발")

# 코디에 넣지 않는 칸
NOT_WORN = ("내의",)


@dataclass(frozen=True)
class Candidate:
    """1단계를 통과한 아이템 하나 — 그 날씨에 쓸 수 있다고 본 후보."""

    item: Item
    tier: int           # 1 = 1순위, 2 = 2순위
    cool: bool = False  # 린넨 · 쿨 버전으로 봐야 들어온 후보
    reason: str = ""

    @property
    def clo(self) -> float:
        """이 후보의 따뜻함. 린넨 · 쿨로 들어온 후보면 그만큼 시원하게 센다 (01 '안내')."""
        if self.cool and self.item.cool_delta is not None:
            return round(self.item.clo + self.item.cool_delta, 4)
        return self.item.clo


def reference_temp(item: Item, weather: Weather) -> float:
    """그 아이템을 거를 때 쓰는 기온 (T-03)."""
    return weather.temp_max if item.slot in BY_DAY_HIGH else weather.temp_min


def tier_of(item: Item, temp: float, params: dict) -> int | None:
    """1순위 · 2순위 · 제외(None). 폭은 `01_params.json`에서 읽는다.

    기모 쪽 설정값(`fleece_extra_colder` · `fleece_show_at_or_below`)은 여기서 안 쓴다.
    v1부터 기모는 별도 아이템이라 제 적정 기온을 갖고 있고, 소재 바꾸기는 6단계 일이다.
    """
    if item.temp_min <= temp <= item.temp_max:
        return TIER_MAIN
    if item.temp_min - params["tier2_colder"] <= temp <= item.temp_max + params["tier2_hotter"]:
        return TIER_SECOND
    return None


def prefers_cool(item: Item, temp: float, params: dict, band_min: float) -> bool:
    """린넨 · 쿨 버전으로 보여줄 후보인가 (01 '기온별 후보'의 '린넨·쿨 버전 후보' 열).

    - 적정 기온보다 더운 날이면 린넨 · 쿨로 (최고 + `cool_extra_hotter`까지)
    - 구간 최저가 `cool_show_at_or_above` 이상이면 1순위 아이템도 린넨 · 쿨로 같이
    """
    if item.cool_delta is None:
        return False
    if item.temp_max < temp <= item.temp_max + params["cool_extra_hotter"]:
        return True
    return band_min >= params["cool_show_at_or_above"]


def wearable(item: Item, *, sex: str, wet: bool) -> str | None:
    """성별 · 비 · 눈 · 생존템으로 빼야 하면 그 이유를, 쓸 수 있으면 None."""
    if item.slot in NOT_WORN:
        return "코디에 넣지 않는 칸 (D-11)"
    if not item.use:
        return "01 '추천에 쓰기'가 X — 표에는 두고 추천에서만 뺀다 (T-58 ⑫)"
    if item.name in config.SURVIVAL_OUTERS:
        return "생존템 — 코디 추천 대상이 아니다 (T-27)"
    if item.sex != "공용" and item.sex != sex:
        return f"성별 {item.sex} 전용"
    if wet and item.drop_when_wet:
        return "비 · 눈 오는 날 빼기 Y"
    return None


def collect(tables: Tables, weather: Weather, *, sex: str,
            include_recipe_only: bool = False) -> dict[str, list[Candidate]]:
    """칸별 날씨 후보. T-93 추가 전용 아이템은 명시적으로 요청할 때만 포함한다."""
    out: dict[str, list[Candidate]] = {}
    for item in tables.items.values():
        # T-99: 새 신발이 기존 카드 공급량·일반/추가 코디 가지를 바꾸지 않는다.
        if item.post_shoe_only:
            continue
        if item.recipe_only and not include_recipe_only:
            continue
        if wearable(item, sex=sex, wet=weather.wet) is not None:
            continue
        temp = reference_temp(item, weather)
        tier = tier_of(item, temp, tables.params)
        if tier is None:
            continue
        cool = prefers_cool(item, temp, tables.params, weather.temp_min)
        reason = (f"{item.name}: 적정 기온 {item.temp_min}~{item.temp_max}℃, "
                  f"기준 {temp}℃ → {tier}순위" + (" (린넨 · 쿨)" if cool else ""))
        out.setdefault(item.slot_code, []).append(
            Candidate(item=item, tier=tier, cool=cool, reason=reason))

    for slot in out:
        out[slot].sort(key=lambda c: (c.tier, not c.item.basic, c.item.id))
    return out


def inner_layer(tables: Tables, name: str, *, sex: str, wet: bool, tier: int,
                label: str = "속 아우터", follows: str = "겉 아우터") -> Candidate | None:
    """**안에 받쳐 입는** 후보 하나. 기온은 겉에 입는 옷을 따른다 (01 '안내' 칸 뜻).

    1단계에서 제 기온으로 거르면 안 된다 — 후드 집업(12~19℃)은 한파에 탈락하는데,
    01 '기온별 후보'의 '안에 받쳐 입기' 열과 02 '아우터 두 겹' L26(후드 집업 + 숏패딩
    = 기본)은 그때도 쓸 수 있다고 적어 두었다. 성별 · 비 · 눈 · 생존템만 따진다.

    속 아우터(기본)와 **속 상의**(02 '상의 두 겹', T-45)가 같은 규칙이라 함께 쓴다 —
    `label` · `follows`는 이유 문구에만 쓴다.
    """
    item = tables.items.get(name)
    if item is None:
        return None
    if wearable(item, sex=sex, wet=wet) is not None:
        return None
    return Candidate(item=item, tier=tier,
                     reason=f"{name}: {label}라 기온은 {follows}를 따름 (01 '안내')")


def legwear_extends(tables: Tables, item_name: str) -> float | None:
    """스타킹을 신으면 그 스커트 · 원피스를 쓸 수 있는 최저 기온 (T-05)."""
    return config.LEGWEAR_EXTENDS_MIN_TEMP.get(item_name)


def collect_with_legwear(tables: Tables, weather: Weather, *,
                         sex: str, include_recipe_only: bool = False) -> dict[str, list[Candidate]]:
    """collect + T-05: 16℃ 이하면 스타킹을 신는 전제로 스커트 · 원피스를 더 넣는다.

    D-10으로 엑셀의 '자동으로 붙임'을 껐기 때문에, 이 규칙이 없으면 겨울에
    스커트 · 원피스가 한 벌로 아예 성립하지 않는다.
    """
    out = collect(tables, weather, sex=sex, include_recipe_only=include_recipe_only)
    if weather.temp_min > 16 or sex != "여성":
        return out
    # T-62: 한파에는 쓰지 않는다 — 보정값(-10℃)과 '하의는 낮 최고로 거른다'(T-03)가 겹쳐
    # 아침 -15℃에 롱스커트가 들어왔다. 스타킹은 '선택' 칸이라 안 신으면 맨다리가 된다.
    if (config.LEGWEAR_EXTENDS_SKIP_COLD_WAVE
            and weather.temp_min <= config.COLD_WAVE_TEMP):
        return out

    present = {c.item.name for group in out.values() for c in group}
    for name, floor_temp in config.LEGWEAR_EXTENDS_MIN_TEMP.items():
        item = tables.items.get(name)
        if item is None or name in present:
            continue
        if item.recipe_only and not include_recipe_only:
            continue
        if wearable(item, sex=sex, wet=weather.wet) is not None:
            continue
        temp = reference_temp(item, weather)
        if not (floor_temp <= temp <= item.temp_max):
            continue
        out.setdefault(item.slot_code, []).append(Candidate(
            item=item, tier=TIER_SECOND,
            reason=f"{name}: 스타킹을 신으면 {floor_temp}℃까지 (T-05)"))

    for slot in out:
        out[slot].sort(key=lambda c: (c.tier, not c.item.basic, c.item.id))
    return out
