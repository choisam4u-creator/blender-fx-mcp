# 구조 / Architecture

코드를 읽기 전에 한 번 훑어보는 지도입니다. English follows the Korean section.

## 한국어

### 한 번의 도구 호출이 지나가는 길

```
[MCP 클라이언트: Claude · Cursor · Codex …]
   │  도구 호출  destroy(target="Building", material="brick", pieces=200)
   ▼
[src/blender_fx_mcp/server.py]  MCP 서버(stdio). 도구 33개
   │  1. check_choices / check_ranges — 오타·범위 밖 값은 여기서 바로 오류 (블렌더로 안 감)
   │  2. build_code — "PARAMS = {...}" 한 줄 + recipes/_common.py + recipes/destroy.py 를 이어 붙임
   ▼
[src/blender_fx_mcp/bridge.py]  localhost:9876 소켓. 명령마다 붙었다 뗀다
   │  {"type": "execute_code", "params": {"code": "..."}}
   ▼
[블렌더 안 수신기 애드온 (blender-mcp 의 addon.py)]  메인 스레드에서 코드 실행
   │
   ▼
[레시피]  main() → run_guarded(main) → 표준 출력에 "FX_RESULT {json}" 한 줄
   │
   ▼
[server.py]  parse_result — 마지막 FX_RESULT 를 읽음. ok=false 면 error 문장을 그대로 사용자에게
   │  render 레시피를 한 번 더 보내 미리보기 프레임(png)을 만듦
   ▼
[MCP 클라이언트]  결과 문장(한/영) + 미리보기 이미지
```

목록형 도구(`list_objects`·`inspect_mesh`·`list_snapshots`)는 같은 내용을 구조화 값(`structuredContent`)으로도 준다(`_with_data`).
AI 가 문장을 다시 파싱하지 않고 이름·크기를 집는다. 실패는 다른 도구처럼 문장만.
`doctor` 도 점검 항목마다 `ok`·`fix`(다음 할 일)와 `failed`(고쳐야 할 항목 id)를 준다(`--json` 과 같은 항목 모양, `doctor.check_rows`).
`last_error` 는 마지막 도구 실패(시각·도구·첫 줄, 집 폴더 `~`, 7일 넘으면 `stale: true`, `doctor.last_error`)라 AI 가 신고 초안에 오류 문장을 다시 묻지 않는다(`--json` 도 같은 칸).

AI 는 블렌더 코드를 짜지 않습니다. 검증된 레시피와 값만 고릅니다.

### 파일별 역할

| 파일 | 하는 일 |
|---|---|
| `src/blender_fx_mcp/server.py` | MCP 도구 정의, 인자 미리 검사(`CHOICES`·`RANGES`, 같은 표로 도구 스키마의 `enum`·`minimum`·`maximum` 도), 레시피 조립(`build_code`), 결과 문장, 긴 작업 진행 알림(`FxServer`·`_progress`) |
| `src/blender_fx_mcp/bridge.py` | 수신기와 소켓 통신, 연결 거부·시간 초과 오류 문장 |
| `src/blender_fx_mcp/disk.py` | 출력 폴더 디스크 여유(doctor 선택 항목, 굽기 전 1GB 아래면 멈춤)와 지울 수 있는 묶음(캐시·스냅샷·실행 결과)별 크기 |
| `src/blender_fx_mcp/i18n.py` | `t(한국어, 영어)` — `BLENDER_FX_LANG`, 없으면 로캘로 언어 고르기 |
| `src/blender_fx_mcp/doctor.py` | `blender-fx-doctor` 준비물 점검 |
| `src/blender_fx_mcp/headless.py` | `blender-fx-headless` — 소켓 없이 블렌더를 백그라운드로 띄워 레시피 실행(개발·시험용) |
| `src/blender_fx_mcp/first_render.py` | `blender-fx-first-render` — 공식 `mcp` 클라이언트로 서버를 띄워 첫 렌더까지(저장소 없이 PyPI 로). `examples/first_render.py` 는 그 껍데기 |
| `src/blender_fx_mcp/opener.py` | 렌더 결과를 여는 OS별 명령 한 줄(`open`·`xdg-open`·`start ""`) |
| `src/blender_fx_mcp/recipes/_common.py` | 레시피 공용 도우미: `FxError`·`L()`·`run_guarded`·재질·힘장·렌더 품질 |
| `src/blender_fx_mcp/recipes/destroy.py` 등 | 효과 하나당 파일 하나. 블렌더 안에서만 돈다(`bpy`) |
| `scripts/e2e_socket.py` | 실제 MCP 클라이언트 → 서버 → 열린 블렌더까지 끝까지 확인 |
| `tests/` | 아래 "시험 경로" |

