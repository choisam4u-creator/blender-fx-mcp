# SPDX-License-Identifier: MIT
# `pip install bpy` 로 받은 블렌더 모듈에서 Mantaflow 유체(물·연기·불)를 되살린다. headless.py 가 레시피 앞뒤에 붙여 보낸다.
#
# 무엇이 깨졌나: 휠의 manta 바인딩은 클래스끼리의 상속이 풀려 있다. LevelsetGrid 의 부모가 Grid<Real> 이 아니라 object 라서
# 굽기 첫 줄에서 `'LevelsetGrid' object has no attribute 'setConst'` 로 프로세스가 죽는다(4.2·4.5·5.0·5.2·5.3 휠 모두, 앱은 정상).
# 어떻게 고치나: 부모 클래스 자체는 모듈 안에 멀쩡히 있으므로, 클래스마다 파이썬이 메서드를 찾는 순서(MRO)만 원래 상속대로 채운다.
# C 로 만든 클래스라 파이썬 문법으로는 못 바꿔서 타입 구조체의 MRO 칸을 직접 쓴다. 5.2.6·5.3.1 에서 앱용 유체 시험 5개가 통과한다.
# 값을 바꾸는 곳은 이 프로세스의 메모리뿐이다. 앱에서는 부르지 않는다(headless.is_bpy_python 일 때만).
import ctypes
import os
import sys

# 자식 → 부모 (Mantaflow 소스의 PYTHON 클래스 상속)
MANTA_PARENTS = {
    "Solver": "PbClass", "Timings": "PbClass", "NoiseField": "PbClass", "MovingObstacle": "PbClass",
    "GridBase": "PbClass", "Grid_Real": "GridBase", "Grid_int": "GridBase", "Grid_Vec3": "GridBase",
    "LevelsetGrid": "Grid_Real", "MACGrid": "Grid_Vec3", "FlagGrid": "Grid_int",
    "Grid4dBase": "PbClass", "Grid4d_int": "Grid4dBase", "Grid4d_Real": "Grid4dBase",
    "Grid4d_Vec3": "Grid4dBase", "Grid4d_Vec4": "Grid4dBase",
    "Mesh": "PbClass", "VortexSheetMesh": "Mesh", "MeshDataBase": "PbClass",
    "MeshDataImpl_int": "MeshDataBase", "MeshDataImpl_Real": "MeshDataBase", "MeshDataImpl_Vec3": "MeshDataBase",
    "Shape": "PbClass", "Box": "Shape", "Sphere": "Shape", "Cylinder": "Shape", "NullShape": "Shape", "Slope": "Shape",
    "ParticleBase": "PbClass",
    "ParticleSystem_BasicParticleData": "ParticleBase", "ParticleSystem_ParticleIndexData": "ParticleBase",
    "ParticleSystem_TurbulenceParticleData": "ParticleBase", "ParticleSystem_VortexParticleData": "ParticleBase",
    "BasicParticleSystem": "ParticleSystem_BasicParticleData", "ParticleIndexSystem": "ParticleSystem_ParticleIndexData",
    "TurbulenceParticleSystem": "ParticleSystem_TurbulenceParticleData",
    "VortexParticleSystem": "ParticleSystem_VortexParticleData",
    "ParticleDataBase": "PbClass", "ParticleDataImpl_int": "ParticleDataBase",
    "ParticleDataImpl_Real": "ParticleDataBase", "ParticleDataImpl_Vec3": "ParticleDataBase",
}
POINTERS_IN_TYPE = 48  # PyTypeObject 앞부분에서 살펴볼 포인터 수(tp_mro 는 40번 안쪽)


def restore_manta_inheritance():
    """manta 클래스의 상속을 되살린다. 이미 멀쩡하면(고쳐진 판) 아무것도 안 하고, 모양이 예상과 다르면 손대지 않고 False."""
    try:
        import manta
    except ImportError:
        return False
    if hasattr(manta.LevelsetGrid, "setConst"):
        return True
    types = {t.__name__: t for t in vars(manta).values() if isinstance(t, type)}
    if any(n not in types for pair in MANTA_PARENTS.items() for n in pair):
        return False
    plan = []
    for name, parent in MANTA_PARENTS.items():
        cls, chain = types[name], [types[name]]
        while parent:
            chain.append(types[parent])
            parent = MANTA_PARENTS.get(parent)
        words = (ctypes.c_void_p * POINTERS_IN_TYPE).from_address(id(cls))
        slots = [i for i in range(POINTERS_IN_TYPE) if words[i] == id(cls.__mro__)]
        if len(slots) != 1:
            return False  # MRO 칸을 하나로 못 집으면 쓰지 않는다
        plan.append((cls, words, slots[0], (*chain, object)))
    for cls, words, slot, mro in plan:
        ctypes.pythonapi.Py_IncRef(ctypes.py_object(mro))  # 타입이 끝까지 들고 있는다
        words[slot] = id(mro)
        ctypes.pythonapi.PyType_Modified(ctypes.py_object(cls))
    return hasattr(manta.LevelsetGrid, "setConst")


def leave_without_teardown():
    """유체를 쓴 bpy 모듈은 파이썬이 끝날 때 Mantaflow 를 정리하다 죽는다(결과는 이미 다 나온 뒤). 정리 없이 바로 끝낸다."""
    import bpy

    if any(m.type == "FLUID" for o in bpy.data.objects for m in o.modifiers):
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(0)
