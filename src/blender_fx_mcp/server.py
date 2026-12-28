# SPDX-License-Identifier: MIT
"""blender-fx MCP 서버. AI 가 말로 시키면 블렌더 FX 를 만든다.

도구는 검증된 레시피(recipes/*.py)를 블렌더 안 수신기로 보내 실행한다.
AI 는 코드를 짜지 않고 도구와 값만 고른다.
메시지 언어는 환경변수 BLENDER_FX_LANG (ko 기본 / en) 으로 고른다.
"""

from __future__ import annotations

import contextlib
import contextvars
import difflib
import inspect
import json
import math
import os
import re
import shutil
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

import anyio.from_thread
import anyio.lowlevel
from mcp.server.mcpserver import Image, MCPServer
from mcp.types import CallToolResult, Icon, TextContent, ToolAnnotations
from pydantic import Field

from . import bridge, disk
from .help_index import RECIPE_HELP
from .bridge import BlenderError
from .i18n import is_en, t
from .opener import open_line

RECIPES = Path(__file__).parent / "recipes"
LONG = 1800.0  # 굽기가 오래 걸리는 도구의 대기 시간(초)


def long_timeout(floor: float = LONG) -> float:
    """굽기·렌더 도구의 대기 시간. BLENDER_FX_TIMEOUT 이 더 크면 그 값을 쓴다(늘릴 수만 있고 줄이지는 않는다)."""
    return max(floor, bridge.default_timeout())

# 대화마다 들어가므로 짧게. 도구 설명에 있는 말(인자 뜻·효과 이름 풀이)은 되풀이하지 않는다 — tests/test_tool_budget.py 상한.
INSTRUCTIONS_KO = """블렌더 FX 도구 상자. 사용자의 언어로 답한다. 사용자는 블렌더를 모르는 감독이고, 당신이 손이다.

① doctor 로 준비 확인 ② list_objects 로 대상 확인, 남의 모델은 import_model 뒤 inspect_mesh
③ 효과: destroy / explode / water / fire / smoke / particles / ocean / cloth_flag
④ 연출: camera, camera_shake, set_look, set_ground, wind, set_timing, set_physics, set_render
⑤ 위험한 작업 전에 snapshot, 마음에 안 들면 restore
⑥ 마무리: render_video, save_blend, export_model

돌아온 미리보기 프레임에 무엇이 보이는지 쉬운 말로 설명한다.
지시("더 잘게", "물을 옆으로 쏴", "꿀처럼", "중력 절반")를 인자로 바꿔 다시 실행한다.
실패 메시지에 무엇을 바꿀지 들어 있으니 그대로 전달한다."""

INSTRUCTIONS_EN = """Blender FX toolbox. Answer in the user's language. The user is a director who does not know Blender; you are the hands.

1. doctor to check the setup  2. list_objects to see targets; for someone else's model, import_model then inspect_mesh
3. Effects: destroy / explode / water / fire / smoke / particles / ocean / cloth_flag
4. Direction: camera, camera_shake, set_look, set_ground, wind, set_timing, set_physics, set_render
5. snapshot before risky steps, restore if the user does not like the result
6. Finish: render_video, save_blend, export_model

Describe what you see in the returned preview frames in plain words.
Turn directions ("smaller pieces", "shoot the water sideways", "like honey", "half gravity") into arguments and run again.
Failure messages already say what to change, so pass them on as they are."""

# 서버를 띄울 때의 BLENDER_FX_LANG 으로 고른다
INSTRUCTIONS = t(INSTRUCTIONS_KO, INSTRUCTIONS_EN)


# MCP 도구 annotations. 클라이언트가 위험한 도구 앞에서 사용자 확인을 띄우는 근거가 된다.
# 모두 이 컴퓨터의 블렌더만 건드리므로 openWorldHint=False.
# 읽기만: 장면·파일을 바꾸지 않는다
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
# 설정: 장면 설정을 같은 값으로 덮어쓴다(같은 인자로 다시 불러도 결과가 같다)
SETTING = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
# 더하기: 효과를 만든다. 같은 효과를 다시 부르면 이 도구가 만든 이전 결과만 바꾼다(reset_destroy 로 되돌림)
ADDITIVE = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)
# 되돌리기 어려움: 장면을 통째로 바꾸거나, 오브젝트·캐시를 지우거나, 같은 이름의 파일을 덮어쓴다
DESTRUCTIVE = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False)

# 지금 처리 중인 도구 호출의 (MCP Context, 이벤트 루프 토큰). 동기 도구는 작업 스레드에서 돌지만 contextvar 는 따라간다.
_CALL: contextvars.ContextVar[tuple | None] = contextvars.ContextVar("blender_fx_call", default=None)
# 긴 작업 중 진행 알림 간격(초). BLENDER_FX_PROGRESS_EVERY 로 바꿀 수 있다(시험이 stdio 서버를 빠르게 돌릴 때 등).
def progress_every(raw: str | None) -> float:
    """BLENDER_FX_PROGRESS_EVERY 값 → 초(최소 0.05). 비었거나 숫자가 아니면 5."""
    try:
        value = float(raw) if raw else 5.0
    except ValueError:
        return 5.0
    return max(0.05, value) if value == value else 5.0  # value == value: NaN 거르기


PROGRESS_EVERY = progress_every(os.environ.get("BLENDER_FX_PROGRESS_EVERY"))


def _drop_titles(node):
    """JSON 스키마에서 pydantic 이 붙이는 "title"(인자 이름을 다시 쓴 것)을 뺀다. "title" 이라는 이름의 인자는 남긴다."""
    if isinstance(node, list):
        return [_drop_titles(x) for x in node]
    if not isinstance(node, dict):
        return node
    out = {}
    for key, value in node.items():
        if key == "title" and isinstance(value, str):
            continue
        if key in ("properties", "$defs") and isinstance(value, dict):
            out[key] = {name: _drop_titles(sub) for name, sub in value.items()}
        else:
            out[key] = _drop_titles(value)
    return out



# 도구 이름과 서버가 검사에 쓰는 레시피 이름이 다른 것(CHOICES·RANGES 의 키). 나머지는 도구 이름 = 레시피 이름.
TOOL_RECIPES: dict[str, tuple[str, ...]] = {
    "make_demo_building": ("demo_scene",),
    "fire": ("emit",),
    "smoke": ("emit",),
    "explode": ("explode", "destroy"),
    "render_preview": ("render",),
}


def _with_limits(tool: str, schema: dict) -> dict:
    """서버가 검사하는 고정 목록(CHOICES)·범위(RANGES)를 인자 스키마에도 적는다(enum·minimum·maximum).
    클라이언트·AI 가 설명 글을 읽지 않고도 고를 수 있는 값을 안다. 검사는 그대로 서버가 한다(오타면 "혹시 …?" 안내).
    기본값이 목록·범위 밖인 인자(0 = 지금 값 그대로 같은 특별값)는 적지 않는다: 스키마가 기본값을 틀렸다고 말하게 된다."""
    props = schema.get("properties", {})
    for recipe in TOOL_RECIPES.get(tool, (tool,)):
        for name, allowed in CHOICES.get(recipe, {}).items():
            prop = props.get(name)
            if prop and prop.get("type") == "string" and "enum" not in prop and prop.get("default", allowed[0]) in allowed:
                prop["enum"] = list(allowed)
        for name, (lo, hi) in RANGES.get(recipe, {}).items():
            prop = props.get(name)
            if not prop or prop.get("type") not in ("integer", "number") or "minimum" in prop:
                continue
            default = prop.get("default", lo)
            if lo <= default and (hi is None or default <= hi):
                prop["minimum"] = lo
                if hi is not None:
                    prop["maximum"] = hi
    return schema

class FxServer(MCPServer):
    """도구 호출마다 Context 를 기억해, 긴 굽기·렌더 동안 작업 스레드에서 진행 알림을 보낼 수 있게 한다.
    도구 목록은 모든 대화의 문맥을 차지하므로 군더더기를 뺀다(설명 들여쓰기·인자 title·문장 도구의 {"result": 문자열} 출력 스키마)."""

    async def call_tool(self, name, arguments, context=None):
        token = _CALL.set((context, anyio.lowlevel.current_token()) if context is not None else None)
        try:
            return await super().call_tool(name, arguments, context)
        finally:
            _CALL.reset(token)

    def add_tool(self, fn: Callable[..., Any], name: str | None = None, title: str | None = None,
                 description: str | None = None, annotations: ToolAnnotations | None = None,
                 icons: list[Icon] | None = None, meta: dict[str, Any] | None = None,
                 structured_output: bool | None = None) -> None:
        # 문장을 돌려주는 도구는 같은 문장을 structuredContent 로 한 번 더 보내지 않는다. 구조화 값은 _with_data 가 직접 만든다.
        super().add_tool(fn, name=name, title=title, description=inspect.cleandoc(description or fn.__doc__ or ""),
                         annotations=annotations, icons=icons, meta=meta,
                         structured_output=False if structured_output is None else structured_output)

    async def list_tools(self):
        return [tool.model_copy(update={"input_schema": _with_limits(tool.name, _drop_titles(tool.input_schema))})
                for tool in await super().list_tools()]


mcp = FxServer("blender-fx", instructions=INSTRUCTIONS)


# ---------- 내부 도우미 ----------

def out_root() -> Path:
    root = Path(os.environ.get("BLENDER_FX_OUT", "~/blender-fx-output")).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    return root


AUTO_SNAPSHOT = "before_restore"  # restore 가 되돌리기 직전 장면을 자동 저장하는 스냅샷 이름


def snapshot_dir() -> Path:
    d = out_root() / "snapshots"
    d.mkdir(parents=True, exist_ok=True)
    return d


def input_path(path: str) -> str:
    """읽을 파일(모델·HDRI)의 상대 경로를 이 컴퓨터의 절대 경로로 푼다. 블렌더에 그대로 보내면 블렌더의 작업 폴더
    (Finder 로 켠 Mac 앱은 `/`) 기준이 되어 엉뚱한 곳을 찾는다. 서버 작업 폴더(클라이언트가 띄운 폴더) → 출력 폴더 순으로 찾고,
    둘 다 없으면 찾아본 곳과 다음 할 일을 말한다. 블렌더가 다른 컴퓨터면 그쪽 경로라 건드리지 않는다."""
    if not path or not bridge.is_local():
        return path
    p = Path(path).expanduser()
    if p.is_absolute():
        return str(p)
    tried = [Path.cwd() / p, out_root() / p]
    for cand in tried:
        if cand.exists():
            return str(cand)
    where = ", ".join(str(c.parent) for c in tried)
    raise BlenderError(t(
        f"파일이 없습니다: {path}. 상대 경로라 이 폴더들에서 찾아봤습니다: {where}. "
        "전체 경로로 다시 시키세요(파일을 터미널 창에 끌어다 놓으면 전체 경로가 나옵니다).",
        f"File not found: {path}. It is a relative path, so these folders were searched: {where}. "
        "Ask again with the full path (drag the file onto a terminal window to see it)."))


def output_path(path: str) -> str:
    """내보낼 파일의 상대 경로는 출력 폴더(BLENDER_FX_OUT) 기준으로 푼다(블렌더 작업 폴더에 쓰다가 실패하거나 못 찾지 않게).
    블렌더가 다른 컴퓨터면 건드리지 않는다."""
    if not path or not bridge.is_local():
        return path
    p = Path(path).expanduser()
    return str(p if p.is_absolute() else out_root() / p)


def safe_name(name: str, fallback: str) -> str:
    """파일 이름 한 칸. `/`·`..`·`:` 같은 것을 `_` 로 바꿔 출력 폴더 밖으로 나가거나 Windows 에서 깨지지 않게."""
    return re.sub(r"[^\w\-]+", "_", name).strip("_")[:60] or fallback


def new_run_dir(label: str) -> Path:
    safe = re.sub(r"[^\w\-]+", "_", label)[:40]
    d = out_root() / f"{time.strftime('%Y%m%d-%H%M%S')}_{safe}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def build_code(recipe: str, params: dict) -> str:
    """PARAMS 한 줄 + 공용 도우미 + 레시피를 이어 붙인다."""
    common = (RECIPES / "_common.py").read_text(encoding="utf-8")
    body = (RECIPES / f"{recipe}.py").read_text(encoding="utf-8")
    return f"PARAMS = {params!r}\n" + common + "\n" + body + "\n"


RESULT_PREFIX = "FX_RESULT "


def _result_line(line: str) -> dict | None:
    """FX_RESULT 줄 하나를 푼다. 결과 줄이 아니거나 JSON 객체로 풀리지 않으면 None.

    블렌더가 결과를 찍다가 죽거나 시간 초과로 끊기면 줄이 중간에 잘린다. 그런 줄은 결과가 아니다:
    예전에는 json 오류가 그대로 새어, run_steps 의 "몇 번째 단계에서 멈춤" 안내 대신 날 JSON 오류 문장이 나갔다.
    """
    if not line.startswith(RESULT_PREFIX):
        return None
    try:
        obj = json.loads(line[len(RESULT_PREFIX):])
    except (ValueError, RecursionError):  # 잘린 줄, 아주 깊이 겹친 괄호
        return None
    return obj if isinstance(obj, dict) else None


def parse_results(stdout: str) -> list[dict]:
    """표준 출력의 온전한 FX_RESULT 줄들(순서대로). 깨진 줄은 건너뛴다(결과 수가 단계 수보다 적어지는 것으로 드러남)."""
    return [r for r in map(_result_line, stdout.splitlines()) if r is not None]