### 레시피 규칙

- 맨 위에 `PARAMS`(dict)가 있다고 가정합니다. 서버가 붙입니다. `PARAMS["_lang"]` 은 `ko`/`en`.
- `def main(): ... return dict(...)` 뒤에 `run_guarded(main)`. 성공이면 `FX_RESULT {"ok": true, ...}`.
- 사용자에게 보일 실패는 `raise FxError(L("한국어", "English"))`. 그 밖의 예외는 원인 추적이 함께 갑니다.
- 레시피는 문자열로 블렌더에 보내져 실행되므로 커버리지 측정에서 빠집니다.

### 시험 경로

```
블렌더 없이 (CI server-tests, 3.11·3.12·3.13·3.14)
  tests/test_server*.py · test_doctor.py · test_headless.py · …
  가짜 소켓·가짜 레시피 결과·가짜 실행 파일로 server/bridge/doctor/headless 를 시험

bpy 모듈로 (CI recipe-tests-bpy: Linux · recipe-tests-bpy-macos: macOS arm64, 같은 bpy 판)
  tests/test_recipes*.py → headless.run_steps → BLENDER_FX_BLENDER(파이썬+bpy) 로 레시피 실행
  macOS 러너(가상 머신)에서도 Metal 렌더가 됨(2026-10-12 첫 실행 1098 통과). 두 작업 모두 PR 을 막음
  Mantaflow 유체는 bpy 휠에서 깨져 있어 bpy_wheel_fluid.py 가 되살린 뒤 돈다(5.2 이상. 그 아래 휠은 app_only 건너뜀)

블렌더 앱으로 (Mac · 손 실행 app-tests 워크플로)
  uv run pytest -q  — app_only 까지 전부
  uv run python scripts/e2e_socket.py  — 블렌더 창 + 수신기를 켠 상태에서 끝까지
```

새 효과를 더하는 순서는 [CONTRIBUTING.md](../CONTRIBUTING.md), 오류 문장별 해결법은 [troubleshooting.md](troubleshooting.md).

## English

### The path of one tool call

```
[MCP client: Claude, Cursor, Codex, ...]
   │  tool call  destroy(target="Building", material="brick", pieces=200)
   ▼
[src/blender_fx_mcp/server.py]  MCP server over stdio, 33 tools
   │  1. check_choices / check_ranges: typos and out-of-range values fail here, before Blender
   │  2. build_code: one "PARAMS = {...}" line + recipes/_common.py + recipes/destroy.py
   ▼
[src/blender_fx_mcp/bridge.py]  socket to localhost:9876, one connection per command
   │  {"type": "execute_code", "params": {"code": "..."}}
   ▼
[receiver add-on inside Blender (addon.py from blender-mcp)]  runs the code on the main thread
   │
   ▼
[recipe]  main() → run_guarded(main) → prints one "FX_RESULT {json}" line
   │
   ▼
[server.py]  parse_result reads the last FX_RESULT; if ok=false the error sentence goes to the user as is
   │  then sends the render recipe to make preview frames (png)
   ▼
[MCP client]  result sentence (Korean or English) + preview images
```

