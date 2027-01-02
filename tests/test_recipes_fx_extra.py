# FX 보조 기능 검증: 모델 가져오기·내보내기, 카메라, 흔들림, 조명, 타이밍, 불·연기, 파티클, 바람, 바다, 깃발, 캐시 정리
import json
import os
import re
from pathlib import Path

import pytest

from blender_fx_mcp.headless import find_blender, run_steps

BLENDER = find_blender()
pytestmark = pytest.mark.skipif(BLENDER is None, reason="블렌더 실행 파일이 없어 건너뜀")


def _differ(a, b):
    return open(a, "rb").read() != open(b, "rb").read()


def test_scene_tools(tmp_path):
    glb = tmp_path / "model.glb"
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "junk.uni").write_bytes(b"x" * 2048)
    results = run_steps([
        ("demo_scene", {}),
        ("export_model", {"path": str(glb)}),
        ("import_model", {"path": str(glb), "name": "Imported", "size": 6.0}),
        ("camera", {"preset": "low"}),
        ("camera_shake", {"frame": 5, "strength": 0.5, "duration": 6}),
        ("set_look", {"preset": "sunset"}),
        ("render", {"out_dir": str(tmp_path), "frames": [1, 8], "quality": "preview"}),
        ("clear_caches", {"cache_dirs": [str(cache)]}),
        ("list_objects", {}),
    ], blender=BLENDER)
    for r in results:
        assert r["ok"], r
    export, imported, cam, shake, look, render, cleared, listing = results[1:]
    assert os.path.getsize(glb) > 1000 and export["objects"] >= 1
    assert imported["name"] == "Imported" and abs(max(imported["size_m"]) - 6.0) < 0.05, imported
    assert cam["preset"] == "low" and cam["lens"] == 28
    assert shake["duration"] == 6
    assert look["preset"] == "sunset"
    assert _differ(*render["paths"])  # 8프레임은 흔들리는 중이라 1프레임과 달라야 한다
    assert cleared["freed_mb"] >= 0.0 and not os.path.exists(cache / "junk.uni")
    assert any(o["name"] == "Imported" for o in listing["objects"])


@pytest.mark.app_only
def test_fire_wind_timing(tmp_path):
    results = run_steps([
        ("demo_scene", {}),
        ("wind", {"direction_deg": 90, "strength": 4.0, "turbulence": 1.0}),
        ("emit", {"kind": "fire", "target": "Building", "frames": 24, "resolution": 32, "cache_dir": str(tmp_path / "emit")}),
        ("set_timing", {"slow_from": 8, "slow_to": 16, "slow_factor": 0.25, "rebake": True}),
        ("render", {"out_dir": str(tmp_path), "frames": [2, 20], "quality": "smoke"}),
    ], blender=BLENDER)
    for r in results:
        assert r["ok"], r
    wind, fire, timing, render = results[1:]
    assert wind["objects"] == ["FX_Wind", "FX_Turbulence"]
    assert fire["cache_files"] > 0 and fire["target"] == "Building"
    assert timing["slow_motion"]["applied_to"], timing
    assert render["engine"] != "BLENDER_WORKBENCH"
    assert _differ(*render["paths"])


def test_particles_ocean_flag(tmp_path):
    results = run_steps([
        ("ocean", {"size": 30, "frames": 24}),
        ("particles", {"kind": "snow", "frames": 24, "area": 10.0}),
        ("particles", {"kind": "sparks", "at": [0.0, 0.0, 3.0], "start_frame": 3, "frames": 24}),
        ("cloth_flag", {"at": [8.0, 0.0, 0.0], "frames": 24}),
        ("render", {"out_dir": str(tmp_path), "frames": [1, 24], "quality": "preview"}),
    ], blender=BLENDER)
    for r in results:
        assert r["ok"], r
    ocean, snow, sparks, flag, render = results
    assert ocean["frames"] == 24
    assert snow["kind"] == "snow" and snow["count"] > 0
    assert sparks["count"] == 900 and sparks["frames"] == [3, 17]
    assert flag["pinned"] > 0 and flag["tip_moved_m"] > 0.05, flag
    assert _differ(*render["paths"])