def parse_result(stdout: str) -> dict:
    results = parse_results(stdout)
    if results:
        return results[-1]
    tail = stdout.strip()[-600:] or t("(비어 있음)", "(empty)")
    if any(line.startswith(RESULT_PREFIX) for line in stdout.splitlines()):
        raise BlenderError(t(
            "블렌더가 결과 줄(FX_RESULT)을 찍다가 멈췄습니다(줄이 잘렸거나 깨짐). 블렌더가 도중에 꺼졌거나 시간 초과로 끊겼을 수 있습니다. "
            "블렌더 창을 확인하고 다시 시켜 보세요. 같은 일이 계속되면 uvx --from blender-fx-mcp blender-fx-doctor --issue 결과와 아래 출력을 붙여 신고해 주세요. "
            "출력 끝부분: ",
            "Blender stopped while writing its FX_RESULT line (the line is cut off or broken). Blender may have quit or timed out. "
            "Check the Blender window and try again. If it keeps happening, please report it with the output of "
            "uvx --from blender-fx-mcp blender-fx-doctor --issue and the text below. End of output: ",
        ) + tail)
    raise BlenderError(t(
        "블렌더가 결과 줄(FX_RESULT)을 돌려주지 않았습니다. 같은 일이 계속되면 uvx --from blender-fx-mcp blender-fx-doctor --issue 결과와 아래 출력을 붙여 신고해 주세요. "
        "출력 끝부분: ",
        "Blender returned no FX_RESULT line. If it keeps happening, please report it with the output of uvx --from blender-fx-mcp blender-fx-doctor --issue "
        "and the text below. End of output: ",
    ) + tail)


# 고정 목록 인자. 블렌더로 보내기 전에 검사해 오타를 바로(블렌더가 꺼져 있어도) 알려 준다.
# 레시피 쪽 목록과 같아야 한다 — tests/test_server_choices.py 가 레시피 파일과 비교한다.
_DESTROY_MATERIALS = ("concrete", "brick", "glass", "wood", "stone", "metal", "ice", "plaster")
CHOICES: dict[str, dict[str, tuple[str, ...]]] = {
    "destroy": {
        "impact": ("left", "right", "front", "back", "top", "none"),
        "material": _DESTROY_MATERIALS,
        "pattern": ("uniform", "impact", "radial", "slabs"),
        "dust": ("none", "low", "high"),
        "glue": ("none", "weak", "medium", "strong"),
        "collision": ("auto", "convex", "mesh", "box", "sphere"),
        "interior": ("auto", "none") + _DESTROY_MATERIALS,
    },
    "water": {
        "mode": ("drop", "stream", "pool", "object"),
        "shape": ("sphere", "box", "column"),
        "liquid": ("water", "oil", "honey", "lava", "mercury", "slime"),
    },
    "demo_scene": {
        "style": ("plain", "windows"),
        "ground": ("asphalt", "concrete", "grass", "sand", "dirt", "snow"),
    },
    "particles": {"kind": ("rain", "snow", "sparks", "ash")},
    "emit": {"kind": ("fire", "smoke", "both")},
    "set_ground": {"material": ("asphalt", "concrete", "grass", "sand", "dirt", "snow")},
    "set_look": {
        "preset": ("day", "sunset", "night", "overcast", "studio"),
        "sky": ("flat", "procedural"),
    },
    "camera": {"preset": ("wide", "medium", "closeup", "low", "high", "top", "front", "side")},
    "render": {"quality": ("preview", "smoke", "final")},
    "render_video": {"quality": ("preview", "smoke", "final")},
}


def check_finite(params: dict) -> None:
    """nan·inf 실수는 블렌더로 보내는 코드(`PARAMS = {...}`)에서 이름 오류가 되고, 물리에도 쓸 수 없다. 미리 막는다."""
    for name, value in params.items():
        values = value if isinstance(value, (list, tuple)) else [value]
        if any(isinstance(v, float) and not math.isfinite(v) for v in values):
            raise BlenderError(t(f"{name} 에 유한한 숫자를 주세요(지금 {value!r}).",
                                 f"{name} must be a finite number (got {value!r})."))


def check_choices(recipe: str, params: dict) -> None:
    """고정 목록 인자가 목록 밖이면 가능한 값과 가장 가까운 값을 알려 주는 BlenderError 를 낸다."""
    for name, allowed in CHOICES.get(recipe, {}).items():
        value = params.get(name)
        if value is None or value in allowed:
            continue
        close = difflib.get_close_matches(str(value).strip().lower(), allowed, n=1, cutoff=0.5)
        listed = " / ".join(allowed)
        msg = t(f"{name} 값 '{value}' 은(는) 쓸 수 없습니다. 가능한 값: {listed}.",
                f"{name} '{value}' is not allowed. Choose one of: {listed}.")
        if close:
            msg += t(f" 혹시 '{close[0]}' 인가요?", f" Did you mean '{close[0]}'?")
        raise BlenderError(msg)


# 숫자 인자 범위 (가장 작은 값, 가장 큰 값 — None 이면 끝 없음). 레시피는 범위 밖 값을 조용히 잘라 쓰므로,
# 사용자가 준 값과 다르게 돌지 않도록 서버에서 먼저 알려 준다.
# 레시피 쪽 max(...)/min(...) 과 같아야 한다 — tests/test_server_ranges.py 가 레시피 파일과 비교한다.
RANGES: dict[str, dict[str, tuple[float, float | None]]] = {
    "destroy": {"pieces": (2, 1500), "frames": (12, None), "focus": (0.0, 1.0)},
    "explode": {"frames": (12, None), "resolution": (16, 256)},
    "water": {"frames": (12, None), "resolution": (16, 320)},
    "emit": {"frames": (12, None), "resolution": (16, 256)},
    "particles": {"frames": (12, None)},
    "set_render": {"samples": (1, None), "width": (16, 7680), "height": (16, 7680), "fps": (1, 240)},
    # 렌더 크기는 레시피가 자르지 않는다(음수는 블렌더까지 가서 원인 모를 오류). 8K(7680) 넘게는 메모리·시간이 감당 안 된다.
    "render": {"width": (16, 7680), "height": (16, 7680)},
    "render_video": {"width": (16, 7680), "height": (16, 7680), "fps": (1, 240),
                     "frame_start": (1, 1048574), "frame_end": (1, 1048574)},
    # fps·프레임 번호도 레시피가 그대로 블렌더에 넣는다(fps=-24 는 원인 모를 오류). 1048574 는 블렌더의 마지막 프레임 번호.
    "set_timing": {"fps": (1, 240), "frame_start": (1, 1048574), "frame_end": (1, 1048574),
                   "slow_from": (1, 1048574), "slow_to": (1, 1048574)},
    "set_physics": {"fps": (1, 240)},
}

# RANGES 중 레시피가 자르지 않아 서버에서만 막는 것(tests/test_server_ranges.py 가 레시피 비교에서 뺀다)
SERVER_ONLY_RANGES = ({(r, n) for r in ("set_render", "render", "render_video") for n in ("width", "height")}
                      | {(r, "fps") for r in ("set_render", "render_video", "set_timing", "set_physics")}
                      | {(r, n) for r in ("render_video", "set_timing") for n in ("frame_start", "frame_end")}
                      | {("set_timing", "slow_from"), ("set_timing", "slow_to")})

def _range_hint(name: str) -> str:
    """범위 오류에 덧붙이는 권장 값."""
    if name == "pieces":
        return t("50~400 권장. 많을수록 잘게 부서지고 오래 걸립니다.", "50-400 recommended; more pieces take longer.")
    if name == "resolution":
        return t("32 빠름 / 64 보통 / 128 고화질. 높을수록 몇십 분씩 걸릴 수 있습니다.",
                 "32 fast / 64 normal / 128 high quality; higher values can take tens of minutes.")
    if name == "frames":
        return t("24fps 기준 72 = 3초.", "72 frames = 3 seconds at 24 fps.")
    if name == "samples":
        return t("미리보기 16~32, 최종 64~128 권장. 높을수록 깨끗하고 느립니다.",
                 "16-32 for previews, 64-128 for final renders recommended; higher is cleaner and slower.")
    if name == "focus":
        return t("1 이면 맞은 곳만 아주 잘게, 0 이면 고르게.", "1 = only the hit area is finely broken, 0 = even.")
    if name in ("width", "height"):
        return t("가로 1280×720·1920×1080, 세로 1080×1920 권장. 0 이면 set_render 로 정한 크기(미리보기는 긴 변 640)를 씁니다.",
                 "1280×720 or 1920×1080 (landscape), 1080×1920 (portrait) recommended; "
                 "0 uses the set_render size (preview: 640 on the long side).")
    if name == "fps":
        return t("24(영화 느낌)·30(보통 영상)·60(부드러운 움직임) 권장. 0 이면 지금 장면 값을 그대로 씁니다.",
                 "24 (film look), 30 (regular video) or 60 (smooth motion) recommended; 0 keeps the scene's current fps.")
    if name in ("frame_start", "frame_end", "slow_from", "slow_to"):
        return t("프레임 번호는 1 부터입니다. 0 이면 지금 장면 값을 그대로 씁니다. 장면 길이는 list_objects 로 확인하세요.",
                 "Frame numbers start at 1; 0 keeps the scene's current value. Check the scene length with list_objects.")
    return ""


def check_ranges(recipe: str, params: dict) -> None:
    """숫자 인자가 레시피가 쓸 수 있는 범위 밖이면 범위와 권장 값을 알려 주는 BlenderError 를 낸다."""
    for name, (lo, hi) in RANGES.get(recipe, {}).items():
        value = params.get(name)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        if lo <= value and (hi is None or value <= hi):
            continue
        span = f"{lo} ~ {hi}" if hi is not None else t(f"{lo} 이상", f"at least {lo}")
        msg = t(f"{name} 값 {value} 은(는) 범위 밖입니다. 가능한 범위: {span}.",
                f"{name} {value} is out of range. Allowed: {span}.")
        hint = _range_hint(name)
        raise BlenderError(msg + (" " + hint if hint else ""))


# 함께 주면 순서가 맞아야 하는 인자 쌍(앞, 뒤, 같아도 되는지). 레시피는 앞의 값을 먼저 장면에 넣은 뒤 순서 오류를 내
# 실패했는데 장면이 반쯤 바뀐 채 남았다. 한쪽만 주면 지금 장면 값과의 비교는 레시피가 바꾸기 전에 한다.
ORDERS: dict[str, list[tuple[str, str, bool]]] = {
    "set_timing": [("frame_start", "frame_end", True), ("slow_from", "slow_to", False)],
    "render_video": [("frame_start", "frame_end", True)],
}


def check_order(recipe: str, params: dict) -> None:
    """앞뒤가 있는 두 인자를 거꾸로 주면 바꿔 줄 값을 알려 주는 BlenderError 를 낸다."""
    for first, second, equal_ok in ORDERS.get(recipe, []):
        a, b = params.get(first), params.get(second)
        if a is None or b is None or b > a or (equal_ok and b == a):
            continue
        rule = t("같거나 커야", "at least") if equal_ok else t("커야", "greater than")
        raise BlenderError(t(
            f"{second}({b}) 는 {first}({a}) 보다 {rule} 합니다. 장면은 바꾸지 않았습니다. "
            f"{first}={b}, {second}={a} 처럼 두 값을 바꿔 다시 시키세요.",
            f"{second}({b}) must be {rule} {first}({a}). The scene was not changed. "
            f"Swap the two values ({first}={b}, {second}={a}) and ask again."))


# 진행 알림에 보일 사람 말(레시피 파일 이름 대신). 레시피를 새로 만들면 여기에도 더한다(tests/test_server_progress.py 가 확인).
def recipe_labels() -> dict[str, str]:
    """레시피 이름 → 지금 언어의 사람 말."""
    return {
        "camera": t("카메라 맞추는 중", "Framing the camera"),
        "camera_shake": t("카메라 흔들림 넣는 중", "Adding camera shake"),
        "clear_caches": t("캐시 지우는 중", "Clearing caches"),
        "cloth_flag": t("깃발 천 계산 중", "Simulating the flag"),
        "demo_scene": t("연습 건물 만드는 중", "Building the practice scene"),
        "destroy": t("조각내고 무너뜨리는 중", "Fracturing and collapsing"),
        "emit": t("불·연기 굽는 중", "Baking fire and smoke"),
        "explode": t("폭발 굽는 중", "Baking the explosion"),
        "export_model": t("내보내는 중", "Exporting"),
        "import_model": t("모델 가져오는 중", "Importing the model"),
        "inspect_mesh": t("모델 진단 중", "Inspecting the mesh"),
        "list_objects": t("장면 살펴보는 중", "Listing objects"),
        "ocean": t("바다 만드는 중", "Building the ocean"),
        "particles": t("파티클 계산 중", "Simulating particles"),
        "render": t("미리보기 렌더 중", "Rendering previews"),
        "render_video": t("영상 렌더 중", "Rendering the video"),
        "reset": t("원래대로 되돌리는 중", "Resetting the scene"),
        "restore": t("스냅샷 불러오는 중", "Restoring the snapshot"),
        "save_blend": t("장면 저장 중", "Saving the scene"),
        "set_ground": t("바닥 바꾸는 중", "Changing the ground"),
        "set_look": t("조명·하늘 바꾸는 중", "Changing light and sky"),
        "set_physics": t("물리 다시 굽는 중", "Re-baking physics"),
        "set_render": t("렌더 설정 중", "Changing render settings"),
        "set_timing": t("시간 설정 후 다시 굽는 중", "Re-timing and re-baking"),
        "snapshot": t("스냅샷 저장 중", "Saving a snapshot"),
        "water": t("물 굽는 중", "Baking the liquid"),
        "wind": t("바람 넣는 중", "Adding wind"),
    }


