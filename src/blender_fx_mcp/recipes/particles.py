# SPDX-License-Identifier: MIT
# 파티클 프리셋: 비 / 눈 / 불꽃 / 재. 같은 종류를 다시 부르면 이전 것을 바꾼다.
# PARAMS: kind(rain|snow|sparks|ash), at, target, area(m), count, frames, start_frame, height(m)

KINDS = ("rain", "snow", "sparks", "ash")


def cleanup_kind(kind):
    for o in list(bpy.data.objects):
        if o.get(FX_TAG) == "particles" and o.get("fx_kind") == kind:
            remove_object(o)
    ps = bpy.data.particles.get(f"FX_Particles_{kind}")
    if ps is not None and ps.users == 0:
        bpy.data.particles.remove(ps)


def make_bit(kind):
    bm = bmesh.new()
    if kind == "rain":
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=6, radius1=0.008, radius2=0.008, depth=0.3)
        mat = simple_material("FX_RainDrop", (0.75, 0.85, 0.95), roughness=0.1, alpha=0.6)
    elif kind == "snow":
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.04)
        mat = simple_material("FX_SnowFlake", (0.95, 0.96, 1.0), roughness=0.9)
    elif kind == "sparks":
        # 앞이 굵고 뒤로 가늘어지는 줄기. 빠른 불꽃은 눈에도 카메라에도 점이 아니라 선으로 남는다
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=6, radius1=0.004, radius2=0.018, depth=0.32,
                              matrix=Matrix.Rotation(math.pi / 2, 4, "Y"))  # 파티클은 물체의 X 축을 날아가는 쪽으로 돌린다
        mat = simple_material("FX_Spark", (1.0, 0.55, 0.15), roughness=0.5, emission=(1.0, 0.38, 0.07), emission_strength=40.0)
    else:
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.045)
        mat = simple_material("FX_Ash", (0.16, 0.15, 0.14), roughness=1.0)
    o = new_mesh_object(f"FX_ParticleBit_{kind}", bm, Matrix.Translation((0.0, 0.0, -500.0)), tag="particles")
    bm.free()
    o["fx_kind"] = kind
    o.data.materials.append(mat)
    return o


