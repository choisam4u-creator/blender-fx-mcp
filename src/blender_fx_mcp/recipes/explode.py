# SPDX-License-Identifier: MIT
# 폭발 레시피: 연기·불(Mantaflow) + 순간 힘장(주변 조각을 날린다).
# target 이 있으면 그 건물 중심(높이 40%)에서 터진다. 조각은 destroy(impact="none", hold_until=burst_frame) 로 미리 만들어 둔다.
# PARAMS: target, at([x,y,z]), radius, power, fire, frames, burst_frame, resolution, cache_dir

EXPLODE_ROLES = ("smoke_domain", "smoke_flow", "blast")
BURST_FRAMES = 5       # 연기·불을 뿜는 길이
FIREBALL_GROWTH = 2.4  # 뿜는 동안 덩어리가 반지름의 몇 배로 커지나


def cleanup_explosion():
    for o in list(bpy.data.objects):
        if o.get(FX_TAG) in EXPLODE_ROLES:
            remove_object(o)


def blast_geometry(p):
    """폭발 중심, 반지름, 카메라용 상자, 바닥 높이를 정한다."""
    target = p.get("target")
    radius = float(p.get("radius") or 0.0)
    if target:
        t = get_target(target)
        lo, hi = world_bbox(t)
        size = hi - lo
        center = Vector((lo.x + size.x / 2, lo.y + size.y / 2, lo.z + size.z * 0.4))
        radius = radius or max(0.5, 0.45 * min(size.x, size.y))
        return center, radius, lo, hi, lo.z
    center = point(p.get("at") or [0.0, 0.0, 1.0], "at")
    radius = radius or 1.0
    ground_z = 0.0 if center.z >= 0.0 else center.z - radius
    # 높은 곳에서 터지면 땅까지 다 담느라 불덩이가 점만 해진다 → 불덩이 둘레만 담는다
    lo = Vector((center.x - radius * 2.5, center.y - radius * 2.5, max(ground_z, center.z - radius * 4)))
    hi = Vector((center.x + radius * 2.5, center.y + radius * 2.5, center.z + radius * 4))
    return center, radius, lo, hi, ground_z


