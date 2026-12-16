#!/usr/bin/env python3
"""D-22 조사 — 더움 때문에 코디가 탈락하거나 바뀌는 경로를 하나씩 풀어 영향을 잰다.

쓰는 법:
    python scripts/d22_heat_paths.py             # 경로별 해제 실험 (P0 ~ P13)
    python scripts/d22_heat_paths.py --census    # 지금 코드가 더움으로 떨어뜨리는 후보 수
    python scripts/d22_heat_paths.py --ceiling   # 상황별 후보 풀이 허용하는 최대 clo
    python scripts/d22_heat_paths.py --caps      # P13의 더움 줄에 상한 안 A~E를 대 본다
    python scripts/d22_heat_paths.py --alts      # 대안(카드당 2벌)까지 포함한 영향
    python scripts/d22_heat_paths.py --detail P9 # 그 실험에서 바뀐 줄을 하나씩 본다
    python scripts/d22_heat_paths.py P3 P9       # 고른 실험만 (여러 개면 겹쳐서 적용)

결과 정리는 `docs/d22-investigation.md`에 있다. 이 스크립트는 **읽기 전용**이다 —
엔진 함수의 소스를 메모리에서만 바꿔 다시 정의하고, 저장소 파일은 건드리지 않는다.

패치는 `engine/*.py`의 **문자열을 그대로 찾아** 바꾼다. 엔진을 고쳐 그 문자열이 사라지면
조용히 넘어가지 않고 멈춘다 — 그때는 아래 실험 정의를 지금 코드에 맞춰 고친다.

비교 기준은 `compare_runs.py`와 같다: `make_review_sheet.SITUATIONS`의 상황 30개 ×
카드 3장 = 대표 90줄. 두 기준은 퍼스널컬러 '모름'과 기본 입력이다.
"""

from __future__ import annotations

import inspect
import sys
import textwrap
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from engine import candidates, config, load, outfit as outfit_mod  # noqa: E402
from engine import rank as rank_mod, warmth as warmth_mod, weather as weather_mod  # noqa: E402
from engine.recommend import Request, recommend  # noqa: E402
from make_review_sheet import SITUATIONS  # noqa: E402

# D안(아우터 필요도별 상한)에서 비교해 볼 값. **실험용 가정이지 결정이 아니다** —
# 채택하면 결정 번호를 달아 engine/config.py로 옮긴다 (D-17).
OUTER_NEED_CAP = {"없음": 0.05, "선택": 0.10, "권장": 0.15, "필수": 0.20}

# 표는 main()에서 한 번만 읽는다 (import만 해도 엑셀을 읽지 않게).
TABLES = None

_ORIGINALS: dict[tuple[str, str], object] = {}


# ----------------------------------------------------------------- 패치 도구
def patch(module, name: str, *replacements) -> None:
    """module.name의 소스에서 문자열을 치환해 같은 이름으로 다시 정의한다.

    치환 하나는 (옛 문자열, 새 문자열) 또는 (옛, 새, 예상 횟수)다.
    횟수가 다르면 멈춘다 — 엔진이 바뀐 것을 조용히 넘기지 않기 위함이다.
    """
    key = (module.__name__, name)
    if key not in _ORIGINALS:
        _ORIGINALS[key] = getattr(module, name)
    src = textwrap.dedent(inspect.getsource(_ORIGINALS[key]))
    for replacement in replacements:
        old, new, *rest = replacement
        expected = rest[0] if rest else 1
        if src.count(old) != expected:
            raise SystemExit(
                f"패치 실패 {key[0]}.{key[1]} — '{old[:60]}' {src.count(old)}회 "
                f"(기대 {expected}). 엔진이 바뀌었으면 이 스크립트의 실험 정의를 고친다.")
        src = src.replace(old, new)
    namespace = dict(module.__dict__)
    # rank.py는 warmth에서 OK만 가져오므로 비교에 쓸 이름을 넣어 준다.
    namespace.update(OK=warmth_mod.OK, COLD=warmth_mod.COLD, HOT=warmth_mod.HOT)
    exec(compile(src, f"<d22 patch {key[0]}.{key[1]}>", "exec"), namespace)
    setattr(module, name, namespace[name])


def restore() -> None:
    """패치한 함수를 모두 원래대로 되돌린다."""
    for (mod_name, name), func in _ORIGINALS.items():
        setattr(sys.modules[mod_name], name, func)