def main():
    p = PARAMS
    kind = p.get("kind", "snow")
    if kind not in KINDS:
        raise FxError(L(f"kind 는 {list(KINDS)} 중 하나여야 합니다. 받은 값: {kind}",
                        f"kind must be one of {list(KINDS)}, got: {kind}"))
    frames = max(12, int(p.get("frames") or min(scene().frame_end, 96)))
    start = max(1, int(p.get("start_frame") or 1))
    sc = scene()
    a = p.get("at")
    at = point(a, "at") if a else None  # 숫자 셋이 아니면 지난 파티클을 지우기 전에 멈춘다
    lo, hi = fx_bbox(p.get("target") or None)  # 없는 대상도 지우기·장면 길이 바꾸기 전에 멈춘다
    cleanup_kind(kind)
    set_frame_end(frames)

    size = hi - lo
    center = at if at is not None else Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    # 높은 건물이면 폭만으로는 화면 가운데에만 내린다. 키도 함께 본다
    area = float(p.get("area") or max(size.x, size.y, size.z, 4.0) * 3.0)
    height = float(p.get("height") or (hi.z - lo.z) + 6.0)
    ground_z = lo.z

    bit = make_bit(kind)
    ps = bpy.data.particles.new(f"FX_Particles_{kind}")
    ps.type = "EMITTER"
    ps.render_type = "OBJECT"
    ps.instance_object = bit
    ps.particle_size = 1.0
    ps.emit_from = "FACE"
    ps.distribution = "RAND"
    ps.use_emit_random = True
    ps.physics_type = "NEWTON"

    bm = bmesh.new()
    if kind == "sparks":
        count = int(p.get("count") or 900)
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.15)
        emitter = new_mesh_object("FX_ParticleEmitter_sparks", bm, Matrix.Translation(center if a else Vector((center.x, center.y, ground_z + size.z * 0.4))), tag="particles")
        ps.count = count
        ps.frame_start = start
        ps.frame_end = start + 14
        ps.lifetime = 40
        ps.lifetime_random = 0.7
        ps.normal_factor = 7.0
        ps.factor_random = 4.0
        ps.effector_weights.gravity = 1.0
        ps.size_random = 0.7
        # 줄기가 날아가는 쪽을 보게 한다. 셋이 다 켜져야 한다(하나라도 빠지면 줄기가 모두 가로로 눕는다)
        ps.use_rotations = True
        ps.rotation_mode = "VEL"
        ps.use_dynamic_rotation = True
        ps.use_rotation_instance = True
    else:
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=area / 2)
        top = ground_z + height
        emitter = new_mesh_object(f"FX_ParticleEmitter_{kind}", bm, Matrix.Translation((center.x, center.y, top)), tag="particles")
        ps.frame_start = start
        ps.frame_end = frames
        if kind == "rain":
            ps.count = int(p.get("count") or int(area * area * 25))
            ps.lifetime = max(12, int(height / 12.0 * sc.render.fps) + 4)
            ps.object_align_factor = (0.0, 0.0, -12.0)
            ps.normal_factor = 0.0
            ps.effector_weights.gravity = 0.3
        elif kind == "snow":
            ps.count = int(p.get("count") or int(area * area * 12))
            ps.lifetime = max(24, int(height / 0.8 * sc.render.fps) + 12)
            ps.object_align_factor = (0.0, 0.0, -0.8)
            ps.normal_factor = 0.0
            ps.factor_random = 0.3
            ps.brownian_factor = 0.4
            ps.drag_factor = 0.2
            ps.effector_weights.gravity = 0.02
            ps.size_random = 0.6
        else:  # ash: 천천히 떠다니며 가라앉는다
            ps.count = int(p.get("count") or int(area * area * 6))
            ps.lifetime = max(24, int(height / 0.5 * sc.render.fps) + 12)
            ps.object_align_factor = (0.0, 0.0, -0.5)
            ps.normal_factor = 0.0
            ps.factor_random = 0.5
            ps.brownian_factor = 0.6
            ps.drag_factor = 0.3
            ps.effector_weights.gravity = 0.01
            ps.size_random = 0.7
        if p.get("lifetime") is not None:
            ps.lifetime = float(p["lifetime"])
        if not p.get("start_frame"):
            # 시작 프레임을 따로 정하지 않았으면 첫 프레임에 이미 온통 내리고 있어야 한다.
            # 눈은 15m 를 내려오는 데 19초가 걸려, 1프레임부터 뿌리면 짧은 장면에서는 한 송이도 안 보였다
            pre = int(ps.lifetime)
            ps.frame_start = start - pre
            ps.count = int(ps.count * (pre + frames) / float(max(pre, 1))) if not p.get("count") else ps.count
    bm.free()
    ps.count = min(ps.count, int(p.get("count") or 20000))  # 넓은 장면에서 수십만 개가 되는 걸 막는다
    # 사용자가 준 값으로 덮어쓴다 (안 주면 프리셋 그대로)
    for key, attr in (("size", "particle_size"), ("size_random", "size_random"), ("drag", "drag_factor"),
                      ("brownian", "brownian_factor"), ("lifetime", "lifetime"), ("speed", "normal_factor"),
                      ("randomness", "factor_random")):
        if p.get(key) is not None:
            try:
                setattr(ps, attr, type(getattr(ps, attr))(p[key]))
            except Exception:
                pass
    if p.get("gravity") is not None:
        ps.effector_weights.gravity = float(p["gravity"])
    emitter["fx_kind"] = kind
    emitter.show_instancer_for_render = False
    emitter.show_instancer_for_viewport = False
    mod = emitter.modifiers.new("FX_Particles", "PARTICLE_SYSTEM")
    mod.particle_system.settings = ps
    mod.particle_system.point_cache.frame_start = int(min(ps.frame_start, 1))
    for orphan in list(bpy.data.particles):
        if orphan.users == 0:
            bpy.data.particles.remove(orphan)

    # 바닥에 닿으면 사라지게 (바다가 바닥이면 바닥 평면이 없다)
    ground = ensure_ground(ground_z)
    if ground is not None and ground.modifiers.get("FX_Collision") is None:
        ground.modifiers.new("FX_Collision", "COLLISION")
        ground.collision.use_particle_kill = True
    ensure_camera(lo, hi)
    ensure_light()
    method = bake_pointcaches(sc.frame_end)
    sc.frame_set(1)
    return dict(kind=kind, count=ps.count, frames=[int(ps.frame_start), int(ps.frame_end)], lifetime=ps.lifetime,
                area_m=round(area, 1), bake=method, size=round(ps.particle_size, 3),
                gravity=round(ps.effector_weights.gravity, 3), drag=round(ps.drag_factor, 3))


run_guarded(main)
