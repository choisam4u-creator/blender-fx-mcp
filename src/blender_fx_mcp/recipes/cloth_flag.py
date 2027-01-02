# SPDX-License-Identifier: MIT
# 깃발(천 시뮬레이션): 깃대에 한쪽을 고정한 천이 바람에 펄럭인다. PARAMS: at, width, height, pole_height, wind_strength, frames


PRE_ROLL = 30  # 1프레임 앞에서 미리 계산하는 프레임 수


def add_flutter(center, width, strength, frames):
    """깃발 둘레의 소용돌이 바람. 한 방향 바람만 불면 천은 금세 팽팽하게 굳어 매 프레임 같은 모양이 된다.
    소용돌이 무늬는 힘장 자리에 붙어 있어서, 힘장을 깃발 둘레로 돌려야 물결이 천을 타고 흐른다. 깃발 가까이에만 미친다."""
    e = make_force_field("FX_Flutter", "flutter", "TURBULENCE", center)
    e.field.strength = strength
    e.field.size = width * 0.5
    e.field.flow = 0.0
    orbit = width * 1.5
    e.field.use_max_distance = True
    e.field.distance_max = orbit + width * 1.5
    fps = scene().render.fps
    for f in range(1 - PRE_ROLL, frames + 7, 6):
        turn = f / fps * 4.0 / orbit  # 초속 4m
        e.location = center + Vector((math.cos(turn), 0.0, math.sin(turn))) * orbit
        e.keyframe_insert("location", frame=f)
    return e


def main():
    p = PARAMS
    # 인자를 모두 읽은 뒤에 옛 깃발을 지운다(잘못된 값이면 옛 깃발이 그대로 남게)
    at = point(p.get("at") or [0.0, 0.0, 0.0], "at")
    width = float(p.get("width", 3.0))
    height = float(p.get("height", 2.0))
    pole_h = float(p.get("pole_height") or height * 2.5)
    wind_strength = float(p.get("wind_strength", 6.0))
    frames = max(12, int(p.get("frames") or min(scene().frame_end, 96)))
    for o in list(bpy.data.objects):
        if o.get(FX_TAG) in ("flag", "pole", "flutter"):
            remove_object(o)
    sc = scene()
    set_frame_end(frames)

    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12, radius1=0.05, radius2=0.04, depth=pole_h)
    pole = new_mesh_object("FX_FlagPole", bm, Matrix.Translation((at.x, at.y, at.z + pole_h / 2)), tag="pole")
    bm.free()
    pole.data.materials.append(simple_material("FX_Pole", (0.6, 0.6, 0.62), roughness=0.4))

    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=36, y_segments=24, size=0.5)
    top = at.z + pole_h - 0.05
    for v in bm.verts:
        along = v.co.x + 0.5
        # 완전히 평평하면 바람이 결을 못 만들고 뻣뻣하게 버틴다. 끝으로 갈수록 살짝 물결지게 시작한다
        ripple = 0.03 * width * along * math.sin(along * 7.0 + v.co.y * 2.0)
        v.co = Vector((0.06 + along * width, ripple, top - (0.5 - v.co.y) * height))
    flag = new_mesh_object("FX_Flag", bm, Matrix.Translation((at.x, at.y, 0.0)), tag="flag")
    bm.free()
    flag.data.polygons.foreach_set("use_smooth", [True] * len(flag.data.polygons))
    flag.data.materials.append(simple_material("FX_FlagCloth", (0.85, 0.15, 0.12), roughness=0.8))

    # 깃대 쪽 세로줄을 고정
    xs = [v.co.x for v in flag.data.vertices]
    min_x = min(xs)
    pinned = [v.index for v in flag.data.vertices if abs(v.co.x - min_x) < 1e-4]
    vg = flag.vertex_groups.new(name="FX_Pin")
    vg.add(pinned, 1.0, "REPLACE")

    mod = flag.modifiers.new("FX_Cloth", "CLOTH")
    s = mod.settings
    s.vertex_group_mass = "FX_Pin"
    s.quality = 8
    s.mass = 0.3 * max(0.05, min(1.0, width * height / 6.0))  # 정점 하나의 무게. 작은 깃발은 바람 받는 넓이도 작아 그만큼 가벼워야 난다
    s.tension_stiffness = 15.0
    s.compression_stiffness = 15.0
    s.shear_stiffness = 5.0
    s.bending_stiffness = 0.1
    s.air_damping = 1.0
    # 천은 힘장에 아주 둔하다. 그대로 두면 바람 6 으로도 중력을 못 이겨 깃발이 깃대에 늘어져 접힌다.
    # 힘장이 아니라 천 쪽 감도를 올려서, 바람 도구(wind)로 만든 바람에도 똑같이 펄럭이고 파티클·연기는 영향을 안 받게 한다
    s.effector_weights.wind = 160.0
    s.effector_weights.turbulence = 200.0
    s.effector_weights.gravity = 0.3  # 제 무게를 다 받으면 바람이 불어도 윗귀가 처지며 세모로 말린다
    # 1프레임부터 이미 펄럭이고 있게 조금 앞에서 계산을 시작한다
    mod.point_cache.frame_start = 1 - PRE_ROLL
    mod.point_cache.frame_end = frames

    if not any(o.get(FX_TAG) == "wind" for o in bpy.data.objects):
        wind = make_force_field("FX_Wind", "wind", "WIND", Vector((at.x - 4.0, at.y, top - height / 2)))
        wind.field.strength = wind_strength
        # 돌풍: 바람 방향이 좌우로 흔들려야 물결이 이어진다(한 방향으로만 불면 금세 굳은 모양이 된다)
        for f in range(1 - PRE_ROLL, frames + 5, 4):
            sway = 0.40 * math.sin(f * 0.45) + 0.24 * math.sin(f * 0.21 + 1.0)
            wind.rotation_euler = Vector((1.0, sway, 0.0)).to_track_quat("Z", "Y").to_euler()
            wind.keyframe_insert("rotation_euler", frame=f)
        wind.field.noise = 0.5
        wind.field.flow = 0.3

    add_flutter(Vector((at.x + width / 2, at.y, top - height / 2)), width, wind_strength * 2.0, frames)

    ensure_ground(at.z)
    ensure_camera(Vector((at.x - 1.0, at.y - 1.0, at.z)), Vector((at.x + width + 1.0, at.y + 1.0, top + 0.5)))
    ensure_light()
    method = bake_pointcaches(sc.frame_end)

    # 실제로 펄럭였는지: 끝 정점이 움직인 거리와, 천이 깃대에서 가로로 뻗은 정도(늘어져 접히면 작아진다)
    tips, reach = [], []
    for f in (1, (1 + sc.frame_end) // 2, sc.frame_end):
        sc.frame_set(f)
        verts = flag.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices
        tips.append(verts[-1].co.copy())
        reach.append(max(v.co.x for v in verts) / width)
    sc.frame_set(1)
    return dict(width=width, height=height, pole_height=pole_h, pinned=len(pinned), frames=frames, bake=method,
                tip_moved_m=round(max((t - tips[0]).length for t in tips), 2), reach=round(min(reach), 2))


run_guarded(main)