def recipe_label(recipe: str) -> str:
    return recipe_labels().get(recipe, recipe)


@contextlib.contextmanager
def _progress(label: str):
    """블렌더가 일하는 동안 PROGRESS_EVERY 초마다 MCP 진행 알림(걸린 초)을 보낸다.
    클라이언트가 progressToken 을 주지 않았거나 MCP 호출 밖(시험·스크립트)이면 아무것도 하지 않는다."""
    call = _CALL.get()
    if call is None:
        yield
        return
    ctx, loop = call
    stop = threading.Event()
    start = time.monotonic()

    def beat():
        while not stop.wait(PROGRESS_EVERY):
            secs = int(time.monotonic() - start)
            msg = t(f"{label} — {secs}초 지남(블렌더에서 작업 중)", f"{label} — {secs}s so far (Blender is working)")
            try:
                anyio.from_thread.run(ctx.report_progress, secs, None, msg, token=loop)
            except Exception:  # 알림이 실패해도 도구는 계속한다(연결이 끊겼거나 요청 문맥이 없음)
                return

    th = threading.Thread(target=beat, name="blender-fx-progress", daemon=True)
    th.start()
    try:
        yield
    finally:
        stop.set()
        th.join(timeout=2)


def _check_bake_space() -> None:
    """굽기(캐시를 쓰는 레시피) 전에 디스크 여유를 본다. 부족하면 블렌더에 보내기 전에 해결법과 함께 멈춘다."""
    root = out_root()
    free = disk.free_bytes(root)
    if free is None or free >= disk.BAKE_MIN_BYTES:
        return
    raise BlenderError(t(
        f"디스크 여유가 {disk.gb(free)} 뿐이라 굽기를 시작하지 않았습니다(물·연기 캐시는 수 GB). "
        f"clear_caches 로 구운 캐시를 지우거나, BLENDER_FX_OUT 을 여유 있는 디스크의 폴더로 바꾼 뒤 다시 시키세요. (폴더: {root})",
        f"Only {disk.gb(free)} of disk space is left, so the bake was not started (water and smoke caches take several GB). "
        f"Run clear_caches to delete baked caches, or point BLENDER_FX_OUT to a folder on a disk with more space, then ask again. (folder: {root})"))


# [x, y, z] 위치 인자. 길이가 틀리면 레시피가 옛 효과를 지운 뒤 IndexError 로 멈추던 것을 서버에서 먼저 막는다
POINT_PARAMS = ("at", "domain_at")


def check_points(params: dict) -> None:
    for name in POINT_PARAMS:
        value = params.get(name)
        if isinstance(value, (list, tuple)) and len(value) != 3:
            raise BlenderError(t(f"{name} 은(는) [x, y, z] 숫자 세 개로 주세요(지금 {list(value)}). 예: {name}=[0, 0, 1]. "
                                 "장면은 바꾸지 않았습니다.",
                                 f"Give {name} as three numbers [x, y, z] (got {list(value)}), e.g. {name}=[0, 0, 1], "
                                 "and ask again. The scene was not changed."))


def run_recipe(recipe: str, params: dict, timeout: float | None = None) -> dict:
    params = {k: v for k, v in params.items() if v is not None}
    check_finite(params)
    check_points(params)
    check_choices(recipe, params)
    check_ranges(recipe, params)
    check_order(recipe, params)
    params.setdefault("_lang", "en" if is_en() else "ko")
    if params.get("cache_dir"):
        _check_bake_space()
    with _progress(recipe_label(recipe)) if timeout else contextlib.nullcontext():  # 긴 작업(굽기·렌더)만 진행 알림
        stdout = bridge.run_python(build_code(recipe, params), timeout=timeout)
    res = parse_result(stdout)
    if not res.get("ok"):
        msg = res.get("error", t("(원인 없음)", "(no reason given)"))
        msg += help_link(msg)
        if res.get("traceback"):
            msg += "\n" + res["traceback"]
        raise BlenderError(msg)
    return res


def help_link(error: str) -> str:
    """레시피·서버 오류 문장에 맞는 해결법 절 링크(" 해결법: …#절"). 표(help_index.py)에 없거나 이미 링크가 있으면 빈 문자열."""
    if bridge.TROUBLESHOOTING_URL in error:
        return ""
    for phrase, anchor in RECIPE_HELP.items():
        if phrase in error:
            url = f"{bridge.TROUBLESHOOTING_URL}#{anchor}"
            return t(f" 해결법: {url}", f" Help: {url}")
    return ""


LAST_ERROR = "last_error.txt"  # 출력 폴더에 남기는 마지막 실패(blender-fx-doctor --issue 가 읽어 신고에 붙인다)


def _fail(e: Exception) -> CallToolResult:
    """도구 실패 결과. 문장에 isError 를 붙여 돌려준다: 클라이언트와 AI 가 문장 머리("실패:")를 읽지 않고도 실패로 안다(MCP 규약).
    서버 쪽 오류(스냅샷 없음·예약 이름·FX_RESULT 없음 등)에도 첫 줄 끝에 해결법 링크를 붙인다(이미 있으면 그대로).
    도구 이름(부른 함수)과 첫 줄을 출력 폴더 last_error.txt 에 남겨, 신고할 때 오류 문장을 따로 복사하지 않아도 되게 한다."""
    msg = str(e)
    first, sep, rest = msg.partition("\n")
    msg = first + help_link(msg) + sep + rest
    caller = inspect.currentframe()
    caller = caller.f_back if caller else None
    _record_failure(caller.f_code.co_name if caller else "?", first)
    return CallToolResult(content=[TextContent(type="text", text=t(f"실패: {msg}", f"Failed: {msg}"))], is_error=True)


def _record_failure(tool: str, first_line: str) -> None:
    """마지막 실패 한 줄(시각·도구·문장 첫 줄 300자)을 덮어쓴다. 못 써도 도구 결과는 그대로 돌려준다."""
    try:
        line = " ".join((first_line.splitlines() or [""])[0].split())[:300]
        (out_root() / LAST_ERROR).write_text(f"{time.strftime('%Y-%m-%d %H:%M')}\t{tool}\t{line}\n", encoding="utf-8")
    except OSError:
        pass


def _with_data(text: str, data: dict) -> CallToolResult:
    """문장(content)과 같은 내용을 구조화 값(structured_content)으로도 준다. AI 가 문장을 다시 파싱하지 않고 이름·크기를 집는다.
    실패는 다른 도구처럼 _fail 의 isError 결과(구조화 값 없음)를 돌려준다."""
    return CallToolResult(content=[TextContent(type="text", text=text)], structured_content=data)


def _images(paths: list[str]) -> list:
    return [Image(path=p) for p in paths if os.path.exists(p)]


def _render(label: str, quality: str = "preview", frame_count: int = 3, frames: list[int] | None = None):
    run_dir = new_run_dir(label)
    params = dict(out_dir=str(run_dir), quality=quality, frame_count=frame_count)
    if frames:
        params["frames"] = list(frames)
    return run_recipe("render", params, timeout=long_timeout()), run_dir


def _preview_note(rend: dict) -> str:
    if rend.get("missing_in_preview"):
        return t(" (빠른 미리보기라 하늘·연기·물은 보이지 않습니다. render_preview(quality=\"smoke\") 로 보세요.)",
                 " (Fast preview: sky, smoke and water are not shown. Use render_preview(quality=\"smoke\").)")
    return ""


def _open_note(path: str) -> str:
    """렌더 결과를 여는 명령 줄. 블렌더가 다른 컴퓨터면 그쪽 경로라 이 컴퓨터에서 열 수 없어 붙이지 않는다."""
    return open_line(path) if bridge.is_local() else ""


def _notes(res: dict) -> str:
    items = res.get("notes") or []
    return ("\n" + "\n".join(f"- {n}" for n in items)) if items else ""


def _cache_dirs() -> dict:
    root = out_root()
    return dict(fluid=str(root / "cache_fluid"), liquid=str(root / "cache_liquid"), emit=str(root / "cache_emit"))


# ---------- 점검·조회 ----------

@mcp.tool(annotations=READ_ONLY)
def doctor() -> CallToolResult:
    """Check prerequisites (python, mcp, uv, Blender, receiver add-on, connection, output folder).
    준비물 점검. 뭔가 안 될 때 먼저 부른다."""
    from .doctor import check_rows, failed, format_report, help_urls, last_error, run_checks
    # 이 도구를 부른 클라이언트가 곧 등록돼 있다는 증거라 클라이언트 등록 항목은 뺀다(엉뚱한 등록 명령을 권하지 않게)
    checks = run_checks(clients=False)
    text = format_report(checks, for_ai=True)
    # 항목마다 ok·다음 할 일(fix)을 구조화 값으로도 준다. AI 가 실패한 항목과 고칠 방법을 문장에서 다시 찾지 않는다
    bad = [c["id"] for c in failed(checks)]
    return _with_data(text, dict(ok=not bad, failed=bad, checks=check_rows(checks),
                                 help=help_urls(checks)[0] if bad else None, summary=text,
                                 last_error=last_error()))  # 신고 초안에 쓸 마지막 도구 실패(--json 과 같은 값)


@mcp.tool(annotations=READ_ONLY)
def ping_blender() -> str | CallToolResult:
    """Check the socket connection to Blender and show its version.
    블렌더 수신기와 연결되는지 확인하고 블렌더 판을 보여 준다(시험한 판이 아니면 경고)."""
    try:
        bridge.ping()
    except BlenderError as e:
        return _fail(e)
    version = bridge.blender_version()
    text = t(f"연결됨 ({bridge.host()}:{bridge.port()}", f"Connected ({bridge.host()}:{bridge.port()}")
    text += f", Blender {version})" if version else ")"
    warning = bridge.version_warning(version)
    return f"{text} {warning}" if warning else text


@mcp.tool(annotations=READ_ONLY)
def list_objects() -> CallToolResult:
    """List mesh objects with their names and sizes.
    장면에 있는 메시 이름과 크기(m)를 돌려준다. 효과의 target 을 고를 때 쓴다."""
    try:
        res = run_recipe("list_objects", {})
    except BlenderError as e:
        return _fail(e)
    return _with_data(json.dumps(res, ensure_ascii=False, indent=1), res)


@mcp.tool(annotations=READ_ONLY)
def inspect_mesh(target: str, decimate_to: int = 0) -> CallToolResult:
    """Diagnose a mesh before fracturing it: closed?, volume, concavity, face count, repair preview.
    부수기 전에 모델 상태를 본다. 닫혀 있는지, 부피, 오목한 정도, 면 수, 수리하면 얼마나 나아지는지.
    남이 만든 모델을 가져왔을 때 destroy 전에 부르면 문제를 미리 알 수 있다."""
    try:
        res = run_recipe("inspect_mesh", dict(target=target, decimate_to=decimate_to or None), timeout=long_timeout())
    except BlenderError as e:
        return _fail(e)
    return _with_data(json.dumps(res, ensure_ascii=False, indent=1), res)


# ---------- 장면 만들기 ----------

@mcp.tool(annotations=ADDITIVE)
def make_demo_building(floors: int = 3, width: float = 4.0, depth: float = 4.0, floor_height: float = 3.0,
                       name: str = "Building", style: str = "plain", windows_per_side: int = 3, ground: str = ""):
    """Create a practice building with ground, camera and light. Returns one preview frame.
    연습용 건물과 바닥·카메라·조명을 만든다. 부술 오브젝트가 없을 때 쓴다.
    style: plain(민무늬) / windows(벽을 실제로 파낸 창문 건물)
    ground: asphalt / concrete / grass / sand / dirt / snow. 비우면 기본 바닥"""
    try:
        res = run_recipe("demo_scene", dict(floors=floors, width=width, depth=depth, floor_height=floor_height,
                                            name=name, style=style, windows_per_side=windows_per_side,
                                            ground=ground or None))
        rend, _ = _render(f"demo_{name}", frames=[1])
    except BlenderError as e:
        return _fail(e)
    s = res["size_m"]
    text = t(
        f"건물 '{res['target']}' 생성: {s[0]}×{s[1]}×{s[2]}m, {res['floors']}층, 모양 {res['style']}, "
        f"창문 {res['windows']}개, 바닥 {res['ground']}, 부피 {res['volume_m3']}m³, 닫힌 메시 {res['closed']}.",
        f"Created '{res['target']}': {s[0]}×{s[1]}×{s[2]}m, {res['floors']} floors, style {res['style']}, "
        f"{res['windows']} windows, ground {res['ground']}, volume {res['volume_m3']}m³, closed {res['closed']}.",
    )
    if res.get("overlapping"):
        text += t(f" 주의: {res['overlapping']} 이(가) 건물 자리에 겹쳐 있습니다.",
                  f" Note: {res['overlapping']} overlaps the building.")
    return [text + _notes(res) + _preview_note(rend)] + _images(rend["paths"])


