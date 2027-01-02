# README 그림 만드는 순서

README 맨 위의 `docs/media/demo.gif`(무너지는 건물)와 `docs/media/effects.png`(효과 여섯 장)를 만든 도구와 값.
도구나 재질을 바꿔 그림이 달라졌을 때 같은 순서로 다시 만든다. 목표는 GIF 5MB 이하, 가로 720.

## 무너지는 건물 (`demo.gif`)

| # | AI에게 하는 말 | 호출되는 도구(인자) | 화면에 보일 것 |
|---|---|---|---|
| 1 | "창문 있는 연습용 건물 만들어, 바닥은 아스팔트" | `make_demo_building(style="windows", ground="asphalt")` | 3층 건물 + 바닥 |
| 2 | "노을 분위기, 진짜 하늘로, 로우앵글로" | `set_look(preset="sunset", sky="procedural")` → `camera(preset="low")` | 노을 하늘, 올려다보는 구도 |
| 3 | "왼쪽에서 충격 줘서 콘크리트처럼 무너뜨려, 먼지 많이" | `destroy(target="Building", impact="left", material="concrete", pieces=120, dust="high", frames=120)` | 금이 가고 무너짐 |
| 4 | "무너지는 순간 카메라 흔들어" | `camera_shake(frame=12, strength=0.3)` | — |
| 5 | "영상으로 뽑아 줘" | `render_video(quality="smoke", width=1280, height=720)` | `~/blender-fx-output/<실행 폴더>/fx.mp4` |

먼저 `doctor` 로 연결을 보고 `reset_destroy` 로 이전 결과를 비운다. 슬로모션(`set_timing` 의 `slow_from`)은 파티클에 안 걸려
조각과 먼지가 따로 놀기 때문에 이 그림에는 쓰지 않았다.
`render_video` 의 `quality="preview"` 는 하늘과 연기가 안 나오는 빠른 미리보기라 여기서는 `smoke` 로 뽑는다.
0.8.2 의 GIF 는 시간을 줄이려고 같은 장면을 720×405 로, 1~107 프레임을 한 장 걸러(초당 12장) 뽑아 붙였다.

```bash
ffmpeg -i fx.mp4 -vf "fps=12,scale=720:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=bayer:bayer_scale=3" -loop 0 docs/media/demo.gif
```

## 효과 여섯 장 (`effects.png`)

| 그림 | AI에게 하는 말 | 호출되는 도구(인자) | 프레임 |
|---|---|---|---|
| 폭발 | "낮에 건물을 안에서 터뜨려" | `make_demo_building(style="windows", ground="asphalt")` → `set_look(preset="day", sky="procedural")` → `explode(target="Building", frames=60, resolution=64)` | 26 |
| 불 | "노을에 2층 건물에 불 질러" | `make_demo_building(floors=2, style="windows", ground="asphalt")` → `set_look(preset="sunset", sky="procedural")` → `fire(target="Building", frames=48, resolution=64)` | 44 |
| 바다 | "노을 지는 바다" | `ocean(frames=24)` → `set_look(preset="sunset", sky="procedural")` | 24 |
| 물 | "왼쪽에서 물대포를 쏴" | `make_demo_building(style="windows", ground="concrete")` → `set_look(preset="day", sky="procedural")` → `water(mode="stream", at=[-6, 0, 5], size=0.5, direction_deg=90, pitch_deg=-10, speed=9, duration=30, frames=34, resolution=96)` | 30 |
| 깃발 | "바람에 펄럭이는 깃발, 로우앵글로" | `cloth_flag(at=[0, 0, 0], frames=48)` → `set_look(preset="day", sky="procedural")` → `camera(preset="low", target="FX_Flag")` | 40 |
| 눈 | "밤에 눈 내려" | `make_demo_building(style="windows", ground="snow")` → `set_look(preset="night")` → `particles(kind="snow", frames=48)` | 30 |

장마다 `render_preview(quality="smoke", width=640, height=360)` 로 뽑아 3×2 로 붙였다.

## 확인

- GIF 크기 5MB 이하 (`ls -lh docs/media/demo.gif`)
- README 첫 화면에서 두 그림이 깨지지 않는지 GitHub 에서 확인