# ----------------------------------------------------------------- 실험 정의
EXPERIMENTS: dict[str, tuple[str, object]] = {}


def experiment(key: str, label: str):
    """실험 하나를 이름표와 함께 등록한다."""
    def wrap(fn):
        EXPERIMENTS[key] = (label, fn)
        return fn
    return wrap


@experiment("P0", "대조군 — 아무것도 풀지 않음 (0/90이 나와야 한다)")
def _p0():
    pass


@experiment("P1", "① warmth.wearable 실내 더움 하드 탈락 해제")
def _p1():
    patch(warmth_mod, "wearable",
          ("    if warmth.indoor != OK:\n        return False\n", ""))


@experiment("P2", "② warmth.wearable 야외 더움 상한(WARMTH_ALLOWED_GAP) 해제")
def _p2():
    patch(warmth_mod, "wearable",
          ("    return warmth.off_by <= config.WARMTH_ALLOWED_GAP",
           "    if warmth.outdoor == HOT:\n        return True\n"
           "    return warmth.off_by <= config.WARMTH_ALLOWED_GAP"))


@experiment("P3", "①+② — wearable이 더움으로 전혀 거르지 않음")
def _p3():
    _p1()
    _p2()


@experiment("P4", "③ warmth.adjust의 더울 때 쿨 소재 교체 끄기 (T-88 복구는 유지)")
def _p4():
    patch(warmth_mod, "adjust",
          ("            twin = (_fleece_twin(tables, piece, outfit.color_at(index))\n"
           "                    if want_warmer else _cool_twin(tables, weather, piece))",
           "            twin = (_fleece_twin(tables, piece, outfit.color_at(index))\n"
           "                    if want_warmer else None)"))


@experiment("P5", "④ warmth._recover_cool — T-88 추가 쿨 복구 끄기")
def _p5():
    patch(warmth_mod, "_recover_cool",
          ("    eligible = [", "    return outfit, current\n    eligible = ["))


@experiment("P6", "⑤ outfit.add_top_layer — T-47 상의 두 겹 목표 상한 해제")
def _p6():
    patch(outfit_mod, "add_top_layer",
          ("            if total > weather.target_clo_max:", "            if False:"))


@experiment("P7", "⑥ outfit._add_outers — T-33 멋 레이어드 목표 상한 해제 (하한 유지)")
def _p7():
    patch(outfit_mod, "_add_outers",
          ("            elif _in_target(two.outdoor_clo(), weather):",
           "            elif two.outdoor_clo() >= weather.target_clo_min:"))


@experiment("P8", "⑦ rank._alternative_allowed — 대안의 더움 탈락 해제")
def _p8():
    patch(rank_mod, "_alternative_allowed",
          ("    if candidate.warmth.outdoor != OK or candidate.warmth.indoor != OK:\n"
           "        return False\n", ""))


@experiment("P9", "⑨ rank.pick의 warm_rescue — 대표 복구의 '적당' 조건 해제")
def _p9():
    patch(rank_mod, "pick", (".warmth.outdoor == OK", ".warmth.outdoor != COLD", 5))


@experiment("P10", "⑪ recommend의 카드 보강·복구 경로에서 더움 허용")
def _p10():
    import engine.recommend as rec
    patch(rec, "_refine_inner_layers",
          ("                 and s.warmth.outdoor == warmth_mod.OK\n"
           "                 and s.warmth.indoor == warmth_mod.OK\n",
           "                 and s.warmth.outdoor != warmth_mod.COLD\n"))
    patch(rec, "_cold_requested_pools",
          ("                    or scored.warmth.outdoor != warmth_mod.OK\n"
           "                    or scored.warmth.indoor != warmth_mod.OK)",
           "                    or scored.warmth.outdoor == warmth_mod.COLD)"))


@experiment("P11", "P3 ~ P8 전부 (대표 복구 ⑨는 그대로 둔다)")
def _p11():
    _p3(); _p4(); _p5(); _p6(); _p7(); _p8()


@experiment("P12", "P3 + P9 — wearable 상한과 대표 복구를 함께 해제")
def _p12():
    _p3(); _p9()


@experiment("P13", "P11 + P9 — 찾은 더움 경로를 모두 해제")
def _p13():
    _p11(); _p9()


