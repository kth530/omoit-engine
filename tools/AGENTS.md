# tools/ 규칙

- `viewer/`: 검수용 뷰어 (Streamlit). 조건을 바꿔 가며 코디 3개를 착장 그림으로 보고 '이상함'을 메모한다.
  `app.py` 화면 · `adapter.py` 엔진 결과 → 템플릿 모양 · `page.py` 템플릿 가공 · `look_template.html` 그림(SVG)
- **`look_template.html`은 고치지 않는다.** `page.py`가 세 군데만 떼어 쓴다 — 떼어낼 자리를 못 찾으면 `TemplateChanged`로 멈춘다.
- **뷰어에서 안 쓰는 칸은 지우지 말고 `hidden`으로 숨긴다.** 지우면 템플릿의 `getElementById(...)`가 null에서 터져 스크립트가 통째로 멈춘다.
- 엔진을 직접 부른다 (`recommend()`). 뷰어에서 추천 규칙을 손대지 않는다 — 규칙은 `engine/`에만 있다.
- `viewer/requirements.txt`는 **클라우드 배포용**이다. Streamlit Community Cloud는 진입 파일 폴더 → 저장소 뿌리 순서로 의존성 파일을 찾고 처음 하나만 쓴다. 로컬은 `requirements-dev.txt`를 쓴다.
- 클라우드에서는 파일이 남지 않는다 — `on_cloud()`가 참이면 메모 저장을 숨기고 GitHub 이슈로 안내한다. `review/notes.csv`는 커밋하지 않는다.
