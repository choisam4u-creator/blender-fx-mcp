# 변경 이력

## [0.8.2] - 2027-01-02

**English summary**

Pictures that match the words: every effect was rendered in Blender 5.2.6, looked at, and fixed where the picture was wrong.

*Fixes*
- **Explosions billow.** The force field that throws the pieces also pushed the gas, so 0.3 s after the blast the smoke filled its whole domain and the rest of the shot was a flat
  black box. Smoke now ignores that force and grows from a cluster of swelling lobes: a fireball that burns about a second and cools into grey smoke. The domain scales with `power`.
- **Dust is a haze**, not grey marbles, and the wrecking ball is smooth dark steel. In `preview` renders dust stays faint so it does not hide the pieces.
  Hazy puffs cost more to draw: with software rendering a `dust="high"` collapse took about 1.8 times as long and an explosion about 1.25 times as long as in 0.8.1.
- **The ground reaches the horizon.** The corner of the ground plane used to show as a peaked skyline with a blue band. The far ground is scenery only: no physics, not listed, not exported.
  A new scene's ground without a `ground` material is mid grey instead of near white, so fire, smoke and sparks stand out.
- **Water poured on a tall building reaches the ground.** The liquid domain was narrower than the splash; it is now as wide as its longest side, at the same cell size.
- **Sparks are streaks** that point where they fly, and **flags keep waving**: a steady wind rolled the cloth into a stiff triangle. Small flags (1 m) fly too.
- **The ocean has no brown wedge** at the edge of the waves.

*Tests and CI*
- `tests/test_recipes_looks_right.py` measures each of these in Blender; all but the two flag sizes that already flew fail on 0.8.1. It also checks explosions 8 m and 20 m up.

*Docs*
- The README pictures (collapse GIF and effect sheet) are rendered again with this version.

**고침**

- 폭발 연기가 터지고 0.3초 만에 네모난 검은 벽이 되던 문제. 조각을 날리는 힘장(수십 톤 건물에 맞춘 세기)이 기체도 밀어 연기가 도메인을 가득 채우고
  벽에서 잘렸다. 연기는 그 힘을 받지 않게 하고, 불덩이는 크고 작은 덩어리가 벌어지며 부풀게, 1초쯤 타다 회색 연기로 식게 했다.
  연기가 연기에 지는 그늘을 켜 뭉게뭉게한 결이 보인다. 도메인은 `power` 에 맞춰 커진다
- 먼지가 회색 구슬처럼 보이던 문제. 가장자리로 갈수록 사라지고 군데군데 해진 뿌연 뭉치로 바꿨다. 조각이 날아간 자리에 먼지 꼬리가 남는다. 충격체는 각진 흰 공에서 매끈한 쇠공으로
  뿌연 뭉치는 겹쳐 그리는 값이 더 든다. 소프트웨어 렌더로 재면 `dust="high"` 붕괴는 0.8.1 의 약 1.8배, 폭발은 약 1.25배 걸린다
- 바닥판 모서리가 산처럼 솟은 지평선으로 보이던 문제. 바닥판 바깥을 지평선까지 채운다(보이기만 하고 물리·목록·내보내기에는 안 낀다)
- 높은 건물에 쏟은 물이 땅에 닿기 전에 사라지던 문제. 물 공간의 가로를 가장 긴 변까지 넓혔다(격자 한 칸 크기는 그대로)
- 불꽃이 점으로 보이던 문제. 날아가는 쪽을 보는 줄기로 바꾸고 더 오래, 더 많이 튄다
- 깃발이 세모로 말려 굳던 문제. 깃발 둘레에 작은 소용돌이 바람을 돌린다. 1m 안팎의 작은 깃발도 난다
- 바다 물결 끝에 갈색 땅 같은 쐐기가 보이던 문제. 물결 골 밑으로 비치던 틈을 먼바다가 메운다
- 바닥 재질을 안 고른 새 장면의 바닥을 거의 흰색에서 중간 회색으로. 불·연기·불꽃이 바래 보이지 않는다

**시험**

- 위 문제들을 블렌더에서 숫자로 재는 `tests/test_recipes_looks_right.py`. 원래도 날던 깃발 크기 둘만 빼고 0.8.1 에서 모두 실패한다. 8 m·20 m 위에서 터지는 폭발도 본다

**문서**

- README 의 무너지는 건물 GIF 와 효과 그림 여섯 장을 이 판으로 다시 뽑음

## [0.8.1] - 2026-12-28

**English summary**

*Fixes*
- **Fire on a wall shows from the front.** `fire(target=…)` on a box without windows lit only the edges: the burning layer was thinner than one grid cell
  and the render sliced depth too coarsely, which also drew stripes on slanted walls. Flames now climb every side in separate tongues,
  windows stay visible, and it looks alike from a 0.3 m box to a 10 m building. `density=0` (the new default of `fire`) picks the smoke density from the size.

*Tests and CI*
- A front-view pixel test for fire on 2 m and 4 m walls without windows, and one that the fire burns evenly to the last frame. Every recipe test also passes on Blender 5.3.1 (`bpy` wheel, Linux).

*Docs*
- The fire picture in the README is rendered with the new fire.

**고침**

- 창 없는 상자에 붙인 불이 테두리만 빛나고 정면은 비던 문제(2m 상자는 거의 안 붙음). 원인은 셋이다. 불이 나는 띠의 두께(`surface_distance`)는
  격자 칸 수인데 미터로 여겨 한 칸이 안 됐고, 렌더가 볼륨의 깊이를 32칸으로 성기게 나눠 얇은 불이 빠졌고(비스듬한 벽의 줄무늬도 이것),
  벽 전체가 고르게 타 결이 없었다. 띠를 두 칸 이상으로, 깊이를 128칸으로 하고, 불이 군데군데 솟게 했다. CPU 렌더는 장당 30%쯤 느려진다
- `fire` 의 `density` 기본값을 0(자동: 대상 크기에 맞춤)으로. 전처럼 하려면 `density=3.5`. `smoke` 와 허공의 불(`at`)은 그대로

**시험**

- 창 없는 2m·4m 벽을 정면에서 그려 불빛이 벽을 덮는 비율을 재는 시험(고치기 전 0%. 다 덮어도 창이 안 보이므로 실패), 불의 양이 끝 프레임까지 고른지 재는 시험
- bpy 5.3.1 휠(Linux)에서 레시피 시험 전체 통과, 먼지를 켠 붕괴 200번 모두 정상

**문서**

- README 의 효과 그림 가운데 불을 새로 렌더

## [0.8.0] - 2026-12-28

Python 3.10 을 빼면서 버전 네 곳(`pyproject.toml`·`__init__.py`·`server.json.example`·`CITATION.cff`)과 `uv.lock` 을 0.8.0 으로 올렸다.

**English summary**

*Breaking*
- Python 3.11 or newer is required. Python 3.10 reached end of life in 2026-10; 0.7.0 is the last release that supports it.

*Pictures that match the words* (found by rendering every effect in Blender 5.2.6 and looking at it)
- **`destroy` collapses instead of bursting.** The pieces' collision margin sat outside their hulls, so neighbours started 4 cm inside each other and
  shot apart on impact (a 3-floor building rose up to 5.4 m). The margin now goes inside the hull and the same hit raises pieces by 0.1 m; `max_rise_m` reports it.
  With dust on, about one bake in twenty also crashed Blender (0.7.0 too): the collision shape was read from a mesh that another thread was
  rebuilding for the dust particles. Pieces now read their own mesh; the motion is the same.
- **Pieces keep all materials of the model.** Fracturing reset every face to the first material, so window glass and multi-material models turned one colour. `surface_materials` lists what survived.
- **Fire and explosions look like fire.** Brightness follows the simulated flame instead of an even glow, flames rise off the wall instead of hugging it (a plain box without openings still shows little fire on its front face), smoke rises,
  the fireball has detail, and an automatic camera backs off to fit the blast (a view set with `camera` or by hand is kept).
- **Snow, rain and ash fall from frame 1** (a 48-frame snow scene had no visible flake), over the whole view; `start_frame` still starts them later. `cloth_flag` flies out and ripples (it sagged against the pole; `reach` reports it).
- **Water, sea and sky.** Clear liquids refract what is behind them (a thin puddle on a light floor is clear, not black) and no longer climb an invisible wall at the edge of the simulation; `ocean` is smooth, reaches the horizon and is seen from the water;
  `sky="procedural"` no longer washes the scene out or casts a second shadow. A scene with no light and an untouched grey background gets a daylight sky.

*Fixes*
- **A failed call leaves the scene as it was.** A misspelled target no longer deletes the previous explosion or fire (`explode`, `emit`);
  `water` no longer deletes the previous water and resets the frame range before its checks; `destroy` stops on a mesh without faces before touching
  the scene; `export_model` checks the format before `bake_physics` turns the pieces into keyframes; `import_model` removes what it imported when no
  part matches `parts`. `restore("before_restore")` (undoing an undo) swaps the two states instead of overwriting one, and `destroy`/`reset_destroy`
  with a target no longer delete unrelated effects (ocean, water, smoke, flag, wind) or other buildings' glue.
  `ocean`, `wind`, `cloth_flag`, `emit`, `explode`, `water` and `particles` read every argument (positions included) before removing the previous one, and `set_ground` no longer shows the hidden ground under an ocean.
- **Bad values stop before Blender, with the values to use.** `width`/`height` 16-7680, `fps` 1-240 (24/30/60 recommended) and frame numbers from 1
  in `render_preview`, `render_video`, `set_render`, `set_timing` and `set_physics`; a reversed pair (`frame_end` before `frame_start`,
  `slow_to` not after `slow_from`) gets the swapped values; a position (`at`, `domain_at`) must be three numbers, and `explode` checks it before checking bake space or fracturing the target. `samples` out of range gets recommended values like the other numbers.
  Tool schemas now carry the same choices and ranges (`enum`, `minimum`, `maximum`), so a client can show or check them before calling.
- **Timing.** `set_timing(fps=…)` always failed after already changing the scene (duplicate result key); fixed. `global_slow` is relative to the
  original speed (asking twice no longer stretches 48 → 192 frames; 1.0 undoes it). `set_timing` and `render_video` say the length in seconds
  ("72 frames = 3s at 24fps"), and `set_timing` says when Blender moved the other end of the range (`frame_start=500` alone pushes `frame_end`).
  `set_timing` with both `global_slow` and `slow_from`/`slow_to` bakes the simulations once, after both changes (it baked twice), and names any
  simulation whose time could not be keyed (`not_applied`) instead of skipping it silently.
  `render_video` with only `frame_start` after the scene's end (or only `frame_end` before its start) says to give both, not to swap them.
- **Rendering.** Renders keep the samples and size set with `set_render` (`render_video` uses them by default); `render_preview` without a size
  follows that aspect at 640 on the long side (a 1080×1920 scene previews at 360×640).
  A Blender crash in a later step no longer hides the results of earlier steps (result lines are flushed), so the error names the step that crashed.
  A result line cut off mid-write (Blender quit or timed out while printing it) no longer surfaces as a raw JSON error; the step that stopped is named, or the error says the line was cut off.
- **Smaller tool list, structured results, clearer errors.** The tool list each client loads is 24% smaller (33,015 → 25,093 characters) and the server
  instructions shorter (Korean 656 → 515, English 994 → 819), both under a tested budget. `list_objects`, `inspect_mesh`, `list_snapshots` and `doctor`
  return MCP structured content (`doctor`: `ok`, `fix` and `help` per check, plus `last_error`, also in `--json`). A receiver failure or a missing result line says how to report it
  (`blender-fx-doctor --issue`); a dropped connection, a cut-off reply and invalid `BLENDER_FX_TIMEOUT`/`BLENDER_FX_PORT` each get their own message;
  `set_ground` under an ocean names `reset_destroy` (it named a `reset` tool that does not exist). Docs no longer mention `destroy` arguments that do not exist.
  Every tool failure now carries MCP `isError: true` (same text), so a client or AI no longer has to read the word "Failed" to tell.