# --------------------------------------------------------------------- 실행
def rows_for(pc_off: bool, *, with_alternatives: bool = False) -> list[dict]:
    """상황 30개 × 카드 3장 = 대표 90줄. pc_off면 퍼스널컬러를 모두 '모름'으로."""
    out: list[dict] = []
    for index, situation in enumerate(SITUATIONS, start=1):
        pc = "모름" if pc_off else situation[4]
        extra = ({"alternatives_per_card": config.MAX_ALTERNATIVES_PER_CARD}
                 if with_alternatives else {})
        result = recommend(
            Request(temp_min=situation[0], temp_max=situation[1], sex=situation[2],
                    skin=situation[3], personal_color=pc,
                    styles=tuple(situation[5]), wet=situation[6]),
            TABLES, **extra)
        alt_by_rank = {a["rank"]: a["outfits"] for a in result.get("alternatives", [])}
        for outfit in result["outfits"]:
            alts = alt_by_rank.get(outfit["rank"], [])
            out.append({
                "situation": index,
                "temp": f"{situation[0]}~{situation[1]}",
                "rank": outfit["rank"],
                "style": outfit["style"],
                "items": [f"{i['slot']}:{i['item']}:{i['color']}" for i in outfit["items"]],
                "body": " / ".join(i["item"] for i in outfit["items"]
                                   if i["slot"] in ("top", "bottom", "outer", "dress")),
                "outdoor": outfit["warmth"]["outdoor"],
                "indoor": outfit["warmth"]["indoor"],
                "outdoor_clo": outfit["warmth"]["outdoor_clo"],
                "indoor_clo": outfit["warmth"]["indoor_clo"],
                "target": outfit["warmth"]["target"],
                "alts": len(alts),
                "alt_bodies": [[i["item"] for i in a["items"]] for a in alts],
                "alt_hot": sum(a["warmth"]["outdoor"] != warmth_mod.OK for a in alts),
            })
    return out


def diff(base: list[dict], now: list[dict]) -> dict:
    """compare_runs와 같은 방식 — 같은 자리끼리 대고 바뀐 줄 수와 첫 카드 변동을 센다."""
    pairs = list(zip(base, now))
    changed = [b for b, n in pairs if (b["items"], b["style"]) != (n["items"], n["style"])]
    return {
        "changed": len(changed),
        "first": sum(b["rank"] == 1 for b in changed),
        "outdoor_ok": sum(r["outdoor"] == warmth_mod.OK for r in now),
        "indoor_ok": sum(r["indoor"] == warmth_mod.OK for r in now),
        "outdoor_hot": sum(r["outdoor"] == warmth_mod.HOT for r in now),
        "alts": sum(r["alts"] for r in now),
        "alts_hot": sum(r["alt_hot"] for r in now),
        "alts_changed": sum(b["alt_bodies"] != n["alt_bodies"] for b, n in pairs),
    }


def _baseline(with_alternatives: bool) -> dict[bool, list[dict]]:
    """지금 코드(패치 없음)의 두 기준 결과."""
    base = {}
    for pc_off in (True, False):
        started = time.perf_counter()
        base[pc_off] = rows_for(pc_off, with_alternatives=with_alternatives)
        rows = base[pc_off]
        print(f"기준선 {'퍼컬 모름' if pc_off else '기본 입력'} "
              f"({time.perf_counter() - started:.1f}초): "
              f"야외 적당 {sum(r['outdoor'] == warmth_mod.OK for r in rows)}/90 · "
              f"실내 적당 {sum(r['indoor'] == warmth_mod.OK for r in rows)}/90 · "
              f"대안 {sum(r['alts'] for r in rows)}벌 "
              f"(그중 더움 {sum(r['alt_hot'] for r in rows)})", flush=True)
    return base


def run_paths(keys: list[str], *, with_alternatives: bool = False) -> None:
    """고른 실험을 하나씩 돌려 두 기준의 변화를 표로 찍는다."""
    base = _baseline(with_alternatives)
    for key in keys:
        label, setup = EXPERIMENTS[key]
        restore()
        try:
            setup()
            line = []
            for pc_off, name in ((True, "모름"), (False, "기본")):
                d = diff(base[pc_off], rows_for(pc_off, with_alternatives=with_alternatives))
                line.append(f"{name} {d['changed']}/90 첫{d['first']}/30 "
                            f"더움{d['outdoor_hot']}"
                            + (f" 대안{d['alts']}벌(묶음 {d['alts_changed']}/90 변경)"
                               if with_alternatives else ""))
            print(f"{key:4s} {label}\n     " + " | ".join(line), flush=True)
        except Exception as exc:                       # noqa: BLE001 — 실패도 결과다
            print(f"{key:4s} {label}\n     실패 — {type(exc).__name__}: {exc}", flush=True)
    restore()