@mcp.tool(annotations=ADDITIVE)
def import_model(path: str, name: str = "", size: float = 0.0, on_ground: bool = True, center: bool = True,
                 parts: list[str] | None = None):
    """Import a 3D model (glb/gltf/fbx/obj/stl/usd/blend), join it into one mesh and stand it on the ground.
    외부 모델을 가져와 하나의 메시로 합치고 바닥에 세운다.
    size: 가장 긴 변을 이 길이(m)로 맞춤(0이면 원본). 가져온 뒤 inspect_mesh 로 상태를 보고 destroy 한다.
    parts: 파일 안 부품 중 남길 것의 이름(일부만 적어도 됨). 비우면 전부 합친다.
    path 는 전체 경로가 좋다. 상대 경로면 서버 작업 폴더, 그다음 출력 폴더에서 찾는다."""
    try:
        path = input_path(path)
        res = run_recipe("import_model", dict(path=path, name=name or None, size=size,
                                              on_ground=on_ground, center=center, parts=parts), timeout=long_timeout())
        rend, _ = _render(f"import_{res['name']}", frames=[1])
    except BlenderError as e:
        return _fail(e)
    s = res["size_m"]
    text = t(
        f"가져오기 완료: '{res['name']}' {s[0]}×{s[1]}×{s[2]}m, 정점 {res['vertices']}개, 면 {res['faces']}개 "
        f"(메시 {res['joined']}개를 하나로 합침).",
        f"Imported '{res['name']}': {s[0]}×{s[1]}×{s[2]}m, {res['vertices']} vertices, {res['faces']} faces "
        f"(joined {res['joined']} meshes).",
    )
    if res.get("source"):
        text += t(f" 파일: {res['source']}", f" File: {res['source']}")
    notes = list(res.get("notes") or [])
    unit = _unit_hint(s) if size <= 0 else ""
    if unit:
        notes.append(unit)
    return [text + _notes(dict(notes=notes)) + _preview_note(rend)] + _images(rend["paths"])


# 가져온 모델의 가장 긴 변이 이 범위 밖이면 단위(cm·mm)가 다르게 저장된 파일일 때가 많다
UNIT_HINT_MIN_M, UNIT_HINT_MAX_M = 0.05, 500.0


def _unit_hint(size_m: list) -> str:
    """size 를 주지 않고 가져온 모델이 아주 작거나 크면, 단위 탓일 수 있다고 알리고 다시 가져올 size 값을 짐작해 준다."""
    longest = max(size_m or [0.0])
    if UNIT_HINT_MIN_M <= longest <= UNIT_HINT_MAX_M:
        return ""
    if longest < UNIT_HINT_MIN_M:
        guess = round(longest * 100, 2)
        return t(f"가장 긴 변이 {longest}m 로 아주 작습니다. 파일이 cm·mm 단위로 저장됐을 수 있고, 그대로면 부수기·물 격자가 어긋납니다. "
                 f"실제 크기(m)로 다시 가져오세요: import_model(size={guess}) (cm 였다면 {guess}m).",
                 f"The longest side is only {longest}m. The file may be saved in cm or mm, which throws off destroy and water grids. "
                 f"Import again at the real size in metres: import_model(size={guess}) ({guess}m if it was cm).")
    guess = round(longest / 100, 2)
    return t(f"가장 긴 변이 {longest}m 로 아주 큽니다. 파일 단위가 cm·mm 인데 m 로 읽혔을 수 있고, 그대로면 부수기·물 격자가 어긋납니다. "
             f"실제 크기(m)로 다시 가져오세요: import_model(size={guess}) (cm 였다면 {guess}m).",
             f"The longest side is {longest}m. The file's units (cm or mm) may have been read as metres, which throws off "
             f"destroy and water grids. Import again at the real size in metres: import_model(size={guess}) ({guess}m if it was cm).")


@mcp.tool(annotations=DESTRUCTIVE)
def export_model(path: str, names: list[str] | None = None, bake_physics: bool = False) -> str | CallToolResult:
    """Export to glb/gltf/fbx/obj, or .abc (Alembic) which also carries the animated water surface.
    장면을 내보낸다. .abc 로 하면 물 표면과 조각 움직임이 프레임마다 구워져 다른 프로그램에서 그대로 보인다.
    bake_physics=True 면 조각 물리를 키프레임으로 굽는다(되돌릴 수 없으니 먼저 snapshot).
    연기(볼륨)는 어떤 형식으로도 나가지 않는다.
    path 가 상대 경로(예: "tower.glb")면 출력 폴더(BLENDER_FX_OUT) 안에 만든다. 결과에 전체 경로가 나온다."""
    try:
        path = output_path(path)
        res = run_recipe("export_model", dict(path=path, names=names or [], bake_physics=bake_physics), timeout=long_timeout())
    except BlenderError as e:
        return _fail(e)
    mb = res["size_bytes"] / 1_000_000
    text = t(f"내보내기 완료: {res['path']} ({mb:.1f}MB, 오브젝트 {res['objects']}개)",
             f"Exported: {res['path']} ({mb:.1f}MB, {res['objects']} objects)")
    if res["baked_chunks"]:
        text += t(f". 조각 {res['baked_chunks']}개의 물리를 키프레임으로 구웠습니다.",
                  f". Baked physics to keyframes for {res['baked_chunks']} chunks.")
    return text


# ---------- 파괴·폭발 ----------

@mcp.tool(annotations=ADDITIVE)
def destroy(
    target: str,
    impact: str = "left",
    material: str = "concrete",
    pieces: int = 120,
    pattern: str = "impact",
    focus: float = 0.5,
    time_scale: float = 1.0,
    frames: int = 72,
    impact_height: float = 0.35,
    impact_power: float = 0.04,
    dust: str = "low",
    glue: str = "none",
    collision: str = "auto",
    interior: str = "auto",
    repair: bool = True,
    shell_thickness: float = 0.0,
    density: float = 0.0,
    friction: float = -1.0,
    bounce: float = -1.0,
    decimate_to: int = 20000,
    seed: int = 1,
    preview_frames: int = 5,
):
    """Fracture any mesh into Voronoi chunks and collapse it with real physics. Works on imported models.
    아무 메시나 보로노이(돌 깨지듯 다각형) 조각으로 부수고 물리로 무너뜨린다. 미리보기 프레임을 돌려준다.

    target: 부술 메시 이름
    impact: 충격 방향 left / right / front / back / top / none(충격체 없이)
    material: concrete / brick / glass / wood / stone / metal / ice / plaster (무게·마찰·튐·속 색)
    pieces: 조각 수 2~1500 (50~400 권장). 많을수록 잘게 부서지고 느려진다
    pattern: 조각이 촘촘해지는 곳. impact(맞은 곳) / uniform(고르게) / radial(중심에서) / slabs(층층이)
    focus: 0~1. pattern 의 집중도. 1이면 맞은 곳만 아주 잘게
    impact_power: 충격체 무게 = 대상 전체 무게 × 이 값 (0.02 약하게, 0.04 보통, 0.15 폭발처럼)
    dust: none / low / high. 무너질 때 날리는 먼지 양
    glue: none / weak / medium / strong. 조각을 붙여 두면 맞은 곳만 무너지고 나머지는 버틴다
    collision: auto / convex(빠름) / mesh(오목한 모양 정확) / box / sphere
    interior: 부순 단면 재질. auto(재질에 맞춰) / none(속 재질 없음) / concrete / brick / glass / wood / stone / metal / ice / plaster
    repair: 구멍 난 메시를 자동 수리 (남의 모델에 특히 필요)
    shell_thickness: 껍데기뿐인 모델에 줄 두께(m). 닫히지 않은 모델에서만 쓰임
    density / friction / bounce: 재질 프리셋을 덮어쓰는 값 (0 또는 음수면 프리셋 그대로)
    decimate_to: 면이 이 수보다 많으면 줄여서 부순다
    결과의 volume_kept 가 1.0 에 가까우면 물리적으로 맞게 쪼개진 것이다."""
    params = dict(
        target=target, impact=impact, material=material, pieces=pieces, pattern=pattern, focus=focus,
        time_scale=time_scale, frames=frames, impact_height=impact_height, impact_power=impact_power,
        dust=dust, glue=glue, collision=collision, interior=interior, repair=repair,
        shell_thickness=shell_thickness, decimate_to=decimate_to, seed=seed,
        density=density or None, friction=friction if friction >= 0 else None,
        bounce=bounce if bounce >= 0 else None,
    )
    try:
        res = run_recipe("destroy", params, timeout=long_timeout())
        rend, run_dir = _render(f"destroy_{target}", frame_count=preview_frames)
    except BlenderError as e:
        return _fail(e)
    moved = int(res["moved_ratio"] * 100)
    text = t(
        f"'{res['target']}' 파괴: 조각 {res['pieces']}개({res['pattern']}, focus {res['focus']}), 재질 {res['material']}, "
        f"충격 {res['impact']}, {res['frames']}프레임. 무게 약 {res['total_mass_kg']}kg, 접착 {res['glue']}({res['glue_constraints']}개), "
        f"먼지 {res['dust']}. 움직인 조각 {moved}%, 최대 낙하 {res['max_fall_m']}m. "
        f"부피 보존 {res['volume_kept']} (1.0 이면 완벽), 열린 조각 {res['open_chunks']}개. "
        f"미리보기 {rend['frames']} → {run_dir}",
        f"Destroyed '{res['target']}': {res['pieces']} chunks ({res['pattern']}, focus {res['focus']}), "
        f"material {res['material']}, impact {res['impact']}, {res['frames']} frames. Mass ~{res['total_mass_kg']}kg, "
        f"glue {res['glue']} ({res['glue_constraints']} joints), dust {res['dust']}. {moved}% of chunks moved, "
        f"max drop {res['max_fall_m']}m. Volume kept {res['volume_kept']} (1.0 is perfect), "
        f"{res['open_chunks']} open chunks. Preview {rend['frames']} → {run_dir}",
    )
    if res["moved_ratio"] < 0.1:
        text += t(" 거의 안 움직였습니다. impact_power 를 올리거나 glue 를 낮추세요.",
                  " Almost nothing moved. Raise impact_power or lower glue.")
    return [text + _notes(res) + _preview_note(rend)] + _images(rend["paths"])


@mcp.tool(annotations=ADDITIVE)
def explode(
    target: str = "",
    at: list[float] | None = None,
    radius: float = 0.0,
    power: float = 1.0,
    fire: bool = True,
    frames: int = 72,
    burst_frame: int = 12,
    resolution: int = 48,
    pieces: int = 120,
    material: str = "concrete",
    pattern: str = "radial",
    dust: str = "low",
    glue: str = "none",
    smoke_collision: bool = False,
    preview_frames: int = 5,
):
    """Explosion: fracture the target, blow the chunks outward, and add smoke and fire.
    폭발. target 을 주면 그 물건을 조각내 안에서 터뜨리고, 없으면 at 위치에 연기·불만 만든다.
    power 0.5 작게 / 1 보통 / 2 크게. resolution 16~256: 32 빠름 / 48 보통 / 96 고화질.
    smoke_collision=True 면 연기가 조각을 통과하지 않고 부딪힌다(느려짐).
    material: concrete / brick / glass / wood / stone / metal / ice / plaster
    pattern: radial(중심에서) / impact / uniform / slabs
    dust: none / low / high
    glue: none / weak / medium / strong"""
    try:
        # 조각내기(수 분) 전에 두 단계의 인자·디스크를 모두 본다. 조각만 내고 굽기 단계에서 멈추면 장면이 반쯤 바뀐 채 남는다
        shatter = dict(target=target, impact="none", hold_until=max(1, burst_frame - 1), material=material,
                       pieces=pieces, frames=frames, dust=dust, glue=glue, pattern=pattern)
        blast = dict(target=target or None, at=at, radius=radius, power=power, fire=fire, frames=frames,
                     burst_frame=burst_frame, resolution=resolution, smoke_collision=smoke_collision,
                     cache_dir=_cache_dirs()["fluid"])
        for recipe, params in (("destroy", shatter if target else {}), ("explode", blast)):
            given = {k: v for k, v in params.items() if v is not None}
            check_points(given)
            check_choices(recipe, given)
            check_ranges(recipe, given)
        _check_bake_space()
        if target:
            run_recipe("destroy", shatter, timeout=long_timeout())
        res = run_recipe("explode", blast, timeout=long_timeout())
        rend, run_dir = _render(f"explode_{target or 'point'}", quality="smoke", frame_count=preview_frames)
    except BlenderError as e:
        return _fail(e)
    text = t(
        f"폭발: 중심 {res['center']}, 반지름 {res['radius']}m, {res['burst_frame']}프레임에 터짐, 세기 {res['power']}, "
        f"불 {'있음' if res['fire'] else '없음'}, 연기 해상도 {res['resolution']}. ",
        f"Explosion: center {res['center']}, radius {res['radius']}m, bursts at frame {res['burst_frame']}, "
        f"power {res['power']}, fire {'on' if res['fire'] else 'off'}, smoke resolution {res['resolution']}. ",
    )
    if res.get("chunks"):
        pct = int((res["moved_ratio"] or 0) * 100)
        text += t(f"조각 {res['chunks']}개 중 {pct}% 가 날아감. ", f"{pct}% of {res['chunks']} chunks were thrown. ")
    if res.get("smoke_effectors"):
        text += t(f"조각 {res['smoke_effectors']}개가 연기를 막음. ", f"{res['smoke_effectors']} chunks block the smoke. ")
    text += t(f"미리보기 {rend['frames']} → {run_dir}", f"Preview {rend['frames']} → {run_dir}")
    # 폭발 연기 공간은 반지름의 10배와 대상 크기 중 큰 쪽이라 power 로는 줄지 않는다
    shrink = t("radius 를 줄이거나 더 작은 대상 고르기", "lower radius or pick a smaller target")
    return [text + _emit_detail(res, shrink)] + _images(rend["paths"])