def test_set_timing_errors_leave_the_scene_unchanged():
    """순서가 거꾸로이거나 슬로모션 대상이 없으면 길이·fps 를 바꾸기 전에 멈춘다(반쯤 바뀐 장면을 남기지 않음)."""
    results = run_steps([
        ("set_timing", {"frame_start": 1, "frame_end": 48, "fps": 24}),
        ("set_timing", {"frame_start": 90, "frame_end": 30, "fps": 60}),
        ("set_timing", {"frame_end": 120, "fps": 30, "slow_from": 40, "slow_to": 20}),
        ("set_timing", {"frame_end": 120, "fps": 30, "slow_from": 10, "slow_to": 20}),
        ("set_timing", {}),
    ], blender=BLENDER)
    first, reversed_frames, reversed_slow, no_sim, after = results
    assert first["ok"]
    assert not reversed_frames["ok"] and "frame_end(30)" in reversed_frames["error"]
    assert not reversed_slow["ok"] and "slow_to(20)" in reversed_slow["error"]
    assert not no_sim["ok"]
    assert after["frame_range"] == [1, 48] and after["fps"] == 24, after


def test_set_timing_reports_the_end_blender_moved():
    """한쪽만 준 값으로 블렌더가 다른 쪽을 따라 옮기면 결과 `moved` 에 옛 값·새 값을 남긴다(서버가 알림 문장으로)."""
    results = run_steps([
        ("set_timing", {"frame_start": 1, "frame_end": 48}),
        ("set_timing", {"frame_start": 100}),
        ("set_timing", {"frame_end": 20}),
        ("set_timing", {"frame_start": 5, "frame_end": 60}),
        ("set_timing", {"frame_start": 10}),
    ], blender=BLENDER)
    for r in results:
        assert r["ok"], r
    _, start_only, end_only, both, inside = results
    assert start_only["moved"] == {"frame_end": [48, 100]} and start_only["frame_range"] == [100, 100]
    assert end_only["moved"] == {"frame_start": [100, 20]} and end_only["frame_range"] == [20, 20]
    assert "moved" not in both and "moved" not in inside and inside["frame_range"] == [10, 60]


def test_set_timing_global_and_range_slow_together():
    """전체 슬로모션과 구간 슬로모션을 한 번에 주면 둘 다 걸리고, 굽기는 모든 시간 변경 뒤 한 번만 한다
    (전에는 global_slow 직후 한 번, 구간 키를 넣은 뒤 또 한 번 구웠고 첫 굽기는 버려졌다)."""
    src = (Path(__file__).resolve().parents[1] / "src/blender_fx_mcp/recipes/set_timing.py").read_text(encoding="utf-8")
    assert src.count("bake_pointcaches(") == 1 and len(re.findall(r"(?<!def )_rebake\(sc\)", src)) == 1
    results = run_steps([
        ("set_timing", {"frame_start": 1, "frame_end": 48}),
        ("set_timing", {"global_slow": 0.5, "slow_from": 10, "slow_to": 20, "slow_factor": 0.25}),
    ], blender=BLENDER, extra_code="import bpy\nbpy.ops.rigidbody.world_add()")
    for r in results:
        assert r["ok"], r
    timing = results[1]
    assert timing["global_slow"]["new_frame_end"] == 96 and timing["frame_map"] == [100, 200], timing
    assert timing["slow_motion"]["applied_to"] == ["rigidbody_world"] and "not_applied" not in timing["slow_motion"]
    assert timing["rebaked"] is True


# ---------- 눈으로 보고 고친 것들(2026-12-27, 블렌더 5.2.6 렌더). 숫자는 통과해도 그림이 틀렸던 결함이다 ----------

SMALL = {"quality": "preview", "width": 320, "height": 180}


@pytest.mark.parametrize("kind", ["snow", "rain", "ash"])
def test_weather_fills_the_view_from_the_first_frame(tmp_path, kind):
    """눈·비·재는 첫 프레임부터 화면에 내리고 있어야 한다. 전에는 1프레임부터 지붕 위에서 뿌려 48프레임 눈 장면에 눈이 한 송이도 없었다."""
    from conftest import changed_pixels

    r = run_steps([
        ("demo_scene", {}),
        ("particles", {"kind": kind, "frames": 48, "count": 1}),  # 외곽선 같은 미리보기 설정을 같게 한 거의 빈 장면
        ("render", dict(SMALL, out_dir=str(tmp_path / "before"), frames=[1])),
        ("particles", {"kind": kind, "frames": 48}),
        ("render", dict(SMALL, out_dir=str(tmp_path / "after"), frames=[1, 48])),
    ], blender=BLENDER)
    assert all(x["ok"] for x in r), r
    before = r[2]["paths"][0]
    for shot in r[4]["paths"]:
        assert changed_pixels(before, shot) > 0.002, (kind, shot)


