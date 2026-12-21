# tools/ 규칙

- `viewer/`: 검수용 뷰어 (Streamlit). 조건을 바꿔 가며 코디 3개를 착장 그림으로 보고 '이상함'을 메모한다.
  `app.py` 화면 · `adapter.py` 엔진 결과 → 템플릿 모양 · `page.py` 템플릿 가공 · `look_template.html` 그림(SVG)
- `export_html.py`: 현재 표의 30상황과 대표·대안을 같은 UI의 단일 HTML로 만든다. 저장 경로는 `python tools/viewer/export_html.py <경로>`로 지정한다.
- **`look_template.html`은 고치지 않는다.** `page.py`가 세 군데만 떼어 쓴다 — 떼어낼 자리를 못 찾으면 `TemplateChanged`로 멈춘다.
- **뷰어에서 안 쓰는 칸은 지우지 말고 `hidden`으로 숨긴다.** 지우면 템플릿의 `getElementById(...)`가 null에서 터져 스크립트가 통째로 멈춘다.
- 엔진을 직접 부른다 (`recommend()`). 뷰어에서 추천 규칙을 손대지 않는다 — 규칙은 `engine/`에만 있다.
- `viewer/requirements.txt`는 **클라우드 배포용**이다. Streamlit Community Cloud는 진입 파일 폴더 → 저장소 뿌리 순서로 의존성 파일을 찾고 처음 하나만 쓴다. 로컬은 `requirements-dev.txt`를 쓴다.
- 클라우드에서는 파일이 남지 않는다. 메모를 남기는 길이 셋이다 — ① `github_token`이 있으면 저장을 누르면 **GitHub '검수' 이슈가 바로 올라간다**(API 직접 호출) ② 토큰 없이 클라우드면 칸이 채워진 이슈 작성 화면 링크 ③ 로컬이면 `review/notes.csv`. 토큰은 앱 Secrets · `.streamlit/secrets.toml` · 환경변수 `GITHUB_TOKEN` 중 하나에 두고 **저장소에 넣지 않는다**.
- `review/notes.csv`는 커밋하지 않는다 (케이스별 메모는 `scripts/review_notes.py`로 `review/case_notes.csv`에 모은다).