- **Install and doctor.** Install commands use the PyPI package (`uvx blender-fx-mcp`, `uvx --from blender-fx-mcp blender-fx-doctor`); git is no longer
  needed. doctor says when PyPI has a newer release (quiet offline or with `BLENDER_FX_NO_UPDATE_CHECK=1`), links the troubleshooting section for each
  failed check, ends an all-OK report with the next step (a first prompt or `examples/first_render.py`), and when less than 5GB is free names the largest parts of the output folder and the tool that clears each. Progress notifications use
  plain words ("Baking the liquid — 45s so far"). The manual-install hint for a missing `mcp` library is `pip install blender-fx-mcp`
  (it named a `[cli]` extra that does not exist, which zsh, the macOS default shell, rejects with "no matches found").

*Tests and CI*
- `examples/first_render.py` runs end to end in tests against the real server and a fake Blender receiver socket
  (five progress lines, exit 0 and the PNG paths; a recipe failure exits 1 with the error, the way back and how to report it).
- The release workflow checks the tag through `release_check.py --tag`, so the rule lives in one place and is tested; CI lints every workflow with a pinned actionlint.
  A CodeQL job scans the Python code and the workflows on every PR, push to main and weekly (results in the Security tab).
- A Blender test fails every recipe once with a representative bad argument and compares the scene before and after; tests keep every
  server-side error telling the next step in Korean and English, and tool and argument names in the docs real.
  CI type-checks the server code with a pinned mypy (`uv run --with mypy==2.4.1 mypy`); the last type errors are fixed.
  Fluids (water, smoke, fire) are now tested on every PR. The `pip install bpy` module ships Mantaflow classes without their parent classes, so every bake aborted and those five tests
  were always skipped in CI; `blender-fx-headless` repairs the bindings in memory (bpy 5.2+). CI moved from bpy 5.0.1 to 5.2.6, the Blender version the project supports, on Linux and macOS.
- Maintainer scripts: `release_notes.py vX.Y.Z` prints a CHANGELOG section as GitHub release notes (`--draft` for an unreleased one),
  and `release_check.py --tag vX.Y.Z` checks a tag before it is pushed, with the same rule the release workflow uses.
  `release_check.py` also checks that the help-link table is current and that `scripts/lint.sh --print` matches the CI lint steps.
  After PyPI publishing, the release workflow opens a draft GitHub release with these notes and the packages (only that job can create releases; a person publishes it).
  SECURITY and SUPPORT list 0.7.x (the latest on PyPI) as supported until 0.8.0 ships; `release_check.py` asks to trim them to the new series once the release is dated.
  Releases now carry signed build provenance for the wheel and sdist (`gh attestation verify <file> --repo choisam4u-creator/blender-fx-mcp`; bundle attached as `.intoto.jsonl`).
- Security: the indirect dependency `opentelemetry-api` is raised to 1.46.1 (GHSA-mf5v-w3w3-f6cg); the weekly `pip-audit` job is green again.
  The `mcp` dependency is capped below the next major (`mcp[cli]>=2.0,<3`), so a future SDK 3 can't break installs before it is tested.
- Fuzzing: an Atheris (libFuzzer) target in `fuzz/` feeds random text to the two parsers of Blender's replies (`FX_RESULT` lines and the receiver's socket bytes); the `fuzz` workflow runs it for two minutes on related PRs, pushes to main and weekly.

*Docs*
- Troubleshooting: "Still on the old version" (clear the uv cache; use the `git+` address only to try unreleased `main`), and "Argument value rejected"
  (the range, choice, order and finite-number errors the server stops before Blender; a test keeps each sentence searchable on the page).
- README shows a real collapse GIF and six effect stills (rendered in Blender 5.2.6; steps and values in `docs/demo-script.md`), a PyPI version badge, and (both languages) a three-line "Getting help": `doctor --issue` → the matching form → reply targets.
- `docs/maintenance.md` has an eight-step release procedure (bump, check, tag, build, approve, PyPI, registry, release notes), tested against `release.yml`,
  and "Responding to red CI" (fix within the week after 3 days red, or open an issue); `triage_report.py` no longer lets a cancelled run hide a red branch.
- `docs/registry.md` and `docs/maintenance.md` say to run `release_check.py --tag` before pushing a tag.
  `docs/README.md` lists the docs for users and maintainers; the internal planning reports (HTML) moved to `docs/history/` with an index.
- README quick start: the uv step gives the Linux and Windows install commands directly (it used to point to doctor, which itself needs uv),
  and each step links the troubleshooting section to read when stuck. Troubleshooting has a new "uv not found" section.
  A test keeps the quick start at five steps or fewer up to the first render.
- CONTRIBUTING (both languages) has "Error message rules": what was wrong, the next step, real tool names, a Korean/English pair, and the tests that enforce them.

**동작 변화**
- ⚠️ Python 3.11 이상이 필요합니다. Python 3.10 은 2026-10 에 지원이 끝나(EOL) 약속대로 뺐습니다(0.7.0 이 3.10 을 지원한 마지막 판).
  `requires-python`·분류자·ruff `target-version`·CI 행렬·`uv.lock`·SUPPORT·README 배지·architecture·maintenance 를 함께 고침. 3.10 에서만 쓰던
  간접 의존성 `exceptiongroup` 이 빠져 제3자 라이선스 표도 39개. 시험의 `importorskip("tomllib")` 는 보통 import 로

**그림이 말과 맞게** (2026-12-27, 블렌더 5.2.6 으로 효과를 하나씩 렌더해 눈으로 보고 고침)
- `destroy`: 무너지지 않고 위로 터지던 것. `use_margin` 을 켜면 충돌 여유 2cm 가 볼록 껍질 바깥에 붙어 맞닿은 조각이 처음부터 4cm 파고든 상태였다. 끄면 블렌더가 껍질 안쪽에 넣는다
  (3층 건물 120조각, 왼쪽 충격: 최대 상승 5.40m → 0.09m). 결과에 `max_rise_m`
- `destroy`: 조각에서 둘째 재질부터 사라지던 것. `materials.clear()` 가 면의 재질 번호를 모두 0 으로 되돌렸다. 결과에 `surface_materials`
- `fire`·`explode`: 불빛을 온도(Blackbody) 대신 시뮬레이션의 `flame` 값으로. 부력(`beta` 1 → 10)·타는 속도(0.9 → 0.25)를 고쳐 불길이 벽에서 떨어져 치솟는다. 폭발은 노이즈로 결을 더하고, 자동 구도일 때만 카메라가 물러난다
- `particles`: `start_frame` 을 안 주면 첫 프레임 전부터 내리고 있던 것처럼(눈은 지붕 위에서 땅까지 19초라 짧은 장면에서 안 보였음). 뿌리는 넓이는 대상의 키도 본다
- `cloth_flag`: 천의 바람 감도를 올리고(힘장 세기는 그대로라 파티클·연기는 영향 없음) 돌풍·미리 계산 30프레임. 결과에 `reach`
- `ocean`: 부드러운 면, 어두운 청록 재질, 수평선까지 이어지는 테두리, 바다만 있는 장면은 물 위 낮은 구도. `water`: 굴절 재질(물 두께를 격자 두 칸으로 줘 바닥에 깔린 얇은 물도 맑음), 옆벽 열기(`pool` 은 그대로)
- `sky="procedural"`: 블렌더 5 의 바뀐 이름(`MULTIPLE_SCATTERING`·`aerosol_density`)에 맞추고 세기를 낮춤, 태양 원반을 꺼 그림자가 두 방향으로 지지 않게. 조명도 하늘도 없는 장면에는 낮 하늘을 깐다. 바닥은 480m 로 넓혀 모서리가 안 보인다

**고침**
- `destroy` 에 먼지를 켜면 굽는 도중 가끔 블렌더가 꺼지던 문제(0.7.0 에도 있음, bpy 5.2.6 실측 20번에 1번쯤 세그폴트). 충돌 모양을 읽는 메시를
  먼지 파티클이 다른 스레드에서 다시 만들고 있었다. 이제 조각의 원본 메시에서 읽는다(움직임은 같음, 고친 뒤 300번 모두 정상)
- 유체(물·연기·불) 시험 5개를 PR 마다 돌린다. `pip install bpy` 휠의 Mantaflow 클래스는 상속이 풀려 있어(`LevelsetGrid.setConst` 없음) 굽기가 늘 중단됐고, 그래서 CI 에서 계속 건너뛰었다.
  `bpy_wheel_fluid.py` 가 프로세스 메모리에서 상속을 되살린다(5.2.6·5.3.1 휠에서 5개 통과, 5.0.1 은 되살려도 중간에 멈춰 건너뜀). CI 를 지원 판인 bpy 5.2.6(파이썬 3.13)으로 올림
- 유체를 굽는 레시피의 결과가 가끔 통째로 사라지던 것: Mantaflow 가 C 로 찍는 진행 줄이 중간에 끊긴 자리에 결과 줄이 붙어 서버가 못 알아봤다. 결과 줄을 늘 새 줄에서 시작
- 도구 실패에 MCP `isError: true` 를 붙임(문장은 그대로 "실패: …" + 해결법 링크). 전에는 실패를 보통 결과로 돌려줘서, 클라이언트·AI 가
  첫 낱말("실패:")을 읽어야만 실패인 줄 알았다. `examples/first_render.py` 도 `is_error` 로 판단(0.7.0 까지의 서버를 위해 문장 머리 검사는 남김)
