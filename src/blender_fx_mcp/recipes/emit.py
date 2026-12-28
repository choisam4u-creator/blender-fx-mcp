# SPDX-License-Identifier: MIT
# 계속 타오르는 불 / 피어오르는 연기 (Mantaflow). target 이 있으면 그 표면에서, 없으면 at 위치의 공에서 나온다.
# PARAMS: kind(fire|smoke|both), target, at, radius, power, frames, start_frame, end_frame, resolution, cache_dir

EMIT_ROLES = ("emit_domain", "emit_flow", "emit_obstacle")


def cleanup_emit():
    for o in list(bpy.data.objects):
        if o.get(FX_TAG) in EMIT_ROLES:
            remove_object(o)
    for o in bpy.data.objects:
        m = o.modifiers.get("FX_Emit")
        if m is not None:
            o.modifiers.remove(m)


def break_up_flames(fs, frames):
    """벽 전체가 고르게 타지 않고 군데군데 불길이 솟게, 불이 나는 세기에 움직이는 얼룩무늬를 준다.
    고르게 타면 창 없는 벽에서는 불이 결 없는 막 한 장으로 보인다."""
    name = "FX_EmitPatches"
    noise = bpy.data.textures.get(name) or bpy.data.textures.new(name, "CLOUDS")
    noise.noise_scale = 0.1
    noise.contrast = 5.0
    noise.intensity = 0.25  # 낮출수록 불이 안 나는 자리가 넓어져 벽과 창이 드러난다
    fs.use_texture = True
    fs.noise_texture = noise
    fs.texture_map_type = "AUTO"
    # 무늬가 움직이는 속도가 곧 불의 양이다(빠르면 벽을 두루 태우고 멈추면 같은 자리만 탄다). 처음과 끝 두 곳만 정하면
    # 블렌더가 양 끝을 천천히 이어 뒤로 갈수록 불이 줄어드므로, 프레임마다 정해 속도를 일정하게 한다
    for f in range(1, frames + 1):
        fs.texture_offset = f * 0.05
        fs.keyframe_insert("texture_offset", frame=f)