def run_detail(keys: list[str]) -> None:
    """그 실험에서 바뀐 줄과 '적당'이 아닌 줄을 하나씩 본다 (퍼컬 모름 기준)."""
    base = rows_for(True)
    restore()
    for key in keys:
        EXPERIMENTS[key][1]()
    now = rows_for(True)
    hot = [r for r in now if r["outdoor"] != warmth_mod.OK]
    print(f"\n{' + '.join(keys)} — 야외 '적당' 아님 {len(hot)}/90")
    for r in hot:
        print(f"  상황{r['situation']:>3} {r['temp']:>7}℃ 카드{r['rank']} "
              f"clo {r['outdoor_clo']:.3f} / 목표max {r['target'][1]:.3f} "
              f"({r['outdoor_clo'] - r['target'][1]:+.3f})  {r['body']}")
    changed = [(b, n) for b, n in zip(base, now)
               if (b["items"], b["style"]) != (n["items"], n["style"])]
    print(f"\n바뀐 줄 {len(changed)}/90")
    for b, n in changed:
        print(f"  상황{b['situation']:>3} {b['temp']:>7}℃ 카드{b['rank']}"
              f"\n     전: {b['outdoor_clo']:.3f} {b['outdoor']}  {b['body']}"
              f"\n     후: {n['outdoor_clo']:.3f} {n['outdoor']}  {n['body']}")
    restore()


def run_census() -> None:
    """지금 코드에서 wearable이 내리는 판정을 종류별로 센다 (결과는 바꾸지 않는다)."""
    original = warmth_mod.wearable
    counts: Counter = Counter()

    def counting(warmth, weather):
        verdict = original(warmth, weather)
        if verdict:
            counts["적당 통과" if warmth.outdoor == warmth_mod.OK else
                   "야외 더움이지만 통과 (상한 이내)" if warmth.outdoor == warmth_mod.HOT else
                   "추움이지만 통과"] += 1
        else:
            counts["실내 더움으로 탈락" if warmth.indoor != warmth_mod.OK else
                   "야외 더움 상한 초과로 탈락" if warmth.outdoor == warmth_mod.HOT else
                   "추움 상한 초과로 탈락"] += 1
        return verdict

    warmth_mod.wearable = counting
    try:
        for pc_off in (True, False):
            counts.clear()
            for s in SITUATIONS:
                recommend(Request(temp_min=s[0], temp_max=s[1], sex=s[2], skin=s[3],
                                  personal_color="모름" if pc_off else s[4],
                                  styles=tuple(s[5]), wet=s[6]), TABLES)
            total = sum(counts.values())
            print(f"\n=== 퍼컬 {'모름' if pc_off else '기본 입력'} · 판정 {total:,}회 ===")
            for name, n in counts.most_common():
                print(f"  {name:<30} {n:>8,}  ({n / total * 100:>5.1f}%)")
    finally:
        warmth_mod.wearable = original


def run_ceiling() -> None:
    """상한을 완전히 풀었다고 가정했을 때 1단계 후보 풀이 허용하는 최대 clo (느슨한 천장).

    상의 · 아우터는 두 겹까지, 나머지 칸은 가장 두꺼운 것 하나씩 더한다. 실제 코디는
    금지 조합 · 02 궁합 · 카드 필터를 더 거치므로 이 값보다 작다.
    """
    multi = {"top": 2, "outer": 2}
    print(f"{'#':>3} {'기온':>9} {'성별':<4} {'목표max':>8} {'지금허용':>9} {'천장':>8} "
          f"{'초과':>8}  가장 두꺼운 후보")
    for index, s in enumerate(SITUATIONS, start=1):
        w = weather_mod.read(TABLES, temp_min=s[0], temp_max=s[1], wet=s[6])
        cands = candidates.collect(TABLES, w, sex=s[2])
        total, thickest = config.BASE_CLO, None
        for slot, rows in cands.items():
            if not rows:
                continue
            best = sorted(rows, key=lambda c: c.clo, reverse=True)[:multi.get(slot, 1)]
            total += sum(c.clo for c in best)
            if thickest is None or best[0].clo > thickest.clo:
                thickest = best[0]
        total = round(total, 3)
        allowed = round(w.target_clo_max + config.WARMTH_ALLOWED_GAP, 3)
        print(f"{index:>3} {s[0]:>3}~{s[1]:<5} {s[2]:<4} {w.target_clo_max:>8.3f} "
              f"{allowed:>9.3f} {total:>8.3f} {total - allowed:>+8.3f}  "
              f"{thickest.item.name} {thickest.clo:.2f}")