- `release_check.py` 파일 점검에 Mac 실측 한 줄: `docs/test-reports/latest.md` 의 종합이 FAIL 이거나 날짜가 30일 넘게 오래됐으면 "Mac 에서 `scripts/mac_report.py` 를 다시"(release.yml 의 태그 점검도 같은 함수라 실제 블렌더 결과 없이 출시되지 않음). maintenance 출시 절차 2단계 한/영.
- `triage_report.py` CI 칸에 "흔들림" 줄: 목록 API 는 실행마다 마지막 시도만 주어 재실행해서 초록이 되면 표에서 사라졌음 → `run_attempt` > 1 인 초록 실행의 앞 시도(`attempts/N-1`)가 빨가면 표 아래에 워크플로·최근 30일 횟수·실행 링크(종료 코드에는 안 셈). maintenance '빨간 CI 대응' 한/영.
- `last_error`(doctor `--json`·MCP `doctor` 구조화 값)에 `stale`: 7일 넘은 마지막 실패는 `true`, `--issue` 표 "최근 실패한 도구" 끝에 "오래됨(7일 넘음), 지금 문제와 다를 수 있음"(한/영). 지난주 실패가 오늘 신고에 섞여 엉뚱한 원인을 쫓지 않게.
- `blender-fx-first-render --help`(`-h`)는 사용법·종료 코드를 한/영으로, 서버 명령을 못 찾으면 traceback 대신 종료 코드 2 와 다음 할 일.
- 첫 렌더 확인을 저장소 없이: 본체를 패키지 모듈 `blender_fx_mcp.first_render` + 콘솔 진입점 `blender-fx-first-render` 로 옮김(`uvx --from blender-fx-mcp blender-fx-first-render`). `examples/first_render.py` 는 같은 코드를 부르는 껍데기. README 한/영·doctor 다음 할 일에서 "(저장소에서)" 조건이 빠짐.
- `render_preview`·`render_video` 결과 끝 줄과 `examples/first_render.py` 끝에 결과를 바로 여는 명령 한 줄(macOS `open`·Linux `xdg-open`·Windows `start ""`, 경로 따옴표): 미리보기는 폴더, 영상은 mp4, 예제는 첫 PNG. 블렌더가 다른 컴퓨터면 붙이지 않음(한/영).
- `triage_report.py` CI 칸이 취소된 실행(새 push 로 concurrency 가 끊은 것)·건너뛴 실행·포크 PR 승인 대기를 세지 않음: 빨간 main 위에 취소된 실행 하나가 있으면 CI 가 초록으로 보이던 문제. GitHub REST 문서의 실제 응답 모양(`workflow_runs[]`·`jobs[]` 모든 칸, 쪽 나눔, 재실행)을 고정 자료(`tests/fixtures/github_actions_rest.json`)로 시험. `docs/maintenance.md` 에 "빨간 CI 대응" 한/영(3일 넘으면 그 주에 고치거나 이슈로)
- `release_check.py` 파일 점검에 두 줄: 해결법 대응표(`gen_help_index.py`)가 문서·오류 문장과 같은지, `scripts/lint.sh --print` 가 ci.yml lint 단계와 같은지(다르면 양쪽 명령과 고칠 곳). 출시 절차 8단계는 이 스크립트 하나만 돌리므로. bash 가 없으면 lint 줄은 건너뜀 + 시험 3개
- `examples/first_render.py` 가 도구 실패로 끝나면(종료 코드 1) 마지막 줄에 신고 방법: `uvx --from blender-fx-mcp blender-fx-doctor --issue` 출력을 버그 양식에(표에 방금 실패한 도구가 이미 들어감). 한/영·실제 진입점·가짜 수신기 끝까지 시험
- `blender-fx-doctor --json` 과 MCP `doctor` 도구 구조화 값에 `last_error`(마지막 도구 실패의 시각·도구·첫 줄, 집 폴더 `~`, 없으면 null). `--issue` 표의 "최근 실패한 도구" 와 같은 값이라 AI 가 신고 초안을 만들 때도 오류 문장을 다시 묻지 않음. 버그 양식 "무엇이 나왔나" 칸에 "표에 이미 있으면 위 표 참고" + 시험
- `blender-fx-doctor` 가 모두 정상이면 마지막 줄에 다음 할 일 하나: AI 에게 보낼 첫 문장(또는 `/first_demo`)과 AI 없이 확인하는 `uv run python examples/first_render.py`. MCP `doctor` 도구는 AI 가 할 순서(`make_demo_building → snapshot → destroy → render_preview`). 실패가 있으면 붙이지 않음 + 한/영·실제 도구 이름·예제 명령 시험
- 해결법 링크 끝까지 시험: 서버를 stdio 하위 프로세스로 띄우고 가짜 수신기가 레시피 실패(+traceback)를 돌려줄 때, 도구 결과 첫 줄이 "실패: … 해결법: …#절" 이고 링크가 한 번만·traceback 은 그 뒤에 남는지, 서버 쪽 오류(`restore` 스냅샷 없음)도 같은지, 하위 프로세스가 `last_error.txt` 를 남기는지(한/영)
- `blender-fx-doctor --issue` 표에 "최근 실패한 도구" 한 줄: 도구가 실패하면 서버가 출력 폴더 `last_error.txt` 에 시각·도구 이름·문장 첫 줄(300자)을 덮어쓰고 doctor 가 읽어 붙임(집 폴더 `~`, 표를 깨는 `|` 는 `\|`). 못 쓰거나 못 읽어도 결과는 그대로. 시험이 개발자의 출력 폴더를 건드리지 않게 conftest 가 시험마다 `BLENDER_FX_OUT` 을 임시 폴더로
- `scripts/triage_report.py` 에 CI 칸: 기본 브랜치·열린 PR 마다 워크플로별 최신 실행이 빨가면 빨간 지 며칠째(연달아 실패한 첫 실행부터)·실패 잡 이름·실행 링크, 3일 넘으면 ⚠ 와 종료 코드 1(`--no-ci` 로 끔). 최근 30일 실행만 물어 `--paginate` 가 끝없이 받지 않게. `triage.yml` 에 `actions: read` 만 더함 + 가짜 응답 시험
- `scripts/lint.sh`: CI lint 잡과 같은 세 검사(ruff·actionlint·zizmor)를 CONTRIBUTING 판 표에서 읽은 판으로 한 줄에. actionlint 는 판을 고정한 `shellcheck-py` 를 함께 깔아(`--with`) PATH 에 shellcheck 가 없어도 `run:` 검사를 건너뛰지 않음(10/15~17 lint 빨강이 로컬에서 안 보이던 원인). CI 도 같은 명령으로 바꾸고, 스크립트 명령이 CI 단계와 같은지·하나가 실패해도 셋 다 돌고 실패를 이름으로 알리는지 시험
- 서버 쪽 도구 실패(스냅샷 없음·`before_restore` 예약 이름·`keep` 범위·FX_RESULT 없음·디스크 부족·유한한 숫자 등)에도 첫 줄 끝에 `해결법: …#절` 링크. `gen_help_index.py` 가 `server.py` 의 `BlenderError(t(…))` 열쇠까지 표에 넣고 `_fail` 이 붙인다(이미 링크가 있는 연결 오류는 그대로). 해결법 문서에 `clear_snapshots(keep=…)` 거부 문장
- `water` 결과에 격자 한 칸 크기(m)와 "더 작은 물방울이 필요하면 resolution=N(한 칸 X m, 굽기가 몇 배 느려짐)" 한 줄. 상한 320 이면 `domain_at`·`domain_size` 로 공간을 줄이라고.
- `fire`·`smoke` 의 `target`, `water(mode="object")` 의 `source_object`·`obstacles` 에 지난 효과의 보조 메시(`list_objects` 에 보이는 `FX_EmitFlow`·`FX_LiquidFlow` 등)를 주면, 정리 함수가 그것을 지운 뒤 `StructRNA … has been removed` 로 멈춰 지난 효과만 사라지던 것. 지우기 전에 원래 메시 이름을 알려 주며 멈춘다(한/영, bpy 시험).
- CI lint 가 10/15(PR #20 부터) 빨갛던 것: actionlint 의 shellcheck 가 커버리지 줄의 따옴표 없는 `$GITHUB_STEP_SUMMARY`(SC2086)를 잡음. 따옴표로 감싸고, 로컬에서도 같게 보려면 shellcheck 가 PATH 에 있어야 한다고 CONTRIBUTING 한/영에.
- 해결법 문서에 서버 쪽 오류 문장 5개(스냅샷 없음 2가지·FX_RESULT 없음·`before_restore` 예약 이름·원격 블렌더 되돌리기)와 새 절 "Snapshot or restore refused". 서버·bridge 의 `BlenderError` 문장이 문서에 없으면 시험이 잡음.
- `.github/workflows/triage.yml`: 주 1회 `scripts/triage_report.py` 를 읽기 권한(`issues`·`pull-requests: read`)만으로 돌려 첫 답 목표 표를 잡 요약에만 남김(댓글·라벨 없음, 넘은 것은 경고). 권한·진입점 시험.
- CodeQL 정적 분석 작업 `.github/workflows/codeql.yml`: 파이썬(서버·레시피·스크립트)과 워크플로를 PR·main 푸시·매주 본다(OpenSSF Scorecard SAST). 결과는 Security 탭. SECURITY 공급망 표 한 줄, 시험 `test_codeql_workflow_scans_python_and_workflows`
- 퍼징: `fuzz/fuzz_parsers.py`(Atheris, libFuzzer)가 블렌더 응답을 푸는 두 곳(FX_RESULT 줄, 수신기 소켓 바이트)에 무작위 글을 넣는다. `fuzz` 워크플로가 관련 PR·main push·매주 2분씩 돌린다(OpenSSF Scorecard Fuzzing)
- 레시피 오류 문장(대상 없음·굽기 결과 없음·형식·내보내기 등 52개 문구) 끝에 `해결법: …/troubleshooting.md#절` 링크. 전에는 연결 오류에만 있었다. 표는 `scripts/gen_help_index.py` 가 문서에서 만들고, 링크가 그 문장을 설명한 절인지 시험이 본다.
- `import_model` 결과에 레시피 알림(닫히지 않은 메시·면이 많음·부품 합침/뺌·충돌용 껍데기 의심)이 빠져 있던 것 고침. `size` 없이 가져온 모델의 가장 긴 변이 0.05m 미만이나 500m 초과면 cm·mm 단위일 수 있다며 다시 가져올 `import_model(size=…)` 값을 한/영으로 알려 줌.
- `fire`·`smoke`·`explode` 결과에도 격자 한 칸 크기(m)와 "뭉개져 보이면 resolution=N" 한 줄(상한 256 이면 공간 줄이기: 불·연기는 radius·power·at, 폭발은 radius·더 작은 대상). 사용자가 준 resolution 은 더 이상 "(자동)"이라 하지 않음.
- 문제 해결 문서에 새 절 셋(오브젝트·파일을 찾을 수 없음, 먼저 다른 단계가 필요함, 내보내기 실패)과 부수기·가져오기·인자 절 보강: 레시피가 내는 오류 문장마다 Ctrl+F 로 찾을 인용과 다음 할 일. 문서에 없는 새 오류 문장은 시험이 잡음.
- `scripts/triage_report.py`: 열린 이슈·PR 의 첫 답까지 일수를 SUPPORT.md 목표(7·14일)와 대조해 넘은 것만 표로(`gh api` 만 씀, 토큰 저장 안 함). 유지보수 문서 이슈 분류 6단계.
- 실패한 호출이 장면을 바꾸지 않게(레시피 6곳): `explode`·`emit` 은 대상 이름이 틀리면 지난 폭발·불을 지운 뒤 멈췄고, `water` 는 이름·크기 검사 전에
  지난 물을 지우고 프레임 범위를 1~ 로 바꿨고, `destroy` 는 면 없는 메시에서 다른 효과를 지우고 바닥·카메라를 만든 뒤 멈췄고, `export_model` 은
  `bake_physics` 로 조각 물리를 키프레임으로 바꾼 뒤 "지원하지 않는 형식" 으로 멈췄고, `import_model` 은 `parts` 가 안 맞으면 가져온 부품을 남겼다.
  bpy 시험이 레시피 11종에 잘못된 인자 17개를 넣고 앞뒤 장면(오브젝트·역할·모디파이어·프레임·fps·크기)을 비교한다
- `set_timing` 에 한쪽만 준 값(`frame_start=500`)으로 블렌더가 다른 쪽을 따라 옮기면 결과에 "알림: … 옮겼습니다" 와 함께 주라는 안내
- 해결법 문서에 "인자 값이 거부됨" 절(범위·선택지·순서·유한한 숫자). 서버가 실제로 만든 한/영 문장이 문서에서 검색되는지, 서버의 검사 함수가 모두 시험에 드는지 시험
- 영어 요약 *Fixes* 를 주제별 6개로 다시 묶음(첫 항목이 29줄 한 덩어리였음) + 미출시 절 요약 항목 6줄 상한 시험
- CI 액션: `actions/checkout` v7.0.1, `astral-sh/setup-uv` v10.3.0, `actions/stale` v11.0.0(dependabot #12·#17·#14 검토 뒤, SHA·입력·node24 확인)
- 예제 이름 시험: `examples/*.py` 의 docstring·print 문장 속 이름과 실제로 부르는 도구·인자(`call_tool`·`STEPS`)가 서버에 있는지
- CI lint 잡이 판을 고정한 actionlint(`actionlint-py` 1.7.12.25)로 워크플로 전체를 검사. 태그 때만 도는 release.yml 의 문법·표현식 오류를 PR 단계에서 잡는다 + 시험
- `set_timing(global_slow=0.5)` 를 두 번 시키면 시간 배율은 2배 그대로인데 길이만 또 늘어(48 → 96 → 192프레임) 뒤 절반이 멈춘 화면이던 문제.
  배율은 늘 원래 속도 기준(다시 시켜도 겹치지 않음), `global_slow=1` 이면 되돌림. 같은 호출의 `frame_end` 는 원래 길이로 본다
- `set_timing`·`render_video` 결과 문장에 영상 길이를 초로("72프레임 = 24fps 로 3초"). 프레임 수만으로는 몇 초짜리인지 몰랐다
- 문서 도구·인자 이름 시험을 `examples/README.md`·`docs/architecture.md`·`CONTRIBUTING.md` 까지 넓히고(기여자 문서의 내부 함수 이름은 코드에 있어야 함),
  호출 안 인자 이름(`destroy(glue_max=3)` 꼴)도 본다. recipes.md 가 `destroy` 도구에 없는 `hold_until` 을 도구 호출처럼 적던 것을 "서버 안쪽 값"으로
- `blender-fx-doctor` 의 "해결법:" 줄이 문서 첫머리 대신 실패 항목의 절로 바로(uv → `#uv-not-found`, 애드온·연결 → `#connection-refused`,
  클라이언트 → `#tools-not-visible-in-the-client`, 디스크 → `#fluid-bake-failed`, 출력 폴더 → 새 절 `#output-folder-not-writable`). `--json`·MCP `doctor` 도구는 항목마다 `help` 로. 앵커가 실제 절 제목인지 시험
- 블렌더가 뒤 단계에서 죽어도(세그폴트) 앞 단계의 결과 줄(FX_RESULT)이 남게 바로 내보냄(flush). 전에는 버퍼에 남은 채 사라져 "결과 0개, 1번째 단계에서 멈춤" 처럼 엉뚱한 단계를 지목했다(Mac CI 에서 실제로 봄). 시험은 PYTHONUNBUFFERED 없이 버퍼를 비우지 않고 끝나는 프로세스로 확인
- 블렌더가 결과 줄(FX_RESULT)을 찍다가 꺼지거나 시간 초과로 끊겨 줄이 잘리면, 서버가 날 JSON 오류(`Expecting ',' delimiter` 등)를 그대로 내던 문제. 잘린 줄은 결과로 세지 않아 "몇 번째 단계에서 멈춤" 안내가 나가고, 결과가 하나도 없으면 "결과 줄을 찍다가 멈췄습니다" 로 알린다. 퍼징을 붙이자마자 찾음
- `set_timing(fps=…)` 가 결과에 `fps` 가 겹쳐 늘 실패하던 문제(장면은 이미 바뀐 뒤). 거꾸로 준 쌍(`frame_end` < `frame_start`, `slow_to` ≤ `slow_from`)은
  서버가 블렌더에 보내기 전에 바꿔 줄 값과 함께 막고, 레시피도 순서·슬로모션 대상 검사를 길이·fps 를 바꾸기 전에 한다(실패했는데 장면이 반쯤 바뀐 채 남던 문제)
- `set_timing` 에 `global_slow` 와 `slow_from`/`slow_to` 를 함께 주면 시뮬레이션을 두 번 굽던 것을 두 변경이 끝난 뒤 한 번만 굽게. 시간 키를 못 넣은 시뮬레이션은 조용히 건너뛰지 않고 `not_applied` 로 알려 준다. 레시피 `main` 을 검사·범위·전체 슬로모션·구간 슬로모션·다시 굽기 함수로 나눔
- `snapshot` 이 같은 이름(이름 정리 뒤 같아지는 `a b`·`a_b` 포함)의 이전 스냅샷을 덮어쓰면 그렇다고 알려 준다
- ruff 에 실제 결함을 잡는 규칙(bugbear `B`, 닫히지 않는 파일 `SIM115`, 쓰지 않는 변수 `RUF059`)을 더하고 걸린 9곳을 고침
- `destroy(target=B)`·`reset_destroy(target=B)` 가 그 대상과 상관없는 효과(바다·물·연기·불·파티클·바람·깃발)와 다른 건물의 접착까지 지우던 문제.
  대상을 정하면 그 대상의 조각·접착과 충격체만 지운다(대상 없이 `reset_destroy()` 는 전처럼 모두)
- 빠른 미리보기(워크벤치)가 장면의 렌더 셰이딩(그림자·캐비티·외곽선·조명)을 켠 채 남기던 문제. 렌더 뒤 원래대로
- `set_render` 로 정한 샘플·크기를 렌더가 무시하던 문제: 미리보기·굽기 뒤 미리보기가 샘플을 16 으로 영구히 덮었고, `render_video` 는 늘 1280×720 이었다.
  이제 렌더는 바꾼 샘플을 되돌리고, `quality="final"` 은 `set_render` 의 샘플을, `render_video` 는 크기를 안 주면 `set_render` 크기(정한 적 없으면 720p)를 쓴다.
  `render_video(fps=60)` 결과에 옛 fps 를 보고하던 것, 미리보기가 중간에 실패하면 해상도·형식·경로·엔진이 바뀐 채 남던 것도 고침
- 모든 대화마다 클라이언트 문맥에 들어가는 도구 목록을 24% 줄임(33,015 → 25,093자): 인자마다 붙던 `title`, 문장 도구의 `{"result": 문자열}` 출력 스키마
  (응답마다 같은 문장을 `structuredContent` 로 한 번 더 보내던 것), 독스트링 들여쓰기를 뺌. 설명 문구는 그대로. 상한 시험(`tests/test_tool_budget.py`)
- 목록형 도구(`list_objects`·`inspect_mesh`·`list_snapshots`)가 문장과 같은 내용을 MCP 구조화 출력(`structuredContent`)으로도 준다. 전에는 JSON 을 문자열로만 줘
  (구조화 값은 `{"result": "...문자열..."}` 껍데기) AI 가 다시 파싱해야 했다. 실패는 다른 도구처럼 문장만
- `render_preview` 가 `set_render` 로 어떤 크기를 정해도 늘 640×360 으로 렌더해 세로·정사각 구도를 확인할 수 없던 문제. 크기를 안 주면 정한 비율을 긴 변 640 으로 줄여
  (1080×1920 → 360×640, 640 보다 작으면 그대로, 정한 적 없으면 640×360). 하나만 주면 나머지는 비율로
- `nan`·`inf` 실수 인자를 블렌더에 보내기 전에 막음(전에는 블렌더 안에서 `NameError: inf` 로 원인 모를 오류). `save_blend`·`render_video` 의 `name` 을
  파일 이름으로 정리(`/tmp/x`·`../x` 가 출력 폴더 밖으로 나가거나 Windows 에서 `:`·`?` 로 깨지던 문제). doctor `--json` 도 집 폴더를 `~` 로 가리고,
  `/home/sam:`·`/home/sam,` 처럼 문장부호가 붙은 경로도 가린다
- 도구 인자 스키마에 서버가 검사하는 고정 목록·범위를 함께 적음(`enum`·`minimum`·`maximum`, 같은 `CHOICES`·`RANGES` 표에서). 전에는 설명 글에만
  있어서, 클라이언트가 값을 미리 보여 주거나 검사할 수 없었다. 기본값이 특별값(0 = 지금 값 그대로)인 인자는 빼고, 검사·오타 안내는 그대로 서버가 한다
- 수신기 연결 오류를 원인대로: 연결 뒤 끊김(블렌더가 굽다가 죽음)은 "명령 도중 연결이 끊겼습니다 → 블렌더 확인·restore" 로(전에는 "연결할 수 없음·애드온 설치"),
  응답이 중간에 끊기면 받은 바이트 수와 함께, JSON 객체가 아닌 응답은 "알 수 없는 응답"으로. 객체 뒤 군더더기가 붙어도 기다리지 않고, 큰 응답을 빠르게 읽는다.
  `BLENDER_FX_TIMEOUT=0`·음수·글자, 숫자가 아니거나 범위 밖인 `BLENDER_FX_PORT` 는 모든 도구가 같은 한 문장(고칠 곳)으로 알린다(전에는 0 이면 애드온 설치 안내, 글자면 예외).
  해결법 문서에 새 문장 4개
- `explode` 가 건물을 조각낸(수 분) 뒤에야 굽기 인자(`resolution` 등) 범위 검사에 걸려 장면이 조각만 난 채 남던 문제. 두 단계 인자를 조각내기 전에 모두 본다
- CI lint 에 서버 쪽 타입 검사(mypy 2.4.1, 판은 CONTRIBUTING 표, 설정은 `pyproject.toml` 의 `[tool.mypy]`, 레시피 제외). 남은 타입 오류 고침:
  `disk.py` 경로 인자 타입, `headless.py`·`first_render.py` 의 단계 표 타입, `FxServer.add_tool` 이 상위 클래스와 같은 인자를 받게
- `restore("before_restore")`(되돌리기를 되돌리기)가 되돌아갈 파일을 지금 장면으로 먼저 덮어써 그 상태를 잃던 문제. 원본을 옮겨 두고 열어 두 상태가 맞바뀐다.
  `snapshot` 에 `before_restore` 이름은 쓸 수 없게(예약)
- 다른 컴퓨터의 블렌더(`BLENDER_FX_HOST`)에서도 `restore` 이름이 틀리면 블렌더에 먼저 물어 직전 상태(before_restore)를 덮어쓰기 전에 멈춘다
- 설치 명령을 PyPI 패키지로: `uvx blender-fx-mcp`, 점검은 `uvx --from blender-fx-mcp blender-fx-doctor`(git 이 없어도 됨).
  README·`examples/`(설정 3개·README·스크립트 2개)·doctor 등록 안내·연결 거부 오류·버그 양식. troubleshooting 에 "새 판이 나왔는데 예전 판이 돎"
  (`uv cache clean blender-fx-mcp`, 미출시 `main` 은 `git+` 주소로) 절
- doctor 의 "mcp 라이브러리 설치 안 됨" 직접 설치 안내를 `pip install blender-fx-mcp` 로(없는 extra `[cli]` 를 적어 pip 는 경고, macOS 기본 셸 zsh 는 "no matches found" 로 실패). 안내한 extra 가 pyproject 에 있는지 시험
- doctor "출력 폴더 여유 공간" 이 5GB 아래면 출력 폴더의 큰 묶음(구운 캐시 `cache_*`·`clear_snapshots` 가 실제로 지울 스냅샷·렌더 결과·폴더 바로 아래 파일)과 크기를 큰 것부터 보이고,
  지울 방법(`clear_caches`·`clear_snapshots`·날짜 폴더나 내보낸 파일을 손으로)을 같은 순서로 짝지어 안내. 100MB 아래 묶음은 빼고, 다 작으면
  "출력 폴더는 작아서 지워도 소용없음" 이라고 말한다(전에는 크기와 상관없이 늘 `clear_caches` 를 권함)
- `docs/README.md`: 사용자·관리자 문서와 작업 기록을 한눈에. 개발 중 기획·완료 보고 HTML 11개는 `docs/history/` 로 옮기고 목록(README)을 붙임
  (docs 첫 화면에 내부 기획서가 사용자 문서와 섞여 보이던 것을 정리)
- `docs/maintenance.md` 에 출시 절차 8단계(한/영): 판 올리기 → `release_check.py --build --tag` → 태그 → build 잡 → 환경 `pypi` 승인
  → PyPI 확인 → 레지스트리 → GitHub 릴리스 노트(CHANGELOG 절 복사), 잘못 민 태그 지우기. 문서의 잡·환경·artifact 이름이 release.yml 과 같은지 시험
- 시험: `examples/first_render.py` 를 진짜 서버(stdio) + 가짜 블렌더 수신기(소켓, 애드온과 같은 JSON 규약)로 끝까지.
  5단계 진행 줄·종료 코드 0·서버가 출력 폴더에 만든 PNG 경로·되돌리기 안내(한/영), 블렌더 안 레시피 실패면 오류 문장·렌더 안 부름·종료 코드 1
- README 첫 화면에 PyPI 판 배지(패키지 이름이 pyproject 와 같은지 시험). 파이썬 판 배지는 PyPI 분류자 대신 main 의 pyproject 를 따름
- README 한/영에 "도움 받기" 3줄(`doctor --issue` → 맞는 양식 3개 → 첫 답 목표, 보안은 SECURITY.md). 명령·양식·일수가 실제와 다르면 시험이 실패한다
- `scripts/mac_report.py`: CLOUD-NOTES 맨 위 Mac 명령을 돌려 `docs/test-reports/latest.md` 를 새로 쓴다(명령별 PASS/FAIL·걸린 시간·실패 끝 25줄, 집 폴더는 `~`)
- 시험: 서버 쪽 커버리지 100%(남은 오류 갈래), bpy 레시피 시험 4분대 → 2분대
- 진행 알림 문장을 내부 레시피 이름(`save_blend: …`) 대신 사람 말로: "물 굽는 중 — 45초 지남(블렌더에서 작업 중)" / "Baking the liquid — 45s so far".
  레시피 27개 모두 한/영 이름표가 있는지 시험
- 시험: 진행 알림을 배포 형태 그대로(서버를 stdio 하위 프로세스로, 느린 가짜 수신기) 공식 클라이언트 `progress_callback` 까지 확인.
  알림 간격은 `BLENDER_FX_PROGRESS_EVERY`(초, 기본 5)
- `scripts/release_notes.py vX.Y.Z`: CHANGELOG 의 그 절을 GitHub 릴리스 본문으로(영어 요약 먼저, 절 맨 앞 관리자 메모는 빼고, 끝에 PyPI 주소).
  없는 판·미출시 판은 종료 코드 1. 출시 절차 8단계가 손 복사 대신 이 명령을 쓴다(자동 게시는 하지 않음)
  `--draft` 면 미출시 절도 맨 위에 초안 표시를 달아(PyPI 설치 줄 없이) 미리 보여 준다
- release.yml 에 `attest` 잡: 휠·sdist 의 빌드 출처 증명(SLSA provenance, Sigstore 서명)을 GitHub 증명 저장소에 올리고, 서명 묶음 `blender-fx-mcp-vX.Y.Z.intoto.jsonl` 을
  릴리스 초안에 함께 붙임(OpenSSF Scorecard Signed-Releases). 확인은 `gh attestation verify <파일> --repo choisam4u-creator/blender-fx-mcp`
- doctor "새 판" 선택 줄: PyPI 에 설치된 판보다 새 판이 있으면 `uv cache clean blender-fx-mcp` 뒤 클라이언트 재시작을 안내(pip 면 `pip install -U`).
  2초 제한, 네트워크가 없거나 `BLENDER_FX_NO_UPDATE_CHECK=1` 이면 줄 없이 건너뜀. MCP `doctor` 도구에서는 묻지 않음
- `scripts/release_check.py --tag v0.8.0`: 밀 태그가 `v` + pyproject 판인지 본다. `v` 가 빠졌거나 판이 다르면 고칠 곳과
  이미 밀었을 때 지우는 명령을 적는다. `release.yml` build 잡도 셸 비교 대신 같은 명령(`--tag "${GITHUB_REF_NAME}"`)을 돈다
- 보안: 간접 의존성 `opentelemetry-api` 를 1.46.1 로 올림(GHSA-mf5v-w3w3-f6cg). 12-01 부터 빨갛던 매주 `pip-audit` 가 다시 통과
- 의존성 `mcp[cli]>=2.0` 에 상한 `<3`. mcp SDK 는 2.0 에서 모듈 이름(`FastMCP` → `MCPServer`)까지 바뀌었다. 다음 큰 판이 나와도 시험하기 전에
  사용자 설치가 깨지지 않는다. 시험이 상한(바로 다음 큰 판)과 `uv.lock` 이 맞는지 본다

## [0.7.0] - 2026-10-11

버전 네 곳(`pyproject.toml`·`src/blender_fx_mcp/__init__.py`·`server.json.example`·`CITATION.cff`)과 `uv.lock` 의 루트 패키지 판을 0.7.0 으로 올렸다
(`tests/test_registry.py`·`scripts/release_check.py` 가 어긋나면 실패한다). 태그·릴리스·PyPI 게시는 사람이 승인한 뒤 Mac 에서 한다(아래 "출시 순서" 4~5).

**English summary**

*Deprecation*
- 0.7.0 is the last release that supports Python 3.10 (end of life 2026-10). 0.8.0 will require Python 3.11 or newer.

*Fixes*
- `import_model` with `size` reported the volume from before resizing; fixed. Rigid-body `glue` no longer crashes headless `bpy`
  or adds a stray constraint to the active piece.
- All server, recipe and doctor messages, and the MCP server instructions, now follow `BLENDER_FX_LANG=en`.
  Without it the language follows the locale: English unless it is Korean (Korean when no locale is set).
- Arguments with fixed choices (`material`, `pattern`, `quality`, ...) and numeric ranges (`pieces`, `resolution`, `frames`, ...)
  are checked **before** anything is sent to Blender, with the allowed values and the closest match in the error.
  Out-of-range values used to be clamped silently.
- `BLENDER_FX_TIMEOUT` now also extends the bake and render tools, and the timeout error says how long it waited and how to raise it.
- All 33 tools carry MCP annotations; tools that overwrite or delete data are marked `destructiveHint`.
  MCP prompts `/first_demo` (building → collapse → preview), `/my_model` (import → inspect → collapse) and `/undo_last` (snapshot list → confirm → restore) appear in the client's `/` menu.
- `blender-fx-doctor` ends with numbered next steps in install order (uv with the command for this OS, add-on install path, Connect, port),
  shows the Blender executable as optional `[- ]` (only headless tests need it), and `--json` prints the same checks with language-independent ids.
  Headless runs and doctor read Blender output as UTF-8, so non-UTF-8 bytes on Windows no longer raise `UnicodeDecodeError`.
  The connection-refused error now names one next step: install the add-on (none found), click Connect, or match a changed port.
  Missing model, HDRI and snapshot paths list similar files or existing snapshots, a mistyped `target` gets "Did you mean 'Building'?",
  and every recipe error says what to do next.
  `restore` with an unknown name stops before touching Blender, so it no longer overwrites the previous `before_restore`.
  Water, smoke and explosion bakes stop before touching Blender when less than 1GB is free; doctor shows free space.
  Relative paths are resolved on this computer before reaching Blender (whose working folder is `/` for a Finder-launched app):
  `export_model` writes them into the output folder, `import_model` and the HDRI look in the server folder, then the output folder.
  New `clear_snapshots(keep=5)` deletes old snapshots (never `before_restore`); `clear_caches` and it report the space freed and left.
  Long bake, render and save tools send an MCP progress notification every 5 s while Blender works.
  `blender-fx-doctor --issue` prints Markdown for bug reports with the home folder masked as `~`; the bug form shows it as a table (`--json` goes in its own optional field).
  `ping_blender` and doctor show the connected Blender version and warn when it is not the tested LTS.
  doctor also looks for `blender-fx` in Claude Code, Claude Desktop, Cursor and Codex settings and, if missing, prints the register command (optional step; not in the MCP `doctor` tool, whose caller is already connected).
  When only Claude Desktop, Cursor or Codex is installed it names that client's config file and example instead, with the full `uvx` path
  for desktop apps that do not see the shell PATH; `--json` adds `clients`. Running the server command in a terminal prints a short
  "not frozen" hint on stderr. New troubleshooting section: tools not visible in the client.

*Tests and CI*
- Server-side unit tests grew from 9 to over 540, running on Python 3.10–3.14 in CI with coverage in the job summary (99%).
- Most recipe tests run without the Blender app through `pip install bpy`; Mantaflow tests are marked `app_only`.
- Static checks keep every message in Korean/English pairs and every tool description's value list equal to what the server accepts.
- ruff lint, Dependabot, read-only workflow tokens and SHA-pinned actions, an OpenSSF Scorecard job and badge, and a daily job that closes `needs-info` issues after 30 quiet days.
- CI runs every test file except the Blender-only recipe tests, fails below 95% server coverage, and checks the built wheel and sdist metadata (metadata version, version, project URLs, license expression, README, `mcp-name`) and runs `twine check`.
- Security: the indirect dependency `pyjwt` is raised to 2.15.1 (PYSEC-2026-4141, PYSEC-2026-4183); a weekly `pip-audit` job checks `uv.lock`.

*Docs*
- English sections in the README and `docs/recipes.md`; new `docs/troubleshooting.md`, `docs/architecture.md`, `docs/maintenance.md`, `SUPPORT.md`,
  `SECURITY.md`, `CODE_OF_CONDUCT.md` and `CITATION.cff`.
- Client configs for Claude Desktop, Cursor and Codex in `examples/`, plus `first_render.py` (terminal to first preview PNG with `[i/5]` progress lines, exit 2 with next steps if not connected, linked from the README install section); YAML bug, feature request and question forms and a PR template.
- `server.json.example` matches the 2025-12-11 MCP registry schema, and `scripts/release_check.py` checks a release in one step.
- `docs/third-party-licenses.md` lists the license of every installed dependency; CI checks them against a permissive allow list.
- The README first screen is four numbered setup steps in doctor's order (uv → add-on → Connect → register), each with the doctor line that confirms it.

**지원 종료 예고**
- 0.7.0 이 Python 3.10 을 지원하는 마지막 판입니다(3.10 은 2026-10 EOL). 0.8.0 부터 Python 3.11 이상이 필요합니다.

**고침**
- `blender-fx-doctor --issue`: 이슈에 붙일 마크다운(판·OS·파이썬·블렌더·클라이언트·언어 표 + 점검 전체), 집 폴더(사용자 이름)는 `~` 로 가림.
  버그·질문 양식이 이것을 권한다. `--json` 에 `lang_source`. 버그 양식의 doctor 칸은 `render` 없이 받아 표·접기가 그대로 보이고
  (전에는 코드 블록 안 글자로 보였음), `--json` 은 `render: json` 인 별도 선택 칸
- 긴 도구(굽기·렌더·저장) 동안 5초마다 MCP 진행 알림("save_blend: 블렌더에서 작업 중 — 45초"). 클라이언트가 progressToken 을 줄 때만 보내고,
  진행 알림을 받으면 시간 제한을 늘려 주는 클라이언트에서는 긴 굽기가 끊기지 않는다
- 디스크 여유 점검: doctor 에 "출력 폴더 여유 공간" 선택 줄(5GB 아래면 `[- ]`, 이 폴더가 쓰는 크기·`clear_caches` 안내). 물·연기·폭발 굽기는 여유가 1GB 아래면
  블렌더에 보내기 전에(폭발은 조각내기 전에) 멈추고 해결법을 알려 준다. 해결법 문서에 그 문장
- 상대 경로를 블렌더에 보내기 전에 이 컴퓨터의 절대 경로로 푼다. 전에는 블렌더의 작업 폴더(Finder 로 켠 Mac 앱은 `/`) 기준이라
  `export_model("tower.glb")` 가 쓰기 실패하거나 엉뚱한 곳에 생겼다. ⚠️ 동작 변화: 내보내기 상대 경로는 출력 폴더(`BLENDER_FX_OUT`) 안에,
  가져오기·HDRI 상대 경로는 서버 작업 폴더 → 출력 폴더 순으로 찾고, 둘 다 없으면 찾아본 폴더와 "전체 경로로 다시"를 말하며 블렌더에 보내지 않는다.
  `import_model` 결과 끝에 파일 전체 경로. 블렌더가 다른 컴퓨터(`BLENDER_FX_HOST`)면 그대로 보낸다
- 새 도구 `clear_snapshots(keep=5)`: 오래된 스냅샷부터 지우고 최근 `keep`개를 남긴다(블렌더가 남기는 `.blend1` 이전 판까지 정리, `before_restore` 는 늘 남김, destructive).
  `list_snapshots` 끝에 개수·합계 크기, 5개를 넘으면 이 도구 안내. `clear_caches` 와 함께 지운 용량과 출력 폴더 디스크 여유를 알려 주고,
  그래도 1GB 아래면 다음 할 일(오래된 스냅샷·렌더 폴더·`BLENDER_FX_OUT`)을 말한다. 지울 캐시가 없었으면 그렇게 말한다
- 대상 이름 오타에 가까운 이름 제안: `destroy(target="building")` → "혹시 'Building' 인가요? 이름은 대소문자까지 같아야 합니다". 메시가 아닌 오브젝트(카메라 등)면 그 종류를,
  장면에 메시가 없으면 `make_demo_building`·`import_model` 을 알려 준다
- 언어 자동 선택: `BLENDER_FX_LANG` 이 없으면 로캘(`LC_ALL`→`LC_MESSAGES`→`LANG`)이 한국어면 한국어, 다른 언어면 영어. 로캘이 없거나 `C`/`POSIX` 면 지금처럼 한국어.
  doctor `--json` 에 `lang_source`(무엇으로 정했는지). ⚠️ 동작 변화: 영어 로캘 터미널에서 환경변수 없이 쓰면 이제 영어
- `import_model` 에 `size` 를 주면 결과의 `volume_m3` 가 크기를 바꾸기 **전** 부피로 나오던 문제.
  4.5m 로 줄인 건물이 144㎥(실제 18㎥)로 보고됐다
- 힘장을 못 만들었을 때의 오류 2곳이 `BLENDER_FX_LANG=en` 에서도 한국어로만 나오던 문제
- 조각 접착(`glue`)이 활성 객체를 잘못 다루던 문제. `constraint_add` 는 임시 문맥이 아니라 뷰 레이어의 **실제 활성 객체**에
  제약을 붙여서, 활성 객체가 없으면 bpy 모듈에서 세그폴트, 있으면 그 객체(조각 하나)에 빈 제약이 하나 더 붙었다.
  접착용 빈 객체를 진짜로 활성화했다가 원래대로 되돌린다
- MCP 서버 안내문(instructions)이 한국어뿐이던 문제. `BLENDER_FX_LANG=en` 이면 영어 안내문을 보낸다
- `BLENDER_FX_TIMEOUT` 이 굽기·렌더 도구(1800초 고정, `render_video` 3600초)에는 먹지 않던 문제. 이제 더 큰 값을 주면 그 도구들도 따라 늘어난다
- 시간 초과 오류가 몇 초 기다렸는지와 `BLENDER_FX_TIMEOUT` 으로 늘리는 방법을 알려 준다
- `blender-fx-doctor` 첫 줄에 blender-fx-mcp 판 번호를 표시(이슈 재현용)
- `blender-fx-doctor` 마지막에 **다음 할 일**을 설치 순서대로 번호를 매겨 보여 준다(uv 는 OS 별 설치 명령, 애드온 설치 메뉴 경로, Connect, 포트를 바꿨으면 포트 맞추기).
- 연결 거부 오류("블렌더에 연결할 수 없습니다")가 원인을 좁혀 다음 한 단계를 말한다: 이 컴퓨터에 수신기 애드온 파일이 없으면 설치 메뉴 경로부터,
  있으면 Connect, `BLENDER_FX_PORT` 를 바꿨으면 BlenderMCP 탭의 Port 도 같은 값으로. 다른 컴퓨터의 블렌더(`BLENDER_FX_HOST`)면 애드온 폴더는 보지 않는다.
- 파일·스냅샷 경로 오류에 다음 할 일: `import_model`·HDRI 파일이 없으면 같은 폴더의 비슷한 이름(없으면 가져올 수 있는 파일, 폴더도 없으면 그 사실)을,
  `restore` 스냅샷이 없으면 있는 스냅샷 이름(없으면 snapshot 으로 먼저 저장)을 알려 준다. 내보내기 실패·면 없음·값 순서 오류 등 레시피 오류 문장마다 다음 할 일을 붙였다.
- MCP 프롬프트 3개: `/first_demo`(연결 확인 → 연습 건물 → 스냅샷 → 붕괴 → 미리보기, `impact`·`material` 선택), `/my_model`(스냅샷 → 모델 가져오기 → `inspect_mesh` 로 상태 점검·문제면 확인 → 붕괴 → 미리보기),
  `/undo_last`(스냅샷 목록 → 확인 → restore).
  클라이언트의 `/` 메뉴에서 바로 골라 README 의 예시 문장을 복사해 붙이지 않아도 된다. 인자가 틀리면 가능한 값을 문장으로 돌려준다.
- doctor 에 **MCP 클라이언트 등록** 선택 항목: Claude Code(`~/.claude.json`·폴더의 `.mcp.json`)·Claude Desktop·Cursor·Codex 설정에서 `blender-fx` 를 찾고,
  없으면 README 4단계 등록 명령을 "(선택)" 할 일로 보여 준다(필수 항목이 모두 OK 면 '모두 정상입니다' 아래 '더 할 수 있는 일').
  MCP `doctor` 도구에서는 이 항목을 뺀다(부른 클라이언트가 이미 연결돼 있으므로).
  Claude Code 가 없고 Claude Desktop·Cursor·Codex 만 깔려 있으면 그 설정 파일과 `examples/` 예제를 안내하고, 창 앱(Claude Desktop·Cursor)에는
  셸 PATH 를 못 보니 `command` 를 `uvx` 전체 경로로 쓰라고 한다(uv 줄에도 `uvx` 경로). `--json` 에 `clients`(등록이 보인 클라이언트).
  그래도 안 보이면 해결법 문서의 새 절 "Tools not visible in the client"(등록 확인 → 앱 완전 재시작 → 설정 파일 위치·문법 → `uvx` 전체 경로)
- 서버 명령(`blender-fx-mcp`)을 터미널에서 직접 치면 stderr 로 "멈춘 것이 아닙니다" + 등록·점검·끝내기 안내(클라이언트가 띄울 때는 조용)
- `ping_blender`·doctor 연결 줄에 연결된 블렌더 판을 보여 주고, 시험한 판(5.2 LTS)이 아니면 한 줄 경고(효과가 실패하면 5.2 LTS 로 다시).
- `restore` 에 없는 이름을 주면 블렌더에 보내기 전에 멈춘다. 지금까지는 자동 저장부터 해서 지난 `before_restore`(진짜 되돌릴 곳)를 덮어썼다.
  MCP 사용에 필요 없는 "블렌더 실행 파일"(헤드리스 시험용)은 못 찾아도 `[X ]` 가 아니라 `[- ]` 선택 항목으로 표시
- 헤드리스 실행·doctor 가 블렌더 출력을 UTF-8 로 읽는다. Windows 기본 코드 페이지로 읽다가 `UnicodeDecodeError` 가 날 수 있던 문제
- 보안: 간접 의존성 `pyjwt` 를 2.15.1 로 올림(PYSEC-2026-4141·4183). 매주 `pip-audit` 로 `uv.lock` 을 점검하는 작업 추가
- 32개 도구 모두에 MCP annotations(`readOnlyHint`·`destructiveHint`·`idempotentHint`·`openWorldHint=false`).
  `restore`·`clear_caches`·`reset_destroy`·`export_model`·`snapshot`(같은 이름 덮어쓰기)은 destructive 로 표시해
  클라이언트가 실행 전에 확인을 띄울 수 있다
- 고정 목록 인자(`impact`·`material`·`pattern`·`glue`·`dust`·`collision`·`interior`·`mode`·`shape`·`liquid`·`kind`·`preset`·`sky`·`quality`)를
  블렌더로 보내기 **전에** 검사한다. 틀리면 가능한 값과 가장 가까운 값을 알려 준다(예: `concret` → "혹시 'concrete' 인가요?").
  지금까지는 블렌더가 꺼져 있으면 오타도 "연결할 수 없습니다"로만 보였고, `interior`·`quality` 오타는 조용히 다른 값으로 돌았다
- 숫자 인자 범위(`pieces` 2~1500, `resolution` 16~320/256, `frames` 12 이상, `focus` 0~1, `samples` 1 이상)를 블렌더로 보내기 **전에**
  검사하고 권장 값을 알려 준다. 지금까지 레시피는 범위 밖 값을 조용히 잘라 써서, `resolution=2000` 을 줘도 320 으로 돌고
  사용자는 왜 결과가 다른지 몰랐다
- `make_demo_building` 의 `style`·`ground` 도 블렌더로 보내기 전에 검사한다
- 도구 설명(docstring)의 값 목록을 실제 허용 값과 맞췄다. `explode` 의 `material`·`pattern`·`dust`·`glue`,
  `destroy` 의 `dust`, `render_video` 의 `quality` 는 설명에 값이 없었고, `interior` 는 "다른 material 이름"으로만 적혀 있었다.
  이제 모든 고정 목록 인자를 `이름: a / b / c` 한 줄로 적고, 시험이 서버 목록과 같은지 확인한다
- `blender-fx-doctor` 가 `--version` 에 아무것도 출력하지 않는 블렌더를 "실행 실패: list index out of range" 대신 "버전 출력 없음"으로 보여 준다
- Windows 에서 `blender-fx-doctor` 가 애드온 경로를 `/`·`\` 섞어 보여 주던 문제, `scripts/release_check.py --dist` 가 Windows 체크아웃(CRLF)으로
  만든 sdist 의 README 본문·`mcp-name` 줄을 못 찾던 문제. CI 에 macOS·Windows 서버 시험을 넣다가 찾음
- `blender-fx-doctor --json`: 같은 점검을 JSON 으로(판·블렌더 경로·호스트·포트·항목별 `id`/결과/내용·실패 목록·해결법 주소).
  항목 `id` 는 언어와 상관없이 같다. 버그 양식에 안내. 줄 출력과 항목·결과·종료 코드가 같은지 시험한다

**시험·CI**
- 블렌더 없이 도는 서버 단위 시험 추가(파라미터 변환·오류 메시지·가짜 소켓 수신기·레지스트리 형식). 9 → 37개
- `pip install bpy`(5.0.1, Python 3.11)로 **레시피 시험 대부분을 블렌더 앱 없이** 돌린다.
  `BLENDER_FX_BLENDER` 에 bpy 를 설치한 파이썬 경로를 주면 된다. CI 에 이 작업을 추가(Linux, 소프트웨어 EGL 렌더)
- bpy 모듈에서 깨지는 기능(Mantaflow 유체)을 쓰는 시험은 `@pytest.mark.app_only` 로 표시해
  bpy 로 돌릴 때만 건너뛴다. 블렌더 앱에서는 전부 돈다
- `run_steps` 실패 메시지에 **몇 번째 단계에서 멈췄는지**와 종료 이유(세그폴트·중단 등)를 넣었다
- 레시피 오류 메시지가 모두 `L(한국어, 영어)` 쌍인지 정적으로 검사하는 시험
- 서버·연결·점검 메시지가 모두 `t(한국어, 영어)` 쌍인지, 도구 설명 첫 줄이 영어인지 정적으로 검사하는 시험
- 공식 블렌더 Linux 빌드로 `app_only` 시험을 돌리는 손 실행 작업 `app-tests`(bpy 4.2·4.5·5.0 휠은 모두 유체가 깨져 있음)
- CI 파이썬 행렬을 분류자의 모든 판(3.10·3.11·3.12·3.13·3.14)으로. 분류자에 있는 판이 행렬에 빠지면 시험이 실패한다
- Python 3.14 지원 추가: 서버 시험 579개가 3.14.6 에서 통과(커버리지 99.35%), `uv.lock` 의 의존성이 모두 cp314 휠을 냄
- ruff lint 작업(판 고정 0.15.20, 설정은 `pyproject.toml`)
- dependabot: uv 의존성·GitHub Actions 판을 주 1회 갱신 PR 로
- CI 서버 시험이 커버리지(레시피 제외)를 작업 요약에 남긴다. 59% → 84%
- 도구 29개를 가짜 레시피 결과로 끝까지 불러 한/영 결과 문장·미리보기 이미지를 확인하는 시험(`tests/test_server_tools.py`). server.py 커버리지 49% → 88%
- 워크플로 기본 토큰을 읽기 전용(`permissions: contents: read`)으로. 빠지면 시험이 실패한다
- `headless.py`·`doctor.py` 실패 갈래 시험(가짜 실행 파일로 즉시 종료·세그폴트·시간 초과·애드온 없음·출력 폴더 쓰기 실패·종료 코드). 서버 쪽 커버리지 84% → 94%
- 워크플로의 외부 액션을 커밋 SHA + 판 주석으로 고정(OpenSSF Scorecard Pinned-Dependencies). 태그로 되돌아가면 시험이 실패한다
- 고정 목록 인자·숫자 범위 검사 시험(`tests/test_server_choices.py`·`tests/test_server_ranges.py`, 도구 설명과 레시피 상수를 ast 로 비교)
- 도구 29개가 블렌더 연결 실패 때 예외 대신 "실패: …"/"Failed: …" 를 고른 언어로 돌려주는지, `ping_blender`·`doctor` 도구 시험. server.py 커버리지 94% → 99%
- 시험 42 → 580개(블렌더 없이 546개)

**문서**
- PyPI 페이지용 `[project.urls]`(이슈·변경 기록·보안 정책)와 Python 3.10~3.14 분류자
- README 첫 화면: 한 줄 소개, 처음 한 번 4단계(uv → 애드온 설치 → Connect → 클로드 등록, doctor "다음 할 일"과 같은 순서, 단계마다 확인할 doctor `[OK]` 줄), 첫 명령 예시, 데모 GIF 자리. "준비물 3가지"도 같은 순서로
- `docs/recipes.md`: 자연어 명령 5개와 실제 결과 수치. 같은 5개를 영어 절(`#english`)로도 적고 README 영어 절에서 링크.
  한/영 예시의 도구 호출이 다르거나, 없는 도구·인자를 쓰거나, 서버 검사(목록·범위)에 걸리면 시험이 실패한다
- `docs/recipes.md` 에 "나머지 도구 한 줄 예시"(한/영): 위 5개 예시에 안 나온 도구 25개를 말 한 마디·호출·결과로.
  32개 도구 중 예시가 없는 도구가 생기거나, 예시 인자가 서버 검사에 막히면 시험이 실패한다
- `scripts/gen_tool_table.py`: README 한/영 도구 표가 서버와 어긋난 곳(빠진 도구, `a/b/c` 로 적은 값 목록이 허용 값과 다름)을 짚고,
  `--draft` 로 도구 설명에서 새 행 초안을 만든다. CONTRIBUTING 의 새 도구 순서에 추가, 시험 3개
- README 에 영어 절(설치·환경변수·첫 명령·도구 전체 표). 한/영 도구 표가 실제 도구와 어긋나면 시험이 실패한다
- `docs/demo-script.md`: 데모 GIF 촬영 대본
- `docs/registry.md`: 공식 MCP 레지스트리 등록 절차
- 버튼 이름을 "Connect to MCP server" 로 통일
- `SECURITY.md`(9876 포트 무인증 수신기 위험·비공개 신고)·`CODE_OF_CONDUCT.md`·기능 요청 이슈 양식(YAML 폼: 원하는 결과·예시 명령·대신 쓰는 방법이 필수 칸)
- 질문 이슈 양식(`question.yml`, 한/영, 라벨 `question`): 하려는 일·해 본 것이 필수 칸, doctor 출력은 선택. SUPPORT 의 질문 줄을 이 양식으로
- 버그 신고 양식을 YAML 폼(`bug_report.yml`, 한/영)으로: doctor 출력·블렌더 판·OS·MCP 클라이언트·재현 명령·결과를 필수 칸으로.
  지금까지 .md 양식은 칸을 비워도 올라갔다. 필수 칸·라벨이 빠지거나 문서가 없는 양식을 링크하면 시험이 실패한다
- `SUPPORT.md`(한/영): 질문·버그·보안 신고를 어디로 보내는지, 응답 목표(보안·버그 7일, 질문·기능 14일), 지원하는 블렌더·파이썬 판 표.
  README 한/영에서 링크. 표의 판이 `pyproject.toml` 분류자·CI 행렬·`bpy` 판·README·SECURITY.md 와 어긋나면 시험이 실패한다
- `examples/`: 클로드 데스크톱·커서·코덱스 연결 설정(코덱스는 굽기용 `tool_timeout_sec`)
- `examples/list_tools.py`: 공식 `mcp` 파이썬 클라이언트로 서버를 stdio 로 띄워 도구 목록·`ping_blender` 결과를 출력하는 예제.
- `examples/first_render.py`: 같은 방식으로 `ping_blender` → `make_demo_building` → `destroy` → `render_preview` 를 차례로 불러 미리보기 PNG 경로를 출력.
  연결이 안 되면 다음 할 일을 출력하고 종료 코드 2, 도구가 실패하면 오류 문장과 종료 코드 1. MCP 클라이언트 없이 첫 렌더까지 확인한다.
  시작 전에 지금 장면을 스냅샷 `first_render_before` 로 저장하고 되돌리는 방법을 출력한다.
  단계마다 `[2/5] make_demo_building … (기다리는 중)` 진행 줄과 걸린 초를 출력한다. README 한/영 설치 절에서 바로 찾을 수 있다.
  블렌더 없이 한/영으로 돌려 도구 목록이 서버와 같은지 시험한다
- README 맨 위 배지(CI·라이선스·Python 판). 실제 파일과 어긋나면 시험이 실패한다
- PR 양식(한/영): ruff·pytest·한/영 문장·새 레시피 확인 칸
- `docs/troubleshooting.md`(한/영): 연결 거부·시간 초과·빈 응답·포트 충돌·유체 굽기 실패·검은 미리보기·부수기/가져오기·영상 실패의
  오류 문장별 해결법. 연결·시간 초과 오류와 doctor 의 "확인 필요" 줄 끝에 이 문서 링크를 붙였다.
  문서의 오류 문장이 소스와 어긋나거나 링크한 절이 없으면 시험이 실패한다
- `docs/architecture.md`(한/영): 도구 호출 한 번이 서버 → 소켓 → 수신기 → 레시피 → `FX_RESULT` 로 지나가는 길, 파일별 역할, 시험 경로.
  README·CONTRIBUTING 에서 링크. CONTRIBUTING 구조 그림의 없는 파일(`splash.py`)을 `water.py` 로 고침
- CHANGELOG 미출시 절 맨 위에 영어 요약(고침·시험·문서). 미출시 절에 영어 요약이 없거나 한글이 섞이면 시험이 실패한다
- `CITATION.cff`: GitHub 저장소 화면에 "Cite this repository" 가 뜬다. 판·라이선스·저장소 주소·저자가
  `pyproject.toml`·LICENSE·server.json 과 어긋나면 시험과 `scripts/release_check.py` 가 실패한다
- `docs/maintenance.md`(한/영): 이슈 분류 순서, dependabot PR 처리(액션 메이저 판은 변경 기록 확인 뒤), 판 번호·출시 주기,
  지원 끝난 파이썬·블렌더 판 정리 기준. README·SUPPORT 에서 링크. 응답 일수·라벨·dependabot 설정과 어긋나면 시험이 실패한다
- `.github/labels.yml`: 라벨 8개(이름·색·한/영 설명)와 maintenance.md 의 `gh label create` 명령. dependabot PR 에는 `dependencies` 라벨만 붙는다.
  양식·문서·dependabot 이 쓰는 라벨이 정의에 없거나 명령과 정의가 다르면 시험이 실패한다
- `needs-info` 30일 마감 자동화 `.github/workflows/stale.yml`(actions/stale SHA 고정, 매일): 23일 조용하면 `stale` 라벨·한/영 안내,
  7일 더 조용하면 닫음. PR 은 건드리지 않음. 권한은 작업 단위 `issues: write` 만. 일수 합이 SUPPORT 의 30일과 다르면 시험이 실패한다
- `SECURITY.md` 에 공급망 조치 표(한/영): 액션 SHA 고정·읽기 전용 토큰·`pull_request_target` 안전·잠금 파일 설치·dependabot·라이선스·Scorecard·패키지 점검과
  그것을 지키는 시험·CI 작업. CI 의 모든 `uv sync` 에 `--locked`(uv.lock 과 다르면 멈춤). 표의 파일·시험이 없으면 시험이 실패한다
- 첫 기여자 인사 `.github/workflows/greet.yml`(actions/first-interaction SHA 고정): 첫 이슈·PR 에 응답 목표·doctor·CONTRIBUTING 길잡이(한/영).
  PR 코드를 체크아웃하지 않음, 쓰기 권한은 작업 단위 `issues`·`pull-requests` 만. 안내한 일수·문서가 실제와 다르면 시험이 실패한다
- OpenSSF Scorecard 작업 `.github/workflows/scorecard.yml`(매주·main 푸시, SHA 고정, `publish_results`)과 README 배지.
  쓰기 권한은 작업 단위 `security-events`·`id-token` 만. 배지 주소·권한이 어긋나면 시험이 실패한다

- 의존성 라이선스 점검 `scripts/license_check.py`: `uv.lock` 에서 `mcp[cli]` 아래 패키지 40개(플랫폼 조건 포함)를 모아 허용 목록(MIT·BSD·Apache-2.0·ISC·PSF·MPL 등)
  안인지, `docs/third-party-licenses.md`(한/영 표)와 같은지 CI lint 작업에서 본다. README 한/영 라이선스 절에서 링크

**배포 준비**
- `server.json.example` 을 MCP 레지스트리 2025-12-11 스키마(camelCase 키)에 맞춤
- README 에 PyPI 소유 확인용 `mcp-name` 줄 추가
- `scripts/release_check.py`: 출시 전 점검(버전 세 곳·CHANGELOG 맨 위 절의 판과 날짜·`mcp-name`, `--build` 면 휠 METADATA 의 판·URL).
  실패 줄마다 고칠 곳을 적는다
- CI 패키징 점검: `uv build` 뒤 `scripts/release_check.py --dist dist` 가 휠·sdist 의 METADATA(판·Project-URL·License-Expression·
  마크다운 README 본문·`mcp-name` 줄)를 본다. 판 번호·"미출시" 점검은 하지 않아 출시 전 PR 에서도 돈다
- 같은 점검에 Metadata-Version(PyPI 가 받는 2.1~2.5) 칸을 더하고, CI 가 `uvx twine@7.0.0 check dist/*` 도 돈다.
  hatchling 이 2.5 를 써서 twine 6.x 는 거부하지만 PyPI·twine 7.0.0 은 받는다(그래서 hatchling 판은 묶지 않음)
- 패키지·레시피·스크립트·예제 파일 41개 첫 줄에 `# SPDX-License-Identifier: MIT`(셔뱅이 있으면 그 다음 줄). 빠지면 시험이 실패한다
- `.gitattributes`: 모든 OS 에서 줄 끝 LF(`*.sh` 포함), 이미지·영상·`.blend` 는 바이너리. 저장소에 CRLF 파일이 생기면 시험이 실패한다
- 모든 마크다운 문서(19개)의 상대 링크와 `#앵커`가 실제 파일·제목을 가리키는지 한 시험으로(`tests/test_docs_links.py`, GitHub 앵커 규칙·한글 제목 포함)
- `release_check.py --dist` 가 휠의 `.dist-info/licenses/LICENSE`, sdist 의 `LICENSE`·`docs/third-party-licenses.md` 포함도 본다(점검 25개)
- CI 서버 시험은 파일을 손으로 적지 않고 블렌더 전용 레시피 시험만 뺀다. 서버 쪽 커버리지가 95% 아래면 실패한다

**출시 순서 (샘님 Mac)**
1. Mac 에서 `uv run pytest -q` 전부 통과(블렌더 앱으로 71개)
2. ~~데모 GIF 를 찍어 `docs/media/demo.gif` 로 넣고 README 주석을 푼다(선택)~~ (0.8.0 에서 넣음)
3. ~~버전 네 곳을 0.7.0 으로, 이 절의 제목을 날짜로 바꾼다~~ — 클라우드 회차(2026-10-11)에 함
4. `uv run python scripts/release_check.py --build` 가 모두 OK 인지 본다(버전 네 곳·CHANGELOG 날짜·휠 METADATA)
5. 태그·PyPI·레지스트리 등록은 `docs/registry.md` 순서대로

## 0.6.3 — 2026-09-21

**진짜 파일로 끝까지 확인**
- 충격체가 **바운딩 박스가 아니라 실제 표면**을 조준한다(`surface_aim`). 팔을 벌린 T 포즈처럼
  가로로 넓고 얄팍한 모델에서 허공을 치는 바람에 조각이 **하나도 움직이지 않았다**
  (움직인 비율 0.0 → **1.0**, 최대 낙하 0.0m → **1.39m**). 데모 건물도 0.09m → 0.29m 로 개선
- `.blend` 가져오기에서 **면이 없는 부품을 자동으로 뺀다**. 리깅 조작용 위젯(`WGT-…`)이
  한 파일에 132개 들어 있어 그대로 합쳐지고 있었다
- 부품 이름 목록이 길면 8개까지만 보여 준다(133개를 다 찍던 문제)
- `import_model` 결과에 `empty_parts` 추가
- 결함 회귀 테스트 6종 추가: 겹친 면, n각형, 거울상(음수 크기), 납작(비균등 크기),
  가로로 넓고 얄팍한 모양의 충격 판정, 실제 `.blend` 캐릭터. 테스트 37 → 42개
- **실제 소켓 경로(블렌더 앱 ↔ MCP)를 v0.5 이후 처음으로 다시 확인**. 12단계 전부 성공
- 배포 파일을 0.6.2 로 새로 만듦

## 0.6.2 — 2026-09-20

**실제 게임 에셋(뼈대 있는 캐릭터) 대응**
- 파일 안 **부품 목록**을 결과에 싣고, `parts` 로 원하는 부품만 골라 가져올 수 있게 함.
  보이지 않는 충돌용 껍데기(면 80개짜리 구)가 섞여 있으면 **경고**한다.
  이 구를 그냥 합치면 캐릭터가 통째로 구가 되어 버렸다(부피 0.14㎥ → 3.66㎥)
- 스킨된 메시는 모디파이어를 **먼저 구운 뒤** 부모를 뗀다. 부모를 떼고 위치를 되돌리는
  순서도 교정. 예전 순서로는 부품이 제자리를 벗어나고 크기가 100배 어긋났다
- 수리 단계 보강: 찌그러진 면 정리, **겹친 면 걷어내기**, **비다양체 모서리의 여분 면 걷어내기**,
  구멍 메우기 2차 시도. 캐릭터가 비다양체 10개·구멍 256개에서 **완전히 닫힘**으로 바뀜
- 정리(`resolve_solid`)가 결과를 더 망가뜨리면 **버리고 원본을 쓴다**(캐릭터에서 비다양체가
  10개 → 8,390개로 늘어난 적이 있다). 대신 조각 불리언에서 자기교차 처리를 켠다.
  이 경로로 캐릭터 보존율 **0.405 → 1.00**
- 완전히 닫히진 않아도 구멍이 면 수의 1% 이하이면 씨앗 안쪽 판정을 쓴다.
  요청 60조각에 50개만 나오던 것이 60개로 회복
- `inspect_mesh` 의 볼록한 정도를 **수리된 닫힌 메시에서만** 계산. 팔다리가 벌어진 캐릭터가
  1.0(완전한 볼록 덩어리)으로 나오던 오류 수정(이제 **0.307**)
- 속이 빈 껍데기 모델은 무게를 통짜로 계산한다는 점과 낮출 `density` 값을 알려 준다
- 부피 비교에서 반올림 제거. 5cm 물건이 보존율 1.25 로 뜨던 문제 수정
- 실제 CC0 게임 캐릭터 회귀 테스트 추가(파일이 없으면 건너뜀). 테스트 36 → 37개

## 0.6.1 — 2026-09-20

**내려받은 무료 에셋도 제대로 부서지게**
- 가져오기(glb/gltf 등)에서 **쪼개진 꼭짓점을 다시 붙인다**. glTF 는 저장할 때 꼭짓점을 쪼개므로
  그대로 두면 모든 면이 따로 놀아 닫히지 않은 메시가 되고 조각내기가 망가졌다(실측 `volume_kept` 15.24)
- 수리를 먼저 하고 면 줄이기를 나중에 하도록 순서 교정. 반대로 하면 결과가 깨졌다
- 보로노이 셀을 **볼록 껍질로 다시 만들어** 항상 닫히게 함. 자르는 도중 생긴 틈 때문에 불리언이 실패하던 문제 해결
- **겹치거나 맞닿은 덩어리를 먼저 하나의 solid 로 정리**(`resolve_solid`). 바퀴가 몸통에 박힌 모델,
  내용물이 바닥에 붙은 모델에서 조각이 통째로 사라지던 문제 해결(실측 0.69·0.93 → 1.00)
- `source_volume_m3` 를 불리언 솔버 기준으로 측정. 겹친 덩어리를 두 번 세어 부풀던 값 교정
- 씨앗 안쪽 판정이 좌표를 두 번 변환하던 버그 수정. 물체가 원점에서 떨어져 있으면
  씨앗이 거의 놓이지 않아 요청한 40개 중 3~4개만 나왔다
- 씨앗을 표면에서 살짝 띄우고 씨앗끼리 최소 간격을 두어 종잇장 같은 조각이 버려지지 않게 함
- 셀 자르기 횟수 상한 제거. 조각이 많을 때 셀이 덜 잘려 겹치고 부피가 부풀었다(실측 1.172 → 1.00)
- `destroy` 결과에 `cells_built`, `empty_cells`, `solid_resolved` 추가
- `destroy` 의 `neighbors` 인자 삭제(정확한 조기 종료가 대신하므로 아무 일도 하지 않았다)
- 결함 있는 에셋(겹침·맞닿음·분리)과 조각 200개 회귀 테스트 추가. 테스트 32 → 35개

## 0.6.0 — 2026-09-20

**아무 메시나 물리에 맞게 부수기**
- 조각내기를 무작위 평면에서 **보로노이 셀 + 정확 불리언**으로 교체. 조각 부피의 합이 원본과 일치(`volume_kept` 1.00)
- 메시 자동 진단·수리: 겹친 점 합치기, 법선 정리, 구멍 메우기, `shell_thickness` 로 껍데기에 두께 주기
- `inspect_mesh` 도구: 닫혔는지, 부피, 오목한 정도, 면 수, 수리 예상 결과와 주의사항
- 조각 분포 `pattern`(impact/uniform/radial/slabs)과 `focus`, 충돌 모양 `collision`, 단면 재질 `interior`
- 재질 8종(콘크리트·벽돌·유리·나무·돌·금속·얼음·석고)과 `density`/`friction`/`bounce` 덮어쓰기
- 면이 많은 모델은 `decimate_to` 로 자동 축소 후 조각내기

**물을 마음대로**
- `water` 도구: `mode`(drop/stream/pool/object), `direction_deg`·`pitch_deg`·`speed` 로 방향과 세기,
  `shape`(sphere/box/column), `liquid` 6종(water/oil/honey/lava/mercury/slime), `viscosity`·`surface_tension`·`gravity_scale`
- 물이 날아갈 거리까지 계산해 도메인을 잡고, 바닥판은 크기 계산에서 제외
- 물 덩어리가 계산 격자보다 작으면 필요한 `resolution` 숫자를 알려 주는 오류
- `splash` 는 `water(mode="drop")` 의 간단 버전으로 유지

**설정 개방**
- `set_physics`: 중력 세기·기울기, 하위단계, 해석 반복, 물리 속도, fps
- `set_render`: 샘플, 모션블러, 해상도, 노출, 필름 룩, 배경 빼기
- `fire`/`smoke` 에 density·dissolve·vorticity·noise, `particles` 에 size·gravity·drag·lifetime·speed

**약점 해결**
- 창문을 벽에 실제로 파냄(하나의 닫힌 껍데기 유지)
- `set_timing(global_slow=)` 로 파티클까지 포함한 전체 슬로모션
- `.abc`(Alembic) 내보내기로 물 표면·조각 움직임을 다른 프로그램으로
- `restore` 가 직전 상태를 `before_restore` 로 자동 저장
- 불 해상도 자동 결정, 빠른 미리보기에서 안 보이는 것 안내, 도구 설명 영어 한 줄 추가
- 충격체가 대상 안까지 파고들어 폭발하던 문제 수정(표면에서 멈추고 물리로 전환)
- 낙하 높이를 마지막 프레임에서 재도록 수정

테스트 32개 (헤드리스 23개).

## 0.5.0 — 2026-09-20

- 스냅샷: `snapshot` / `list_snapshots` / `restore` — 저장해 두고 언제든 그때로 되돌린다
- 조각 접착: `destroy(glue=...)` 로 리지드바디 제약을 만들어 맞은 곳만 무너지는 구조 붕괴
- 창문 건물: `make_demo_building(style="windows")` — 층마다 창문 판(3층 기준 36개)
- 연기·조각 충돌: `explode(smoke_collision=True)`, `fire/smoke(smoke_collision=True)`
- 하늘: `set_look(sky="procedural")` 하늘 텍스처, `hdri=경로` 로 내 HDRI 사진 사용. 하늘 조명이 켜지면 태양을 45%로 낮춤
- 바닥 재질: `set_ground` (asphalt/concrete/grass/sand/dirt/snow), `make_demo_building(ground=...)`
- 영어 메시지: `BLENDER_FX_LANG=en`. 서버·브리지·doctor·레시피 오류 전부
- 수정: 낙하 높이를 마지막 프레임에서 재도록(프레임을 되돌린 뒤 재서 항상 0이었음)
- 테스트 24개 (헤드리스 15개). 실제 블렌더 창 소켓 경로로 스냅샷·되돌리기 확인

## 0.4.0 — 2026-09-19

- FX 작업 도구 13개 추가: `import_model`, `export_model`, `camera`, `camera_shake`, `set_look`, `set_timing`, `clear_caches`, `fire`, `smoke`, `particles`, `wind`, `ocean`, `cloth_flag`
- 공용 도우미 정리: 재질(물·연기·단색), 힘장 만들기, 효과 전체 상자(`fx_bbox`), 프레임 길이 규칙(`set_frame_end`)
- 바다가 있으면 바닥 평면을 숨김. 파티클이 있으면 워크벤치 외곽선을 끔(눈이 검은 점으로 찍히던 문제)
- 불: 대상 복사본을 장애물로 두고 표면 바깥 띠에서만 타게 해 벽을 타고 오르도록 수정
- 테스트 14개 (헤드리스 8개)

## 0.3.0 — 2026-09-19

- 물: `splash` 도구 (Mantaflow 액체, 대상은 장애물)
- 영상: `render_video` (mp4, 블렌더 5.x media_type 대응)
- 저장: `save_blend`
- 점검: `doctor` 도구와 `blender-fx-doctor` CLI
- 렌더 품질 설정을 공용 도우미로 통합 (`apply_render_quality`)

## 0.2.0 — 2026-09-19

- 폭발: `explode` 도구 (Mantaflow 연기·불 + 힘장 + 조각 날리기)
- 파괴에 `impact="none"`, `hold_until` 추가 (폭발과 연결)
- 렌더에 `quality="smoke"` (EEVEE 저샘플) 추가

## 0.1.0 — 2026-09-19

- 파괴: `destroy` (랜덤 평면 조각내기, 리지드바디, 충격체, 먼지 파티클)
- `make_demo_building`, `list_objects`, `render_preview`, `reset_destroy`, `ping_blender`
- 헤드리스 테스트 CLI, 소켓 E2E 스크립트