def main():
    p = PARAMS
    kind = p.get("kind", "fire")
    if kind not in ("fire", "smoke", "both"):
        raise FxError(L(f"kind 는 fire / smoke / both 중 하나여야 합니다. 받은 값: {kind}",
                        f"kind must be fire / smoke / both, got: {kind}"))
    fire = kind in ("fire", "both")
    frames = max(12, int(p.get("frames", 72)))
    start = max(1, int(p.get("start_frame") or 1))
    end = int(p.get("end_frame") or 0) or frames
    power = max(0.1, float(p.get("power", 1.0)))
    resolution = int(p.get("resolution", 0) or 0)  # 0 이면 대상 크기에 맞춰 자동
    cache_dir = p.get("cache_dir") or os.path.join(os.path.expanduser("~"), "blender-fx-output", "cache_emit")

    sc = scene()
    target_name = p.get("target")
    # 이름이 틀렸거나 지난 불·연기의 보조 오브젝트(FX_EmitFlow 등)면 그것을 지우기 전에 멈춘다
    t = reject_effect_part(get_target(target_name), EMIT_ROLES) if target_name else None
    at = None if target_name else point(p.get("at") or [0.0, 0.0, 0.5], "at")  # at 도 지우기 전에 검사
    cleanup_emit()
    radius = float(p.get("radius") or 0.0)
    if target_name:
        unhide(t)
        lo, hi = world_bbox(t)
        size = hi - lo
        center = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
        radius = radius or max(size.x, size.y) / 2
        flow_obj = t
        mod = t.modifiers.new("FX_Emit", "FLUID")
        # 같은 모양의 복사본을 장애물로 두면 불이 건물 안이 아니라 표면 바깥에서만 생겨 벽을 타고 오른다
        shell = t.copy()
        shell.name = f"FX_EmitObstacle_{t.name}"
        shell[FX_TAG] = "emit_obstacle"
        shell.modifiers.clear()
        shell.hide_render = True
        shell.display_type = "WIRE"
        link(shell)
        smod = shell.modifiers.new("FX_EmitObstacle", "FLUID")
        smod.fluid_type = "EFFECTOR"
        smod.effector_settings.effector_type = "COLLISION"
        smod.effector_settings.use_effector = True
    else:
        center = at
        radius = radius or 0.5
        lo = Vector((center.x - radius, center.y - radius, center.z - radius))
        hi = Vector((center.x + radius, center.y + radius, center.z + radius))
        size = hi - lo
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=radius)
        flow_obj = new_mesh_object("FX_EmitFlow", bm, Matrix.Translation(center), tag="emit_flow")
        bm.free()
        flow_obj.display_type = "WIRE"
        flow_obj.hide_render = True
        mod = flow_obj.modifiers.new("FX_Emit", "FLUID")

    mod.fluid_type = "FLOW"
    fs = mod.flow_settings
    fs.flow_type = "BOTH" if fire else "SMOKE"
    fs.flow_behavior = "INFLOW"
    fs.use_initial_velocity = True
    fs.velocity_normal = 1.2 * power
    fs.velocity_random = 0.4 * power
    fs.density = 1.0
    fs.smoke_color = (0.15, 0.14, 0.13) if fire else (0.35, 0.35, 0.36)
    fs.subframes = 1
    if fire:
        fs.fuel_amount = 1.0 * power
        fs.temperature = 3.0
    fs.use_inflow = False
    fs.keyframe_insert("use_inflow", frame=1)
    fs.use_inflow = True
    fs.keyframe_insert("use_inflow", frame=start)
    if end < frames:
        fs.use_inflow = False
        fs.keyframe_insert("use_inflow", frame=end + 1)

    # 도메인: 대상 폭의 2.5배, 위로는 대상 높이 + 폭의 1.5배 (너무 크면 같은 해상도에서 불이 뭉개진다)
    ground_z = lo.z
    w = max(size.x, size.y, radius * 2) * 2.5 * max(1.0, power ** 0.5)
    # 공중의 연기·불은 위로 길게 피어오르므로 더 높게(낮으면 천장에 닿아 납작하게 잘린다)
    h = (hi.z - lo.z) + max(size.x, size.y, radius * 2) * (1.5 if target_name else 3.5) * max(1.0, power ** 0.5)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * w, v.co.y * w, (v.co.z + 0.5) * h))
    dom = new_mesh_object("FX_EmitDomain", bm, Matrix.Translation((center.x, center.y, ground_z)), tag="emit_domain")
    bm.free()
    dom.display_type = "WIRE"
    if resolution <= 0:
        # 불길의 갈래가 보이려면 대상 폭이 20칸은 되어야 한다
        resolution = int(min(128, max(64, round(max(w, h) / max(0.12, radius * 0.10)))))
    resolution = max(16, min(resolution, 256))
    # 표면 바깥 띠에서 불이 난다. 이 값은 미터가 아니라 격자 칸 수라서 띠 두께를 칸 크기로 나눈다. 전에는 미터로 여겨
    # 한 칸이 안 되는 띠(2m 상자는 0.5칸)가 되어, 벽에 불이 거의 안 붙었다
    fs.surface_distance = min(8.0, max(2.0, radius * 2 * 0.10 / (max(w, h) / resolution)))
    on_wall = fire and bool(target_name)
    if on_wall:
        break_up_flames(fs, frames)

    dmod = dom.modifiers.new("Fluid", "FLUID")
    dmod.fluid_type = "DOMAIN"
    ds = dmod.domain_settings
    ds.domain_type = "GAS"
    ds.resolution_max = resolution
    ds.use_adaptive_domain = True
    ds.cache_type = "ALL"
    ds.cache_frame_start = 1
    ds.cache_frame_end = frames
    os.makedirs(cache_dir, exist_ok=True)  # 인자·장면 검사를 다 통과한 뒤에(실패한 호출이 빈 캐시 폴더를 남기지 않게)
    ds.cache_directory = cache_dir
    ds.use_noise = bool(p.get("noise", False))
    ds.vorticity = float(p.get("vorticity", 0.35))
    ds.use_dissolve_smoke = True
    ds.dissolve_speed = int(p.get("dissolve", 160))
    for attr, key in (("alpha", "buoyancy_density"), ("beta", "buoyancy_heat")):
        if p.get(key) is not None:
            try:
                setattr(ds, attr, float(p[key]))
            except Exception:
                pass
    if p.get("buoyancy_heat") is None:
        # 뜨거운 만큼 뜨는 힘. 기본값 1 로는 몇 m 짜리 장면에서 불꽃·연기가 1초에 한 칸도 못 올라가 제자리에 뭉쳐 있었다
        ds.beta = 10.0 if fire else 8.0
    if fire:
        ds.flame_smoke = 0.4 if on_wall else 1.5
        ds.flame_max_temp = 3.0
        # 천천히 타야 불꽃이 위로 치솟을 때까지 남아 있는다. 벽에 붙은 불은 아래층 불길이 위층까지 이어져 건물을 다 가리므로 더 빨리 태운다
        ds.burning_rate = float(p.get("burn_rate", 0.9 if on_wall else 0.25))
        ds.flame_vorticity = 0.6
    dom.data.materials.clear()
    if on_wall:
        # 벽에 붙은 불은 얇아서 연기가 옅으면 밝은 벽이 비쳐 정면이 뿌연 막처럼 보인다. 불의 두께가 폭에 비례하니
        # 작은 물체일수록 짙게 해, 크기와 상관없이 벽을 비슷하게 가린다
        density, glow = 14.0 / (radius * 2), 36.0 / (radius * 2) ** 0.5
    else:
        density, glow = 3.5, 40.0
    dom.data.materials.append(smoke_material(fire, name="FX_EmitSmoke", density=float(p.get("density") or density), glow=glow))

    effectors = 0
    if p.get("smoke_collision"):
        others = [o for o in mesh_objects() if o.get(FX_TAG) in ("chunk", None) and o is not flow_obj and not o.hide_viewport]
        effectors = add_fluid_effectors([o for o in others if o.get(FX_TAG) == "chunk"])

    sc.frame_start = 1
    sc.frame_end = frames
    ensure_ground(ground_z)
    ensure_camera(Vector((center.x - w / 2, center.y - w / 2, ground_z)), Vector((center.x + w / 2, center.y + w / 2, ground_z + h * 0.7)))
    ensure_light()
    bake_fluid(dom)
    cache_files = count_cache_files(cache_dir)
    if cache_files == 0:
        raise FxError(L("연기 굽기 결과가 비어 있습니다. resolution 을 낮추거나 frames 를 줄여 다시 시도하세요.",
                        "The smoke bake produced nothing. Lower resolution or frames and try again."))
    sc.frame_set(1)
    return dict(kind=kind, target=target_name, smoke_effectors=effectors, at=[round(v, 2) for v in center], radius=round(radius, 2), frames=frames,
                emit_frames=[start, end], resolution=resolution, cell_m=round(max(w, h) / resolution, 3), domain_size_m=[round(w, 1), round(w, 1), round(h, 1)],
                cache_files=cache_files, cache_dir=cache_dir)


run_guarded(in_temp_dir(main))
