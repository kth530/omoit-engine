<!-- 추천 결과가 바뀌는 PR이면 아래 세 줄을 채우고, 상대방을 리뷰어로 지정하세요
     (태현 @kth530 · 장원 @kimarthurs). Approve 전에는 머지하지 않습니다.
     결과가 안 바뀌는 PR(버그 · 문서 · 도구)이면 세 줄을 지우고 올린 사람이 바로 머지해도 됩니다. -->

**바뀌는 것**:
**이유**:
**결과 변화**: `python scripts/compare_runs.py develop` → 바뀐 줄 0/90 · 1순위 0/30

---

## 무엇을

## 검증

- [ ] `pytest`
- [ ] `python scripts/compare_runs.py develop` (결과가 바뀌면 숫자를 위에 적었다)
- [ ] 엔진 · 표를 고쳤으면 검수 시트 재생성 (`make_review_sheet.py`, `--no-pc`도)
- [ ] 결정을 바꿨으면 `docs/DECISIONS.md`에 `T-xx` 기록
