# FX 보조 기능 검증: 모델 가져오기·내보내기, 카메라, 흔들림, 조명, 타이밍, 불·연기, 파티클, 바람, 바다, 깃발, 캐시 정리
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
    assert sparks["count"] == 600 and sparks["frames"] == [3, 9]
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