# ---------- 물 ----------

@mcp.tool(annotations=ADDITIVE)
def water(
    mode: str = "drop",
    at: list[float] | None = None,
    size: float = 0.0,
    shape: str = "sphere",
    direction_deg: float = 0.0,
    pitch_deg: float = -90.0,
    speed: float = 0.0,
    liquid: str = "water",
    frames: int = 60,
    start_frame: int = 1,
    duration: int = 0,
    resolution: int = 64,
    viscosity: float = -1.0,
    surface_tension: float = -1.0,
    gravity_scale: float = 1.0,
    obstacles: list[str] | None = None,
    source_object: str = "",
    spray: bool = False,
    smoothing: int = 2,
    particle_radius: float = 2.0,
    domain_at: list[float] | None = None,
    domain_size: float = 0.0,
    preview_frames: int = 5,
):
    """Liquid you aim: drop it, shoot it sideways, pour a stream, fill a pool, or turn any mesh into water.
    물을 원하는 방향·모양·점성으로 만든다.

    mode: drop(덩어리가 떨어짐) / stream(호스처럼 계속 뿜음) / pool(바닥에 물이 차 있음) / object(내 메시가 물이 됨)
    at: 물이 나오는 위치 [x, y, z] (m). 비우면 대상 위
    size: 물 덩어리 반지름 또는 pool 깊이(m). 계산 격자보다 작으면 물이 안 생기니 오류로 알려 준다
    shape: sphere(공) / box(상자) / column(기둥)
    direction_deg: 나가는 방향. 0=+Y 쪽, 90=+X 쪽, 180=-Y, 270=-X
    pitch_deg: 0=수평, -90=바로 아래, +90=위로
    speed: 처음 속도(m/s). 0이면 그냥 떨어진다
    liquid: water / oil / honey / lava / mercury / slime (점성·표면장력·색 프리셋)
    viscosity, surface_tension: 프리셋을 덮어쓰는 숫자 (음수면 프리셋 그대로)
    gravity_scale: 0이면 무중력에서 떠다니는 물방울
    duration: stream 일 때 몇 프레임 동안 뿜을지
    obstacles: 물이 부딪힐 물건 이름 목록. 비우면 보이는 메시 전부(바닥판 제외)
    source_object: mode="object" 일 때 물이 될 메시 이름
    spray: 물보라·거품 알갱이 계산 켜기
    resolution: 16~320. 32 빠름 / 64 보통 / 128 고화질(느리고 메모리 많이 씀)
    결과의 drift 로 물이 실제로 어느 쪽으로 갔는지 확인할 수 있다."""
    try:
        res = run_recipe("water", dict(
            mode=mode, at=at, size=size or None, shape=shape, direction_deg=direction_deg, pitch_deg=pitch_deg,
            speed=speed, liquid=liquid, frames=frames, start_frame=start_frame, duration=duration or None,
            resolution=resolution, viscosity=viscosity if viscosity >= 0 else None,
            surface_tension=surface_tension if surface_tension >= 0 else None, gravity_scale=gravity_scale,
            obstacles=obstacles or None, source_object=source_object or None, spray=spray,
            smoothing=smoothing, particle_radius=particle_radius,
            domain_at=domain_at, domain_size=domain_size or None, cache_dir=_cache_dirs()["liquid"],
        ), timeout=long_timeout())
        rend, run_dir = _render(f"water_{mode}_{liquid}", quality="smoke", frame_count=preview_frames)
    except BlenderError as e:
        return _fail(e)
    text = t(
        f"물({res['liquid']}, {res['mode']}): 위치 {res['at']}, 크기 {res['size']}m, 방향 {res['direction_deg']}° "
        f"기울기 {res['pitch_deg']}° 속도 {res['speed']}m/s, 점성 {res['viscosity']}, 중력 ×{res['gravity_scale']}, "
        f"해상도 {res['resolution']}, 공간 {res['domain_size_m']}m, 장애물 {res['effectors']}개. "
        f"물이 간 방향 {res['drift']} (x,y,z m). 미리보기 {rend['frames']} → {run_dir}",
        f"Water ({res['liquid']}, {res['mode']}): at {res['at']}, size {res['size']}m, direction {res['direction_deg']}° "
        f"pitch {res['pitch_deg']}° speed {res['speed']}m/s, viscosity {res['viscosity']}, gravity ×{res['gravity_scale']}, "
        f"resolution {res['resolution']}, domain {res['domain_size_m']}m, {res['effectors']} obstacles. "
        f"Water moved {res['drift']} (x,y,z m). Preview {rend['frames']} → {run_dir}",
    )
    return [text + _water_detail(res)] + _images(rend["paths"])


def _water_detail(res: dict) -> str:
    """격자 한 칸 크기와 더 잘게 하는 다음 값(resolution 두 배, 상한 320). 상한이면 공간을 줄이는 길을 알려 준다."""
    cell, now = res["cell_m"], res["resolution"]
    if now >= 320:
        return t(f"\n격자 한 칸 {cell:.3f}m. resolution 이 상한 320 이라, 더 작은 물방울이 필요하면 domain_at·domain_size 로 물 공간을 줄이세요.",
                 f"\nGrid cell {cell:.3f}m. resolution is at its 320 limit; for smaller droplets, shrink the liquid space with domain_at and domain_size.")
    finer = min(320, now * 2)
    return t(f"\n격자 한 칸 {cell:.3f}m. 더 작은 물방울이 필요하면 resolution={finer}(한 칸 {cell * now / finer:.3f}m, 굽기가 몇 배 느려짐).",
             f"\nGrid cell {cell:.3f}m. For smaller droplets, use resolution={finer} (cell {cell * now / finer:.3f}m, bakes several times slower).")


@mcp.tool(annotations=ADDITIVE)
def splash(target: str = "", at: list[float] | None = None, radius: float = 0.0, drop_height: float = 0.0,
           velocity: float = 3.0, frames: int = 48, resolution: int = 64, preview_frames: int = 5):
    """Drop a blob of water on something (shortcut for water(mode="drop")).
    물 덩어리를 위에서 떨어뜨린다. water 의 간단 버전. 더 세밀한 제어는 water 를 쓴다."""
    at_pos = at
    if not at_pos and target:
        at_pos = None  # water 가 대상 위로 알아서 잡는다
    return water(mode="drop", at=at_pos, size=radius, speed=velocity, pitch_deg=-90.0,
                 frames=frames, resolution=resolution,
                 obstacles=[target] if target else None, preview_frames=preview_frames)


# ---------- 불·연기·파티클·환경 ----------

def _emit(kind: str, target: str, at, radius: float, power: float, frames: int, start_frame: int,
          end_frame: int, resolution: int, smoke_collision: bool, density: float, dissolve: int,
          vorticity: float, noise: bool, preview_frames: int):
    try:
        res = run_recipe("emit", dict(kind=kind, target=target or None, at=at, radius=radius or None, power=power,
                                      frames=frames, start_frame=start_frame, end_frame=end_frame or None,
                                      resolution=resolution or None, smoke_collision=smoke_collision,
                                      density=density, dissolve=dissolve, vorticity=vorticity, noise=noise,
                                      cache_dir=_cache_dirs()["emit"]), timeout=long_timeout())
        rend, run_dir = _render(f"{kind}_{target or 'point'}", quality="smoke", frame_count=preview_frames)
    except BlenderError as e:
        return _fail(e)
    where = t(f"대상 {res['target']}", f"target {res['target']}") if res["target"] else t(f"위치 {res['at']}", f"at {res['at']}")
    label = {"fire": t("불", "Fire"), "smoke": t("연기", "Smoke")}[kind]
    auto = t("(자동)", " (auto)") if not resolution else ""  # 사용자가 준 값을 "자동"이라 하지 않는다
    text = t(
        f"{label}: {where}, {res['emit_frames'][0]}~{res['emit_frames'][1]}프레임 동안 뿜음, 해상도 {res['resolution']}{auto}, "
        f"공간 {res['domain_size_m']}m. 미리보기 {rend['frames']} → {run_dir}",
        f"{label}: {where}, emitting frames {res['emit_frames'][0]}-{res['emit_frames'][1]}, "
        f"resolution {res['resolution']}{auto}, domain {res['domain_size_m']}m. Preview {rend['frames']} → {run_dir}",
    )
    return [text + _emit_detail(res)] + _images(rend["paths"])


def _emit_detail(res: dict, shrink: str = "") -> str:
    """불·연기 격자 한 칸 크기와 더 잘게 하는 다음 값(resolution 두 배, 상한 256). 상한이면 공간을 줄이는 길(shrink)을 알려 준다.
    fire·smoke 의 공간은 대상(없으면 radius)과 power 로 커지므로 기본은 그 둘을 줄이거나 at 으로 좁히는 것이다."""
    cell, now = res.get("cell_m"), res["resolution"]
    if cell is None:  # 예전 레시피(cell_m 없음)와 섞여도 결과 문장은 그대로
        return ""
    if now >= 256:
        how = shrink or t("radius·power 를 줄이거나 target 대신 at 으로 타는 곳을 좁히기",
                          "lower radius or power, or use at instead of target to burn a smaller area")
        return t(f"\n격자 한 칸 {cell:.3f}m. resolution 이 상한 256 이라, 불·연기가 뭉개져 보이면 공간을 줄이세요({how}).",
                 f"\nGrid cell {cell:.3f}m. resolution is at its 256 limit; if the fire or smoke looks blurry, shrink the space ({how}).")
    finer = min(256, now * 2)
    return t(f"\n격자 한 칸 {cell:.3f}m. 불·연기가 뭉개져 보이면 resolution={finer}(한 칸 {cell * now / finer:.3f}m, 굽기가 몇 배 느려짐).",
             f"\nGrid cell {cell:.3f}m. If the fire or smoke looks blurry, use resolution={finer} "
             f"(cell {cell * now / finer:.3f}m, bakes several times slower).")


@mcp.tool(annotations=ADDITIVE)
def fire(target: str = "", at: list[float] | None = None, radius: float = 0.0, power: float = 1.0, frames: int = 72,
         start_frame: int = 1, end_frame: int = 0, resolution: int = 0, smoke_collision: bool = False,
         density: float = 0.0, dissolve: int = 160, vorticity: float = 0.35, noise: bool = False,
         preview_frames: int = 4):
    """Continuous fire with smoke, burning on a target's surface or at a point.
    계속 타오르는 불. target 을 주면 그 표면이 타고, 없으면 at 위치에서 탄다.
    resolution 0 이면 대상 크기에 맞춰 자동으로 정한다(건물이면 알아서 높게).
    density 연기 농도(0 이면 자동), dissolve 사라지는 속도(클수록 오래 남음), vorticity 소용돌이, noise 디테일."""
    return _emit("fire", target, at, radius, power, frames, start_frame, end_frame, resolution,
                 smoke_collision, density, dissolve, vorticity, noise, preview_frames)


@mcp.tool(annotations=ADDITIVE)
def smoke(target: str = "", at: list[float] | None = None, radius: float = 0.0, power: float = 1.0, frames: int = 72,
          start_frame: int = 1, end_frame: int = 0, resolution: int = 0, smoke_collision: bool = False,
          density: float = 3.5, dissolve: int = 160, vorticity: float = 0.35, noise: bool = False,
          preview_frames: int = 4):
    """Rising smoke without fire (chimney, smouldering debris, fog column).
    피어오르는 연기. 인자는 fire 와 같다."""
    return _emit("smoke", target, at, radius, power, frames, start_frame, end_frame, resolution,
                 smoke_collision, density, dissolve, vorticity, noise, preview_frames)


@mcp.tool(annotations=ADDITIVE)
def particles(kind: str = "snow", target: str = "", at: list[float] | None = None, area: float = 0.0, count: int = 0,
              frames: int = 0, start_frame: int = 1, height: float = 0.0, size: float = 0.0, gravity: float = -1.0,
              drag: float = -1.0, lifetime: int = 0, speed: float = -1.0, preview_frames: int = 3):
    """Rain, snow, sparks or ash particles.
    비·눈·불꽃·재.
    kind: rain / snow / sparks / ash
    size 알갱이 크기, gravity 중력 비율, drag 공기 저항, lifetime 수명(프레임), speed 튀어나가는 속도.
    음수/0 이면 프리셋 그대로."""
    try:
        res = run_recipe("particles", dict(kind=kind, target=target or None, at=at, area=area or None,
                                           count=count or None, frames=frames or None, start_frame=start_frame,
                                           height=height or None, size=size or None,
                                           gravity=gravity if gravity >= 0 else None,
                                           drag=drag if drag >= 0 else None, lifetime=lifetime or None,
                                           speed=speed if speed >= 0 else None), timeout=long_timeout())
        rend, _ = _render(f"particles_{kind}", frame_count=preview_frames)
    except BlenderError as e:
        return _fail(e)
    text = t(
        f"파티클 {res['kind']}: {res['count']}개, {res['frames'][0]}~{res['frames'][1]}프레임 발생, 수명 {res['lifetime']}, "
        f"크기 {res['size']}, 중력 {res['gravity']}, 저항 {res['drag']}.",
        f"Particles {res['kind']}: {res['count']}, frames {res['frames'][0]}-{res['frames'][1]}, "
        f"lifetime {res['lifetime']}, size {res['size']}, gravity {res['gravity']}, drag {res['drag']}.",
    )
    return [text + _preview_note(rend)] + _images(rend["paths"])


