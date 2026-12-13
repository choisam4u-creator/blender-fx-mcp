# SPDX-License-Identifier: MIT
"""블렌더 창 없이 터미널에서 첫 렌더까지: 서버를 공식 `mcp` 파이썬 클라이언트로 띄워
ping_blender → make_demo_building → destroy → render_preview 를 차례로 부르고 미리보기 PNG 경로와 첫 장을 여는 명령을 출력한다.
From the terminal to a first render: start the server with the official `mcp` Python client, call
ping_blender → make_demo_building → destroy → render_preview in order and print the preview PNG paths.

    uvx --from blender-fx-mcp blender-fx-first-render       # PyPI 로 설치한 서버 / the installed server
    uv run blender-fx-first-render                           # 이 저장소의 서버 / the server in this checkout
    uv run blender-fx-first-render uvx blender-fx-mcp        # 다른 서버 명령 / another server command

저장소의 examples/first_render.py 는 이 모듈을 부르는 얇은 껍데기다(같은 동작).
examples/first_render.py in the repository is a thin wrapper around this module (same behaviour).

블렌더를 켜고 BlenderMCP 탭에서 Connect 를 눌러 둔 뒤 돌린다. 연결이 안 되면 다음 할 일을 출력하고 종료 코드 2.
Open Blender and click Connect in the BlenderMCP tab first. If it cannot connect, it prints the next steps and exits with code 2.
도구가 실패하면 그 오류 문장(무엇을 바꾸면 되는지 들어 있음)을 출력하고 종료 코드 1. 장면에 'Building' 이 하나 더해진다.
If a tool fails it prints the error (which says what to change) and exits with code 1. It adds a 'Building' to the scene.
실패하면 마지막 줄에 신고 방법(doctor --issue 출력을 버그 양식에)을 출력한다.
On a failure the last line says how to report it (paste the doctor --issue output into the bug form).
시작 전에 지금 장면을 스냅샷 first_render_before 로 저장하고, 끝에 되돌리는 방법을 출력한다.
The current scene is saved first as snapshot first_render_before, and the way back is printed at the end.
단계마다 `[2/5] make_demo_building …` 진행 줄과 걸린 초를 출력한다(붕괴·렌더는 수십 초 걸릴 수 있음).
Each step prints a `[2/5] make_demo_building …` progress line and the seconds it took (collapse and render can take tens of seconds).
"""

import asyncio
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from . import bridge
from .opener import open_line

FAILED = ("실패: ", "Failed: ")  # 0.7.0 까지의 서버는 실패에 isError 없이 이 문장 머리만 붙였다(다른 판 서버를 argv 로 줄 때 대비)
BEFORE = "first_render_before"
STEPS: list[tuple[str, dict[str, Any]]] = [
    ("snapshot", {"name": BEFORE}),  # 사용자가 하던 장면을 먼저 저장(실패하면 아무것도 바꾸지 않고 멈춘다)
    ("make_demo_building", {}),
    ("destroy", {"target": "Building", "impact": "left", "material": "concrete", "pieces": 80}),
    ("render_preview", {"frame_count": 3}),
]


def en() -> bool:
    return os.environ.get("BLENDER_FX_LANG", "ko").strip().lower().startswith("en")


def server_params(argv: list[str]) -> StdioServerParameters:
    # 인자가 없으면 지금 파이썬(이 패키지가 깔린 환경)으로 서버 모듈을 띄운다. 있으면 그 명령을 그대로 쓴다(list_tools.py 와 같음).
    command, *args = argv or [sys.executable, "-m", "blender_fx_mcp.server"]
    return StdioServerParameters(command=command, args=args, env=dict(os.environ))


def text_of(result) -> str:
    return "".join(c.text for c in result.content if c.type == "text")


def undo_line() -> str:
    return (f"원래 장면으로: AI 에게 'restore {BEFORE}' 라고 하거나 /undo_last 를 고르세요." if not en() else
            f"To go back: ask your AI to 'restore {BEFORE}' or pick /undo_last.")


REPORT_CMD = "uvx --from blender-fx-mcp blender-fx-doctor --issue"


def report_line() -> str:
    # 오류 문장대로 고쳐도 막히면 갈 곳. --issue 표에 방금 실패한 도구 문장(last_error.txt)이 이미 들어간다
    return (f"막히면 신고: {REPORT_CMD} 출력을 버그 양식에 붙이세요 — "
            "https://github.com/choisam4u-creator/blender-fx-mcp/issues/new?template=bug_report.yml" if not en() else
            f"Still stuck? Report it: paste the output of {REPORT_CMD} into the bug form — "
            "https://github.com/choisam4u-creator/blender-fx-mcp/issues/new?template=bug_report.yml")


