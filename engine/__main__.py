"""명령줄 예시: `python -m engine 3 11 --sex 여성 --style 스타일-2`"""

from __future__ import annotations

import argparse

from .recommend import Request, recommend


def main() -> None:
    """기온과 성별을 받아 추천 카드를 글로 보여준다."""
    parser = argparse.ArgumentParser(description="샘플 데이터로 추천 한 번 돌려 보기")
    parser.add_argument("temp_min", type=float, help="아침 최저 기온")
    parser.add_argument("temp_max", type=float, help="낮 최고 기온")
    parser.add_argument("--sex", choices=("남성", "여성"), default="여성")
    parser.add_argument("--style", action="append", default=[], help="먼저 볼 스타일 (여러 번 가능)")
    parser.add_argument("--wet", action="store_true", help="비 · 눈")
    parser.add_argument("--alternatives", type=int, default=0, help="카드마다 보여줄 대안 수")
    args = parser.parse_args()

    result = recommend(Request(args.temp_min, args.temp_max, args.sex, tuple(args.style), args.wet),
                       alternatives_per_card=args.alternatives)
    print(f"기온 구간: {result['band']}")
    if not result["cards"]:
        print("조건에 맞는 코디가 없습니다.")
    for number, card in enumerate(result["cards"], 1):
        print(f"\n[{number}] {card['style']} · {card['warmth']}")
        for item in card["items"]:
            print(f"  {item['slot']:<7}{item['color']} {item['name']}{' (시원한 소재)' if item['cool'] else ''}")
        if card["needs_inner"]:
            print("  * 안에 내의를 입으면 맞습니다")
        for reason in card["reasons"]:
            print(f"    - {reason}")
        for other in card["alternatives"]:
            print("  대안: " + " + ".join(f"{i['color']} {i['name']}" for i in other["items"])
                  + (" (안에 내의)" if other["needs_inner"] else ""))


if __name__ == "__main__":
    main()
