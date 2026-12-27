# Mac 시험 결과 (최신)

- 날짜: 2026-12-27
- 시험한 브랜치: `release/0.8.0` (커밋 f267578)
- 환경: Darwin arm64 27.3, Blender 5.2.6 LTS, Python 3.13.12
- 종합: **PASS**
- 만든 방법: `uv run python scripts/mac_report.py` (CLOUD-NOTES 맨 위 명령을 그대로 돌림)

| 명령 | 결과 | 확인할 것 |
|---|---|---|
| `uv sync && uv run pytest -q` | PASS (124초) 1725 passed, 1 skipped in 123.05s (0:02:03) | 전체 통과(블렌더 앱으로) |
| `uv run blender-fx-first-render && uv run blender-fx-first-render --help` | PASS (4초) Exit codes: 0 = first render PNGs printed, 1 = a tool failed (error and how to report), 2 = no Blender connection or no server command | 블렌더 Connect 뒤: 끝에 PNG 경로·'결과 보기: open …' 줄, 그 명령으로 열리는지 |
