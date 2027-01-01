# 그림으로 보고 찾은 어색함이 다시 생기지 않게 숫자로 본다: 폭발 연기, 지평선, 먼지, 물이 퍼질 자리, 불꽃 방향, 깃발, 바다 가장자리
import subprocess

import pytest

from blender_fx_mcp.headless import CLEAN_SCENE, blender_command, find_blender, is_bpy_python, with_wheel_fluids
from blender_fx_mcp.server import build_code, parse_results

BLENDER = find_blender()
pytestmark = pytest.mark.skipif(BLENDER is None, reason="블렌더 실행 파일이 없어 건너뜀")

PROBE = '''
import bpy as _bpy, json as _json
_sc = _bpy.context.scene
def _role(name):
    return next(o for o in _bpy.data.objects if o.get("fx_role") == name)
def _ev(o):
    return o.evaluated_get(_bpy.context.evaluated_depsgraph_get())
def _say(**data):
    print("\\nFX_RESULT " + _json.dumps(data), flush=True)
'''


def probe(tmp_path, steps, code, timeout=600):
    """레시피들을 돌린 그 장면에서 code 를 실행해 _say 로 적은 값을 받는다."""
    text = CLEAN_SCENE + "\n".join(build_code(r, p) for r, p in steps) + "\n" + PROBE + code
    script = tmp_path / "probe.py"
    script.write_text(with_wheel_fluids(text) if is_bpy_python(BLENDER) else text, encoding="utf-8")
    proc = subprocess.run(blender_command(BLENDER, str(script)), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)
    results = parse_results(proc.stdout)
    assert len(results) == len(steps) + 1, (proc.returncode, proc.stdout[-800:], proc.stderr[-800:])
    for r in results[:-1]:
        assert r["ok"], r
    return results


@pytest.mark.app_only
def test_blast_does_not_blow_its_own_smoke_into_the_walls(tmp_path):
    """조각을 날리는 힘이 연기까지 밀어, 터지고 0.3초 만에 연기가 도메인을 꽉 채우고 네모난 검은 벽으로 보였다."""
    got = probe(tmp_path, [
        ("demo_scene", {"floors": 2}),
        ("destroy", {"target": "Building", "pieces": 12, "frames": 24, "impact": "none", "hold_until": 5, "dust": "none"}),
        ("explode", {"target": "Building", "frames": 24, "burst_frame": 6, "resolution": 32, "cache_dir": str(tmp_path / "c")}),
    ], '''
_sc.frame_set(18)
_d = _ev(_role("smoke_domain")).modifiers["Fluid"].domain_settings
_g = list(_d.density_grid); _n = [round(r * (len(_g) / (_d.domain_resolution[0] * _d.domain_resolution[1] * _d.domain_resolution[2])) ** (1 / 3)) for r in _d.domain_resolution]
_w = [(i % _n[0]) for i, v in enumerate(_g) if v > 0.02]
_say(width=(max(_w) - min(_w) + 1) / _n[0], cells=len(_w), full=len(_g))
''')[-1]
    assert got["cells"] > 50, got  # 연기는 있다
    assert got["width"] < 0.75, got  # 고치기 전 0.98: 양쪽 벽에 닿았다


@pytest.mark.app_only
@pytest.mark.parametrize("height", [1, 8, 20])
def test_blast_in_the_air_has_room(tmp_path, height):
    """공중 폭발. 연기 공간이 늘 땅에서 시작하면 높은 곳에서 터진 불덩이는 그 위에 있어 아무것도 안 보인다."""
    got = probe(tmp_path, [
        ("explode", {"at": [0, 0, height], "frames": 20, "burst_frame": 4, "resolution": 32, "cache_dir": str(tmp_path / "c")}),
    ], '''
_sc.frame_set(16)
_o = _ev(_role("smoke_domain")); _d = _o.modifiers["Fluid"].domain_settings
_g = list(_d.density_grid); _n = [round(r * (len(_g) / (_d.domain_resolution[0] * _d.domain_resolution[1] * _d.domain_resolution[2])) ** (1 / 3)) for r in _d.domain_resolution]
_z = [i // (_n[0] * _n[1]) for i, v in enumerate(_g) if v > 0.02]
_low = min((_o.matrix_world @ v.co).z for v in _o.data.vertices)
_say(cells=len(_z), bottom=min(_z, default=0) / _n[2], top=(max(_z, default=0) + 1) / _n[2], low=_low)
''')[-1]
    assert got["cells"] > 50 and got["top"] < 0.9, got
    assert got["low"] >= -0.01, got  # 땅 밑으로는 내려가지 않는다
    assert height < 4 or got["bottom"] > 0.05, got  # 공중에서는 아래로도 퍼질 자리가 있다


def test_ground_reaches_the_horizon_and_stays_out_of_the_way(tmp_path):
    """바닥판 모서리가 산처럼 솟은 지평선으로 보였다. 테두리는 바닥판 재질을 따르고 목록·내보내기·구도에는 안 낀다."""
    got = probe(tmp_path, [("demo_scene", {"ground": "asphalt"}), ("set_ground", {"material": "sand"}), ("list_objects", {})], '''
_far, _near = _role("ground_far"), _role("ground")
_say(size=_far.dimensions.x, far=[m.name for m in _far.data.materials], near=[m.name for m in _near.data.materials],
     body=_far.rigid_body is not None, clip=_sc.camera.data.clip_end, count=sum(o.get("fx_role") == "ground_far" for o in _bpy.data.objects))
''')
    listing, far = got[-2], got[-1]
    assert far["size"] >= 16000 and far["clip"] > far["size"] / 2, far
    assert far["far"] == far["near"] == ["FX_Ground_sand"] and far["count"] == 1, far
    assert not far["body"], far  # 물리는 바닥판만
    assert not any(o["name"] == "FX_GroundFar" for o in listing["objects"]), listing