@mcp.tool(annotations=SETTING)
def wind(direction_deg: float = 90.0, strength: float = 3.0, turbulence: float = 0.0) -> str | CallToolResult:
    """Wind force that pushes particles, cloth and smoke.
    바람. direction_deg 0=+Y 쪽, 90=+X 쪽. strength 1 산들 / 3 보통 / 8 강풍. turbulence 흔들림(0~3)."""
    try:
        res = run_recipe("wind", dict(direction_deg=direction_deg, strength=strength, turbulence=turbulence),
                         timeout=long_timeout())
    except BlenderError as e:
        return _fail(e)
    return t(f"바람: 방향 {res['direction_deg']}°, 세기 {res['strength']}, 난류 {res['turbulence']} ({res['objects']}).",
             f"Wind: direction {res['direction_deg']}°, strength {res['strength']}, turbulence {res['turbulence']}.")


@mcp.tool(annotations=ADDITIVE)
def ocean(size: float = 60.0, wave_scale: float = 1.5, choppiness: float = 1.2, wind_velocity: float = 25.0,
          frames: int = 0, preview_frames: int = 3):
    """Animated ocean surface. Hides the flat ground while it exists.
    바다 표면. size 넓이(m), wave_scale 파도 높이(0.5 잔잔 / 1.5 보통 / 4 거침)."""
    try:
        res = run_recipe("ocean", dict(size=size, wave_scale=wave_scale, choppiness=choppiness,
                                       wind_velocity=wind_velocity, frames=frames or None), timeout=long_timeout())
        rend, _ = _render("ocean", frame_count=preview_frames)
    except BlenderError as e:
        return _fail(e)
    text = t(f"바다 {res['size_m']}m: 파도 {res['wave_scale']}, 뾰족함 {res['choppiness']}, 바람 {res['wind_velocity']}.",
             f"Ocean {res['size_m']}m: waves {res['wave_scale']}, choppiness {res['choppiness']}, wind {res['wind_velocity']}.")
    return [text + _preview_note(rend)] + _images(rend["paths"])


@mcp.tool(annotations=ADDITIVE)
def cloth_flag(at: list[float] | None = None, width: float = 3.0, height: float = 2.0, wind_strength: float = 6.0,
               frames: int = 0, preview_frames: int = 3):
    """A cloth flag on a pole, flapping in the wind.
    깃대에 걸린 깃발이 바람에 펄럭인다. at 은 깃대 밑 위치."""
    try:
        res = run_recipe("cloth_flag", dict(at=at, width=width, height=height, wind_strength=wind_strength,
                                            frames=frames or None), timeout=long_timeout())
        rend, _ = _render("flag", frame_count=preview_frames)
    except BlenderError as e:
        return _fail(e)
    text = t(f"깃발 {res['width']}×{res['height']}m, 깃대 {res['pole_height']}m, 끝이 {res['tip_moved_m']}m 움직임.",
             f"Flag {res['width']}×{res['height']}m, pole {res['pole_height']}m, tip moved {res['tip_moved_m']}m.")
    return [text + _preview_note(rend)] + _images(rend["paths"])


# ---------- 연출 ----------

@mcp.tool(annotations=SETTING)
def set_ground(material: str = "concrete", size: float = 0.0, z: float | None = None):
    """Set the ground material: asphalt, concrete, grass, sand, dirt or snow.
    바닥 재질을 바꾼다. size 는 한 변 길이(m), z 는 높이.
    material: asphalt / concrete / grass / sand / dirt / snow"""
    try:
        res = run_recipe("set_ground", dict(material=material, size=size or None, z=z))
        rend, _ = _render(f"ground_{material}", frames=[1])
    except BlenderError as e:
        return _fail(e)
    text = t(f"바닥 {res['material']}: 한 변 {res['size_m']}m, 높이 {res['z']}m.",
             f"Ground {res['material']}: {res['size_m']}m wide, height {res['z']}m.")
    return [text + _preview_note(rend)] + _images(rend["paths"])


@mcp.tool(annotations=SETTING)
def camera(preset: str = "medium", target: str = "", distance_factor: float = 0.0, height: float | None = None,
           angle_deg: float | None = None, lens: float = 0.0):
    """Frame the shot: wide, medium, closeup, low, high, top, front or side.
    카메라 구도. angle_deg 0=정면, 90=오른쪽, -90=왼쪽. height 0=바닥, 1=꼭대기. lens mm.
    preset: wide / medium / closeup / low / high / top / front / side"""
    try:
        res = run_recipe("camera", dict(preset=preset, target=target or None, distance_factor=distance_factor or None,
                                        height=height, angle_deg=angle_deg, lens=lens or None))
        rend, _ = _render(f"camera_{preset}", frames=[1])
    except BlenderError as e:
        return _fail(e)
    text = t(f"카메라 {res['preset']}: 위치 {res['location']}, 렌즈 {res['lens']}mm.",
             f"Camera {res['preset']}: at {res['location']}, lens {res['lens']}mm.")
    return [text + _preview_note(rend)] + _images(rend["paths"])


@mcp.tool(annotations=ADDITIVE)
def camera_shake(frame: int = 12, strength: float = 0.3, duration: int = 20, seed: int = 1) -> str | CallToolResult:
    """Shake the camera at an impact, settling down over time.
    카메라 흔들림. strength m 단위(0.1 살짝, 0.3 보통, 0.8 강하게)."""
    try:
        res = run_recipe("camera_shake", dict(frame=frame, strength=strength, duration=duration, seed=seed))
    except BlenderError as e:
        return _fail(e)
    return t(f"카메라 흔들림: {res['frame']}프레임부터 {res['duration']}프레임, 세기 {res['strength']}m.",
             f"Camera shake: from frame {res['frame']} for {res['duration']} frames, strength {res['strength']}m.")


@mcp.tool(annotations=SETTING)
def set_look(preset: str = "day", sun_strength: float = 1.0, sky: str = "flat", hdri: str = ""):
    """Lighting and sky: day, sunset, night, overcast or studio; flat colour, procedural sky, or your own HDRI file.
    조명·하늘.
    preset: day / sunset / night / overcast / studio
    sky: flat(단색) / procedural(진짜 하늘 텍스처, EEVEE/Cycles 에서만 보임)
    hdri 는 가지고 있는 .hdr/.exr 파일 경로(상대 경로면 서버 작업 폴더, 그다음 출력 폴더에서 찾음). 인터넷에서 받아오지는 않는다."""
    try:
        res = run_recipe("set_look", dict(preset=preset, sun_strength=sun_strength, sky=sky, hdri=input_path(hdri) or None))
        rend, _ = _render(f"look_{preset}", quality="smoke", frames=[1])
    except BlenderError as e:
        return _fail(e)
    text = t(f"분위기 {res['preset']}: 태양 {res['sun_energy']}, 고도 {res['sun_elevation_deg']}°, 하늘 {res['sky_mode']}.",
             f"Look {res['preset']}: sun {res['sun_energy']}, elevation {res['sun_elevation_deg']}°, sky {res['sky_mode']}.")
    return [text] + _images(rend["paths"])


@mcp.tool(annotations=SETTING)
def set_timing(frame_start: int = 0, frame_end: int = 0, fps: int = 0, slow_from: int = 0, slow_to: int = 0,
               slow_factor: float = 0.25, global_slow: float = 0.0) -> str | CallToolResult:
    """Frame range, fps and slow motion.
    프레임 범위·fps·슬로모션. 0 은 '그대로'.
    slow_from~slow_to 구간 슬로모션은 리지드바디·연기·물에만 걸린다(파티클 제외).
    global_slow(0.25 = 4배 느리게, 원래 속도 기준이라 다시 시켜도 겹치지 않고 1 이면 되돌림)는 장면 전체 시간을 늘려 파티클까지 전부 느려진다. 대신 길이가 늘어난다."""
    try:
        res = run_recipe("set_timing", dict(frame_start=frame_start or None, frame_end=frame_end or None,
                                            fps=fps or None, slow_from=slow_from or None, slow_to=slow_to or None,
                                            slow_factor=slow_factor, global_slow=global_slow or None), timeout=long_timeout())
    except BlenderError as e:
        return _fail(e)
    first, last = res["frame_range"]
    text = t(f"타이밍: 프레임 {first}~{last}, {_length(first, last, res['fps'])}.",
             f"Timing: frames {first}-{last}, {_length(first, last, res['fps'])}.")
    for name, (old, new) in (res.get("moved") or {}).items():
        other = "frame_start" if name == "frame_end" else "frame_end"
        text += t(f" 알림: {other} 에 맞춰 블렌더가 {name} 도 {old} → {new} 로 옮겼습니다. "
                  f"원하는 길이가 아니면 frame_start·frame_end 를 함께 주세요.",
                  f" Note: Blender also moved {name} from {old} to {new} to follow {other}. "
                  f"If that is not the length you want, give frame_start and frame_end together.")
    if res.get("slow_motion"):
        sm = res["slow_motion"]
        text += t(f" 구간 슬로모션 {sm['frames'][0]}~{sm['frames'][1]} ×{sm['factor']} ({sm['applied_to']}).",
                  f" Range slow motion {sm['frames'][0]}-{sm['frames'][1]} ×{sm['factor']} ({sm['applied_to']}).")
        if sm.get("not_applied"):
            text += t(f" 경고: {sm['not_applied']} 에는 시간 키를 넣지 못해 원래 속도 그대로입니다.",
                      f" Warning: could not key the time of {sm['not_applied']}; they keep their normal speed.")
    if res.get("global_slow"):
        g = res["global_slow"]
        text += t(f" 전체 슬로모션 ×{g['factor']} (파티클 포함), 길이 {g['new_frame_end']}프레임.",
                  f" Global slow motion ×{g['factor']} (particles included), length now {g['new_frame_end']} frames.")
    return text


def _length(first: int, last: int, fps: int) -> str:
    """프레임 범위를 영상 길이로: "72프레임 = 24fps 로 3초". 프레임 수만으로는 몇 초짜리인지 모른다."""
    frames = last - first + 1
    secs = "?"
    if fps > 0:  # 1초 아래는 소수 둘째 자리까지(1프레임 60fps 가 "0초" 로 보이지 않게)
        secs = f"{frames / fps:.{1 if frames >= fps else 2}f}".rstrip("0").rstrip(".")
    return t(f"{frames}프레임 = {fps}fps 로 {secs}초",
             f"{frames} frame{'s' if frames != 1 else ''} = {secs}s at {fps}fps")


@mcp.tool(annotations=SETTING)
def set_physics(gravity: float = -1.0, gravity_deg: float = 0.0, substeps: int = 0, solver_iterations: int = 0,
                speed: float = -1.0, fps: int = 0, rebake: bool = True) -> str | CallToolResult:
    """Global physics: gravity strength and tilt, simulation accuracy, playback speed.
    물리 전역 설정. gravity 9.81 이 지구, 1.62 가 달, 0 이면 무중력.
    gravity_deg 는 중력을 기울이는 각도. substeps/solver_iterations 를 올리면 정확해지고 느려진다.
    speed 는 물리 진행 속도(0.5 = 절반). 바꾸면 시뮬레이션을 다시 굽는다."""
    try:
        res = run_recipe("set_physics", dict(gravity=gravity if gravity >= 0 else None, gravity_deg=gravity_deg,
                                             substeps=substeps or None, solver_iterations=solver_iterations or None,
                                             speed=speed if speed >= 0 else None, fps=fps or None, rebake=rebake),
                         timeout=long_timeout())
    except BlenderError as e:
        return _fail(e)
    return t(
        f"물리: 중력 {res['gravity']}, 하위단계 {res['substeps']}, 반복 {res['solver_iterations']}, "
        f"속도 {res['speed']}, {res['fps']}fps. 다시 구움 {res['rebaked']}.",
        f"Physics: gravity {res['gravity']}, substeps {res['substeps']}, iterations {res['solver_iterations']}, "
        f"speed {res['speed']}, {res['fps']}fps. Rebaked {res['rebaked']}.",
    )


@mcp.tool(annotations=SETTING)
def set_render(samples: int = 0, motion_blur: bool | None = None, shutter: float = 0.5, width: int = 0,
               height: int = 0, exposure: float | None = None, view_transform: str = "", look: str = "",
               fps: int = 0, transparent_background: bool | None = None) -> str | CallToolResult:
    """Render quality: samples, motion blur, resolution, exposure and film look.
    렌더 설정. samples 높을수록 깨끗하고 느림. motion_blur 는 빠른 물체를 흐리게(영화 느낌).
    view_transform/look 은 필름 룩(예: "AgX", "High Contrast"). transparent_background 는 배경 빼기."""
    try:
        res = run_recipe("set_render", dict(samples=samples or None, motion_blur=motion_blur, shutter=shutter,
                                            width=width or None, height=height or None, exposure=exposure,
                                            view_transform=view_transform or None, look=look or None,
                                            fps=fps or None, transparent_background=transparent_background))
    except BlenderError as e:
        return _fail(e)
    return t(f"렌더 설정: {res['resolution'][0]}×{res['resolution'][1]}, {res['fps']}fps, 노출 {res['exposure']}, "
             f"룩 {res['view_transform']}/{res['look']}. 바뀐 것: {res['changed']}",
             f"Render settings: {res['resolution'][0]}×{res['resolution'][1]}, {res['fps']}fps, exposure {res['exposure']}, "
             f"look {res['view_transform']}/{res['look']}. Changed: {res['changed']}")


