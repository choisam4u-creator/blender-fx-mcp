# 블렌더 응답을 푸는 곳이 잘리거나 깨진 글에도 BlenderError(해결법이 붙는 오류) 말고는 예외를 내지 않는지.
# fuzz/fuzz_parsers.py(Atheris)가 찾은 입력과, 그 퍼저가 CI 에 붙어 있는지를 본다.
import json
import re
import subprocess
from pathlib import Path

import pytest

from blender_fx_mcp import bridge, headless, server
from blender_fx_mcp.bridge import BlenderError

ROOT = Path(__file__).resolve().parents[1]
GOOD = 'FX_RESULT {"ok": true, "step": 1}'


@pytest.mark.parametrize("broken", [
    "FX_RESULT ",                        # 퍼저가 처음 찾은 입력: 접두어 뒤가 비었음
    'FX_RESULT {"ok": true, "step": 2',  # 찍다가 끊긴 줄
    "FX_RESULT 5",                       # 객체가 아님
    'FX_RESULT ["ok"]',
    "FX_RESULT " + "[" * 100_000,        # 아주 깊은 괄호
])
def test_broken_result_line_is_not_a_result(broken):
    assert server.parse_results(f"{GOOD}\n{broken}\n") == [{"ok": True, "step": 1}]
    assert server.parse_result(f"{GOOD}\n{broken}") == {"ok": True, "step": 1}


def test_only_a_cut_off_line_says_it_was_cut_off(monkeypatch):
    monkeypatch.setenv("BLENDER_FX_LANG", "en")
    with pytest.raises(BlenderError, match="stopped while writing its FX_RESULT line") as e:
        server.parse_result('log\nFX_RESULT {"ok": tr')
    assert 'FX_RESULT {"ok": tr' in str(e.value)  # 출력 끝부분도 붙는다
    monkeypatch.setenv("BLENDER_FX_LANG", "ko")
    with pytest.raises(BlenderError, match="찍다가 멈췄습니다"):
        server.parse_result("FX_RESULT {")
    with pytest.raises(BlenderError, match="돌려주지 않았습니다"):  # 결과 줄이 아예 없을 때는 예전 문장
        server.parse_result("nothing")


def test_run_steps_names_the_step_whose_line_was_cut(monkeypatch):
    """headless 블렌더가 2번째 결과를 찍다 죽으면 날 JSON 오류가 아니라 '2번째 단계에서 멈춤' 이 나간다."""
    out = GOOD + '\nFX_RESULT {"ok": true, "ste'
    done = subprocess.CompletedProcess([], -9, stdout=out, stderr="")
    monkeypatch.setattr(headless.subprocess, "run", lambda *a, **k: done)
    with pytest.raises(RuntimeError, match=r"결과 1개 \(기대 2개, 2번째 단계 'render' 에서 멈춤\)"):
        headless.run_steps([("list_objects", {}), ("render", {})], blender="/usr/bin/true")


@pytest.mark.parametrize("data", [b"", b"{", b'{"status": "succ', b"\xff\xfe", "{\"a\": \"é".encode()[:-1]])
def test_bridge_decode_incomplete_is_none(data):
    assert bridge._decode(data) is None


def test_bridge_decode_non_object_is_blender_error():
    with pytest.raises(BlenderError):
        bridge._decode(b"[1, 2]")


def test_fuzz_harness_and_workflow_are_wired():
    harness = (ROOT / "fuzz" / "fuzz_parsers.py").read_text(encoding="utf-8")
    assert "import atheris" in harness  # OpenSSF Scorecard Fuzzing 이 이 줄로 파이썬 퍼저를 알아본다
    assert "server.parse_results" in harness and "bridge._decode" in harness
    wf = (ROOT / ".github" / "workflows" / "fuzz.yml").read_text(encoding="utf-8")
    run = re.findall(r"^      - run: (uvx .*fuzz_parsers\.py.*)$", wf, re.M)
    assert len(run) == 1 and "-max_total_time=" in run[0] and "atheris==" in run[0]
    assert "schedule:" in wf and "pull_request:" in wf
    for seed in (ROOT / "fuzz" / "corpus").iterdir():  # 시드는 실제 응답 꼴: 파서가 결과로 읽는다
        text = seed.read_text(encoding="utf-8")
        assert server.parse_results(text) or isinstance(json.loads(text), dict), seed.name


def test_result_line_survives_a_half_written_progress_line(capfd):
    """유체 굽기의 진행 줄은 C 버퍼라 줄 중간에서 끊긴 채 나올 수 있다. 결과 줄이 그 뒤에 붙으면 안 된다."""
    common = (ROOT / "src/blender_fx_mcp/recipes/_common.py").read_text(encoding="utf-8")
    body = common[common.index("def emit_result("):common.index("def run_guarded(")]
    scope = {"json": json}
    exec(body, scope)
    print("bake: fra", end="", flush=True)
    scope["emit_result"](ok=True, step=3)
    assert server.parse_results(capfd.readouterr().out) == [{"ok": True, "step": 3}]
