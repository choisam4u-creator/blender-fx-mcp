# doctor.py 의 실패 갈래 시험. 사용자가 가장 먼저 돌리는 명령이라 실패 안내가 깨지지 않게 한다. 블렌더 없이 돈다.
import json
import re
import tomllib
from pathlib import Path

import pytest
from conftest import fail_text

from blender_fx_mcp import __version__, bridge, doctor

@pytest.fixture
def env(monkeypatch, tmp_path):
    """집 폴더·출력 폴더를 tmp 로, 수신기는 응답하는 것으로, 블렌더는 없는 것으로 시작한다."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("APPDATA", str(home / "AppData" / "Roaming"))
    monkeypatch.chdir(home)  # 저장소의 .mcp.json 등이 클라이언트 등록으로 잡히지 않게
    monkeypatch.setenv("BLENDER_FX_OUT", str(tmp_path / "out"))
    monkeypatch.setenv("BLENDER_FX_LANG", "ko")
    monkeypatch.setattr(bridge, "ping", lambda: None)
    monkeypatch.setattr(doctor, "find_blender", lambda: None)
    return tmp_path


def _by_name(checks):
    return {c["name"]: c for c in checks}


def test_order_and_version_first(env):
    names = [c["name"] for c in doctor.run_checks()]
    assert names[:2] == ["python", "blender-fx-mcp"]
    assert names[-2:] == ["출력 폴더", "출력 폴더 여유 공간"]


def test_blender_version_line(env, monkeypatch, fake_blender):
    exe = fake_blender('print("Blender 5.2.0 LTS")\nprint("build date")')
    monkeypatch.setattr(doctor, "find_blender", lambda: exe)
    c = _by_name(doctor.run_checks())["블렌더 실행 파일"]
    assert c["ok"] and c["detail"] == f"{exe} — Blender 5.2.0 LTS"


def test_blender_prints_nothing(env, monkeypatch, fake_blender):
    exe = fake_blender("sys.exit(0)")
    monkeypatch.setattr(doctor, "find_blender", lambda: exe)
    assert _by_name(doctor.run_checks())["블렌더 실행 파일"]["detail"].endswith("버전 출력 없음")


def test_blender_fails_to_run(env, monkeypatch):
    missing = str(env / "지워진-blender")
    monkeypatch.setattr(doctor, "find_blender", lambda: missing)
    c = _by_name(doctor.run_checks())["블렌더 실행 파일"]
    assert c["ok"]  # 경로는 찾았으니 OK, 대신 실행 실패를 적는다
    assert c["detail"].startswith(missing) and "실행 실패" in c["detail"]


def test_blender_hangs_is_reported(env, monkeypatch, fake_blender):
    exe = fake_blender("import time\ntime.sleep(2)")
    monkeypatch.setattr(doctor, "find_blender", lambda: exe)
    real_run = doctor.subprocess.run
    monkeypatch.setattr(doctor.subprocess, "run", lambda *a, **k: real_run(*a, **{**k, "timeout": 0.3}))
    assert "실행 실패" in _by_name(doctor.run_checks())["블렌더 실행 파일"]["detail"]


def test_blender_missing_tells_env_var(env, monkeypatch):
    monkeypatch.setenv("BLENDER_FX_LANG", "en")
    c = _by_name(doctor.run_checks())["Blender executable"]
    assert not c["ok"] and "BLENDER_FX_BLENDER" in c["detail"]


def test_addon_missing_and_found(env):
    name = "수신기 애드온 파일(blender-mcp)"
    c = _by_name(doctor.run_checks())[name]
    assert not c["ok"] and "ahujasid/blender-mcp" in c["detail"]

    addon = env / "home" / ".config" / "blender" / "5.2" / "scripts" / "addons" / "blender_mcp.py"
    addon.parent.mkdir(parents=True)
    addon.write_text("")
    c = _by_name(doctor.run_checks())[name]
    assert c["ok"] and c["detail"] == str(addon)


def test_receiver_down_shows_bridge_message(env, monkeypatch):
    def down():
        raise bridge.BlenderError("연결할 수 없습니다(가짜)")
    monkeypatch.setattr(bridge, "ping", down)
    c = _by_name(doctor.run_checks())["수신기 연결"]
    assert not c["ok"] and c["detail"] == "연결할 수 없습니다(가짜)"


def test_receiver_up(env, monkeypatch):
    monkeypatch.setenv("BLENDER_FX_PORT", "9999")
    c = _by_name(doctor.run_checks())["수신기 연결"]
    assert c["ok"] and c["detail"].endswith(":9999 응답함")


def test_output_folder_not_writable(env, monkeypatch):
    blocker = env / "파일"
    blocker.write_text("폴더가 아님", encoding="utf-8")
    monkeypatch.setenv("BLENDER_FX_OUT", str(blocker / "out"))
    c = _by_name(doctor.run_checks())["출력 폴더"]
    assert not c["ok"] and c["detail"].startswith(f"{blocker / 'out'} 에 쓸 수 없음")


def test_output_folder_ok_leaves_no_test_file(env):
    c = _by_name(doctor.run_checks())["출력 폴더"]
    assert c["ok"] and list(Path(c["detail"]).iterdir()) == []


@pytest.mark.parametrize("plat,cmd", [
    ("darwin", "brew install uv"),
    ("linux", "curl -LsSf https://astral.sh/uv/install.sh | sh"),
    ("win32", "irm https://astral.sh/uv/install.ps1 | iex"),
])
def test_uv_missing_gives_install_command_for_this_os(env, monkeypatch, plat, cmd):
    monkeypatch.setattr(doctor.shutil, "which", lambda _: None)
    monkeypatch.setattr(doctor.sys, "platform", plat)
    c = _by_name(doctor.run_checks())["uv"]
    assert not c["ok"] and cmd in c["detail"] and cmd in c["fix"]


def test_blender_missing_is_optional_not_attention(env):
    """블렌더 실행 파일은 헤드리스 시험에만 필요하다. 못 찾아도 X 가 아니라 `-` 이고, 다음 할 일에 들어가지 않는다."""
    checks = doctor.run_checks()
    c = _by_name(checks)["블렌더 실행 파일"]
    assert not c["ok"] and c["optional"] and "필요 없음" in c["detail"]
    report = doctor.format_report(checks)
    assert f"[- ] 블렌더 실행 파일: {c['detail']}" in report.splitlines()
    attention = next(x for x in report.splitlines() if x.startswith("확인 필요:"))
    assert "블렌더 실행 파일" not in attention


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_report_numbers_next_steps_in_install_order(env, monkeypatch, lang):
    """실패한 필수 항목마다 다음 할 일을 설치 순서대로 번호를 매겨 보여 준다(문서를 한 번 더 열지 않게)."""
    import re
    monkeypatch.setenv("BLENDER_FX_LANG", lang)
    monkeypatch.setattr(doctor.shutil, "which", lambda _: None)

    def refused():
        raise bridge.BlenderError("refused")
    monkeypatch.setattr(bridge, "ping", refused)
    checks = doctor.run_checks()
    lines = doctor.format_report(checks).splitlines()
    head = lines.index(next(x for x in lines if x.startswith(("확인 필요:", "Needs attention:"))))
    steps = lines[head + 1:-1]
    assert [s.split(".", 1)[0].strip() for s in steps] == ["1", "2", "3", "4"]
    assert steps[3].split(". ", 1)[1].startswith(("(선택) ", "(optional) ")) and "claude mcp add" in steps[3]
    assert "uv" in steps[0] and "addon.py" in steps[1] and "Connect to MCP server" in steps[2]
    assert "Install from Disk" in steps[1]
    # 해결법 줄은 실패 항목의 절로 바로(uv → addon·connection 은 한 절), 설치 순서대로
    url = bridge.TROUBLESHOOTING_URL
    assert lines[-1].split(": ", 1)[1] == f"{url}#uv-not-found · {url}#connection-refused"
    if lang == "en":
        assert not re.search(r"[가-힣]", "\n".join(lines[head:])), lines[head:]


def test_connect_step_mentions_port_only_when_changed(env, monkeypatch):
    def refused():
        raise bridge.BlenderError("refused")
    monkeypatch.setattr(bridge, "ping", refused)
    assert "BLENDER_FX_PORT" not in _by_name(doctor.run_checks())["수신기 연결"]["fix"]
    monkeypatch.setenv("BLENDER_FX_PORT", "9999")
    fix = _by_name(doctor.run_checks())["수신기 연결"]["fix"]
    assert "BLENDER_FX_PORT" in fix and "9999" in fix


def test_fix_is_empty_when_ok(env):
    for c in doctor.run_checks():
        if c["ok"]:
            assert c["fix"] == "", c
        elif not c["optional"]:
            assert c["fix"], f"{c['id']}: 실패했는데 다음 할 일이 없음"


def test_mcp_missing(env, monkeypatch):
    def gone(_):
        raise doctor.metadata.PackageNotFoundError("mcp")
    monkeypatch.setattr(doctor.metadata, "version", gone)
    c = _by_name(doctor.run_checks())["mcp 라이브러리"]
    assert not c["ok"] and c["detail"].startswith("설치 안 됨")
    # 안내하는 설치 명령은 실제로 있는 패키지 이름 그대로(없는 extra `[cli]` 는 pip 경고, zsh 에서는 "no matches found" 로 실패)
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    extras = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"].get("optional-dependencies", {})
    for extra in re.findall(r"pip install blender-fx-mcp\[(\w+)\]", c["fix"]):
        assert extra in extras, f"pyproject 에 없는 extra [{extra}] 를 안내함: {c['fix']}"
    assert "pip install blender-fx-mcp" in c["fix"], c["fix"]


# ---- MCP 클라이언트 등록(README 4단계) ----

def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_client_missing_is_optional_with_register_command(env):
    checks = doctor.run_checks()
    c = _by_name(checks)["MCP 클라이언트 등록"]
    assert not c["ok"] and c["optional"] and c["id"] == "client"
    assert f"claude mcp add -s user blender-fx -- {doctor.SERVER_CMD}" in c["fix"]
    assert "client" not in [x["id"] for x in doctor.failed(checks)]


@pytest.mark.parametrize("plat", ["darwin", "linux", "win32"])
@pytest.mark.parametrize("client,rel,text", [
    # Claude Code 사용자 범위(-s user)와 폴더 범위(projects.<폴더>.mcpServers)
    ("Claude Code", ".claude.json", '{"mcpServers": {"blender-fx": {"command": "uvx"}}}'),
    ("Claude Code", ".claude.json", '{"projects": {"/x": {"mcpServers": {"fx": {"args": ["blender-fx-mcp"]}}}}}'),
    ("Claude Code", "<cwd>/.mcp.json", '{"mcpServers": {"blender_fx": {}}}'),
    ("Claude Desktop", "<desktop>/claude_desktop_config.json", (Path(__file__).resolve().parents[1]
                                                               / "examples" / "claude_desktop_config.json").read_text(encoding="utf-8")),
    ("Cursor", ".cursor/mcp.json", (Path(__file__).resolve().parents[1] / "examples" / "cursor-mcp.json").read_text(encoding="utf-8")),
    ("Codex", ".codex/config.toml", (Path(__file__).resolve().parents[1] / "examples" / "codex-config.toml").read_text(encoding="utf-8")),
])
def test_client_found_in_each_config(env, monkeypatch, plat, client, rel, text):
    """examples/ 의 설정을 그대로 붙여 넣은 파일을 각 클라이언트 자리에서 찾는다."""
    # sys.platform 을 바꾸면 Python 3.14 의 shutil.which 가 Linux 에서도 Windows 갈래(_winapi)로 가 터진다
    monkeypatch.setattr(doctor.shutil, "which", lambda _: None)
    monkeypatch.setattr(doctor.sys, "platform", plat)
    home = env / "home"
    desktop = {"darwin": home / "Library" / "Application Support" / "Claude",
               "win32": home / "AppData" / "Roaming" / "Claude"}.get(plat, home / ".config" / "Claude")
    path = Path(rel.replace("<cwd>", str(home)).replace("<desktop>", str(desktop)))
    _write(path if path.is_absolute() else home / path, text)
    c = _by_name(doctor.run_checks())["MCP 클라이언트 등록"]
    assert c["ok"] and c["detail"] == client and c["fix"] == ""


def test_client_other_servers_or_broken_file_is_not_registered(env):
    home = env / "home"
    _write(home / ".claude.json", '{"mcpServers": {"other": {"command": "npx", "args": ["other-mcp"]}}}')
    _write(home / ".cursor" / "mcp.json", "{ 깨진 JSON")
    _write(home / ".codex" / "config.toml", "[mcp_servers.other]\ncommand = 'x'\n")
    assert not _by_name(doctor.run_checks())["MCP 클라이언트 등록"]["ok"]


def test_client_lists_each_registered_once(env):
    home = env / "home"
    _write(home / ".claude.json", '{"mcpServers": {"blender-fx": {}}, "projects": {"/a": {"mcpServers": {"blender-fx": {}}}}}')
    _write(home / ".mcp.json", '{"mcpServers": {"blender-fx": {}}}')
    _write(home / ".cursor" / "mcp.json", '{"mcpServers": {"blender-fx": {}}}')
    assert _by_name(doctor.run_checks())["MCP 클라이언트 등록"]["detail"] == "Claude Code, Cursor"


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_all_ok_but_client_missing_suggests_registering(env, monkeypatch, lang):
    """필수 항목이 모두 OK 여도 등록을 못 찾으면 '모두 정상' 아래에 선택 할 일로 등록 명령을 보여 준다."""
    import re
    monkeypatch.setenv("BLENDER_FX_LANG", lang)
    monkeypatch.setattr(bridge, "addon_files", lambda: ["/addons/blender_mcp.py"])
    monkeypatch.setattr(bridge, "blender_version", lambda: "5.2.0 LTS")
    monkeypatch.setattr(doctor.shutil, "which", lambda _: "/bin/uv")
    lines = doctor.format_report(doctor.run_checks()).splitlines()
    i = lines.index("모두 정상입니다." if lang == "ko" else "Everything looks good.")
    assert lines[i + 1] in ("더 할 수 있는 일:", "You may also:")
    assert lines[i + 2].startswith(("  1. (선택) ", "  1. (optional) "))
    assert "claude mcp add -s user blender-fx" in lines[i + 2] and len(lines) == i + 4
    assert lines[-1] == doctor.first_step()
    if lang == "en":
        assert "-e BLENDER_FX_LANG=en" in lines[i + 2] and not re.search(r"[가-힣]", "\n".join(lines[i:]))
    _write(env / "home" / ".claude.json", '{"mcpServers": {"blender-fx": {}}}')
    assert doctor.format_report(doctor.run_checks()).splitlines()[-2:] == [lines[i], lines[-1]]


# ---- 보고서와 종료 코드 ----

@pytest.mark.parametrize("lang", ["ko", "en"])
def test_all_ok_ends_with_first_render_step(env, monkeypatch, lang):
    """모두 정상이면 README 로 돌아가지 않게 마지막 줄이 첫 렌더로 가는 할 일 하나. 실패가 있으면 붙이지 않는다."""
    import re
    monkeypatch.setenv("BLENDER_FX_LANG", lang)
    ok = [doctor._check("a", True, "x")]
    last = doctor.format_report(ok).splitlines()[-1]
    assert last.startswith(("다음 할 일: ", "Next: ")) and "/first_demo" in last
    assert doctor.FIRST_RENDER_CMD in last
    assert (re.search(r"[가-힣]", last) is None) == (lang == "en")
    # 예제 명령이 실제 예제 docstring 명령과 같고 파일이 있다(이름이 바뀌면 여기서 잡힘)
    root = Path(__file__).resolve().parents[1]
    assert doctor.FIRST_RENDER_CMD in (root / "examples" / "first_render.py").read_text(encoding="utf-8")
    # AI 가 부른 doctor 도구는 AI 가 할 순서를, 도구 이름은 실제 서버 도구로
    ai = doctor.format_report(ok, for_ai=True).splitlines()[-1]
    import asyncio

    from blender_fx_mcp import server
    names = {tool.name for tool in asyncio.run(server.mcp.list_tools())}
    for name in ("make_demo_building", "snapshot", "destroy", "render_preview"):
        assert name in ai and name in names
    assert doctor.FIRST_RENDER_CMD not in ai
    bad = ok + [doctor._check("b", False, "y")]
    assert all(not line.startswith(("다음 할 일: ", "Next: ")) for line in doctor.format_report(bad).splitlines())


def test_report_all_ok_and_attention_line(env, monkeypatch):
    ok = [doctor._check("a", True, "x")]
    assert doctor.format_report(ok).splitlines() == ["[OK] a: x", "모두 정상입니다.", doctor.first_step()]
    bad = ok + [doctor._check("b", False, "y")]
    lines = doctor.format_report(bad).splitlines()
    assert lines[1] == "[X ] b: y"
    assert lines[2:] == ["확인 필요: b. 다음 할 일:", "  1. y", f"해결법: {bridge.TROUBLESHOOTING_URL}"]
    with_fix = ok + [doctor._check("b", False, "y", fix="고치는 법")]
    assert doctor.format_report(with_fix).splitlines()[3] == "  1. 고치는 법"


@pytest.mark.parametrize("failing,code", [
    (None, 0),               # 모두 정상
    ("connection", 0),       # 블렌더를 안 켠 것은 치명적이지 않다
    ("blender", 0),
    ("python", 1),
    ("mcp", 1),
])
@pytest.mark.parametrize("lang", ["ko", "en"])
def test_main_exit_code(monkeypatch, capsys, failing, code, lang):
    monkeypatch.setenv("BLENDER_FX_LANG", lang)
    names = {"python": "python", "mcp": "mcp 라이브러리" if lang == "ko" else "mcp library",
             "connection": "수신기 연결", "blender": "블렌더 실행 파일"}
    checks = [doctor._check(n, key != failing, "d", key) for key, n in names.items()]
    monkeypatch.setattr(doctor, "run_checks", lambda: checks)
    with pytest.raises(SystemExit) as e:
        doctor.main([])
    assert e.value.code == code
    assert "[OK] python: d" in capsys.readouterr().out or failing == "python"


# ---- --json ----

def _fake_checks(monkeypatch, tmp_path, lang):
    """실제 run_checks 를 블렌더·수신기 없이 돌린다(블렌더 못 찾음, 연결 실패)."""
    monkeypatch.setenv("BLENDER_FX_LANG", lang)
    monkeypatch.setenv("BLENDER_FX_OUT", str(tmp_path))
    monkeypatch.setattr(doctor, "find_blender", lambda: None)
    monkeypatch.setattr(bridge, "ADDON_GLOBS", [])
    monkeypatch.setattr(doctor, "client_configs", lambda: [])

    def refused():
        raise bridge.BlenderError("refused")

    monkeypatch.setattr(bridge, "ping", refused)


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_json_matches_text_report(monkeypatch, capsys, tmp_path, lang):
    """--json 과 줄 출력이 같은 항목·같은 결과여야 하고, id 는 언어와 상관없이 같아야 한다."""
    _fake_checks(monkeypatch, tmp_path, lang)
    with pytest.raises(SystemExit) as e:
        doctor.main([])
    text_code, text = e.value.code, capsys.readouterr().out.splitlines()
    with pytest.raises(SystemExit) as e:
        doctor.main(["--json"])
    assert e.value.code == text_code
    data = json.loads(capsys.readouterr().out)
    rows = text[:len(data["checks"])]
    for c, row in zip(data["checks"], rows, strict=True):
        assert doctor.mask_home(row) == f"[{doctor.mark(c)}] {c['name']}: {c['detail']}"  # JSON 은 집 폴더를 가림
    assert [c["id"] for c in data["checks"]] == [
        "python", "blender-fx-mcp", "mcp", "uv", "blender", "addon", "connection", "client", "output", "space"]
    assert data["failed"] == [c["id"] for c in data["checks"] if not c["ok"] and not c["optional"]]
    assert {"addon", "connection"} <= set(data["failed"]) and "blender" not in data["failed"]
    assert next(c for c in data["checks"] if c["id"] == "blender")["optional"] is True
    assert all(c["fix"] for c in data["checks"] if c["id"] in data["failed"])
    assert data["ok"] is False and data["help"] == f"{bridge.TROUBLESHOOTING_URL}#connection-refused" and data["help"] in text[-1]
    rows = {c["id"]: c for c in data["checks"]}
    assert rows["connection"]["help"] == rows["addon"]["help"] == data["help"] and rows["output"]["help"] == ""
    assert data["lang"] == lang and data["blender"] is None
    assert data["blender_fx_mcp"] == __version__
    assert (data["host"], data["port"]) == (bridge.host(), bridge.port())
    assert data["clients"] == []


def test_json_all_ok_has_no_help(monkeypatch, capsys):
    monkeypatch.setattr(doctor, "run_checks", lambda: [doctor._check("python", True, "3.11", "python")])
    monkeypatch.setattr(doctor, "find_blender", lambda: "/opt/blender/blender")
    with pytest.raises(SystemExit) as e:
        doctor.main(["--json"])
    data = json.loads(capsys.readouterr().out)
    assert e.value.code == 0
    assert data["ok"] is True and data["failed"] == [] and data["help"] is None
    assert data["blender"] == "/opt/blender/blender"


def test_unknown_option_is_rejected(capsys):
    with pytest.raises(SystemExit) as e:
        doctor.main(["--jsn"])
    assert e.value.code == 2 and "--jsn" in capsys.readouterr().err


# ---- README 준비 단계 = doctor 순서 ----

def _setup_steps(section: str):
    """README 절에서 `<!-- setup-steps: … -->` 표지 뒤 번호 목록의 `[OK] 이름` 들을 차례로 모은다."""
    import re
    m = re.search(r"<!-- setup-steps: ([\w, ]+) -->\n(.*?)\n\n", section, re.S)
    assert m, "README 준비 단계 표지(<!-- setup-steps: … -->)가 없음"
    ids = [x.strip() for x in m.group(1).split(",")]
    oks = re.findall(r"→ `\[OK\] ([^`]+)`", m.group(2))
    return ids, oks


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_readme_setup_steps_follow_doctor_order(env, monkeypatch, lang):
    """첫 화면의 준비 단계가 doctor 필수 항목(uv → 애드온 → 연결) 순서와 같고, 단계마다 doctor 의 줄 이름을 그대로 쓴다."""
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
    ko, en = readme.split("\n## English\n", 1)
    monkeypatch.setenv("BLENDER_FX_LANG", lang)
    checks = doctor.run_checks()
    ids, oks = _setup_steps(ko if lang == "ko" else en)
    order = [c["id"] for c in checks if c["id"] in ids]
    assert ids == order, f"README 단계 {ids} ≠ doctor 순서 {order}"
    names = {c["id"]: c["name"] for c in checks}
    assert oks == [names[i] for i in ids], f"{lang}: README 의 [OK] 이름 {oks} ≠ doctor {[names[i] for i in ids]}"
    # 순서 시험이 doctor 의 '다음 할 일' 번호와도 맞는지: 모두 실패하면 이 순서로 번호가 매겨진다
    # 마지막 등록 단계(client)는 선택 항목이라 필수 번호 뒤에 "(선택)" 으로 붙는다
    order = [c["id"] for c in doctor.failed([dict(c, ok=False) for c in checks])]
    assert [i for i in order if i in ids] == [i for i in ids if i != "client"]


def test_json_lists_registered_clients(monkeypatch, capsys, tmp_path):
    """--json 의 clients 는 등록이 보인 클라이언트 이름(줄 출력의 client 항목과 같은 값)."""
    _fake_checks(monkeypatch, tmp_path, "en")
    cfg = tmp_path / "mcp.json"
    cfg.write_text(json.dumps({"mcpServers": {"blender-fx": {"command": "uvx"}}}), encoding="utf-8")
    monkeypatch.setattr(doctor, "client_configs", lambda: [("Cursor", str(cfg)), ("Codex", str(tmp_path / "x.toml"))])
    with pytest.raises(SystemExit):
        doctor.main(["--json"])
    data = json.loads(capsys.readouterr().out)
    assert data["clients"] == ["Cursor"]
    assert next(c for c in data["checks"] if c["id"] == "client")["detail"] == "Cursor"


# ---- 깔린 클라이언트에 맞춘 등록 안내·uvx 전체 경로 ----

def _which(found):
    return lambda name: found.get(name)


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_client_fix_names_only_installed_gui_client(env, monkeypatch, lang):
    """Claude Code 가 없고 Cursor 설정 폴더만 있으면 claude 명령 대신 Cursor 설정 파일·예제·uvx 전체 경로를 안내한다."""
    import re
    monkeypatch.setenv("BLENDER_FX_LANG", lang)
    monkeypatch.setattr(doctor.shutil, "which", _which({"uv": "/opt/tools/uv", "uvx": "/opt/tools/uvx"}))
    (env / "home" / ".cursor").mkdir()
    c = next(x for x in doctor.run_checks() if x["id"] == "client")
    assert not c["ok"] and "claude mcp add" not in c["fix"]
    assert c["fix"].startswith(("Cursor 에 등록:", "Register with Cursor:"))
    assert str(env / "home" / ".cursor" / "mcp.json") in c["fix"] and "examples/cursor-mcp.json" in c["fix"]
    assert '"/opt/tools/uvx"' in c["fix"] and c["fix"].endswith(doctor.CLIENT_HELP)
    if lang == "en":
        assert not re.search(r"[가-힣]", c["fix"])


def test_client_fix_cli_client_has_no_full_path(env, monkeypatch):
    # Codex 는 터미널에서 돌아 셸 PATH 를 보므로 전체 경로 안내가 필요 없다
    monkeypatch.setattr(doctor.shutil, "which", _which({"uv": "/opt/tools/uv", "uvx": "/opt/tools/uvx", "codex": "/x/codex"}))
    c = next(x for x in doctor.run_checks() if x["id"] == "client")
    assert c["fix"].startswith("Codex 에 등록:") and "examples/codex-config.toml" in c["fix"] and "/opt/tools/uvx" not in c["fix"]


@pytest.mark.parametrize("found", [{"claude": "/x/claude"}, {}])
def test_client_fix_prefers_claude_code_or_unknown(env, monkeypatch, found):
    # Claude Code 가 있거나, 깔린 클라이언트를 하나도 못 찾으면 README 4단계의 등록 명령 그대로
    if found:
        (env / "home" / ".cursor").mkdir()  # Cursor 도 깔려 있지만 Claude Code 가 우선
    monkeypatch.setattr(doctor.shutil, "which", _which(found))
    c = next(x for x in doctor.run_checks() if x["id"] == "client")
    assert c["fix"].startswith("클로드에 등록: claude mcp add -s user blender-fx")


def test_uv_line_shows_uvx_when_in_another_folder(env, monkeypatch):
    monkeypatch.setattr(doctor.shutil, "which", _which({"uv": "/a/uv", "uvx": "/b/uvx"}))
    assert _by_name(doctor.run_checks())["uv"]["detail"] == "/a/uv (uvx: /b/uvx)"
    monkeypatch.setattr(doctor.shutil, "which", _which({"uv": "/a/uv", "uvx": "/a/uvx"}))
    assert _by_name(doctor.run_checks())["uv"]["detail"] == "/a/uv"


def test_client_examples_exist_and_cover_non_cli_clients():
    root = Path(__file__).resolve().parents[1]
    names = {c for c, _ in doctor.client_configs()}
    assert set(doctor.CLIENT_EXAMPLES) == names - {"Claude Code"}
    assert set(doctor.GUI_CLIENTS) <= set(doctor.CLIENT_EXAMPLES)
    readme = (root / "examples" / "README.md").read_text(encoding="utf-8")
    for f in doctor.CLIENT_EXAMPLES.values():
        assert (root / f).is_file(), f
        assert f"]({f.split('/', 1)[1]})" in readme, f
    assert "which uvx" in readme  # 창 앱의 command 를 전체 경로로 바꾸는 안내


# ---- --issue ----

@pytest.mark.parametrize("home", ["/home/sam", "C:\\Users\\sam"])
def test_mask_home_only_at_path_boundary(monkeypatch, home):
    monkeypatch.setattr(doctor.os.path, "expanduser", lambda p: home if p == "~" else p)
    sep = "\\" if "\\" in home else "/"
    assert doctor.mask_home(f"{home}{sep}blender-fx-output") == f"~{sep}blender-fx-output"
    assert doctor.mask_home(f"[OK] uv: {home}") == "[OK] uv: ~"
    assert doctor.mask_home(f"{home}uel{sep}x") == f"{home}uel{sep}x"  # 다른 사용자 폴더는 그대로
    assert doctor.mask_home(f"'{home}/a' and {home.replace(chr(92), '/')}/b") .count("~") == 2


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_issue_markdown_masks_home_and_matches_report(monkeypatch, capsys, tmp_path, lang):
    monkeypatch.setenv("BLENDER_FX_LANG", lang)
    home = str(tmp_path / "home" / "sam")
    monkeypatch.setattr(doctor.os.path, "expanduser", lambda p: home if p == "~" else p)
    monkeypatch.setattr(doctor, "find_blender", lambda: home + "/apps/blender")
    monkeypatch.setattr(doctor, "registered_clients", lambda: ["Claude Code"])
    checks = [doctor._check("python", True, "3.11", "python"),
              doctor._check("output", True, home + "/blender-fx-output", "output")]
    monkeypatch.setattr(doctor, "run_checks", lambda: checks)
    with pytest.raises(SystemExit) as e:
        doctor.main(["--issue"])
    out = capsys.readouterr().out
    assert e.value.code == 0
    assert home not in out and "sam" not in out, "집 폴더(사용자 이름)가 가려지지 않음"
    assert "| blender-fx-mcp | " + __version__ + " |" in out and "~/apps/blender" in out
    assert "| Claude Code |" in out or "Claude Code |" in out
    assert "[OK] output: ~/blender-fx-output" in out
    assert out.count("```text") == 1 and "<details>" in out and "</details>" in out
    assert f"| {lang} (BLENDER_FX_LANG) |" in out  # 언어와 그 근거(lang_source)


@pytest.mark.parametrize("lang,label", [("ko", "최근 실패한 도구"), ("en", "Last failed tool")])
def test_issue_carries_last_failed_tool(monkeypatch, tmp_path, lang, label):
    """서버가 실패한 도구(이름·문장 첫 줄)를 출력 폴더 last_error.txt 에 남기고, --issue 가 그 한 줄을 표에 붙인다(집 폴더는 ~)."""
    from blender_fx_mcp import server
    monkeypatch.setenv("BLENDER_FX_LANG", lang)
    monkeypatch.setenv("BLENDER_FX_OUT", str(tmp_path / "out"))
    monkeypatch.delenv("BLENDER_FX_HOST", raising=False)
    monkeypatch.setattr(doctor, "registered_clients", lambda: [])
    assert f"| {label} | - |" in doctor.format_issue([]), "실패가 없으면 -"

    server.restore("no|such")   # 스냅샷 없음(블렌더 없이 서버가 막음)
    saved = (tmp_path / "out" / server.LAST_ERROR).read_text(encoding="utf-8")
    assert saved.count("\n") == 1 and saved.split("\t")[1] == "restore", saved
    row = next(r for r in doctor.format_issue([]).splitlines() if r.startswith(f"| {label} |"))
    assert row.startswith(f"| {label} | `restore`: ") and "no_such" in row and row.endswith(") |"), row
    assert "Traceback" not in row and "\t" not in row

    # 집 폴더가 든 실패 문장도 가린다. 표 칸을 깨는 | 는 \| 로
    home = str(tmp_path / "home" / "sam")
    monkeypatch.setattr(doctor.os.path, "expanduser", lambda p: home if p == "~" else p)
    server._record_failure("import_model", f"파일이 없습니다: {home}/a|b.glb\n두 번째 줄")
    out = doctor.format_issue([])
    assert "`import_model`: 파일이 없습니다: ~/a\\|b.glb (" in out and "sam" not in out and "두 번째 줄" not in out


def test_json_carries_last_error_same_as_issue(monkeypatch, capsys, tmp_path):
    """--json 의 last_error 는 --issue 표의 "최근 실패한 도구" 와 같은 값(시각·도구·첫 줄, 집 폴더 ~). 실패가 없으면 null."""
    from blender_fx_mcp import server
    _fake_checks(monkeypatch, tmp_path, "ko")
    monkeypatch.setenv("BLENDER_FX_OUT", str(tmp_path / "out"))

    def json_out():
        with pytest.raises(SystemExit):
            doctor.main(["--json"])
        return json.loads(capsys.readouterr().out)

    assert json_out()["last_error"] is None
    home = str(tmp_path / "home" / "sam")
    monkeypatch.setattr(doctor.os.path, "expanduser", lambda p: home if p == "~" else p)
    server._record_failure("import_model", f"파일이 없습니다: {home}/a|b.glb\n두 번째 줄")
    err = json_out()["last_error"]
    assert err["tool"] == "import_model" and err["message"] == "파일이 없습니다: ~/a|b.glb"
    assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", err["time"]), err
    assert doctor.last_failure() == f"`import_model`: 파일이 없습니다: ~/a\\|b.glb ({err['time']})"


@pytest.mark.parametrize("lang, mark", [("ko", " — 오래됨(7일 넘음), 지금 문제와 다를 수 있음"),
                                        ("en", " — stale (over 7 days old), may not be this problem")])
def test_old_last_error_is_marked_stale(monkeypatch, tmp_path, lang, mark):
    """지난주 실패가 오늘 신고에 섞여 엉뚱한 원인을 쫓지 않게, 7일 넘은 마지막 실패는 --json 에 stale: true, --issue 표에 '오래됨'."""
    from datetime import datetime, timedelta
    monkeypatch.setenv("BLENDER_FX_LANG", lang)
    monkeypatch.setenv("BLENDER_FX_OUT", str(tmp_path))
    now = datetime(2026, 10, 18, 12, 0)
    for age, stale in ((timedelta(days=7), False), (timedelta(days=7, minutes=1), True), (timedelta(0), False)):
        when = (now - age).strftime("%Y-%m-%d %H:%M")
        (tmp_path / "last_error.txt").write_text(f"{when}\trestore\t스냅샷 없음\n", encoding="utf-8")
        assert doctor.last_error(now)["stale"] is stale, age
        assert doctor.last_failure(now) == f"`restore`: 스냅샷 없음 ({when})" + (mark if stale else "")
    # 시각을 못 읽으면 오래됐다고 단정하지 않는다. 기본 now 는 지금 시각
    (tmp_path / "last_error.txt").write_text("어제쯤\trestore\tx\n", encoding="utf-8")
    assert doctor.last_error()["stale"] is False
    (tmp_path / "last_error.txt").write_text("2020-01-01 00:00\trestore\tx\n", encoding="utf-8")
    assert doctor.last_error()["stale"] is True and mark in doctor.format_issue([])


def test_bug_form_says_doctor_issue_already_has_the_error():
    """버그 양식 '무엇이 나왔나' 칸이 doctor --issue 표에 이미 있으면 다시 붙이지 않아도 된다고 한/영으로 말한다."""
    root = Path(__file__).resolve().parents[1]
    form = (root / ".github" / "ISSUE_TEMPLATE" / "bug_report.yml").read_text(encoding="utf-8")
    block = form.split("id: actual", 1)[1].split("- type:", 1)[0]
    assert "최근 실패한 도구" in block and "Last failed tool" in block and "doctor --issue" in block


def test_last_failure_quiet_when_broken_and_record_never_raises(monkeypatch, tmp_path):
    from blender_fx_mcp import server
    monkeypatch.setenv("BLENDER_FX_OUT", str(tmp_path))
    (tmp_path / "last_error.txt").write_text("줄 하나뿐\n", encoding="utf-8")
    assert doctor.last_failure() is None
    (tmp_path / "last_error.txt").write_bytes(b"\xff\xfe\t\t")
    assert doctor.last_failure() is None

    def broken():
        raise OSError("read-only")
    monkeypatch.setattr(server, "out_root", broken)
    assert fail_text(server._fail(bridge.BlenderError("Something odd."))).endswith("Something odd.")   # 못 써도 결과는 그대로


def test_issue_and_json_are_exclusive(capsys):
    with pytest.raises(SystemExit) as e:
        doctor.main(["--json", "--issue"])
    assert e.value.code == 2 and "--issue" in capsys.readouterr().err


# ---- 새 판 알림 ----

class _Resp:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _pypi(monkeypatch, body=None, exc=None):
    calls = []

    def fake(url, timeout=None):
        calls.append((url, timeout))
        if exc:
            raise exc
        return _Resp(body)

    monkeypatch.delenv("BLENDER_FX_NO_UPDATE_CHECK", raising=False)
    monkeypatch.setattr(doctor.urllib.request, "urlopen", fake)
    return calls


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_update_check_newer_release(monkeypatch, lang):
    monkeypatch.setenv("BLENDER_FX_LANG", lang)
    monkeypatch.setattr(doctor, "__version__", "0.7.0")
    calls = _pypi(monkeypatch, json.dumps({"info": {"version": "0.8.1"}}).encode())
    c = doctor._update_check()
    assert calls == [(doctor.PYPI_JSON, 2.0)]
    assert c["id"] == "update" and c["optional"] and not c["ok"]
    assert "0.8.1" in c["detail"] and "0.7.0" in c["detail"]
    assert "uv cache clean blender-fx-mcp" in c["fix"] and "BLENDER_FX_NO_UPDATE_CHECK=1" in c["fix"]


@pytest.mark.parametrize("latest", ["0.7.0", "0.6.9"])
def test_update_check_up_to_date(monkeypatch, latest):
    monkeypatch.setattr(doctor, "__version__", "0.7.0")
    _pypi(monkeypatch, json.dumps({"info": {"version": latest}}).encode())
    c = doctor._update_check()
    assert c["ok"] and c["fix"] == "" and latest in c["detail"]


@pytest.mark.parametrize("body, exc", [
    (None, TimeoutError("slow")), (None, OSError("offline")), (b"not json", None),
    (json.dumps({"info": {}}).encode(), None), (json.dumps({"info": {"version": "1.0rc1"}}).encode(), None),
    (json.dumps({"info": {"version": "0.7.0.post1"}}).encode(), None),  # 숫자 판이 아니면 알리지 않음
])
def test_update_check_is_quiet_on_failure(monkeypatch, body, exc):
    _pypi(monkeypatch, body, exc)
    assert doctor._update_check() is None


def test_update_check_can_be_turned_off_and_is_cli_only(monkeypatch, env):
    calls = _pypi(monkeypatch, json.dumps({"info": {"version": "9.9.9"}}).encode())
    monkeypatch.setenv("BLENDER_FX_NO_UPDATE_CHECK", "1")
    assert doctor._update_check() is None and calls == []
    monkeypatch.delenv("BLENDER_FX_NO_UPDATE_CHECK")
    ids = [c["id"] for c in doctor.run_checks()]
    assert ids[:3] == ["python", "blender-fx-mcp", "update"]
    assert "update" not in [c["id"] for c in doctor.run_checks(clients=False)]  # MCP doctor 도구는 묻지 않음
    # 새 판이 있어도 선택 항목이라 종료 코드·"확인 필요"에 들어가지 않는다
    assert "update" not in [c["id"] for c in doctor.failed(doctor.run_checks())]


@pytest.mark.parametrize("home", ["/home/sam", "C:\\Users\\sam"])
def test_mask_home_punctuation_and_json(monkeypatch, home):
    monkeypatch.setattr(doctor.os.path, "expanduser", lambda p: home if p == "~" else p)
    for tail in (":", ",", ".", ";", "|", ")"):
        assert doctor.mask_home(f"cannot write to {home}{tail} denied") == f"cannot write to ~{tail} denied"
    assert doctor.mask_home(f"{home}-old") == f"{home}-old" and doctor.mask_home(f"{home}2") == f"{home}2"
    escaped = json.dumps({"p": home + ("\\x" if "\\" in home else "/x")})
    assert "sam" not in doctor.mask_home(escaped), escaped


def test_json_report_masks_home(monkeypatch, capsys, tmp_path):
    home = str(tmp_path / "sam")
    monkeypatch.setattr(doctor.os.path, "expanduser", lambda p: home if p == "~" else p)
    monkeypatch.setattr(doctor, "find_blender", lambda: home + "/apps/blender")
    monkeypatch.setattr(doctor, "run_checks", lambda: [doctor._check("output", True, home + "/out", "output")])
    with pytest.raises(SystemExit):
        doctor.main(["--json"])
    data = json.loads(capsys.readouterr().out)
    assert data["blender"] == "~/apps/blender" and data["checks"][0]["detail"] == "~/out"


def test_mask_home_skips_root_home(monkeypatch):
    """집 폴더가 / 이면(컨테이너 root 등) 모든 경로를 ~ 로 바꾸지 않게 그대로 둔다."""
    monkeypatch.setattr(doctor.os.path, "expanduser", lambda p: "/" if p == "~" else p)
    assert doctor.mask_home("/usr/bin/blender") == "/usr/bin/blender"


def test_every_help_anchor_is_a_troubleshooting_heading():
    """doctor 가 실패 항목마다 가리키는 절(#앵커)이 해결법 문서에 실제로 있다. 절 제목을 바꾸면 여기서 걸린다."""
    from test_docs_links import anchors
    doc = Path(__file__).resolve().parents[1] / "docs" / "troubleshooting.md"
    assert set(doctor.HELP_ANCHORS.values()) <= anchors(doc)
    assert doctor.CLIENT_HELP == doctor.help_url("client")


def test_help_anchors_name_real_check_ids(env, monkeypatch):
    """앵커 표의 키가 실제 점검 id(+ 새 판 알림 update)다. 오타 난 id 는 조용히 문서 첫머리로 떨어진다."""
    monkeypatch.setattr(bridge, "ping", lambda: None)
    ids = {c["id"] for c in doctor.run_checks(updates=False)} | {"update"}
    assert set(doctor.HELP_ANCHORS) <= ids


@pytest.mark.parametrize("cid,anchor", [("uv", "#uv-not-found"), ("client", "#tools-not-visible-in-the-client"),
                                        ("output", "#output-folder-not-writable"), ("python", "")])
def test_help_url_per_check(cid, anchor):
    assert doctor.help_url(cid) == bridge.TROUBLESHOOTING_URL + anchor