The list tools (`list_objects`, `inspect_mesh`, `list_snapshots`) also return the same content as `structuredContent` (`_with_data`),
so the AI picks names and sizes without re-parsing text. Failures stay plain sentences like every other tool.
`doctor` also returns each check's `ok` and `fix` (the next step) plus `failed` (ids to fix), in the same row shape as `--json` (`doctor.check_rows`).
`last_error` holds the last failed tool (time, tool, first line, home folder as `~`, `stale: true` after 7 days, `doctor.last_error`), so a bug report draft needs no copied error (`--json` has the same field).

The AI never writes Blender code. It only picks a tested recipe and its values.

### Files

| File | Role |
|---|---|
| `src/blender_fx_mcp/server.py` | MCP tools, argument checks (`CHOICES`, `RANGES`, also written into the tool schemas as `enum`/`minimum`/`maximum`), recipe assembly (`build_code`), result sentences, progress notifications for long work (`FxServer`, `_progress`) |
| `src/blender_fx_mcp/bridge.py` | Socket talk with the receiver; connection-refused and timeout messages |
| `src/blender_fx_mcp/disk.py` | Output folder free space (optional doctor check; bakes stop below 1GB before reaching Blender) and size per clearable group (caches, snapshots, run results) |
| `src/blender_fx_mcp/i18n.py` | `t(korean, english)`, picks the language from `BLENDER_FX_LANG`, else the locale |
| `src/blender_fx_mcp/doctor.py` | `blender-fx-doctor` setup check |
| `src/blender_fx_mcp/headless.py` | `blender-fx-headless`: runs recipes in background Blender without the socket (development, tests) |
| `src/blender_fx_mcp/first_render.py` | `blender-fx-first-render`: starts the server with the official `mcp` client and goes up to a first render (works from PyPI, no checkout). `examples/first_render.py` wraps it |
| `src/blender_fx_mcp/opener.py` | One OS-specific command line that opens a render result (`open`, `xdg-open`, `start ""`) |
| `src/blender_fx_mcp/recipes/_common.py` | Shared recipe helpers: `FxError`, `L()`, `run_guarded`, materials, force fields, render quality |
| `src/blender_fx_mcp/recipes/destroy.py` etc. | One file per effect. Runs only inside Blender (`bpy`) |
| `scripts/e2e_socket.py` | End-to-end check: real MCP client → server → open Blender |
| `tests/` | See "Test paths" |

### Recipe rules

- Assume a `PARAMS` dict at the top; the server prepends it. `PARAMS["_lang"]` is `ko` or `en`.
- End with `run_guarded(main)` after `def main(): ... return dict(...)`. Success prints `FX_RESULT {"ok": true, ...}`.
- User-facing failures: `raise FxError(L("Korean", "English"))`. Any other exception is sent with its traceback.
- Recipes are sent to Blender as strings, so coverage does not measure them.

### Test paths

```
Without Blender (CI server-tests, Python 3.11, 3.12, 3.13, 3.14)
  tests/test_server*.py, test_doctor.py, test_headless.py, ...
  fake socket, fake recipe results and fake executables test server/bridge/doctor/headless

With the bpy module (CI recipe-tests-bpy: Linux; recipe-tests-bpy-macos: macOS arm64, same bpy version)
  tests/test_recipes*.py → headless.run_steps → recipes run by BLENDER_FX_BLENDER (python + bpy)
  Metal rendering works on the macOS runner VM (first run 2026-10-12: 1098 passed); both jobs block PRs
  Mantaflow fluids are broken in bpy wheels; bpy_wheel_fluid.py repairs them first (5.2 or newer; older wheels skip app_only tests)

With the Blender app (Mac, manual app-tests workflow)
  uv run pytest -q  — everything, app_only included
  uv run python scripts/e2e_socket.py  — end to end with the Blender window and receiver running
```

How to add an effect: [CONTRIBUTING.md](../CONTRIBUTING.md). Fixes by error message: [troubleshooting.md](troubleshooting.md).