# ---------- 저장·되돌리기 ----------

@mcp.tool(annotations=DESTRUCTIVE)
def snapshot(name: str = "") -> str | CallToolResult:
    """Save the current scene as a snapshot you can go back to.
    지금 장면을 저장한다. 되돌리고 싶을 수 있는 작업 전에 부른다."""
    label = re.sub(r"[^\w\-]+", "_", name)[:40] or time.strftime("%Y%m%d-%H%M%S")
    if label == AUTO_SNAPSHOT:  # restore 가 자동으로 쓰는 이름. 사용자가 쓰면 되돌릴 곳이 섞인다
        return _fail(BlenderError(t(
            f"'{AUTO_SNAPSHOT}' 은 restore 가 직전 상태를 자동으로 저장하는 이름이라 쓸 수 없습니다. 다른 이름으로 다시 시키세요.",
            f"'{AUTO_SNAPSHOT}' is the name restore uses to auto-save the previous state. Ask again with another name.")))
    existed = bridge.is_local() and (snapshot_dir() / f"{label}.blend").exists()
    try:
        res = run_recipe("snapshot", dict(path=str(snapshot_dir() / f"{label}.blend")), timeout=long_timeout())
    except BlenderError as e:
        return _fail(e)
    text = t(f"스냅샷 저장: {label} ({res['size_bytes'] / 1_000_000:.1f}MB, 오브젝트 {res['objects']}개). "
             f"지금 있는 스냅샷: {res['snapshots']}",
             f"Snapshot saved: {label} ({res['size_bytes'] / 1_000_000:.1f}MB, {res['objects']} objects). "
             f"Snapshots: {res['snapshots']}")
    if existed:  # 이름 정리 뒤 같아진 이름("a b" 와 "a_b")도 여기 걸린다
        text += t(f" 같은 이름의 이전 스냅샷 '{label}' 을 덮어썼습니다. 둘 다 남기려면 다른 이름으로 저장하세요.",
                  f" This replaced the earlier snapshot '{label}'. Use another name to keep both.")
    return text


@mcp.tool(annotations=READ_ONLY)
def list_snapshots() -> CallToolResult:
    """List saved snapshots.
    저장해 둔 스냅샷 목록."""
    d = snapshot_dir()
    items = sorted((f.stem, round(f.stat().st_size / 1_000_000, 1),
                    time.strftime("%Y-%m-%d %H:%M", time.localtime(f.stat().st_mtime)))
                   for f in d.glob("*.blend"))
    if not items:
        text = t(f"스냅샷이 없습니다. snapshot 으로 먼저 저장하세요. (폴더: {d})",
                 f"No snapshots yet. Save one with the snapshot tool. (folder: {d})")
        return _with_data(text, dict(snapshots=[], total_mb=0.0, folder=str(d), summary=text))
    total = round(sum(mb for _, mb, _ in items), 1)
    text = t("스냅샷 목록:\n", "Snapshots:\n") + "\n".join(f"- {n} ({mb}MB, {when})" for n, mb, when in items)
    text += t(f"\n모두 {len(items)}개, {total}MB.", f"\n{len(items)} in total, {total}MB.")
    if len(items) > SNAPSHOT_KEEP:
        text += t(f" 오래된 것은 clear_snapshots 로 지울 수 있습니다(최근 {SNAPSHOT_KEEP}개와 before_restore 는 남김).",
                  f" Delete old ones with clear_snapshots (keeps the newest {SNAPSHOT_KEEP} and before_restore).")
    data = dict(snapshots=[dict(name=n, size_mb=mb, modified=when) for n, mb, when in items], total_mb=total,
                folder=str(d), summary=text)
    return _with_data(text, data)


SNAPSHOT_KEEP = disk.SNAPSHOT_KEEP  # clear_snapshots 가 기본으로 남기는 개수(doctor 도 같은 값으로 지울 양을 센다)


@mcp.tool(annotations=DESTRUCTIVE)
def clear_snapshots(keep: int = SNAPSHOT_KEEP) -> str | CallToolResult:
    """Delete old snapshots, keeping the newest `keep` ones. before_restore (the undo point of restore) is always kept.
    오래된 스냅샷부터 지우고 최근 keep 개를 남긴다. restore 의 되돌릴 곳(before_restore)은 늘 남긴다."""
    if isinstance(keep, bool) or not isinstance(keep, int) or not 0 <= keep <= 1000:
        return _fail(BlenderError(t(
            f"keep={keep!r} 은 쓸 수 없습니다. 남길 스냅샷 개수를 0~1000 사이 정수로 다시 시키세요(기본 {SNAPSHOT_KEEP}).",
            f"keep={keep!r} is not allowed. Ask again with the number of snapshots to keep, an integer from 0 to 1000 (default {SNAPSHOT_KEEP}).")))
    d = snapshot_dir()
    files = sorted((f for f in d.glob("*.blend") if f.stem != "before_restore"),
                   key=lambda f: f.stat().st_mtime, reverse=True)
    groups = disk.old_snapshots(d, keep)  # doctor 가 지울 양을 셀 때와 같은 규칙
    old = [g[0] for g in groups]
    if not old:
        return t(f"지울 스냅샷이 없습니다(있는 것 {len(files)}개 ≤ 남길 개수 {keep}개). (폴더: {d})",
                 f"No snapshots to delete ({len(files)} saved, keeping up to {keep}). (folder: {d})")
    freed = 0
    for group in groups:
        # 블렌더가 같은 이름으로 다시 저장할 때 남기는 이전 판(.blend1, .blend2 …)도 함께 지운다
        for g in group:
            try:
                freed += g.stat().st_size
                g.unlink()
            except OSError:
                pass
    names = ", ".join(f.stem for f in old)
    kept = ", ".join(f.stem for f in files[:keep]) or t("없음", "none")
    return t(f"스냅샷 {len(old)}개 지움({freed / 1_000_000:.1f}MB): {names}. 남긴 것: {kept} (+ before_restore 는 늘 남김).",
             f"Deleted {len(old)} snapshots ({freed / 1_000_000:.1f}MB): {names}. Kept: {kept} (+ before_restore is always kept).") \
        + _free_space_note()


def _missing_snapshot(label: str) -> str:
    names = sorted(p.stem for p in snapshot_dir().glob("*.blend"))
    if not names:
        return t(f"스냅샷이 없습니다: {label}. 저장된 스냅샷이 하나도 없습니다. 되돌리고 싶은 상태에서 snapshot 으로 먼저 저장하세요.",
                 f"Snapshot not found: {label}. There are no snapshots yet. Save one with snapshot first, at the state you want to return to.")
    shown = ", ".join(difflib.get_close_matches(label, names, n=3, cutoff=0.5) or names[:10])
    return t(f"스냅샷이 없습니다: {label}. 있는 스냅샷: {shown}. 이 중 하나의 이름으로 restore 를 다시 시키세요(전체 목록은 list_snapshots).",
             f"Snapshot not found: {label}. Existing snapshots: {shown}. Ask restore again with one of these names (full list: list_snapshots).")


@mcp.tool(annotations=DESTRUCTIVE)
def restore(name: str) -> str | CallToolResult:
    """Go back to a snapshot. The current scene is auto-saved as "before_restore" first, so this is undoable.
    스냅샷으로 되돌린다. 되돌리기 직전 상태가 before_restore 로 자동 저장되므로 되돌리기도 되돌릴 수 있다."""
    label = re.sub(r"[^\w\-]+", "_", name)[:40]
    target = snapshot_dir() / f"{label}.blend"
    if bridge.is_local() and not target.exists():
        # 이름이 틀렸는데 자동 저장부터 하면 지난 before_restore 를 덮어써 진짜 되돌릴 곳을 잃는다. 블렌더에 보내기 전에 막는다
        return _fail(BlenderError(_missing_snapshot(label)))
    if not bridge.is_local() and label != AUTO_SNAPSHOT:
        # 다른 컴퓨터의 블렌더면 그쪽 디스크에 있는지 블렌더에 먼저 묻는다(없는데 자동 저장부터 하면 before_restore 를 덮어씀)
        try:
            found = bridge.run_python(f"import os\nprint(os.path.exists({str(target)!r}))", timeout=30.0).strip()
        except BlenderError as e:
            return _fail(e)
        if found.splitlines()[-1:] != ["True"]:
            return _fail(BlenderError(t(
                f"블렌더가 있는 컴퓨터에 스냅샷 '{label}' 이 없습니다({target}). 이름을 확인하세요(목록: list_snapshots). "
                "직전 상태(before_restore)는 건드리지 않았습니다.",
                f"There is no snapshot '{label}' on the Blender computer ({target}). Check the name (list: list_snapshots). "
                "The previous state (before_restore) was left untouched.")))
    source = target
    if label == AUTO_SNAPSHOT:
        # before_restore 로 되돌릴 때 자동 저장을 먼저 하면 되돌아갈 그 파일을 지금 장면으로 덮어써 기록을 잃는다.
        # 같은 컴퓨터면 원본을 옆 폴더로 옮겨 두고 그것을 연다(지금 장면이 새 before_restore 가 되어 서로 맞바뀜).
        if not bridge.is_local():
            return _fail(BlenderError(t(
                "다른 컴퓨터의 블렌더에서는 before_restore 로 되돌릴 수 없습니다(지금 장면을 저장하면 그 파일을 덮어씀). "
                "snapshot 으로 지금 장면을 다른 이름으로 저장한 뒤, 블렌더에서 before_restore.blend 를 직접 여세요.",
                "Restoring before_restore is not supported with a remote Blender (saving the current scene would overwrite it). "
                "Save the current scene with snapshot under another name, then open before_restore.blend in Blender yourself.")))
        swap = snapshot_dir() / ".swap"
        swap.mkdir(exist_ok=True)
        source = swap / f"{AUTO_SNAPSHOT}.blend"
        shutil.copy2(target, source)
    auto = True
    try:
        run_recipe("snapshot", dict(path=str(target.with_name(f"{AUTO_SNAPSHOT}.blend"))), timeout=long_timeout())
    except BlenderError:
        auto = False
    try:
        res = run_recipe("restore", dict(path=str(source)), timeout=300.0)
    except BlenderError as e:
        return _fail(e)
    text = t(
        f"되돌리기 완료: {label} (오브젝트 {res['objects']}개, 메시 {res['meshes']}개, "
        f"프레임 {res['frame_range'][0]}~{res['frame_range'][1]}, 카메라 {res['camera']}).",
        f"Restored: {label} ({res['objects']} objects, {res['meshes']} meshes, "
        f"frames {res['frame_range'][0]}-{res['frame_range'][1]}, camera {res['camera']}).",
    )
    text += t(" 직전 상태는 before_restore 로 저장해 두었습니다." if auto else " 직전 상태는 저장하지 못했습니다.",
              " The previous state was saved as before_restore." if auto else " The previous state could not be saved.")
    return text


@mcp.tool(annotations=ADDITIVE)
def save_blend(name: str = "fx_scene") -> str | CallToolResult:
    """Save the scene as a .blend file you can open in Blender yourself.
    현재 장면을 .blend 로 저장한다."""
    try:
        run_dir = new_run_dir(f"blend_{name}")
        res = run_recipe("save_blend", dict(path=str(run_dir / f"{safe_name(name, 'fx_scene')}.blend")), timeout=long_timeout())
    except BlenderError as e:
        return _fail(e)
    return t(f"저장 완료: {res['path']} ({res['size_bytes'] / 1_000_000:.1f}MB). {res['note']}",
             f"Saved: {res['path']} ({res['size_bytes'] / 1_000_000:.1f}MB). "
             f"Fluid caches live in the cache folder, not inside the .blend.")


# ---------- 렌더·정리 ----------

@mcp.tool(annotations=ADDITIVE)
def render_preview(frame_count: int = 5, quality: str = "preview", width: int = 0, height: int = 0,
                   frames: list[int] | None = None):
    """Re-render the current scene. quality: preview (fast, no sky/smoke/water), smoke (shows them), final (high quality).
    width/height 0 = set_render's aspect scaled to 640 on the long side (640×360 if never set).
    현재 장면을 다시 렌더한다. 크기를 안 주면 set_render 로 정한 비율을 긴 변 640 으로 줄여(정한 적 없으면 640×360).
    quality: preview(빠름, 하늘·연기·물 안 보임) / smoke(그것들까지 보임) / final(고화질)"""
    try:
        run_dir = new_run_dir(f"render_{quality}")
        params = dict(out_dir=str(run_dir), frame_count=frame_count, quality=quality, width=width or None,
                      height=height or None)
        if frames:
            params["frames"] = list(frames)
        rend = run_recipe("render", params, timeout=long_timeout())
    except BlenderError as e:
        return _fail(e)
    text = t(f"렌더 ({rend['engine']}, {rend['size'][0]}×{rend['size'][1]}): 프레임 {rend['frames']} → {run_dir}",
             f"Render ({rend['engine']}, {rend['size'][0]}×{rend['size'][1]}): frames {rend['frames']} → {run_dir}")
    return [text + _preview_note(rend) + _open_note(str(run_dir))] + _images(rend["paths"])


