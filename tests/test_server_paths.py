# 상대 경로를 블렌더에 보내기 전에 이 컴퓨터의 절대 경로로 푸는지. 블렌더 없이 돈다.
# 레시피는 경로를 os.path.expanduser 만 하므로, 그대로 보내면 블렌더의 작업 폴더(Finder 로 켠 Mac 앱은 `/`) 기준이 된다.
import pytest
from conftest import fail_text

from blender_fx_mcp import bridge, server
from blender_fx_mcp.bridge import BlenderError


@pytest.fixture
def sent(monkeypatch, tmp_path):
    """run_recipe 에 간 (레시피, 파라미터)를 모으고 거기서 멈춘다. 서버 작업 폴더는 tmp_path/work, 출력 폴더는 tmp_path/out."""
    out, work = tmp_path / "out", tmp_path / "work"
    work.mkdir()
    monkeypatch.setenv("BLENDER_FX_OUT", str(out))
    monkeypatch.delenv("BLENDER_FX_HOST", raising=False)
    monkeypatch.chdir(work)
    calls = []

    def fake(recipe, params, timeout=None):
        calls.append((recipe, params))
        raise BlenderError("reached")

    monkeypatch.setattr(server, "run_recipe", fake)
    return calls, work, out


def test_export_relative_path_goes_to_output_folder(sent):
    calls, _, out = sent
    server.export_model("tower.glb")
    server.export_model("exports/tower.abc")
    assert [p["path"] for _, p in calls] == [str(out / "tower.glb"), str(out / "exports" / "tower.abc")]


def test_export_absolute_and_home_paths(sent, tmp_path, monkeypatch):
    calls, _, _ = sent
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    server.export_model(str(tmp_path / "abs.glb"))
    server.export_model("~/models/a.glb")
    assert [p["path"] for _, p in calls] == [str(tmp_path / "abs.glb"), str(tmp_path / "home" / "models" / "a.glb")]


def test_import_relative_path_found_in_working_folder_then_output_folder(sent):
    calls, work, out = sent
    (work / "models").mkdir()
    (work / "models" / "tower.glb").write_bytes(b"x")
    out.mkdir(parents=True, exist_ok=True)
    (out / "rock.fbx").write_bytes(b"x")
    server.import_model("models/tower.glb")
    server.import_model("rock.fbx")
    assert [p["path"] for _, p in calls] == [str(work / "models" / "tower.glb"), str(out / "rock.fbx")]


@pytest.mark.parametrize("lang,start,tail", [
    ("ko", "실패: 파일이 없습니다: tower.glb. 상대 경로라 이 폴더들에서 찾아봤습니다: ", "전체 경로로 다시 시키세요"),
    ("en", "Failed: File not found: tower.glb. It is a relative path, so these folders were searched: ", "Ask again with the full path"),
])
def test_import_missing_relative_path_stops_before_blender(sent, monkeypatch, lang, start, tail):
    calls, work, out = sent
    monkeypatch.setenv("BLENDER_FX_LANG", lang)
    text = fail_text(server.import_model("tower.glb"))
    assert not calls, "찾지 못한 파일을 블렌더로 보냄"
    assert text.startswith(start) and str(work) in text and str(out) in text and tail in text, text


def test_set_look_relative_hdri(sent):
    calls, work, _ = sent
    (work / "sky.hdr").write_bytes(b"x")
    server.set_look("day", hdri="sky.hdr")
    server.set_look("day")
    assert calls[0][1]["hdri"] == str(work / "sky.hdr") and calls[1][1]["hdri"] is None


def test_remote_blender_paths_are_left_alone(sent, monkeypatch):
    """블렌더가 다른 컴퓨터면 경로는 그쪽 디스크 기준이라 서버가 풀거나 막지 않는다."""
    calls, _, _ = sent
    monkeypatch.setenv("BLENDER_FX_HOST", "studio-mac.local")
    assert not bridge.is_local()
    server.import_model("tower.glb")
    server.export_model("tower.glb")
    assert [p["path"] for _, p in calls] == ["tower.glb", "tower.glb"]


def test_import_result_shows_full_path(monkeypatch, tmp_path):
    monkeypatch.setenv("BLENDER_FX_OUT", str(tmp_path))
    monkeypatch.setenv("BLENDER_FX_LANG", "en")
    monkeypatch.setattr(server, "run_recipe", lambda recipe, params, timeout=None: {
        "name": "Tower", "size_m": [2.0, 2.0, 12.0], "vertices": 50, "faces": 48, "joined": 1, "source": params["path"]})
    monkeypatch.setattr(server, "_render", lambda *a, **k: ({"paths": []}, None))
    monkeypatch.setattr(server, "_preview_note", lambda rend: "")
    (tmp_path / "tower.glb").write_bytes(b"x")
    text = server.import_model(str(tmp_path / "tower.glb"))[0]
    assert text.endswith(f"(joined 1 meshes). File: {tmp_path / 'tower.glb'}"), text


def _imported(monkeypatch, tmp_path, size_m, lang="ko", notes=None):
    """가짜 import_model 결과(크기 size_m)로 서버 문장을 만든다. 블렌더 없이."""
    monkeypatch.setenv("BLENDER_FX_OUT", str(tmp_path))
    monkeypatch.setenv("BLENDER_FX_LANG", lang)
    monkeypatch.setattr(server, "run_recipe", lambda recipe, params, timeout=None: {
        "name": "M", "size_m": size_m, "vertices": 8, "faces": 6, "joined": 1, "notes": notes or []})
    monkeypatch.setattr(server, "_render", lambda *a, **k: ({"paths": []}, None))
    monkeypatch.setattr(server, "_preview_note", lambda rend: "")
    (tmp_path / "m.fbx").write_bytes(b"x")
    return lambda **kw: server.import_model(str(tmp_path / "m.fbx"), **kw)[0]


@pytest.mark.parametrize("size_m,guess", [([0.01, 0.02, 0.018], "2.0"), ([1800.0, 400.0, 1200.0], "18.0")])
@pytest.mark.parametrize("lang,marker", [("ko", "실제 크기(m)로 다시 가져오세요"), ("en", "Import again at the real size")])
def test_import_odd_size_suggests_unit_fix(monkeypatch, tmp_path, size_m, guess, lang, marker):
    text = _imported(monkeypatch, tmp_path, size_m, lang)()
    assert marker in text and f"import_model(size={guess})" in text, text
    assert "cm" in text


def test_import_unit_hint_quiet_for_normal_size_or_given_size(monkeypatch, tmp_path):
    run = _imported(monkeypatch, tmp_path, [0.01, 0.02, 0.018])
    assert "size=" not in run(size=0.02)          # 사용자가 정한 크기면 말하지 않는다
    for edge in ([0.05, 0.01, 0.01], [500.0, 2.0, 2.0], [2.0, 2.0, 12.0]):
        assert server._unit_hint(edge) == "", edge


def test_import_shows_recipe_notes(monkeypatch, tmp_path):
    # 레시피가 남긴 알림(닫히지 않은 메시·부품 합침 등)이 결과 문장에 나와야 다음 할 일(shell_thickness·parts)을 안다
    text = _imported(monkeypatch, tmp_path, [2.0, 2.0, 12.0], notes=["가져온 모델이 닫혀 있지 않습니다"])()
    assert "\n- 가져온 모델이 닫혀 있지 않습니다" in text, text
