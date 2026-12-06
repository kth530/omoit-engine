# tests/ 규칙

- `pytest` 하나로 다 돌린다. 파일은 엔진 단계와 1:1이다 (`test_weather` 0단계 · `test_candidates` 1단계 · `test_outfit` 2~4단계 · `test_color` 5단계 · `test_warmth` 6단계 · `test_rank` 7단계 · `test_recommend` 전체 · `test_convert` 변환 · `test_review` 검수 시트 · `test_load` 표 읽기 · `test_viewer` 뷰어).
- **표에 근거한 사례로 쓴다.** 기대값을 손으로 적지 말고 표에서 읽어 비교한다 (예: 추천 색 목록을 `t.pc_season`에서 꺼내 쓴다). 표가 바뀌어도 테스트가 따라가야 한다.
- 엔진 단계를 바꾸면 테스트도 함께 바꾼다 (AGENTS 9번). 왜 그렇게 기대하는지 docstring에 결정 번호와 함께 적는다.
- 커밋된 결과물과 대조하는 테스트가 있다 — `test_review`(검수 시트) · `test_convert`(재현성 · `data/source`가 git에서 깨끗한지). **엑셀을 고치면 커밋 전까지 `test_source_excel_untouched`가 실패하는 것이 정상이다.**
- 파일을 쓰는 테스트는 `tmp_path`에 쓴다. 커밋된 `review/*.xlsx`를 덮으면 값이 같아도 git이 매번 바뀐 것으로 본다.