def render_folder(render_text: str) -> str | None:
    """render_preview 문장의 '→ <폴더>' 를 읽는다."""
    if "→ " not in render_text:
        return None
    folder = render_text.split("→ ", 1)[1].split("\n")[0]
    for note in (" (빠른 미리보기라 ", " (Fast preview: "):
        folder = folder.split(note, 1)[0]
    return folder.strip()


def png_paths(render_text: str) -> list[str]:
    """서버와 같은 컴퓨터일 때만 렌더 폴더에서 PNG 를 찾는다."""
    folder = render_folder(render_text)
    if not bridge.is_local() or not folder:
        return []
    return sorted(str(p) for p in Path(folder).glob("*.png") if p.is_file())


def progress(i: int, name: str) -> str:
    """단계를 부르기 전에 찍는 줄. 붕괴·렌더는 수십 초 걸려, 아무 출력이 없으면 멈춘 줄 안다."""
    total = len(STEPS) + 1  # ping_blender 포함
    return f"[{i}/{total}] {name} …" + (" (기다리는 중)" if not en() else " (waiting)")


async def call(session: ClientSession, i: int, name: str, args: dict[str, Any]):
    """진행 줄 → 도구 호출 → '이름 (걸린 초): 결과' 줄. (결과, 문장) 을 돌려준다."""
    print(progress(i, name), flush=True)
    start = time.monotonic()
    result = await session.call_tool(name, args)
    text = text_of(result)
    print(f"{name} ({time.monotonic() - start:.1f}s): {text}", flush=True)
    return result, text


async def run(params: StdioServerParameters) -> int:
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            pinged, ping = await call(session, 1, "ping_blender", {})
            if pinged.is_error or ping.startswith(FAILED):
                # 연결 실패 문장에 원인별 다음 한 단계가 들어 있다. 더 자세한 점검은 doctor
                print("다음 할 일: 위 안내대로 한 뒤 다시 돌리세요. 전체 점검: uv run blender-fx-doctor" if not en() else
                      "Next: follow the step above and run this again. Full check: uv run blender-fx-doctor")
                return 2
            text = ""
            for i, (name, args) in enumerate(STEPS):
                result, text = await call(session, i + 2, name, args)
                if result.is_error or text.startswith(FAILED):
                    if i:  # 스냅샷 뒤에 실패했으면 장면이 바뀌었을 수 있다
                        print(undo_line())
                    print(report_line())
                    return 1
            paths = png_paths(text)
            folder = render_folder(text)
            if not bridge.is_local() and folder:
                print(f"PNG는 블렌더 컴퓨터의 {folder} 에 있습니다." if not en() else
                      f"PNGs are on the Blender computer in {folder}.")
            else:
                print(("PNG {n}개:" if not en() else "{n} PNG files:").format(n=len(paths)))
                for p in paths:
                    print(f"  {p}")
                if paths:  # 첫 장을 바로 여는 명령(서버 문장의 '결과 보기' 는 폴더를 연다)
                    print(open_line(paths[0]).lstrip("\n"))
            print(undo_line())
            return 0


USAGE = ("사용법: blender-fx-first-render [서버 명령 …]   (인자가 없으면 이 패키지의 서버. 예: blender-fx-first-render uvx blender-fx-mcp)\n"
         "종료 코드: 0 = 첫 렌더 PNG 출력, 1 = 도구 실패(오류 문장·신고 방법), 2 = 블렌더 연결 안 됨·서버 명령 없음\n"
         "Usage: blender-fx-first-render [server command …]   (no arguments: this package's server, e.g. blender-fx-first-render uvx blender-fx-mcp)\n"
         "Exit codes: 0 = first render PNGs printed, 1 = a tool failed (error and how to report), 2 = no Blender connection or no server command")


def missing_command(params: StdioServerParameters) -> str | None:
    """서버 명령을 찾지 못하면 다음 할 일 문장(없으면 None). 그대로 띄우면 FileNotFoundError traceback 으로 끝난다."""
    if shutil.which(params.command) or Path(params.command).is_file():
        return None
    return (f"서버 명령 '{params.command}' 를 찾지 못했습니다. 인자는 서버를 띄울 명령입니다 — 인자 없이 돌리거나 "
            "PATH 에 있는 명령으로(예: uvx blender-fx-mcp). 사용법: blender-fx-first-render --help" if not en() else
            f"Server command '{params.command}' not found. The arguments are the command that starts the server: run with no "
            "arguments or use a command on PATH (e.g. uvx blender-fx-mcp). Usage: blender-fx-first-render --help")


def main(argv: list[str] | None = None) -> None:
    """콘솔 진입점 blender-fx-first-render. 인자는 서버를 띄울 명령(없으면 이 패키지의 서버)."""
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] in (["-h"], ["--help"]):
        print(USAGE)
        sys.exit(0)
    params = server_params(argv)
    problem = missing_command(params)
    if problem:
        print(problem)
        sys.exit(2)
    sys.exit(asyncio.run(run(params)))


if __name__ == "__main__":
    main()