def make_domain(center, floor_z, frames, resolution, cache_dir, fire, size):
    """연기가 살 수 있는 상자(도메인). floor_z 에서 시작해 위로 넉넉히."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size, v.co.y * size, (v.co.z + 0.5) * size))
    dom = new_mesh_object("FX_SmokeDomain", bm, Matrix.Translation((center.x, center.y, floor_z)), tag="smoke_domain")
    bm.free()
    dom.display_type = "WIRE"

    mod = dom.modifiers.new("Fluid", "FLUID")
    mod.fluid_type = "DOMAIN"
    ds = mod.domain_settings
    ds.domain_type = "GAS"
    ds.resolution_max = int(resolution)
    # 상자를 연기에 맞춰 줄였다 키우는 기능(adaptive)은 쓰지 않는다: 빠르게 퍼지는 불덩이가 좁은 상자 벽에 눌려 네모나진다
    ds.use_adaptive_domain = False
    # 조각을 날리는 힘장(FX_Blast)은 기체도 민다. 수십 톤 건물에 맞춘 세기라 연기가 0.3초 만에 도메인을 가득 채우고
    # 벽에서 잘려, 터진 뒤 내내 네모난 검은 덩어리만 보였다 → 연기는 이 힘을 받지 않는다
    ds.effector_weights.force = 0.0
    ds.cache_type = "ALL"
    ds.cache_frame_start = 1
    ds.cache_frame_end = int(frames)
    os.makedirs(cache_dir, exist_ok=True)  # 인자·장면 검사를 다 통과한 뒤에(실패한 호출이 빈 캐시 폴더를 남기지 않게)
    ds.cache_directory = cache_dir
    ds.use_noise = True  # 불덩이가 매끈한 공으로 보이지 않게 결을 더한다
    ds.noise_scale = 2
    ds.noise_strength = 0.8
    ds.vorticity = 0.2  # 세게 하면 결이 아니라 잔털처럼 뜯긴다
    ds.use_dissolve_smoke = True
    ds.dissolve_speed = 80  # 연기가 도메인 끝에 닿아 네모나게 잘려 보이기 전에 옅어지게
    if fire:
        ds.flame_smoke = 0.5
        ds.flame_max_temp = 3.0
        ds.burning_rate = 0.25  # 불덩이가 반 초 넘게 타다가 연기로 식는다
        ds.flame_vorticity = 0.5

    dom.data.materials.clear()
    dom.data.materials.append(smoke_material(fire, density=6.0, glow=40.0, albedo=0.3, contrast=4.0))
    return dom


def reach_of(power):
    """세기에 따라 불덩이가 몇 배로 퍼지나(1 이 기본). 도메인도 같은 비율로 커져야 연기가 벽에 안 잘린다."""
    return max(0.7, min(power, 3.0) ** 0.5)


def make_flow(center, radius, burst, power, fire):
    """터지는 순간 몇 프레임만 연기·불을 뿜는 덩어리. 크고 작은 공을 뭉쳐 놓고 그 덩어리째 키우며 밀어 올린다.
    공이 바깥으로 벌어지며 뿜으므로 불덩이가 매끈한 반구가 아니라 여러 갈래로 부푼다."""
    rng = random.Random(3)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=radius * 0.5)
    lobes = 16
    for i in range(lobes):  # 황금각으로 고르게 둘러 세운다(완전히 무작위면 한쪽으로 몰려 모서리가 진다)
        up = -0.35 + 1.3 * (i + 0.5) / lobes
        turn = i * 2.39996 + rng.uniform(-0.3, 0.3)
        flat = math.sqrt(max(0.0, 1.0 - up * up))
        way = Vector((math.cos(turn) * flat, math.sin(turn) * flat, up)) * rng.uniform(0.55, 1.0)
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=radius * rng.uniform(0.2, 0.4),
                                   matrix=Matrix.Translation(way * radius))
    flow = new_mesh_object("FX_SmokeFlow", bm, Matrix.Translation(center), tag="smoke_flow")
    bm.free()
    flow.display_type = "WIRE"
    flow.hide_render = True
    last = burst + BURST_FRAMES
    grow = FIREBALL_GROWTH * reach_of(power)
    for frame, size, rise in ((burst, 0.6, 0.0), (last, grow, radius * 0.9)):
        flow.scale = (size, size, size)
        flow.location = center + Vector((0.0, 0.0, rise))
        flow.keyframe_insert("scale", frame=frame)
        flow.keyframe_insert("location", frame=frame)
    mod = flow.modifiers.new("Fluid", "FLUID")
    mod.fluid_type = "FLOW"
    fs = mod.flow_settings
    fs.flow_type = "BOTH" if fire else "SMOKE"
    fs.flow_behavior = "INFLOW"
    fs.use_initial_velocity = True
    fs.velocity_normal = 3.5 * power
    fs.velocity_random = 1.2 * power
    fs.density = 0.8
    fs.smoke_color = (0.08, 0.075, 0.07)
    fs.subframes = 2
    if fire:
        fs.fuel_amount = 2.0
        fs.temperature = 2.5
    fs.use_inflow = False
    fs.keyframe_insert("use_inflow", frame=1)
    fs.use_inflow = True
    fs.keyframe_insert("use_inflow", frame=burst)
    fs.use_inflow = False
    fs.keyframe_insert("use_inflow", frame=last)
    return flow


def make_blast(center, radius, burst, strength):
    """3프레임만 켜지는 힘장. 리지드바디 조각을 밖으로 밀어낸다."""
    e = bpy.data.objects.new("FX_Blast", None)
    e[FX_TAG] = "blast"
    link(e)
    e.location = center
    e.empty_display_type = "SPHERE"
    e.empty_display_size = radius
    # 빈 오브젝트는 힘장 설정이 비어 있어 블렌더 명령으로 켜 줘야 한다
    if e.field is None:
        with bpy.context.temp_override(scene=scene(), object=e, active_object=e, selected_objects=[e]):
            bpy.ops.object.forcefield_toggle()
    f = e.field
    if f is None:
        raise FxError(L("힘장(force field)을 만들지 못했습니다.", "Could not create the force field."))
    f.type = "FORCE"
    f.shape = "POINT"
    f.falloff_type = "SPHERE"
    f.falloff_power = 1.0
    f.use_max_distance = True
    f.distance_max = radius * 8.0
    f.strength = 0.0
    f.keyframe_insert("strength", frame=max(1, burst - 1))
    f.strength = strength
    f.keyframe_insert("strength", frame=burst)
    f.keyframe_insert("strength", frame=burst + 4)
    f.strength = 0.0
    f.keyframe_insert("strength", frame=burst + 5)
    return e


def main():
    p = PARAMS
    frames = max(12, int(p.get("frames", 72)))
    burst = max(2, min(int(p.get("burst_frame", 12)), frames - 6))
    power = max(0.1, float(p.get("power", 1.0)))
    fire = bool(p.get("fire", True))
    resolution = max(16, min(int(p.get("resolution", 48)), 256))
    cache_dir = p.get("cache_dir") or os.path.join(os.path.expanduser("~"), "blender-fx-output", "cache_fluid")

    sc = scene()
    center, radius, lo, hi, ground_z = blast_geometry(p)  # 대상 이름이 틀렸으면 지난 폭발을 지우기 전에 멈춘다
    cleanup_explosion()
    ensure_ground(ground_z)
    # 불덩이와 파편은 대상보다 훨씬 넓게 퍼진다. 자동 구도면 물러나 담는다
    out = (hi - lo) * 0.35
    ensure_camera(lo - Vector((out.x, out.y, 0.0)), hi + out, grow=True)
    ensure_light()
    sc.frame_start = 1
    sc.frame_end = frames

    # 힘 크기: 주변 조각 무게에 비례 (없으면 가벼운 물건 기준).
    # 힘장은 프레임당 첫 서브스텝에만 걸려 실제로는 1/10 로 희석되므로 크게 잡는다.
    chunks = [o for o in bpy.data.objects if o.get(FX_TAG) == "chunk" and o.rigid_body is not None]
    total_mass = sum(o.rigid_body.mass for o in chunks)
    strength = power * (total_mass * 60.0 if total_mass > 0 else 40000.0)

    size = hi - lo
    dom_size = radius * 14.0 * max(1.0, reach_of(power))
    if p.get("target"):
        dom_size = max(dom_size, size.z * 1.8)
    # 땅에서 시작하되, 공중에서 터지면 불덩이를 따라 올라간다(아래 30%, 위 70%). 상자를 키우면 격자가 거칠어진다
    dom = make_domain(center, max(ground_z, center.z - dom_size * 0.3), frames, resolution, cache_dir, fire, dom_size)
    effectors = add_fluid_effectors(chunks) if p.get("smoke_collision") else 0
    make_flow(center, radius, burst, power, fire)
    make_blast(center, radius, burst, strength)

    # 조각 물리 다시 굽기 (힘장이 생겼으니), 그 다음 연기 굽기
    free_bake()
    rb_method = bake_pointcaches(frames)
    bake_fluid(dom)
    cache_files = count_cache_files(cache_dir)
    if cache_files == 0:
        raise FxError(L("연기 굽기 결과가 비어 있습니다. resolution 을 낮추거나 frames 를 줄여 다시 시도하세요.",
                        "The smoke bake produced nothing. Lower resolution or frames and try again."))

    start_pos = {o.name: o.matrix_world.translation.copy() for o in chunks}
    sc.frame_set(frames)
    view_layer_update()
    moved = sum(1 for o in chunks if (o.matrix_world.translation - start_pos[o.name]).length > 0.05)
    sc.frame_set(1)

    return dict(
        center=[round(v, 2) for v in center], radius=round(radius, 2), frames=frames, burst_frame=burst,
        power=power, fire=fire, resolution=resolution, cell_m=round(dom_size / resolution, 3), chunks=len(chunks), blast_strength=round(strength),
        moved_ratio=round(moved / max(len(chunks), 1), 2) if chunks else None,
        rigid_bake=rb_method, cache_files=cache_files, cache_dir=cache_dir, smoke_effectors=effectors,
    )


run_guarded(in_temp_dir(main))
