# scripts/ 규칙

- `convert_tables.py`: 엑셀 5개 → `data/build/*.json` (+ 표끼리 검사 · 재계산 대조). 진입점 이름과 출력 위치는 바꾸지 않는다. 파일별 변환 로직은 `convert/`에 있다.
- `make_review_sheet.py`: 상황 30개 → `review/engine_v0_review.xlsx` (`--no-pc`면 퍼컬을 '모름'으로 돌린 시트).
- `compare_runs.py`: 기준 커밋 ↔ 지금 코드 (또는 `--pc-off`로 퍼컬 있음 ↔ 없음)를 표로 비교. **엔진을 고치면 먼저 이걸 돌려 몇 줄이 바뀌는지 본다.**
  - **`--pc-off`는 지금 0 차이만 낸다** — `config.ENABLE_PERSONAL_COLOR=False`가 엔진 안에서 먼저 막아 입력을 '모름'으로 돌려도 결과가 같다 (`make_review_sheet.py --no-pc`도 마찬가지다). 퍼컬 회귀 검증은 **OQ-28**이 풀릴 때까지 쓸 수 없다.
- `d22_heat_paths.py`: D-22 조사용 — 더움으로 코디가 탈락·변경되는 경로를 하나씩 풀어 상황 30개에 미치는 영향을 잰다.
  **읽기 전용**이고 엔진 함수의 소스를 메모리에서만 치환한다 (저장소 파일은 안 고친다). 엔진이 바뀌어 치환할 문자열이
  사라지면 조용히 넘어가지 않고 멈추므로, 그때는 이 파일의 실험 정의를 지금 코드에 맞춘다. 결과는 `docs/d22-investigation.md`.
- `make_direction_draft.py`: 03 '조건' 방향 → `docs/` 초안. 엑셀에 '상의 쪽 색' 열이 생기면 이 스크립트를 지운다 (T-14).
- `review_notes.py`: 케이스별 검수 메모를 `review/case_notes.csv`에 모은다 (`--from-sheet` · `--from-viewer` · `--list`). 검수 시트는 자동 생성이라 노란 칸에 적은 것이 재생성 때 날아간다 — 이 CSV가 메모의 원본이다.
- `edit_excel.py`: **사용자가 요청할 때만** 쓴다 (AGENTS 1번). openpyxl로 엑셀을 저장하는 것은 금지.
  `delete_cols` · `delete_sheet` · `rename_sheet`로 열 · 시트를 지우거나 이름을 바꿀 수 있다 (T-125에서 더함).
  **열을 지우기 전에 그 열을 참조하는 수식이 다른 시트에 없는지 확인한다** (있으면 `#REF!`가 된다).
- 엑셀은 읽기만 한다. `data/build/`는 이 폴더의 스크립트로만 만든다.
- **같은 엑셀이면 같은 바이트가 나와야 한다** — 키 순서를 고정하고 시각 · 랜덤을 쓰지 않는다. 두 번 돌려 `git diff`가 비는지 확인한다.
- 엔진이나 표를 고쳤으면 `python scripts/make_review_sheet.py`를 다시 돌려 커밋한다 (`tests/test_review.py`가 커밋된 시트와 대조한다).