def test_dust_is_a_haze_not_marbles(tmp_path):
    """먼지가 불투명한 회색 구슬이었다. 가장자리로 갈수록 사라지는 옅은 뭉치여야 한다."""
    got = probe(tmp_path, [
        ("demo_scene", {}), ("destroy", {"target": "Building", "pieces": 8, "frames": 14, "dust": "low"}),
        ("reset", {}), ("destroy", {"target": "Building", "pieces": 8, "frames": 14, "dust": "low"})], '''
_o = _role("dust"); _m = _o.data.materials[0]
_b = next(n for n in _m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
_ball = _role("impactor")
_say(alpha_linked=_b.inputs["Alpha"].is_linked, method=getattr(_m, "surface_render_method", "BLENDED"), shadow=_o.visible_shadow,
     preview=_m.diffuse_color[3], ball=[m.name for m in _ball.data.materials], smooth=all(f.use_smooth for f in _ball.data.polygons),
     noises=sum(n.type == "TEX_NOISE" for n in _m.node_tree.nodes))
''')[-1]
    assert got["alpha_linked"] and got["method"] == "BLENDED" and not got["shadow"], got
    assert got["noises"] == 1, got  # 지우고 다시 부숴도 재질에 노드가 쌓이지 않는다
    assert got["preview"] < 0.05, got  # 미리보기에서 조각을 가리지 않는다
    assert got["ball"] == ["FX_Steel"] and got["smooth"], got


@pytest.mark.app_only
def test_water_has_room_to_reach_the_ground(tmp_path):
    """높은 건물에 쏟은 물이 좁은 도메인 벽에서 사라져 땅에 한 방울도 안 닿았다. 가로는 가장 긴 변까지 공짜로 늘릴 수 있다."""
    water, got = probe(tmp_path, [
        ("demo_scene", {}),
        ("water", {"mode": "drop", "frames": 48, "resolution": 32, "size": 1.5, "cache_dir": str(tmp_path / "c")})], '''
_sc.frame_set(48)
_o = _ev(_role("liquid_domain")); _z = [(_o.matrix_world @ v.co).z for v in _o.data.vertices]
_say(low=min(_z), wet=sum(z < 2.0 for z in _z))
''')[-2:]
    size = water["domain_size_m"]
    assert min(size[:2]) > 0.99 * max(size), size
    assert got["low"] < 1.0 and got["wet"] > 20, got


def test_sparks_point_where_they_fly(tmp_path):
    """불꽃은 줄기다. 줄기가 날아가는 쪽과 어긋나면 모두 가로로 누운 막대로 보인다."""
    got = probe(tmp_path, [("particles", {"kind": "sparks", "at": [0, 0, 2], "count": 80, "frames": 24})], '''
for _f in range(1, 11):
    _sc.frame_set(_f)
_dg = _bpy.context.evaluated_depsgraph_get()
_em = next(o for o in _bpy.data.objects if o.name.startswith("FX_ParticleEmitter_sparks"))
_bits = [i.matrix_world.copy() for i in _dg.object_instances if i.is_instance and i.instance_object.name.startswith("FX_ParticleBit")]
_dots = []
for _p in _em.evaluated_get(_dg).particle_systems[0].particles:
    if _p.alive_state == "ALIVE" and _p.velocity.length > 1:
        _m = min(_bits, key=lambda m: (m.translation - _p.location).length)
        _dots.append(_m.to_3x3().col[0].normalized().dot(_p.velocity.normalized()))
_say(n=len(_dots), worst=min(_dots))
''')[-1]
    assert got["n"] > 20 and got["worst"] > 0.95, got


@pytest.mark.parametrize("width,height", [(1.2, 0.8), (3.0, 2.0), (8.0, 5.0)])
def test_flag_keeps_waving(tmp_path, width, height):
    """한 방향 바람에 깃발이 세모로 말려 굳어 매 프레임 같은 모양이었다. 크기가 달라도 펴진 채 계속 움직여야 한다."""
    got = probe(tmp_path, [("cloth_flag", {"width": width, "height": height, "frames": 60})], '''
_flag = _role("flag"); _shots = {}
for _f in range(1, 61):
    _sc.frame_set(_f)
    if _f in (30, 38, 50, 58):
        _shots[_f] = [v.co.copy() for v in _ev(_flag).data.vertices]
def _moved(a, b):
    return sum((p - q).length for p, q in zip(_shots[a], _shots[b])) / len(_shots[a])
_say(early=_moved(30, 38), late=_moved(50, 58), reach=max(v.x for v in _shots[58]),
     spread=max(v.z for v in _shots[58]) - min(v.z for v in _shots[58]))
''')[-1]
    assert min(got["early"], got["late"]) > 0.015 * width, got
    assert got["reach"] > 0.75 * width and got["spread"] > 0.6 * height, got


def test_far_sea_meets_the_wave_troughs(tmp_path):
    """물결 골이 먼바다 수면보다 낮아, 그 틈으로 바다 아래 하늘이 갈색 땅처럼 비쳤다."""
    got = probe(tmp_path, [("ocean", {"size": 40, "wave_scale": 2.0, "frames": 12})], '''
_far = _bpy.data.objects["FX_OceanFar"]; _sea = _ev(_bpy.data.objects["FX_Ocean"])
_z = [(_far.matrix_world @ v.co).z for v in _far.data.vertices]
_say(inner=min(_z), rim=max(_z), trough=min((_sea.matrix_world @ v.co).z for v in _sea.data.vertices))
''')[-1]
    assert got["inner"] < got["trough"] * 0.9 and got["rim"] > -0.2, got
