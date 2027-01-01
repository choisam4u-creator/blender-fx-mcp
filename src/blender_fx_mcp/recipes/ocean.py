# SPDX-License-Identifier: MIT
# 바다 표면(Ocean 모디파이어). 파도가 시간에 따라 움직인다. PARAMS: size(m), wave_scale, choppiness, wind_velocity, frames, z, resolution


def sea_material():
    """깊은 물: 거의 불투명한 어두운 청록이 하늘을 비춘다. 투명 재질은 아래에 아무것도 없는 바다에서 회색 판으로 보인다."""
    mat = simple_material("FX_Sea", (0.012, 0.055, 0.085), roughness=0.08)
    set_input(principled(mat), "IOR", 1.33)
    return mat


def far_sea(size, z, mat, trough):
    """바다 조각 바깥을 수평선까지 채우는 잔잔한 테두리. 없으면 바다가 허공에 뜬 네모판으로 보인다.
    조각 가장자리의 골은 잔잔한 수면보다 낮다. 테두리가 평평하면 그 밑 틈으로 바다 아래 하늘(해 질 녘엔 갈색)이 비치므로,
    안쪽을 골 깊이 trough 만큼 낮추고 바깥으로 완만하게 올린다."""
    inner, outer = size * 0.49, max(2000.0, size * 20.0)
    bm = bmesh.new()
    rings = [[bm.verts.new((sx * r, sy * r, depth)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
             for r, depth in ((inner, -trough), (size * 1.5, 0.0), (outer, 0.0))]
    for low, high in ((0, 1), (1, 2)):
        for i in range(4):
            j = (i + 1) % 4
            bm.faces.new((rings[high][i], rings[high][j], rings[low][j], rings[low][i]))
    o = new_mesh_object("FX_OceanFar", bm, Matrix.Translation((0.0, 0.0, z - 0.1)), tag="ocean")
    bm.free()
    o[FX_FAR] = True
    for f in o.data.polygons:
        f.use_smooth = True
    o.data.materials.append(mat)
    return o


def shore_view(cam, size, z):
    """바다만 있는 장면의 첫 구도: 물 위 낮은 곳에서 수평선을 본다."""
    cam.location = (-size * 0.12, -size * 0.42, z + max(2.5, size * 0.055))
    aim = Vector((size * 0.05, size * 0.5, z + size * 0.01))
    cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = 28
    cam.data.clip_end = 5000.0


def main():
    p = PARAMS
    # 인자를 모두 읽은 뒤에 장면을 바꾼다(잘못된 값이면 옛 바다·장면 길이가 그대로 남게)
    size = float(p.get("size", 60.0))
    frames = max(12, int(p.get("frames") or min(scene().frame_end, 96)))
    z = float(p.get("z", 0.0))
    resolution = int(p.get("resolution", 10))
    wave_scale = float(p.get("wave_scale", 1.5))
    choppiness = float(p.get("choppiness", 1.2))
    wind_velocity = float(p.get("wind_velocity", 25.0))
    speed = float(p.get("speed", 1.0))
    for o in list(bpy.data.objects):
        if o.get(FX_TAG) == "ocean":
            remove_object(o)
    sc = scene()
    set_frame_end(frames)
    # 바닥 평면이 있으면 숨긴다 (바다가 바닥)
    for o in bpy.data.objects:
        if o.get(FX_TAG) in ("ground", "ground_far"):
            o.hide_render = True
            o.hide_viewport = True

    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=size / 2)
    ocean = new_mesh_object("FX_Ocean", bm, Matrix.Translation((0.0, 0.0, z)), tag="ocean")
    bm.free()
    mod = ocean.modifiers.new("FX_Ocean", "OCEAN")
    mod.geometry_mode = "GENERATE"
    mod.spatial_size = int(size)
    mod.repeat_x = 1
    mod.repeat_y = 1
    mod.resolution = resolution
    try:
        mod.viewport_resolution = resolution
    except Exception:
        pass
    mod.wave_scale = wave_scale
    mod.choppiness = choppiness
    mod.wind_velocity = wind_velocity
    mod.depth = 200.0
    mod.use_foam = True
    mod.foam_coverage = 0.1
    mod.random_seed = 1
    mod.time = 0.0
    mod.keyframe_insert("time", frame=1)
    mod.time = frames / float(sc.render.fps) * speed
    mod.keyframe_insert("time", frame=frames)
    if ocean.animation_data and ocean.animation_data.action:
        try:
            for fc in ocean.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "LINEAR"
        except Exception:
            pass
    add_smooth_shading(ocean)
    sea = sea_material()
    ocean.data.materials.append(sea)
    far_sea(size, z, sea, trough=wave_scale * 1.2)

    half = size * 0.25
    alone = scene().camera is None
    ensure_camera(Vector((-half, -half, z)), Vector((half, half, z + 2.0)))
    if alone:
        shore_view(sc.camera, size, z)
    ensure_light()
    sc.frame_set(1)
    return dict(size_m=size, wave_scale=mod.wave_scale, choppiness=mod.choppiness, wind_velocity=mod.wind_velocity, frames=frames)


run_guarded(main)
