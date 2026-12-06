# engine/ 규칙

- 파일이 처리 순서와 1:1이다. 고칠 곳을 찾을 때는 `docs/engine-design.md` 3장의 단계 표를 먼저 본다.
  `weather.py` 0단계 · `candidates.py` 1단계 · `outfit.py` 2~4단계 · `color.py` 5단계 ·
  `warmth.py` 6단계 · `rank.py` 7단계 · `recommend.py` 전체를 잇는 입구 · `load.py` 표 읽기 · `config.py` 상수
- **순수 함수다.** 입력과 표 데이터만으로 결과를 낸다 — 네트워크 · 랜덤 · 현재 시각을 쓰지 않는다. 같은 입력이면 항상 같은 결과.
- **판정 값은 표에서 읽는다.** 등급 · 색 · 스타일 목록을 코드에 적지 않는다. 표에 없는 상수와 엑셀과 다른 결정은 `config.py` 한 곳에만 두고 결정 번호(`D-xx` · `T-xx`)를 단다 (D-17).
- **정렬에 쓰는 집계는 값으로 들고 다닌다** (`Outfit.challenge_count` 등). 이유 문구를 다시 읽어 세면 문구가 바뀔 때 조용히 틀린다.
- **색은 조각 자리로 기록한다** (`Outfit.colors`는 `pieces`와 같은 순서). 아이템 이름을 키로 쓰면 6단계에서 기모로 바꿀 때 색을 잃는다 (T-22).
- **후보를 자르는 단계가 결과를 지배한다** (`outfit._prefer` · `prefer_outers` · `_round_robin_by_outer` · `MAX_*`). 새 종류의 후보를 넣을 때는 가지 예산을 따로 뗀다 (T-35).
- 추천마다 이유를 남긴다 — 어떤 표 · 규칙 때문에 들어가거나 빠졌는지 (AGENTS 8번).
- 단계를 바꾸면 `tests/`와 검수 시트를 같이 고친다. 고치기 전후는 `python scripts/compare_runs.py develop`로 수치를 먼저 본다.
