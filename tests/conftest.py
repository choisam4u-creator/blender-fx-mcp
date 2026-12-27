# `pip install bpy` 로 받은 bpy 모듈은 Mantaflow(연기·불·물) 바인딩이 깨져 있다(`LevelsetGrid.setConst` 가 없어 프로세스가 중단된다).
# 5.2 이상 휠에서는 headless.py 가 src/blender_fx_mcp/bpy_wheel_fluid.py 로 되살려 유체 시험(`app_only`)까지 모두 돈다.
# 그 아래 휠은 되살려도 굽기 스크립트가 중간에 멈춰(5.0.1 실측: `flags_s2` 없음) 건너뛴다. BLENDER_FX_FORCE_ALL=1 이면 그래도 돌린다(원인 조사용).
# (리지드바디 접착 세그폴트는 bpy 결함이 아니라 레시피 쪽 원인이었다 — 활성 객체 없이 constraint_add 를 불러서. 2026-10-05 수정)
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from blender_fx_mcp.headless import find_blender, is_bpy_python


FLUID_WHEEL = (5, 2)  # 유체를 되살릴 수 있는 가장 낮은 bpy 휠


def wheel_version(python):
    """bpy 를 깐 파이썬의 블렌더 판 (큰, 작은). bpy 를 불러오면 느려서(1초쯤) 깔린 꾸러미 정보만 읽는다."""
    out = subprocess.run([python, "-c", "from importlib.metadata import version; print(version('bpy'))"],
                         capture_output=True, text=True, timeout=60).stdout.strip()
    return tuple(int(x) for x in out.split(".")[:2]) if out else (0, 0)


def pytest_collection_modifyitems(config, items):
    fluid = [item for item in items if "app_only" in item.keywords]
    blender = find_blender()
    if not fluid or not blender or not is_bpy_python(blender) or os.environ.get("BLENDER_FX_FORCE_ALL") == "1":
        return
    if wheel_version(blender) >= FLUID_WHEEL:
        return
    skip = pytest.mark.skip(reason="5.2 보다 낮은 bpy 휠에서는 유체가 깨져 건너뜀 — 블렌더 앱이나 bpy 5.2 이상에서 돈다")
    for item in fluid:
        item.add_marker(skip)


@pytest.fixture(autouse=True)
def _default_lang(monkeypatch, tmp_path):
    """셸의 BLENDER_FX_LANG(예: Mac 에서 en)이 시험으로 새지 않게 매 시험 기본값(한국어)에서 시작한다.
    언어가 필요한 시험은 monkeypatch.setenv 로 직접 정하고, 끝나면 monkeypatch 가 되돌린다.
    출력 폴더도 시험마다 임시 폴더로: 실패한 도구가 남기는 last_error.txt 등이 개발자의 ~/blender-fx-output 에 쌓이지 않게."""
    monkeypatch.delenv("BLENDER_FX_LANG", raising=False)
    monkeypatch.setenv("BLENDER_FX_OUT", str(tmp_path / "fx-out"))
    monkeypatch.setenv("BLENDER_FX_NO_UPDATE_CHECK", "1")  # doctor 가 시험 중에 PyPI 에 묻지 않게(새 판 시험은 직접 켠다)
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):  # 로캘로 언어를 고르므로(i18n) CI 러너의 en_US 로캘도 막는다
        monkeypatch.delenv(var, raising=False)


def make_fake_blender(folder, body: str, name: str = "blender") -> str:
    """가짜 블렌더 실행 파일을 만든다. 본문은 파이썬이라 Linux·macOS·Windows 에서 같게 돈다.

    받은 인자는 folder/argv.txt 에(한 줄에 하나), 마지막 인자가 파일이면 그 내용을 folder/script.py 에 남긴다.
    POSIX 는 `exec` 하는 /bin/sh 감싸개(시그널로 죽으면 음수 종료 코드가 그대로 보인다), Windows 는 `.cmd` 감싸개.
    """
    folder = Path(folder)
    prelude = (
        "import pathlib, sys\n"
        "sys.stdout.reconfigure(encoding='utf-8'); sys.stderr.reconfigure(encoding='utf-8')\n"
        f"_d = pathlib.Path({str(folder)!r})\n"
        "(_d / 'argv.txt').write_text('\\n'.join(sys.argv[1:]) + '\\n', encoding='utf-8')\n"
        "if sys.argv[1:] and pathlib.Path(sys.argv[-1]).is_file():\n"
        "    (_d / 'script.py').write_text(pathlib.Path(sys.argv[-1]).read_text(encoding='utf-8'), encoding='utf-8')\n"
    )
    script = folder / f"{name}_body.py"
    script.write_text(prelude + body + "\n", encoding="utf-8")
    if sys.platform == "win32":
        exe = folder / f"{name}.cmd"
        exe.write_text(f'@echo off\r\n"{sys.executable}" "{script}" %*\r\nexit /b %ERRORLEVEL%\r\n', encoding="utf-8")
    else:
        exe = folder / name
        exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    return str(exe)



@pytest.fixture
def fake_blender(tmp_path):
    """`fake_blender(본문, name=...)` → 가짜 블렌더 경로. 파일은 tmp_path 에 생긴다."""
    return lambda body, name="blender": make_fake_blender(tmp_path, body, name)


def read_png(path):
    """8비트 PNG 를 (너비, 높이, 채널 수, 바이트) 로 읽는다. 시험에 그림 라이브러리를 더하지 않으려고 표준 라이브러리만 쓴다."""
    import struct
    import zlib

    data = Path(path).read_bytes()
    pos, idat = 8, b""
    while pos < len(data):
        size, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + size]
        if kind == b"IHDR":
            w, h, depth, color = struct.unpack(">IIBB", body[:10])
        elif kind == b"IDAT":
            idat += body
        pos += 12 + size
    assert depth == 8, depth
    n = {0: 1, 2: 3, 4: 2, 6: 4}[color]
    raw, stride, out, prev = zlib.decompress(idat), w * n, bytearray(), bytearray(w * n)
    for y in range(h):
        mode, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a, b, c = (line[i - n] if i >= n else 0), prev[i], (prev[i - n] if i >= n else 0)
            p = a + b - c
            paeth = min((a, b, c), key=lambda v: abs(p - v))
            line[i] = (line[i] + (0, a, b, (a + b) // 2, paeth)[mode]) & 255
        out += line
        prev = line
    return w, h, n, bytes(out)


def changed_pixels(a, b, threshold=12):
    """두 PNG 에서 눈에 띄게(채널 하나라도 threshold 넘게) 다른 픽셀의 비율."""
    w, h, n, pa = read_png(a)
    assert (w, h, n) == read_png(b)[:3]
    pb = read_png(b)[3]
    return sum(any(abs(pa[i + k] - pb[i + k]) > threshold for k in range(min(n, 3))) for i in range(0, len(pa), n)) / (w * h)


def tool_text(out) -> str:
    """도구가 돌려준 값에서 사람이 읽는 문장만. 문장(str), [문장, 이미지...], 구조화 값을 함께 주는 CallToolResult 모두."""
    from mcp.types import CallToolResult

    if isinstance(out, CallToolResult):
        return out.content[0].text
    return out[0] if isinstance(out, list) else out


def fail_text(out) -> str:
    """실패한 도구 결과의 문장. 결과에 isError 가 붙었는지도 함께 본다(문장 머리만 "실패:" 이고 isError 가 없으면 시험 실패)."""
    from mcp.types import CallToolResult

    assert isinstance(out, CallToolResult) and out.is_error, f"isError 가 붙은 실패 결과가 아님: {out!r}"
    return out.content[0].text