@mcp.tool(annotations=ADDITIVE)
def render_video(quality: str = "smoke", width: int = 0, height: int = 0, fps: int = 0,
                 frame_start: int = 0, frame_end: int = 0, name: str = "") -> str | CallToolResult:
    """Render the whole scene to an mp4 video.
    장면 전체를 mp4 로 렌더한다. 72프레임 720p 기준 1~3분.
    width/height 0 이면 set_render 로 정한 크기, 정한 적 없으면 1280×720. quality=final 은 set_render 의 samples 를 따른다.
    quality: preview / smoke / final"""
    try:
        run_dir = new_run_dir(f"video_{name or quality}")
        res = run_recipe("render_video", dict(
            out_path=str(run_dir / f"{safe_name(name, 'fx')}.mp4"), quality=quality, width=width or None, height=height or None,
            fps=fps or None, frame_start=frame_start or None, frame_end=frame_end or None,
        ), timeout=long_timeout(3600.0))
    except BlenderError as e:
        return _fail(e)
    mb = res["size_bytes"] / 1_000_000
    first, last = res["frames"]
    return t(
        f"영상: {res['path']} ({mb:.1f}MB, {res['size'][0]}×{res['size'][1]}, "
        f"프레임 {first}~{last} — {_length(first, last, res['fps'])}, {res['engine']})",
        f"Video: {res['path']} ({mb:.1f}MB, {res['size'][0]}×{res['size'][1]}, "
        f"frames {first}-{last} — {_length(first, last, res['fps'])}, {res['engine']})",
    ) + _open_note(res["path"])


@mcp.tool(annotations=DESTRUCTIVE)
def clear_caches() -> str | CallToolResult:
    """Clear baked caches and free disk space.
    구운 캐시와 캐시 폴더를 비운다. 다음 도구 호출 때 다시 굽는다."""
    try:
        res = run_recipe("clear_caches", dict(cache_dirs=list(_cache_dirs().values())), timeout=long_timeout())
    except BlenderError as e:
        return _fail(e)
    if res["freed_mb"]:
        text = t(f"캐시 정리: {res['freed_mb']}MB 비움, 유체 도메인 {res['fluid_domains']}개 초기화.",
                 f"Caches cleared: freed {res['freed_mb']}MB, reset {res['fluid_domains']} fluid domains.")
    else:
        text = t(f"캐시 정리: 캐시 폴더에 지울 파일이 없었습니다(유체 도메인 {res['fluid_domains']}개 초기화).",
                 f"Caches cleared: there were no cache files to delete ({res['fluid_domains']} fluid domains reset).")
    return text + _free_space_note()


def _free_space_note() -> str:
    """정리 도구 끝에 붙이는 출력 폴더 디스크 여유. 블렌더가 다른 컴퓨터면(디스크가 다름) 붙이지 않는다."""
    if not bridge.is_local():
        return ""
    root = out_root()
    free = disk.free_bytes(root)
    if free is None:
        return ""
    if free >= disk.BAKE_MIN_BYTES:
        return t(f" 출력 폴더 디스크 여유: {disk.gb(free)}.", f" Free disk space for the output folder: {disk.gb(free)}.")
    return t(f" 출력 폴더 디스크 여유: {disk.gb(free)} — 굽기에는 아직 부족합니다({disk.gb(disk.BAKE_MIN_BYTES)} 필요). "
             f"오래된 스냅샷은 clear_snapshots 로 지우고, 지난 렌더 폴더를 직접 지우거나 BLENDER_FX_OUT 을 여유 있는 디스크로 바꾸세요. (폴더: {root})",
             f" Free disk space for the output folder: {disk.gb(free)}, still not enough to bake ({disk.gb(disk.BAKE_MIN_BYTES)} needed). "
             f"Delete old snapshots with clear_snapshots, delete old render folders yourself, or point BLENDER_FX_OUT to a disk with more space. (folder: {root})")


@mcp.tool(annotations=DESTRUCTIVE)
def reset_destroy(target: str = "") -> str | CallToolResult:
    """Remove everything this toolbox created and bring the originals back.
    이 도구가 만든 것(조각·먼지·연기·물·파티클·바다·깃발·접착)을 지우고 원본을 되살린다."""
    try:
        res = run_recipe("reset", dict(target=target or None), timeout=long_timeout())
    except BlenderError as e:
        return _fail(e)
    return t(f"정리 완료: 오브젝트 {res['removed']}개 제거, 원본 복구.",
             f"Cleanup done: removed {res['removed']} objects, originals restored.")


# ---- MCP 프롬프트: 클라이언트의 `/` 메뉴에서 바로 고르는 문장. README 예시 문장을 복사해 붙이지 않아도 된다 ----

# 제목·설명은 INSTRUCTIONS 처럼 서버를 띄울 때의 언어로 고른다
@mcp.prompt(title=t("첫 데모: 건물 무너뜨리기", "First demo: collapse a building"),
            description=t("연습 건물을 만들어 한쪽에서 충격을 줘 무너뜨리고 미리보기를 본다.",
                          "Practice building → concrete collapse from one side → preview frames."))
def first_demo(
    impact: Annotated[str, Field(description="left / right / front / back / top / none")] = "left",
    material: Annotated[str, Field(description=" / ".join(_DESTROY_MATERIALS))] = "concrete",
) -> str:
    try:
        check_choices("destroy", dict(impact=impact, material=material))
    except BlenderError as e:
        # 예외로 내면 클라이언트에는 'Error rendering prompt' 만 보여 가능한 값이 사라진다. 문장으로 돌려준다
        return t(f"/first_demo 인자가 틀렸어: {e} 아무 도구도 부르지 말고 이 문장을 나에게 그대로 보여 줘.",
                 f"Wrong /first_demo argument: {e} Do not call any tool; show me this message as it is.")
    return t(
        "블렌더 FX 첫 데모를 차례로 해 줘. 단계마다 무엇을 했는지 한 줄로 알려 줘.\n"
        "1. ping_blender 로 연결을 확인해. 실패하면 doctor 를 부르고 그 '다음 할 일'을 그대로 알려 준 뒤 멈춰.\n"
        "2. make_demo_building 으로 연습 건물을 만들어(이름 Building).\n"
        "3. snapshot 을 name=before_demo 로 불러 지금 상태를 저장해.\n"
        f"4. destroy 를 target=Building, impact={impact}, material={material} 로 불러 무너뜨려.\n"
        "5. render_preview 로 미리보기를 보여 주고, 무엇이 보이는지 쉬운 말로 설명해.\n"
        "끝나면 바꿔 볼 만한 지시 두 가지(예: '더 잘게', '느리게')를 제안하고, 마음에 안 들면 restore before_demo 로 돌아갈 수 있다고 알려 줘.",
        "Run the Blender FX first demo step by step. After each step, say in one line what you did.\n"
        "1. Check the connection with ping_blender. If it fails, call doctor, pass on its next steps as they are, and stop.\n"
        "2. Create the practice building with make_demo_building (name Building).\n"
        "3. Call snapshot with name=before_demo to save the current state.\n"
        f"4. Call destroy with target=Building, impact={impact}, material={material} to collapse it.\n"
        "5. Show the preview with render_preview and describe what you see in plain words.\n"
        "Then suggest two directions to try (e.g. 'smaller pieces', 'slower'), and mention that restore before_demo goes back.",
    )


@mcp.prompt(title=t("내 모델 부수기", "Break my own model"),
            description=t("모델 파일을 가져와 상태를 점검하고 한쪽에서 부순 뒤 미리보기를 본다.",
                          "Import a model file, check the mesh, break it from one side and show a preview."))
def my_model(
    path: Annotated[str, Field(description="glb / gltf / fbx / obj / stl / usd / blend")],
    size: Annotated[str, Field(description="m, 0 = keep")] = "0",
    impact: Annotated[str, Field(description="left / right / front / back / top / none")] = "left",
) -> str:
    try:
        check_choices("destroy", dict(impact=impact))
        meters = float(size or 0)
        if meters < 0:
            raise ValueError(size)
    except (BlenderError, ValueError) as e:
        if isinstance(e, ValueError):
            e = BlenderError(t(f"size 값 '{size}' 은(는) 0 이상의 숫자(m)여야 합니다. 원래 크기면 0 을 주세요.",
                               f"size '{size}' must be a number of meters, 0 or more. Use 0 to keep the size."))
        return t(f"/my_model 인자가 틀렸어: {e} 아무 도구도 부르지 말고 이 문장을 나에게 그대로 보여 줘.",
                 f"Wrong /my_model argument: {e} Do not call any tool; show me this message as it is.")
    return t(
        "내 모델을 부숴 보고 싶어. 단계마다 무엇을 했는지 한 줄로 알려 줘.\n"
        "1. ping_blender 로 연결을 확인해. 실패하면 doctor 를 부르고 그 '다음 할 일'을 그대로 알려 준 뒤 멈춰.\n"
        "2. snapshot 을 name=before_my_model 로 불러 지금 장면을 저장해.\n"
        f"3. import_model 을 path={path!r}, size={meters:g} 로 불러. 실패하면 그 문장(비슷한 파일 이름이 들어 있음)을 그대로 보여 주고 멈춰.\n"
        "4. 가져온 오브젝트 이름으로 inspect_mesh 를 불러 상태를 쉬운 말로 설명해. 열린 메시·면이 너무 많음 같은 문제가 있으면 계속할지 나에게 물어봐.\n"
        f"5. destroy 를 그 이름, impact={impact} 로 불러 부숴.\n"
        "6. render_preview 로 미리보기를 보여 주고 무엇이 보이는지 설명해. 마음에 안 들면 restore before_my_model 로 돌아갈 수 있다고 알려 줘.",
        "I want to break my own model. After each step, say in one line what you did.\n"
        "1. Check the connection with ping_blender. If it fails, call doctor, pass on its next steps as they are, and stop.\n"
        "2. Call snapshot with name=before_my_model to save the current scene.\n"
        f"3. Call import_model with path={path!r}, size={meters:g}. If it fails, show its message (it lists similar file names) and stop.\n"
        "4. Call inspect_mesh on the imported object and explain its state in plain words. "
        "If there is a problem such as an open mesh or too many faces, ask me whether to continue.\n"
        f"5. Call destroy on that object with impact={impact}.\n"
        "6. Show the preview with render_preview and describe it. Mention that restore before_my_model goes back.",
    )


@mcp.prompt(title=t("마지막 작업 되돌리기", "Undo the last step"),
            description=t("스냅샷 목록을 보고 확인을 받은 뒤 가장 최근 것으로 되돌린다.",
                          "List snapshots and go back to the most recent one after confirming."))
def undo_last() -> str:
    return t(
        "방금 한 작업을 되돌리고 싶어.\n"
        "1. list_snapshots 로 스냅샷 목록을 보여 줘. 하나도 없으면 되돌릴 곳이 없다고 말하고, 다음부터는 작업 전에 snapshot 으로 저장하자고 제안한 뒤 멈춰.\n"
        "2. before_restore 를 뺀 가장 최근 스냅샷을 골라 이름과 저장 시각을 말하고, 그걸로 되돌릴지 나에게 한 번 물어봐.\n"
        "3. 좋다고 하면 restore 를 그 이름으로 불러. 지금 상태는 before_restore 로 자동 저장되니, 되돌린 것도 restore before_restore 로 취소할 수 있다고 알려 줘.",
        "I want to undo what was just done.\n"
        "1. Show the snapshot list with list_snapshots. If there are none, say there is nothing to go back to, "
        "suggest saving with snapshot before the next risky step, and stop.\n"
        "2. Pick the most recent snapshot other than before_restore, tell me its name and time, and ask me once whether to go back to it.\n"
        "3. If I agree, call restore with that name. Mention that the current state is auto-saved as before_restore, "
        "so restore before_restore undoes the undo.",
    )


def terminal_hint() -> str:
    """사람이 터미널에서 서버 명령을 직접 쳤을 때 보일 안내. 서버는 클라이언트의 JSON 을 기다리느라 아무것도 출력하지 않는다."""
    from .doctor import SERVER_CMD
    return t(
        "blender-fx-mcp 는 MCP 클라이언트(클로드·커서 등)가 띄우는 서버라 여기서는 입력을 기다리기만 합니다. 멈춘 것이 아닙니다.\n"
        f"  등록: claude mcp add -s user blender-fx -- {SERVER_CMD}\n"
        "  점검: uvx --from blender-fx-mcp blender-fx-doctor\n"
        "  끝내기: Ctrl+C",
        "blender-fx-mcp is a server that an MCP client (Claude, Cursor, ...) starts; here it only waits for input. It is not frozen.\n"
        f"  Register: claude mcp add -s user blender-fx -e BLENDER_FX_LANG=en -- {SERVER_CMD}\n"
        "  Check: uvx --from blender-fx-mcp blender-fx-doctor\n"
        "  Quit: Ctrl+C",
    )


def main() -> None:
    import sys
    # 클라이언트가 띄우면 표준 입력은 파이프다. 터미널이면 사람이 직접 친 것이라 stderr 로 한 번 안내한다(stdout 은 MCP 전용)
    try:
        tty = sys.stdin.isatty()
    except (AttributeError, ValueError):
        tty = False
    if tty:
        print(terminal_hint(), file=sys.stderr, flush=True)
    mcp.run()


if __name__ == "__main__":
    main()