def test_weather_with_a_start_frame_starts_there(tmp_path):
    """시작 프레임을 정하면 그 전에는 아무것도 내리지 않는다."""
    r = run_steps([("demo_scene", {}), ("particles", {"kind": "snow", "frames": 48, "start_frame": 20})], blender=BLENDER)
    assert r[1]["ok"] and r[1]["frames"] == [20, 48], r[1]


def test_flag_flies_out_from_the_pole():
    """깃발은 바람에 펼쳐져 펄럭여야 한다. 전에는 바람이 중력을 못 이겨 48프레임이면 깃대에 접혀 늘어졌다."""
    r = run_steps([("cloth_flag", {"at": [0.0, 0.0, 0.0], "frames": 72})], blender=BLENDER)[0]
    assert r["ok"], r
    assert r["reach"] > 0.9, r
    assert r["tip_moved_m"] > 0.1, r


def test_day_sky_is_not_washed_out(tmp_path):
    """하늘 텍스처 낮 장면이 하얗게 날아가면 안 된다(실제 밝기 단위를 그대로 써서 잔디가 거의 흰색이었다)."""
    from conftest import read_png

    r = run_steps([
        ("demo_scene", {"ground": "grass"}),
        ("set_look", {"preset": "day", "sky": "procedural"}),
        ("render", {"out_dir": str(tmp_path), "frames": [1], "quality": "smoke", "width": 160, "height": 90}),
    ], blender=BLENDER)
    assert all(x["ok"] for x in r), r
    w, h, n, px = read_png(r[2]["paths"][0])
    i = ((h - 5) * w + 10) * n  # 왼쪽 아래: 햇빛 받는 잔디
    red, green, blue = px[i:i + 3]
    assert green > red + 15 and green > blue + 15 and green < 190, (red, green, blue)


@pytest.mark.app_only
def test_shallow_water_is_clear_not_black(tmp_path):
    """바닥에 얇게 깔린 물은 맑아야 한다. 물 두께를 안 정해 주면 EEVEE 가 크게 어림해 밝은 바닥 위의 물이 새까맸다."""
    from conftest import read_png

    r = run_steps([
        ("demo_scene", {}),
        ("water", {"mode": "stream", "at": [-6, 0, 5], "size": 0.5, "direction_deg": 90, "pitch_deg": -10, "speed": 9,
                   "duration": 22, "frames": 32, "resolution": 48, "cache_dir": str(tmp_path / "cache")}),
        ("render", {"out_dir": str(tmp_path), "frames": [1, 32], "quality": "smoke", "width": 320, "height": 180}),
    ], blender=BLENDER)
    assert all(x["ok"] for x in r), r

    def dark(path):
        w, h, n, px = read_png(path)
        return sum(max(px[i:i + 3]) < 80 for i in range(0, w * h * n, n)) / (w * h)
    dry, wet = (dark(p) for p in r[2]["paths"])
    assert wet < dry + 0.001, (dry, wet)