def run_caps() -> None:
    """P13(모든 더움 경로 해제)의 더움 줄에 상한 안 A~E를 대 본다."""
    tests = {
        "A 상한 없음": lambda r: True,
        "B 구간 목표 폭 이내": lambda r: r["excess"] <= r["band"],
        "C 지금과 같은 고정 상한": lambda r: r["excess"] <= config.WARMTH_ALLOWED_GAP,
        "D 아우터 필요도별": lambda r: r["excess"] <= OUTER_NEED_CAP[r["need"]],
        "E 벗으면 적당": lambda r: r["excess"] <= r["shed"],
    }
    for pc_off, basis in ((True, "퍼컬 모름"), (False, "기본 입력")):
        restore()
        EXPERIMENTS["P13"][1]()
        hot = []
        for index, s in enumerate(SITUATIONS, start=1):
            w = weather_mod.read(TABLES, temp_min=s[0], temp_max=s[1], wet=s[6])
            result = recommend(
                Request(temp_min=s[0], temp_max=s[1], sex=s[2], skin=s[3],
                        personal_color="모름" if pc_off else s[4],
                        styles=tuple(s[5]), wet=s[6]), TABLES)
            for o in result["outfits"]:
                if o["warmth"]["outdoor"] == warmth_mod.OK:
                    continue
                hot.append({
                    "situation": index, "temp": f"{s[0]}~{s[1]}", "rank": o["rank"],
                    "excess": round(o["warmth"]["outdoor_clo"] - o["warmth"]["target"][1], 4),
                    # 벗을 수 있는 양 = 야외 - 실내 (아우터 · 소품이 빠진 차이)
                    "shed": round(o["warmth"]["outdoor_clo"] - o["warmth"]["indoor_clo"], 4),
                    "band": round(w.target_clo_max - w.target_clo_min, 4),
                    "need": w.outer_need,
                    "body": " / ".join(i["item"] for i in o["items"]
                                       if i["slot"] in ("top", "bottom", "outer", "dress")),
                })
        print(f"\n=== P13 · {basis} — 더움 {len(hot)}줄 ===")
        for name, test in tests.items():
            blocked = sum(not test(r) for r in hot)
            print(f"  {name:<22} 통과 {len(hot) - blocked:>2}/{len(hot)} · 막는 줄 {blocked}")
        print("  초과 큰 순 5줄:")
        for r in sorted(hot, key=lambda row: -row["excess"])[:5]:
            print(f"    상황{r['situation']:>3} {r['temp']:>7}℃ 카드{r['rank']} "
                  f"초과 {r['excess']:+.3f} (벗을 수 있는 양 {r['shed']:.2f} · "
                  f"구간 폭 {r['band']:.2f} · 아우터 {r['need']})\n      {r['body']}")
    restore()


def main(argv: list[str]) -> None:
    """옵션을 읽어 해당 분석을 돌린다."""
    global TABLES
    if TABLES is None:
        TABLES = load.load()
    flags = {a for a in argv[1:] if a.startswith("--")}
    keys = [a for a in argv[1:] if not a.startswith("--")]
    unknown = [k for k in keys if k not in EXPERIMENTS]
    if unknown:
        raise SystemExit(f"모르는 실험: {', '.join(unknown)} (있는 것: {', '.join(EXPERIMENTS)})")

    if "--census" in flags:
        run_census()
    elif "--ceiling" in flags:
        run_ceiling()
    elif "--caps" in flags:
        run_caps()
    elif "--detail" in flags:
        run_detail(keys or ["P9"])
    else:
        run_paths(keys or list(EXPERIMENTS), with_alternatives="--alts" in flags)


if __name__ == "__main__":
    main(sys.argv)
