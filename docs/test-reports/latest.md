# Mac 시험 결과 (최신)

- 날짜: 2026-12-28
- 시험한 브랜치: `release/0.8.1` (커밋 9e810cf)
- 환경: Darwin arm64 27.3, Blender 5.3.1, Python 3.13.12
- 종합: **PASS**
- 만든 방법: `uv run python scripts/mac_report.py` (CLOUD-NOTES 맨 위 명령을 그대로 돌림)

| 명령 | 결과 | 확인할 것 |
|---|---|---|
| `uv sync && uv run pytest -q` | PASS (138초) 1730 passed, 1 skipped in 136.62s (0:02:16) | 전체 통과(블렌더 앱으로) |
| `uv run blender-fx-first-render && uv run blender-fx-first-render --help` | PASS (7초) Exit codes: 0 = first render PNGs printed, 1 = a tool failed (error and how to report), 2 = no Blender connection or no server command | 블렌더 Connect 뒤: 끝에 PNG 경로·'결과 보기: open …' 줄, 그 명령으로 열리는지 |