@pytest.mark.app_only
@pytest.mark.parametrize("size", [2.0, 4.0])
def test_fire_covers_a_wall_without_windows(tmp_path, size):
    """창 없는 벽도 정면에서 불길이 보여야 한다. 불이 나는 띠가 격자 한 칸보다 얇고 렌더가 깊이를 성기게 나눠,
    테두리만 빛나고 정면은 비어 있었다(이 시험의 비율이 0)."""
    from conftest import read_png

    r = run_steps([
        ("demo_scene", {"floors": 1, "width": size, "depth": size, "floor_height": size}),
        ("set_look", {"preset": "night", "sky": "flat"}),
        ("emit", {"kind": "fire", "target": "Building", "frames": 24, "resolution": 48, "cache_dir": str(tmp_path / "cache")}),
        ("camera", {"preset": "front", "target": "Building"}),
        ("render", {"out_dir": str(tmp_path), "frames": [24], "quality": "smoke", "width": 320, "height": 180}),
    ], blender=BLENDER)
    assert all(x["ok"] for x in r), r
    w, h, n, px = read_png(r[4]["paths"][0])
    wall = [(y * w + x) * n for y in range(h // 5, h * 4 // 5) for x in range(w * 7 // 20, w * 13 // 20)]  # 벽 안쪽
    burning = sum(px[i] - px[i + 2] > 40 for i in wall) / len(wall)
    assert 0.25 < burning < 0.95, burning  # 다 덮으면 창 있는 건물의 창이 안 보인다


@pytest.mark.app_only
def test_wall_fire_burns_evenly_to_the_end(tmp_path):
    """불의 양이 끝까지 고르다. 불 무늬의 움직임이 양 끝에서 느려져 뒤로 갈수록 불이 3분의 1 넘게 줄던 적이 있다."""
    import subprocess

    from blender_fx_mcp.headless import CLEAN_SCENE, blender_command, is_bpy_python, with_wheel_fluids
    from blender_fx_mcp.server import build_code, parse_results

    code = CLEAN_SCENE + build_code("demo_scene", {}) + "\n" + build_code("emit", {
        "kind": "fire", "target": "Building", "frames": 72, "resolution": 40, "cache_dir": str(tmp_path / "cache")}) + """
import bpy as _bpy, json as _json
_domain = next(o for o in _bpy.data.objects if o.get("fx_role") == "emit_domain")
_cells = []
for _f in range(6, 73, 6):
    _bpy.context.scene.frame_set(_f)
    _gas = _domain.evaluated_get(_bpy.context.evaluated_depsgraph_get()).modifiers["Fluid"].domain_settings
    _cells.append(sum(v > 0.25 for v in _gas.flame_grid))
print("\\nFX_RESULT " + _json.dumps(dict(cells=_cells)), flush=True)
"""
    script = tmp_path / "steady.py"
    script.write_text(with_wheel_fluids(code) if is_bpy_python(BLENDER) else code, encoding="utf-8")
    proc = subprocess.run(blender_command(BLENDER, str(script)), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=600)
    results = parse_results(proc.stdout)
    assert len(results) == 3, (proc.returncode, proc.stdout[-800:], proc.stderr[-800:])
    cells = results[2]["cells"]
    assert cells[-1] > 0.8 * max(cells), cells


def test_auto_camera_and_relative_cache_helpers(tmp_path):
    """렌즈만 바꿔도 손댄 구도로 본다(폭발이 다시 잡아 덮어썼다). 상대 경로 캐시는 임시 폴더가 아니라 원래 작업 폴더 기준이다."""
    import subprocess

    from blender_fx_mcp.headless import blender_command
    from blender_fx_mcp.server import RECIPES

    script = tmp_path / "check.py"
    script.write_text("PARAMS = {'cache_dir': 'cache'}\n" + (RECIPES / "_common.py").read_text(encoding="utf-8") + """
import json
bpy.ops.object.camera_add()
cam = bpy.context.active_object
frame_camera(cam, Vector((-1, -1, 0)), Vector((1, 1, 2)))
auto = camera_is_auto(cam)
cam.data.lens = 85
out = [auto, camera_is_auto(cam), in_temp_dir(lambda: [PARAMS["cache_dir"], os.getcwd()])(), os.getcwd()]
print("\\nCHECK " + json.dumps(out), flush=True)
""", encoding="utf-8")
    r = subprocess.run(blender_command(BLENDER, str(script)), cwd=tmp_path, capture_output=True, text=True, timeout=120)
    line = next((x for x in r.stdout.splitlines() if x.startswith("CHECK ")), None)
    assert line, r.stdout[-800:] + r.stderr[-800:]
    auto, after_lens, (cache, during), after = json.loads(line[6:])
    assert auto and not after_lens
    assert os.path.samefile(os.path.dirname(cache), tmp_path) and os.path.basename(cache) == "cache"
    assert not os.path.samefile(during, tmp_path) and os.path.samefile(after, tmp_path)
