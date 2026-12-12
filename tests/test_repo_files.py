# 저장소 안내 파일(이슈 양식 등) 점검. 블렌더 없이 돈다.
import collections
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import tool_text

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / ".github" / "ISSUE_TEMPLATE"


FORMS = {"bug_report.yml": "bug", "feature_request.yml": "enhancement", "question.yml": "question"}


def _form(name):
    # PyYAML 없이 읽는다: 이 양식들은 `  - type:` 로 칸을 나누는 고정 모양만 쓴다.
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    head, _, body = text.partition("\nbody:\n")
    blocks = re.split(r"^  - type: ", body, flags=re.M)[1:]
    fields = {}
    for b in blocks:
        kind = b.split("\n", 1)[0].strip()
        m = re.search(r"^    id: ([\w-]+)$", b, re.M)
        if kind == "markdown":
            continue
        assert m, f"{name}: {kind} 칸에 id 가 없음"
        assert m.group(1) not in fields, f"{name}: id 중복 {m.group(1)}"
        req = re.search(r"^      required: (true|false)$", b, re.M)
        fields[m.group(1)] = (kind, req and req.group(1) == "true", b)
    return text, head, fields


def _bug_form():
    return _form("bug_report.yml")


def test_issue_templates_are_forms_only():
    # .md 와 .yml 이 같이 있으면 GitHub 가 두 양식을 다 보여 준다. 양식은 모두 YAML 폼으로 받는다.
    assert sorted(p.name for p in TEMPLATES.glob("*.md")) == []
    assert sorted(p.name for p in TEMPLATES.glob("*.yml") if p.name != "config.yml") == sorted(FORMS)


@pytest.mark.parametrize("name", sorted(FORMS))
def test_form_header(name):
    text, head, _ = _form(name)
    assert "\t" not in text, "YAML 에 탭 문자"
    for key in ("name", "description", "labels"):
        assert re.search(rf"^{key}: \S", head, re.M), key
    assert re.search(rf'^labels: \["{FORMS[name]}"\]$', head, re.M)
    assert " / " in re.search(r"^name: (.+)$", head, re.M).group(1), "한/영 이름이 아님"


@pytest.mark.parametrize("name", sorted(FORMS))
def test_form_fields_are_well_formed_and_bilingual(name):
    _, _, fields = _form(name)
    assert any(req for _, req, _ in fields.values()), "필수 칸이 하나도 없음"
    for k, (kind, _, b) in fields.items():
        assert kind in {"input", "textarea", "dropdown", "checkboxes"}, (k, kind)
        label = re.search(r"^      label: (.+)$", b, re.M)
        assert label, f"{k}: label 없음"
        if k != "os":
            assert " / " in label.group(1), f"{k}: 한/영 label 이 아님 ({label.group(1)})"
        if kind == "dropdown":
            assert re.search(r"^      options:\n(        - .+\n)+", b, re.M), f"{k}: options 없음"


def _options(block):
    return re.findall(r"^        - (.+)$", block, re.M)


def test_form_common_fields_match_docs():
    """양식들의 공통 칸이 문서와 같아야 한다: 클라이언트 선택지 = examples/README 표(+ 기타),
    블렌더 판 placeholder = SUPPORT 의 지원 판, OS 선택지 = SUPPORT·CI 가 지원하는 OS. 하나가 바뀌면 같이 바꾼다."""
    ex = (ROOT / "examples" / "README.md").read_text(encoding="utf-8")
    clients = re.findall(r"^\| ([^|`]+?) \| [^|]+ \| [^|]+ \|$", ex, re.M)
    clients = [c for c in clients if c not in ("클라이언트 / Client",) and not c.startswith("---")]
    assert len(clients) >= 4 and "Claude Code" in clients, clients
    support = (ROOT / "SUPPORT.md").read_text(encoding="utf-8")
    supported = re.search(r"^\| 블렌더 / Blender \| ([\d.]+) LTS \| 지원", support, re.M).group(1)
    seen = {"client": 0, "blender-version": 0}
    for name in FORMS:
        _, _, fields = _form(name)
        if "client" in fields:
            seen["client"] += 1
            opts = _options(fields["client"][2])
            assert opts[-1] == "기타 / Other", (name, opts)
            assert sorted(opts[:-1]) == sorted(clients), f"{name}: 클라이언트 선택지 {opts[:-1]} ≠ examples/README {clients}"
        if "blender-version" in fields:
            seen["blender-version"] += 1
            ph = re.search(r'^      placeholder: "(.+)"$', fields["blender-version"][2], re.M).group(1)
            assert ph.startswith(supported + ".") and ph.endswith("LTS"), f"{name}: placeholder {ph} ≠ 지원 판 {supported} LTS"
    assert seen == {"client": 3, "blender-version": 2}, seen
    _, _, bug = _bug_form()
    oses = _options(bug["os"][2])
    assert oses[-1] == "기타 / Other"
    os_row = re.search(r"^\| 운영체제 / OS \| (.+?) \|", support, re.M).group(1)
    for family in os_row.split("·"):
        assert any(o.startswith(family) for o in oses), f"버그 양식 OS 선택지에 {family} 없음"
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "macos-latest" in ci and "windows-latest" in ci and "ubuntu-latest" in ci


def test_bug_form_required_fields():
    _, _, fields = _bug_form()
    required = {k for k, (_, req, _) in fields.items() if req}
    assert {"doctor", "blender-version", "os", "client", "repro", "actual"} <= required


def test_question_form_required_fields():
    text, _, fields = _form("question.yml")
    required = {k for k, (_, req, _) in fields.items() if req}
    assert required == {"goal", "tried"}
    assert "docs/recipes.md" in text and "docs/troubleshooting.md" in text
    assert "`--json`" in fields["doctor"][2]
    support = (ROOT / "SUPPORT.md").read_text(encoding="utf-8")
    assert "issues/new?template=question.yml" in support
    assert "[질문]" not in support, "제목 머리말 안내 대신 양식으로"


def test_feature_form_required_fields():
    text, _, fields = _form("feature_request.yml")
    required = {k for k, (_, req, _) in fields.items() if req}
    assert {"goal", "prompt", "workaround"} <= required
    assert "docs/recipes.md" in text
    support = (ROOT / "SUPPORT.md").read_text(encoding="utf-8")
    assert "issues/new?template=feature_request.yml" in support


def test_bug_form_asks_for_repro_info():
    text, _, fields = _bug_form()
    for needed in ("blender-fx-doctor", "Blender version", "BLENDER_FX_LANG", "SECURITY.md"):
        assert needed in text
    # --json 안내는 doctor 칸 안에, 실제로 있는 옵션이어야 한다
    assert "`--json`" in fields["doctor"][2]
    assert '"--json"' in (ROOT / "src" / "blender_fx_mcp" / "doctor.py").read_text(encoding="utf-8")
    langs = re.findall(r"^        - (\w+)$", fields["lang"][2], re.M)
    assert langs == ["ko", "en"]  # i18n.t 가 고르는 두 언어


def test_bug_form_doctor_issue_renders_as_markdown():
    """`--issue` 는 표·접기(<details>)가 든 마크다운이다. `render:` 가 있으면 GitHub 가 코드 블록 안 글자로 보여 주므로
    doctor 칸은 render 없이 받고, `--json` 은 render: json 인 별도 선택 칸에 받는다."""
    from blender_fx_mcp import doctor
    _, _, fields = _bug_form()
    kind, required, block = fields["doctor"]
    assert kind == "textarea" and required and "render:" not in block, "doctor 칸은 render 없이(표가 보이게)"
    assert "blender-fx-doctor --issue" in block
    kind, required, block = fields["doctor-json"]
    assert kind == "textarea" and not required and "render: json" in block
    out = doctor.format_issue([])
    assert out.startswith("### ") and "| blender-fx-mcp |" in out and "<details>" in out
    _, _, fields = _form("question.yml")
    assert "render:" not in fields["doctor"][2] and "--issue" in fields["doctor"][2]


def test_issue_config_links():
    text = (TEMPLATES / "config.yml").read_text(encoding="utf-8")
    assert re.search(r"^blank_issues_enabled: (true|false)$", text, re.M)
    urls = re.findall(r"^\s+url: (\S+)$", text, re.M)
    assert urls and all(u.startswith("https://github.com/choisam4u-creator/blender-fx-mcp/") for u in urls)
    # 링크가 저장소 안 파일을 가리키면 그 파일이 있어야 한다
    for u in urls:
        if "/blob/main/" in u:
            assert (ROOT / u.split("/blob/main/", 1)[1]).is_file(), u


def test_security_policy_has_private_reporting_and_port_warning():
    text = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert "/security/advisories/new" in text
    assert "9876" in text and "BLENDER_FX_HOST" in text


def test_security_port_matches_bridge_default(monkeypatch):
    from blender_fx_mcp import bridge
    monkeypatch.delenv("BLENDER_FX_PORT", raising=False)
    monkeypatch.delenv("BLENDER_FX_HOST", raising=False)
    text = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert f"{bridge.host()}:{bridge.port()}" in text


def test_code_of_conduct_present():
    text = (ROOT / "CODE_OF_CONDUCT.md").read_text(encoding="utf-8")
    assert "Contributor Covenant" in text and "2.1" in text


def _server_tools():
    src = (ROOT / "src" / "blender_fx_mcp" / "server.py").read_text(encoding="utf-8")
    return re.findall(r"@mcp\.tool\([^)]*\)\s*\ndef (\w+)\(", src)


def _readme_section(title):
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    assert m, f"README 에 '## {title}' 절이 없음"
    return m.group(1)


@pytest.mark.parametrize("title", ["도구 목록", "English"])
def test_readme_tool_tables_cover_every_tool(title):
    """README 의 도구 표(한국어·영어)에 server.py 의 MCP 도구가 빠짐없이 있어야 한다."""
    tools = _server_tools()
    assert len(tools) >= 30
    section = _readme_section(title)
    listed = set(re.findall(r"^\| (.+?) \|", section, re.M))
    names = {n for cell in listed for n in re.findall(r"`(\w+)`", cell)}
    missing = [t for t in tools if t not in names]
    assert not missing, f"README '{title}' 표에 없는 도구: {missing}"


def test_readme_english_section_is_self_contained():
    """해외 사용자가 한국어 없이 설치·첫 명령까지 갈 수 있어야 한다."""
    section = _readme_section("English")
    assert not re.search(r"[가-힣]", section), "영어 절에 한글이 섞여 있음"
    for needed in ("blender-fx-doctor", "claude mcp add", "BLENDER_FX_LANG=en", "Connect to MCP server", "SECURITY.md"):
        assert needed in section, needed
    assert "(#english)" in (ROOT / "README.md").read_text(encoding="utf-8")


def test_dependabot_watches_uv_and_actions():
    """의존성(uv.lock)과 워크플로 액션 판이 주 1회 갱신 PR 로 들어와야 한다."""
    text = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    assert re.search(r"^version: 2$", text, re.M)
    ecosystems = re.findall(r'package-ecosystem: "([^"]+)"', text)
    assert set(ecosystems) == {"uv", "github-actions"}
    assert text.count('interval: "weekly"') == len(ecosystems)
    assert (ROOT / "uv.lock").is_file()


def test_pull_request_template_matches_contributing():
    """PR 양식의 확인 칸이 CONTRIBUTING 절차(ruff·pytest·한/영 문장·README 도구 표)를 빠뜨리지 않아야 한다."""
    text = (ROOT / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
    contributing = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    for cmd in ("uvx ruff@0.15.20 check .", "uv run pytest -q"):
        assert cmd in text and cmd in contributing, cmd
    for needed in ("L(", "t(", "run_guarded(main)", "STEPS", "## 도구 목록", "## English", "app_only", "CHANGELOG.md"):
        assert needed in text, needed
    assert len(re.findall(r"^- \[ \] ", text, re.M)) >= 6


def _badges():
    head = (ROOT / "README.md").read_text(encoding="utf-8").split("\n> ", 1)[0]
    return re.findall(r"\[!\[([^\]]*)\]\(([^)]+)\)\]\(([^)]+)\)", head)


def test_readme_badges_match_repo():
    """README 맨 위 배지가 실제 워크플로·라이선스·지원 파이썬 판과 맞아야 한다."""
    badges = _badges()
    assert len(badges) >= 3, "README 첫 화면에 배지(CI·라이선스·Python)가 없음"
    workflows = ROOT / ".github" / "workflows"
    for _alt, img, link in badges:
        m = re.search(r"/actions/workflows/([\w.-]+\.yml)/badge\.svg", img)
        if m:
            assert (workflows / m.group(1)).is_file(), m.group(1)
            assert img.startswith("https://github.com/choisam4u-creator/blender-fx-mcp/")
            assert link.endswith(f"/actions/workflows/{m.group(1)}")
        elif not link.startswith("http"):
            assert (ROOT / link).is_file(), link
    alts = " ".join(a for a, _, _ in badges)
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    lic = re.search(r'^license = "([^"]+)"$', pyproject, re.M).group(1)
    assert lic in alts and lic in (ROOT / "LICENSE").read_text(encoding="utf-8")
    vers = re.findall(r"Programming Language :: Python :: (3\.\d+)\"", pyproject)
    assert f"{vers[0]}–{vers[-1]}" in alts, f"Python 배지가 분류자 {vers[0]}–{vers[-1]} 와 다름"


def test_ci_reports_server_coverage_without_recipes():
    """CI 서버 시험이 커버리지를 내고, 블렌더 안에서만 도는 레시피는 측정에서 빠져야 한다."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert re.search(r"pytest .*--cov .*markdown-append:\$\{GITHUB_STEP_SUMMARY\}\"", ci)
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "pytest-cov" in pyproject
    assert re.search(r'^omit = \[.*recipes/\*.*\]$', pyproject, re.M)
    # CI 가 돌리는 시험 파일이 모두 실제로 있어야 한다
    for name in re.findall(r"tests/(test_\w+\.py)", ci):
        assert (ROOT / "tests" / name).is_file(), name


def _ignored(text):
    return set(re.findall(r"--ignore=tests/(test_\w+\.py)", text))


def test_ci_runs_every_test_file_except_blender_only_recipes():
    """CI 서버 시험은 파일을 손으로 적지 않고, 블렌더가 있어야 하는 레시피 시험 파일만 뺀다(새 시험 파일이 CI 에서 빠지지 않게)."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    run = next(line for line in ci.splitlines() if "--cov " in line)
    assert re.search(r"pytest -q tests --ignore=", run), "CI 는 tests/ 전체를 돌리고 --ignore 로만 빼야 함"
    listed = set(re.findall(r"tests/(test_\w+\.py)", run)) - _ignored(run)
    assert not listed, f"CI 가 시험 파일을 손으로 적음: {sorted(listed)}"
    blender_only = {
        p.name for p in (ROOT / "tests").glob("test_*.py")
        if re.search(r"^pytestmark = pytest\.mark\.skipif\(BLENDER is None", p.read_text(encoding="utf-8"), re.M)
    }
    assert blender_only, "블렌더 전용 시험 파일을 찾지 못함"
    assert _ignored(run) == blender_only, (
        f"CI 가 빼는 파일 {sorted(_ignored(run))} 과 블렌더 전용 시험 파일 {sorted(blender_only)} 이 다름"
    )


def test_contributing_coverage_command_matches_ci():
    """CONTRIBUTING 의 커버리지 명령(한/영)이 CI 와 같은 파일을 빼야 한다."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    run = next(line for line in ci.splitlines() if "--cov " in line)
    text = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if "--cov" in line and "pytest" in line]
    assert len(lines) >= 2, "CONTRIBUTING 에 한/영 커버리지 명령이 모두 있어야 함"
    for line in lines:
        assert "pytest -q tests --ignore=" in line, line
        assert _ignored(line) == _ignored(run), f"CONTRIBUTING 의 --ignore 목록이 ci.yml 과 다름: {line[:80]}"


def test_coverage_artifacts_are_ignored():
    """`pytest --cov` 가 남기는 .coverage 는 기기마다 다른 SQLite 파일이라 저장소에 들어가면 안 된다."""
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".coverage" in ignored and "htmlcov/" in ignored


# 작업(job) 단위로만, 이 목록의 쓰기 권한만 허용한다. 나머지 워크플로는 write 가 한 글자도 없어야 한다.
JOB_WRITE_PERMISSIONS = {
    "stale.yml": {"issues: write"},
    "scorecard.yml": {"security-events: write", "id-token: write"},
    "codeql.yml": {"security-events: write"},
    "greet.yml": {"issues: write", "pull-requests: write"},
    # PyPI 신뢰 게시(OIDC)는 publish 잡에만, 빌드 출처 증명은 attest 잡에만, 릴리스 초안은 release-draft 잡에만
    # — test_release_workflow_publish_only_uploads_artifact 가 잡 단위로 본다
    "release.yml": {"id-token: write", "contents: write", "attestations: write"},
}
# 같은 쓰기 권한을 여러 잡이 따로 받는 수(그 밖은 한 번만): release.yml 의 OIDC 는 publish(PyPI)와 attest(증명 서명)
JOB_WRITE_REPEATS = {"release.yml": {"id-token: write": 2}}


@pytest.mark.parametrize("path", sorted((ROOT / ".github" / "workflows").glob("*.yml")), ids=lambda p: p.name)
def test_workflow_top_level_permissions_read_only(path):
    text = path.read_text(encoding="utf-8")
    # 최상위(들여쓰기 없는) permissions 가 jobs 보다 먼저 있고, 쓰기 권한이 없어야 한다
    m = re.search(r"^permissions:\n((?:[ \t]+.*\n)+)", text, re.M)
    assert m, f"{path.name}: 최상위 permissions 가 없음"
    assert text.index("\npermissions:") < text.index("\njobs:")
    assert "contents: read" in m.group(1) and "write" not in m.group(1)
    allowed = JOB_WRITE_PERMISSIONS.get(path.name, set())
    writes = re.findall(r"^\s+([\w-]+: write)$", text, re.M)
    want = collections.Counter(dict.fromkeys(allowed, 1)) | collections.Counter(JOB_WRITE_REPEATS.get(path.name, {}))
    assert collections.Counter(writes) == want, f"{path.name}: 허용 밖 write 권한 {writes}"
    assert text.count("write") == len(writes), f"{path.name}: permissions 밖에 write 가 있음"
    blocks = re.findall(r"^    permissions:\n((?:      .*\n)+)", text, re.M)
    for perm in writes:  # 쓰기 권한은 작업 안 permissions 블록에만(작업이 여럿이면 그중 하나)
        assert any(perm in b for b in blocks), f"{path.name}: {perm} 이 작업 단위 permissions 에 없음"


def _job_bodies(text):
    """jobs: 아래 잡 이름 → 그 잡 본문(들여쓰기 2칸 잡 기준)."""
    jobs = text[text.index("\njobs:\n") + len("\njobs:\n"):]
    parts = re.split(r"^  ([\w-]+):\n", jobs, flags=re.M)
    return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}


def test_ci_lint_checks_workflows_with_pinned_actionlint():
    """CI lint 잡이 판을 고정한 actionlint 로 .github/workflows 를 모두 본다(release.yml 은 태그 때만 돌아 그전에 오류를 알 길이 없음)."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    lint = _job_bodies(ci)["lint"]
    runs = re.findall(r"^      - run: (.*actionlint.*)$", lint, re.M)
    assert runs, "ci.yml lint 잡에 actionlint 단계가 없음"
    assert all(re.search(r"actionlint-py@\d+\.\d+\.\d+\.\d+ actionlint$", r) for r in runs), f"판 고정·경로 인자 없이(전체 워크플로): {runs}"


def test_ci_lint_runs_pinned_zizmor_and_checkouts_drop_credentials():
    """CI lint 잡이 판을 고정한 zizmor 로 워크플로 보안을 보고, 모든 checkout 이 토큰을 남기지 않는다(zizmor artipacked).
    greet.yml 의 pull_request_target 은 근거 주석과 함께 그 줄에서만 끈다."""
    wf = ROOT / ".github" / "workflows"
    lint = _job_bodies((wf / "ci.yml").read_text(encoding="utf-8"))["lint"]
    runs = re.findall(r"^      - run: (.*zizmor.*)$", lint, re.M)
    assert len(runs) == 1, f"ci.yml lint 잡에 zizmor 단계가 하나 있어야 함: {runs}"
    assert re.fullmatch(r"uvx zizmor@\d+\.\d+\.\d+ --offline \.github/workflows", runs[0]), runs
    for path in sorted(wf.glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        steps = re.findall(r"^      - uses: actions/checkout@.*\n((?:        .*\n)*)", text, re.M)
        assert all("persist-credentials: false" in s for s in steps), f"{path.name}: checkout 에 persist-credentials: false 가 없음"
    greet = (wf / "greet.yml").read_text(encoding="utf-8")
    assert re.search(r"^  pull_request_target:  # zizmor: ignore\[dangerous-triggers\]$", greet, re.M)
    assert "zizmor: ignore" not in "".join(p.read_text(encoding="utf-8") for p in wf.glob("*.yml") if p.name != "greet.yml")
    assert not re.search(r"^      - (run|uses: actions/checkout)", greet.split("jobs:", 1)[1], re.M), "greet.yml 은 코드를 받거나 실행하지 않아야 끈 근거가 맞음"


def test_triage_workflow_only_reads_and_writes_the_summary():
    """triage.yml: 주 1회(와 손으로) scripts/triage_report.py 를 읽기 권한만으로 돌려 결과를 잡 요약에만 쓴다(댓글·라벨 없음)."""
    text = (ROOT / ".github" / "workflows" / "triage.yml").read_text(encoding="utf-8")
    on = re.search(r"^on:\n((?:[ \t]+.*\n)+)", text, re.M).group(1)
    assert re.fullmatch(r'  schedule:\n    - cron: "[\d ]+\* \* \d"\n  workflow_dispatch:\n', on), f"진입점은 주간 schedule·workflow_dispatch 만: {on!r}"
    jobs = _job_bodies(text)
    assert list(jobs) == ["first-reply"], list(jobs)
    m = re.search(r"^    permissions:\n((?:      .*\n)+)", jobs["first-reply"], re.M)
    assert m and m.group(1) == "      actions: read\n      contents: read\n      issues: read\n      pull-requests: read\n", m and m.group(1)
    assert "write" not in text and "persist-credentials: false" in text
    assert re.findall(r"uses: ([\w-]+/[\w-]+)@", text) == ["actions/checkout"]
    run = text.split("run: |\n", 1)[1]
    assert 'python3 scripts/triage_report.py --repo "${GITHUB_REPOSITORY}"' in run and '>> "${GITHUB_STEP_SUMMARY}"' in run
    assert "${{" not in run, "run 에 표현식을 넣지 않는다(토큰은 env 로만)"
    for forbidden in ("gh issue", "gh pr", "--method", "-X ", "--include-own"):
        assert forbidden not in run, f"triage.yml 은 읽기만: {forbidden}"
    assert "GH_TOKEN: ${{ github.token }}" in text


def test_release_workflow_publish_only_uploads_artifact():
    """release.yml: 태그 v* 로만 돌고, build 는 읽기 권한으로 점검·빌드하고, publish 는 id-token 만 받아
    build 의 결과물만 올린다(저장소 코드를 받거나 실행하지 않음)."""
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    on = re.search(r"^on:\n((?:[ \t]+.*\n)+)", text, re.M).group(1)
    assert re.fullmatch(r'  push:\n    tags: \["v\*"\]\n', on), f"진입점은 tag push 'v*' 만: {on!r}"
    jobs = _job_bodies(text)
    assert set(jobs) == {"build", "publish", "attest", "release-draft"}, sorted(jobs)

    build = jobs["build"]
    assert re.search(r"^    permissions:\n      contents: read\n    steps:", build, re.M), "build 권한은 contents: read 만"
    assert "persist-credentials: false" in build
    # 태그와 pyproject 판 일치는 release_check.py --tag 한 곳의 규칙으로(Mac 에서 태그 전에 같은 명령)
    assert 'scripts/release_check.py --tag "${GITHUB_REF_NAME}"\n' in build, "태그와 pyproject 판 일치 확인"
    assert "${{" not in build, "run 에 표현식을 넣지 않는다(태그 이름 주입 방지, 환경 변수로 읽음)"
    for step in ("uv build", "scripts/release_check.py --dist dist", "actions/upload-artifact@",
                 'scripts/release_notes.py "${GITHUB_REF_NAME}" > notes/notes.md'):
        assert step in build, f"build 에 {step.strip()} 단계가 없음"
    # 노트는 dist 와 다른 artifact(dist/ 의 모든 파일이 PyPI 로 가므로)
    assert re.findall(r"name: ([\w-]+)\n          path: ([\w/]+)", build) == [("dist", "dist/"), ("release-notes", "notes/")]

    publish = jobs["publish"]
    assert "    needs: build\n" in publish and "    environment: pypi\n" in publish
    m = re.search(r"^    permissions:\n((?:      .*\n)+)", publish, re.M)
    assert m and m.group(1) == "      id-token: write\n", "publish 권한은 id-token: write 하나만"
    uses = re.findall(r"uses: ([\w-]+/[\w-]+)@", publish)
    assert uses == ["actions/download-artifact", "pypa/gh-action-pypi-publish"], uses
    assert "run:" not in publish and "checkout" not in publish, "publish 는 저장소 코드를 받거나 실행하지 않는다"

    # 빌드 출처 증명: build 의 파일만 내려받아 서명(OIDC + 증명 쓰기)하고, 서명 묶음을 릴리스용 artifact 로
    attest = jobs["attest"]
    assert "    needs: build\n" in attest and "environment:" not in attest
    m = re.search(r"^    permissions:\n((?:      .*\n)+)", attest, re.M)
    assert m and m.group(1) == "      contents: read\n      id-token: write\n      attestations: write\n", m and m.group(1)
    uses = re.findall(r"uses: ([\w-]+/[\w-]+)@", attest)
    assert uses == ["actions/download-artifact", "actions/attest-build-provenance", "actions/upload-artifact"], uses
    assert "subject-path: dist/*\n" in attest and "checkout" not in attest and "uv " not in attest
    assert ".intoto.jsonl" in attest and "${{" not in attest.split("run: |", 1)[1], "run 에 표현식 대신 환경 변수"
    assert re.findall(r"name: ([\w-]+)\n          path: ([\w/]+)", attest) == [("dist", "dist/"), ("provenance", "provenance/")]

    # 릴리스 초안: 게시·증명 뒤, contents: write 하나만, 저장소 코드 없이 build 의 노트·파일과 서명 묶음으로 초안(--draft)만
    draft = jobs["release-draft"]
    assert "    needs: [publish, attest]\n" in draft and "environment:" not in draft
    m = re.search(r"^    permissions:\n((?:      .*\n)+)", draft, re.M)
    assert m and m.group(1) == "      contents: write\n", "release-draft 권한은 contents: write 하나만"
    uses = re.findall(r"uses: ([\w-]+/[\w-]+)@", draft)
    assert uses == ["actions/download-artifact"] * 3, uses
    assert "checkout" not in draft and "uv " not in draft and "python" not in draft, "release-draft 는 저장소 코드를 받거나 실행하지 않는다"
    run = draft.split("run: >-\n", 1)[1]
    assert "gh release create" in run and "--draft" in run and "--verify-tag" in run and "${{" not in run
    assert "--notes-file notes/notes.md" in run and " dist/* provenance/*" in run
    assert "    permissions:\n      contents: read\n" in build and "contents: write" not in build + publish


@pytest.mark.parametrize("path", sorted((ROOT / ".github" / "workflows").glob("*.yml")), ids=lambda p: p.name)
def test_workflow_actions_pinned_to_sha(path):
    """외부 액션은 40자 커밋 SHA 로 고정하고 판 주석을 단다(OpenSSF Scorecard Pinned-Dependencies).
    태그는 옮겨질 수 있다. dependabot 은 SHA 와 판 주석을 함께 올린다."""
    uses = re.findall(r"^\s*-?\s*uses:\s*(.+)$", path.read_text(encoding="utf-8"), re.M)
    assert uses, f"{path.name}: uses 가 없음"
    for u in uses:
        if u.startswith("./"):  # 저장소 안 액션은 고정 대상이 아님
            continue
        assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40} # v\d+(\.\d+){0,2}", u.strip()), \
            f"{path.name}: SHA 고정 아님 또는 판 주석 없음: {u}"


# ---------- docs/architecture.md ----------
ARCH = ROOT / "docs" / "architecture.md"


def test_architecture_paths_exist():
    """구조 문서에 적은 파일 경로가 모두 저장소에 있어야 한다(파일이 옮겨지면 문서도 고친다)."""
    text = ARCH.read_text(encoding="utf-8")
    paths = set(re.findall(r"(?:src|scripts|tests|docs)/[\w./*-]+\.(?:py|md)", text))
    assert len(paths) >= 8
    missing = sorted(p for p in paths if "*" not in p and not (ROOT / p).exists())
    assert not missing, f"architecture.md 에 있지만 저장소에 없는 파일: {missing}"


def test_architecture_names_exist_in_code():
    """그림에 적은 함수·상수 이름이 실제 코드에 있어야 한다."""
    from blender_fx_mcp import bridge, server
    for name in ("check_choices", "check_ranges", "build_code", "parse_result", "CHOICES", "RANGES"):
        assert hasattr(server, name), name
    assert hasattr(bridge, "run_python")
    common = (ROOT / "src/blender_fx_mcp/recipes/_common.py").read_text(encoding="utf-8")
    for name in ("def run_guarded", "def L(", "class FxError", '"FX_RESULT "'):
        assert name in common, name
    assert '"execute_code"' in (ROOT / "src/blender_fx_mcp/bridge.py").read_text(encoding="utf-8")
    assert "app_only" in (ROOT / "tests/conftest.py").read_text(encoding="utf-8")


def test_architecture_tool_count_matches_server():
    import asyncio

    from blender_fx_mcp import server
    count = len(asyncio.run(server.mcp.list_tools()))
    text = ARCH.read_text(encoding="utf-8")
    assert f"도구 {count}개" in text and f"{count} tools" in text


def test_architecture_has_both_languages_and_is_linked():
    text = ARCH.read_text(encoding="utf-8")
    assert "## 한국어" in text and "## English" in text
    english = text[text.index("## English"):]
    assert not re.search(r"[가-힣]", english), "영어 절에 한글"
    for doc in ("README.md", "CONTRIBUTING.md"):
        assert "docs/architecture.md" in (ROOT / doc).read_text(encoding="utf-8"), f"{doc} 에서 링크 없음"


def test_issue_template_links_point_to_existing_forms():
    # 문서의 `issues/new?template=...` 링크가 지운 양식(.md)을 가리키지 않게
    for path in [ROOT / "README.md", ROOT / "CONTRIBUTING.md", *ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]:
        for name in re.findall(r"issues/new\?template=([\w.-]+)", path.read_text(encoding="utf-8")):
            assert (TEMPLATES / name).is_file(), f"{path.name}: 없는 양식 {name}"


def _support_rows():
    text = (ROOT / "SUPPORT.md").read_text(encoding="utf-8")
    part = text.split("## 지원하는 판", 1)[1]
    return text, [[c.strip() for c in line.strip("|").split("|")] for line in part.splitlines()
                  if line.startswith("| ") and not line.startswith("| 대상")]


def test_support_python_versions_match_classifiers_and_ci():
    _, rows = _support_rows()
    py = next(r for r in rows if r[0].startswith("파이썬"))
    listed = [int(m) for m in re.findall(r"3\.(\d+)", py[1])]
    proj = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    classifiers = [int(m) for m in re.findall(r'"Programming Language :: Python :: 3\.(\d+)"', proj)]
    assert listed == classifiers, (listed, classifiers)
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    matrix = re.search(r"^\s+python: \[(.*?)\]$", ci, re.M).group(1)
    in_ci = [int(m) for m in re.findall(r'"3\.(\d+)"', matrix)]
    said = [int(m) for m in re.findall(r"3\.(\d+)", py[2].split("/")[0])]
    assert said == in_ci, f"SUPPORT.md 는 CI 가 {said} 를 돈다고 하지만 ci.yml 은 {in_ci}"


def test_support_blender_versions_match_ci_and_readme():
    _, rows = _support_rows()
    blender = [r for r in rows if r[0].startswith("블렌더")]
    main = re.match(r"(\d+\.\d+)", blender[0][1]).group(1)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"블렌더 {main}" in readme and f"Blender {main}" in readme
    app = (ROOT / ".github" / "workflows" / "app-tests.yml").read_text(encoding="utf-8")
    assert re.search(rf'default: "{re.escape(main)}\.\d+"', app), "app-tests 기본 블렌더 판이 SUPPORT.md 와 다름"
    bpy = re.search(r"`bpy` (\d+\.\d+\.\d+)", blender[1][1]).group(1)
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert f"bpy=={bpy}" in ci, f"ci.yml 의 bpy 판이 SUPPORT.md({bpy})와 다름"


def test_support_package_line_matches_version_and_security():
    _, rows = _support_rows()
    pkg = next(r for r in rows if r[0] == "blender-fx-mcp")
    series = re.match(r"(\d+\.\d+)\.x", pkg[1]).group(1)
    proj = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(rf'^version = "{re.escape(series)}\.\d+"', proj, re.M)
    assert f"| {series}.x" in (ROOT / "SECURITY.md").read_text(encoding="utf-8")


def test_unreleased_support_tables_keep_latest_pypi_series():
    """CHANGELOG 맨 위가 미출시면 PyPI 에 있는 최신 판(맨 위 다음의 날짜 붙은 절) 계열도 SECURITY·SUPPORT 에서 지원이다.
    (다음 판만 '예' 로 적으면 PyPI 의 유일한 판 사용자가 '그 이전 — 아니오' 를 읽는다)"""
    import importlib.util
    spec = importlib.util.spec_from_file_location("release_check", ROOT / "scripts" / "release_check.py")
    rc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rc)
    heads = rc.HEADING.findall((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    series = lambda v: ".".join(v.split(".")[:2])  # noqa: E731
    current = series(rc.project_version(ROOT))
    if rc.DATE.fullmatch(heads[0][1].strip()):
        want = [current]
    else:
        released = next(v for v, when in heads[1:] if rc.DATE.fullmatch(when.strip()))
        want = [current] + ([series(released)] if series(released) != current else [])
    assert rc.supported_series(ROOT) == {"SECURITY.md": want, "SUPPORT.md": want}


def test_support_links_and_reply_target():
    text, _ = _support_rows()
    for rel in re.findall(r"\]\(((?!https?:)[^)#]+)\)", text):
        assert (ROOT / rel).is_file(), rel
    sec = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert "7일 안" in sec and "| 보안 신고 / Security report | 7일 안" in text, "보안 응답 목표가 SECURITY.md 와 다름"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.count("(SUPPORT.md)") >= 2, "README 한/영 절에서 SUPPORT.md 링크"


def _recipe_sections():
    text = (ROOT / "docs" / "recipes.md").read_text(encoding="utf-8")
    ko, _, en = text.partition("\n## English\n")
    assert en, "docs/recipes.md 에 '## English' 절이 없음"

    def examples(part, level):
        heads = re.split(rf"^{level} (\d+)\. ", part, flags=re.M)[1:]
        return {int(n): re.findall(r"^\| \d+ \| `([^`]+)` \|$", body, re.M) for n, body in zip(heads[::2], heads[1::2], strict=True)}

    return ko, en, examples(ko, "##"), examples(en, "###")


def test_recipes_english_section_mirrors_korean():
    _, _, ko, en = _recipe_sections()
    assert sorted(ko) == sorted(en) == list(range(1, len(ko) + 1)), (sorted(ko), sorted(en))
    for n in ko:
        assert ko[n] and ko[n] == en[n], f"예시 {n}: 한/영 도구 호출이 다름\n{ko[n]}\n{en[n]}"


def test_recipes_calls_use_real_tools_and_args():
    import ast
    import inspect

    from blender_fx_mcp import server
    _, _, ko, _ = _recipe_sections()
    for n, calls in ko.items():
        for call in calls:
            node = ast.parse(call.replace("…", "x"), mode="eval").body
            fn = getattr(server, node.func.id, None)
            assert callable(fn), f"예시 {n}: 없는 도구 {node.func.id}"
            params = inspect.signature(fn).parameters
            for kw in node.keywords:
                assert kw.arg in params, f"예시 {n}: {node.func.id} 에 없는 인자 {kw.arg}"


def test_recipes_english_has_no_hangul_and_is_linked():
    _, en, _, _ = _recipe_sections()
    assert not re.search(r"[가-힣]", en), "영어 절에 한글"
    text = (ROOT / "docs" / "recipes.md").read_text(encoding="utf-8")
    assert "](#english)" in text.split("\n## ", 1)[0], "맨 위에 영어 절 링크"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    english = readme.split("\n## English", 1)[1]
    assert "](docs/recipes.md#english)" in english


def test_recipes_calls_pass_server_checks(monkeypatch, tmp_path):
    # 문서의 인자가 서버의 목록·범위 검사를 통과해 실제로 블렌더까지 가는지(예시를 그대로 따라 하면 오류가 나지 않게)
    from blender_fx_mcp import bridge, server
    monkeypatch.setenv("BLENDER_FX_OUT", str(tmp_path))
    monkeypatch.setenv("BLENDER_FX_LANG", "ko")
    _, _, ko, _ = _recipe_sections()
    for n, calls in ko.items():
        for call in calls:
            sent = []

            def reached(code, timeout=None, sent=sent):
                sent.append(code)
                raise bridge.BlenderError("여기까지 오면 통과")  # 결과 처리는 test_server_tools 몫

            monkeypatch.setattr(bridge, "run_python", reached)
            out = eval(call.replace("…/model.glb", (tmp_path / "model.glb").as_posix()), vars(server))
            out = tool_text(out)
            assert sent, f"예시 {n}: {call} 이 블렌더로 가기 전에 막힘: {out}"


def _changelog_sections():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    parts = re.split(r"^## \[?(\d+\.\d+\.\d+)\]? (?:—|-) (.+)$", text, flags=re.M)
    return [(parts[i], parts[i + 1].strip(), parts[i + 2]) for i in range(1, len(parts), 3)]


def _english_summary(body):
    m = re.search(r"^\*\*English summary\*\*\n(.*?)(?=^\*\*[^*\n]+\*\*$|\Z)", body, re.S | re.M)
    return m and m.group(1)


def test_changelog_unreleased_sections_have_english_summary():
    """해외 사용자·심사자도 릴리스 노트를 읽을 수 있게: 0.7.0 부터(미출시 절은 반드시) 영어 요약이 있어야 한다."""
    checked = 0
    for version, when, body in _changelog_sections():
        unreleased = not re.fullmatch(r"\d{4}-\d{2}-\d{2}", when)
        if not unreleased and tuple(map(int, version.split("."))) < (0, 7, 0):
            continue
        summary = _english_summary(body)
        assert summary, f"{version}: '**English summary**' 절이 없음"
        assert not re.search(r"[가-힣]", summary), f"{version}: 영어 요약에 한글이 섞임"
        for part in ("Fixes", "Tests and CI", "Docs"):
            m = re.search(rf"^\*{part}\*\n((?:- .*\n(?:  .*\n)*)+)", summary, re.M)
            assert m, f"{version}: 영어 요약에 *{part}* 목록이 없음"
            assert 1 <= len(re.findall(r"^- ", m.group(1), re.M)) <= 6, f"{version} {part}: 1~6줄로 요약"
            # 6개 상한을 맞추려 한 항목에 몰아 쓰면 릴리스 노트에서 읽히지 않는다(0.8.0 Fixes 첫 항목이 29줄이던 적이 있음).
            # 이미 나간 판의 노트는 고치지 않으므로 미출시 절만 본다
            for item in re.findall(r"^- .*\n(?:  .*\n)*", m.group(1), re.M) if unreleased else []:
                assert item.count("\n") <= 6, f"{version} {part}: 한 항목이 {item.count(chr(10))}줄 — 6줄 안으로 나누거나 줄인다: {item[:80]}"
        checked += 1
    assert checked >= 1


def test_changelog_english_summary_before_korean_details():
    # 요약이 한국어 상세 목록보다 앞에 있어야 첫 화면에서 보인다
    version, _, body = _changelog_sections()[0]
    assert body.index("**English summary**") < body.index("**고침**"), version


def _contributing_section(title, end):
    text = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    start = text.index(title)
    return text[start:text.index(end, start + len(title))]


HANGUL_RE = re.compile(r"[가-힣]")
GOOD_FIRST_KO = ("## 처음 기여하기 좋은 일", "### Good first contributions")
GOOD_FIRST_EN = ("### Good first contributions", "\n## 규칙")


@pytest.mark.parametrize("bounds", [GOOD_FIRST_KO, GOOD_FIRST_EN])
def test_good_first_paths_and_commands_exist(bounds):
    """'처음 기여하기 좋은 일' 표의 파일·시험 명령이 실제로 있어야 새 기여자가 길을 잃지 않는다."""
    sec = _contributing_section(*bounds)
    paths = set(re.findall(r"`((?:src|docs|tests)/[\w./-]+)`", sec)) | set(re.findall(r"(tests/\w+\.py)", sec))
    assert len(paths) >= 8, paths
    for p in paths:
        assert (ROOT / p).is_file(), p
    commands = re.findall(r"`(uv run pytest -q [^`]+)`", sec)
    assert len(commands) >= 4
    for cmd in commands:
        files = re.findall(r"tests/\w+\.py", cmd)
        assert files, cmd
        k = re.search(r"-k (\w+)", cmd)
        if k:
            # -k 로 고른 이름의 시험이 그 파일에 실제로 있어야 한다(0개 선택은 통과처럼 보인다)
            assert any(re.search(rf"def test_\w*{k.group(1)}", (ROOT / f).read_text(encoding="utf-8")) for f in files), cmd
    # 표에 적은 상수·도구 이름이 코드에 있는지
    server = (ROOT / "src/blender_fx_mcp/server.py").read_text(encoding="utf-8")
    common = (ROOT / "src/blender_fx_mcp/recipes/_common.py").read_text(encoding="utf-8")
    assert "GROUND_MATERIALS = {" in common and "CHOICES:" in server
    assert "def set_ground(" in server and "def make_demo_building(" in server


def test_good_first_labels_match_support():
    ko = _contributing_section(*GOOD_FIRST_KO)
    en = _contributing_section(*GOOD_FIRST_EN)
    support = (ROOT / "SUPPORT.md").read_text(encoding="utf-8")
    for label in ("good first issue", "needs-info"):
        assert f"`{label}`" in ko and f"`{label}`" in en, label
    assert "`needs-info`" in support and "30" in support
    assert "30일" in ko and "30 days" in en
    assert not HANGUL_RE.search(en), "영어 절에 한글이 섞임"
    # 영어 첫 문단에서 이 절로 가는 링크
    assert "(#good-first-contributions)" in (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8").split("\n## ")[0]



def test_ci_has_coverage_floor_matching_contributing():
    """CI 커버리지 하한이 있고, CONTRIBUTING(한/영)이 같은 수치를 말해야 한다."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    m = re.search(r"--cov-fail-under=(\d+)", ci)
    assert m, "ci.yml 에 --cov-fail-under 하한이 없음"
    floor = int(m.group(1))
    # 2026-10-11 부터 100%. 하한이 낮으면 오류 갈래 시험 없이 코드가 늘어도 초록이라 99 아래로 내리지 않는다.
    assert 99 <= floor <= 100, floor
    text = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert f"**{floor}% 아래면 실패**" in text, "CONTRIBUTING 한국어 절의 하한이 ci.yml 과 다름"
    assert f"{floor}% floor" in text, "CONTRIBUTING 영어 절의 하한이 ci.yml 과 다름"
    assert text.count(f"--cov-fail-under={floor}") >= 2


MAINT = ROOT / "docs" / "maintenance.md"


def test_maintenance_has_both_languages_and_is_linked():
    text = MAINT.read_text(encoding="utf-8")
    assert "## 한국어" in text and "## English" in text
    korean, english = text.split("## English")
    assert not re.search(r"[가-힣]", english), "maintenance.md 영어 절에 한글"
    assert korean.count("### ") == english.count("### "), "한/영 소절 수가 다름"
    for doc in ("README.md", "SUPPORT.md"):
        assert "docs/maintenance.md" in (ROOT / doc).read_text(encoding="utf-8"), f"{doc} 에서 링크 없음"
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.count("docs/maintenance.md") >= 2, "README 한/영 절 모두에서 링크"


def test_maintenance_links_exist():
    text = MAINT.read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)#]+)\)", text)
    assert links
    for link in links:
        assert (MAINT.parent / link).resolve().is_file(), link


def test_maintenance_matches_support_and_labels():
    """응답 일수·라벨·needs-info 마감이 SUPPORT.md·CONTRIBUTING 과 같아야 한다."""
    text = MAINT.read_text(encoding="utf-8")
    support = (ROOT / "SUPPORT.md").read_text(encoding="utf-8")
    for days in re.findall(r"(\d+)일 안", support):
        assert f"{days}일 안" in text and f"within {days} days" in text, days
    m = re.search(r"(\d+)일 동안 답이 없으면", support)
    assert m and f"{m.group(1)}일 동안 답이 없으면" in text and f"{m.group(1)} days without a reply" in text
    contributing = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    for label in ("needs-info", "good first issue"):
        assert text.count(f"`{label}`") >= 2, label
        assert label in support or label in contributing, label


def test_maintenance_matches_dependabot_and_python():
    """dependabot 의 커밋 접두어·생태계, 가장 낮은 파이썬 판이 문서와 같아야 한다."""
    text = MAINT.read_text(encoding="utf-8")
    bot = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    for eco, prefix in re.findall(r'package-ecosystem: "([\w-]+)".*?prefix: "(\w+)"', bot, re.S):
        assert f"**`{prefix}`(" in text and f"**`{prefix}` (" in text, prefix
        assert eco in text, eco
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for job in ("server-tests", "recipe-tests-bpy"):
        assert f"{job}:" in ci, job
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    lowest = re.findall(r"Programming Language :: Python :: (3\.\d+)\"", pyproject)[0]
    assert f"지금 가장 낮은 {lowest}" in text and f"The lowest version today, {lowest}" in text


BPY_SCRIPT = ROOT / "scripts" / "bpy_tests.sh"


def test_bpy_script_matches_ci_bpy_job():
    # 클라우드에서 쓰는 bpy 시험 스크립트가 CI 의 recipe-tests-bpy 작업과 같은 판·패키지를 쓰는지.
    script = BPY_SCRIPT.read_text(encoding="utf-8")
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    job = ci.split("recipe-tests-bpy:", 1)[1]
    bpy = re.search(r'^BPY_VERSION="([\d.]+)"', script, re.M).group(1)
    py = re.search(r'^PYTHON_VERSION="([\d.]+)"', script, re.M).group(1)
    assert f"bpy=={bpy}" in job
    assert f"uv python install {py}" in job
    ci_pkgs = set(re.search(r"apt-get install -y ([^\n]+)", job).group(1).split())
    script_pkgs = set(re.search(r"apt-get install -y ([^\"\n]+)", script).group(1).split())
    assert script_pkgs == ci_pkgs


def test_macos_bpy_job_mirrors_linux_job():
    """사용자 대부분이 Mac 이라 macOS 에서도 같은 bpy 판·파이썬·명령으로 레시피 시험을 돈다.
    러너에서 Metal 렌더가 되는 것을 확인해(2026-10-12) Linux 작업처럼 PR 을 막는다."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    linux = ci.split("  recipe-tests-bpy:\n", 1)[1].split("\n\n", 1)[0]
    mac = ci.split("  recipe-tests-bpy-macos:\n", 1)[1].split("\n\n", 1)[0]
    assert "    runs-on: macos-latest\n" in mac
    pick = lambda job: [s for s in job.splitlines() if "uv python install" in s or "bpy==" in s  # noqa: E731
                        or "uv run pytest" in s or "BLENDER_FX_BLENDER" in s or "uses:" in s]
    assert pick(mac) == pick(linux), (pick(mac), pick(linux))
    assert "continue-on-error" not in mac, "macOS 러너에서 렌더가 됨이 확인됐다(2026-10-12). 빨가면 막아야 한다"
    for text in (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8").split("\n## ")[1:]:
        assert "recipe-tests-bpy-macos" in text


def test_bpy_script_is_runnable_and_documented():
    if sys.platform != "win32":  # Windows 체크아웃에는 실행 권한 비트가 없다(Linux·Mac 에서만 확인)
        assert BPY_SCRIPT.stat().st_mode & 0o111, "실행 권한이 없음(chmod +x)"
    assert BPY_SCRIPT.read_text(encoding="utf-8").startswith("#!/usr/bin/env bash\n")
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").split()
    assert ".venv-bpy/" in ignored
    assert "scripts/bpy_tests.sh" in (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")


def _minor_list(text):
    return sorted({int(m) for m in re.findall(r"3\.(\d+)", text)})


def test_python_version_range_is_the_same_everywhere():
    """지원 파이썬 판(가장 낮은 판·가장 높은 판)이 적힌 곳을 한 번에 본다.
    3.10 을 뺄 때 분류자만 고치면 나머지 어긋난 곳을 모두 짚는다(maintenance.md 의 EOL 정리 기준)."""
    proj = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    classifiers = sorted(int(m) for m in re.findall(r'"Programming Language :: Python :: 3\.(\d+)"', proj))
    low, high = classifiers[0], classifiers[-1]
    assert classifiers == list(range(low, high + 1)), f"분류자에 빠진 판: {classifiers}"
    found = {}
    found["pyproject requires-python"] = int(re.search(r'^requires-python = ">=3\.(\d+)"', proj, re.M).group(1))
    found["pyproject ruff target-version"] = int(re.search(r'^target-version = "py3(\d+)"', proj, re.M).group(1))
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    found["uv.lock requires-python"] = int(re.search(r'^requires-python = ">=3\.(\d+)"', lock, re.M).group(1))
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    matrix = _minor_list(re.search(r"^\s+python: \[(.*?)\]$", ci, re.M).group(1))
    found["ci.yml 행렬 최저"] = matrix[0]
    support = next(r for r in _support_rows()[1] if r[0].startswith("파이썬"))
    found["SUPPORT.md 표 최저"] = _minor_list(support[1])[0]
    badge = re.search(r"badge/python-3\.(\d+)%E2%80%933\.(\d+)-", (ROOT / "README.md").read_text(encoding="utf-8"))
    found["README 배지 최저"] = int(badge.group(1))
    arch = ARCH.read_text(encoding="utf-8")
    for line in re.findall(r"^.*CI server-tests.*$", arch, re.M):
        found[f"architecture.md: {line.strip()[:30]}"] = _minor_list(line)[0]
    maint = (ROOT / "docs" / "maintenance.md").read_text(encoding="utf-8")
    found["maintenance.md 한국어"] = int(re.search(r"지금 가장 낮은 3\.(\d+)", maint).group(1))
    found["maintenance.md 영어"] = int(re.search(r"The lowest version today, 3\.(\d+)", maint).group(1))
    wrong = {k: f"3.{v}" for k, v in found.items() if v != low}
    assert not wrong, f"가장 낮은 판이 분류자(3.{low})와 다른 곳: {wrong}"
    assert matrix[-1] == high and _minor_list(support[1])[-1] == high and int(badge.group(2)) == high, \
        f"가장 높은 판(3.{high})이 CI 행렬·SUPPORT 표·README 배지 중 어딘가와 다름"


LABELS = ROOT / ".github" / "labels.yml"
LABEL_RE = re.compile(r'^- name: "([^"]+)"\n  color: "([0-9a-f]{6})"\n  description: "([^"]+)"$', re.M)


def _labels():
    text = LABELS.read_text(encoding="utf-8")
    found = LABEL_RE.findall(text)
    assert len(found) == text.count("- name:"), "labels.yml 의 항목 모양이 다름(name·color·description 순서)"
    return {name: (color, desc) for name, color, desc in found}


def test_labels_file_is_well_formed():
    labels = _labels()
    assert len(labels) == LABELS.read_text(encoding="utf-8").count("- name:"), "라벨 이름 중복"
    for name, (_, desc) in labels.items():
        assert len(desc) <= 100, f"{name}: GitHub 라벨 설명은 100자까지"
        ko, sep, en = desc.partition(" / ")
        assert sep and HANGUL_RE.search(ko) and en and not HANGUL_RE.search(en), f"{name}: 설명이 '한국어 / English' 가 아님"


def _used_labels():
    used = {}
    for name in FORMS:
        m = re.search(r"^labels: \[(.*)\]$", (TEMPLATES / name).read_text(encoding="utf-8"), re.M)
        used.update({lab: name for lab in re.findall(r'"([^"]+)"', m.group(1))})
    bot = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    for line in re.findall(r"^    labels: \[(.*)\]$", bot, re.M):
        used.update({lab: "dependabot.yml" for lab in re.findall(r'"([^"]+)"', line)})
    stale = (ROOT / ".github" / "workflows" / "stale.yml").read_text(encoding="utf-8")
    for key in ("only-labels", "stale-issue-label"):
        used[re.search(rf'^          {key}: "([^"]+)"$', stale, re.M).group(1)] = "stale.yml"
    pattern = re.compile(
        r"`([a-z][a-z -]+)` ?(?:라벨|label)|(?:labell?ed|[Ll]abel|as) `([a-z][a-z -]+)`|^- `([a-z][a-z -]+)` —", re.M
    )
    for doc in ("CONTRIBUTING.md", "SUPPORT.md", "docs/maintenance.md"):
        for m in pattern.finditer((ROOT / doc).read_text(encoding="utf-8")):
            used[next(g for g in m.groups() if g)] = doc
    return used


def test_every_used_label_is_defined():
    """양식·dependabot·문서가 말하는 라벨이 모두 labels.yml 에 있어야 한다(저장소에 실제로 만들 목록)."""
    labels = _labels()
    used = _used_labels()
    for need in ("bug", "enhancement", "needs-info", "good first issue", "dependencies"):
        assert need in used, f"{need} 을 쓰는 곳을 찾지 못함(찾는 규칙이 깨졌는지 확인)"
    missing = {lab: where for lab, where in used.items() if lab not in labels}
    assert not missing, f"labels.yml 에 없는 라벨: {missing}"
    # dependabot 은 labels 를 적지 않으면 기본 라벨(생태계 이름 등)을 붙인다
    bot = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    assert bot.count("    labels: [") == bot.count("package-ecosystem:")


def test_maintenance_label_commands_match_labels_file():
    """maintenance.md 의 `gh label create` 명령이 labels.yml 과 같은 이름·색·설명이어야 한다."""
    text = MAINT.read_text(encoding="utf-8")
    cmds = re.findall(r'^gh label create "([^"]+)" --color (\w+) --description "([^"]+)" --force$', text, re.M)
    assert {n: (c, d) for n, c, d in cmds} == _labels()
    assert len(cmds) == text.count("gh label create \"")
    assert ".github/labels.yml" in text.split("## English")[1]


def test_stale_workflow_matches_needs_info_deadline():
    """needs-info 자동 닫기의 일수 합이 SUPPORT·maintenance.md 의 마감과 같고, PR·다른 이슈는 건드리지 않아야 한다."""
    text = (ROOT / ".github" / "workflows" / "stale.yml").read_text(encoding="utf-8")
    opt = dict(re.findall(r"^          ([\w-]+): (-?\d+)$", text, re.M))
    support = (ROOT / "SUPPORT.md").read_text(encoding="utf-8")
    deadline = int(re.search(r"(\d+)일 동안 답이 없으면", support).group(1))
    stale, close = int(opt["days-before-stale"]), int(opt["days-before-close"])
    assert stale + close == deadline and close > 0
    assert opt["days-before-pr-stale"] == opt["days-before-pr-close"] == "-1"
    assert re.search(r'^          only-labels: "needs-info"$', text, re.M)
    # 안내 문장의 일수가 설정과 같고 한/영 모두 있는지
    assert f"{stale}일" in text and f"{close}일" in text and f"{deadline}일" in text
    assert f"{stale} days" in text and f"{close} days" in text and f"{deadline} days" in text
    maint = MAINT.read_text(encoding="utf-8")
    assert maint.count(".github/workflows/stale.yml") >= 2
    assert f"{stale}일 조용하면" in maint and f"after {stale} quiet days" in maint
    assert re.search(r"^  schedule:\n    - cron: ", text, re.M)


def test_scorecard_workflow_and_badge():
    """Scorecard 작업이 기본 브랜치에서 결과를 공개하고, README 배지가 이 저장소의 점수를 가리켜야 한다."""
    text = (ROOT / ".github" / "workflows" / "scorecard.yml").read_text(encoding="utf-8")
    assert re.search(r"^  push:\n    branches: \[main\]$", text, re.M)
    assert re.search(r"^  schedule:\n    - cron: ", text, re.M)
    assert "pull_request" not in text, "Scorecard 는 PR 에서 결과를 공개할 수 없다"
    assert "publish_results: true" in text and "persist-credentials: false" in text
    assert "ossf/scorecard-action@" in text and "codeql-action/upload-sarif@" in text
    job = re.search(r"^    permissions:\n((?:      .*\n)+)", text, re.M).group(1)
    perms = set(re.findall(r"^      ([\w-]+: \w+)$", job, re.M))
    assert perms == {"contents: read", "actions: read", "security-events: write", "id-token: write"}, perms
    repo = "github.com/choisam4u-creator/blender-fx-mcp"
    badges = {alt: (img, link) for alt, img, link in _badges()}
    img, link = badges["OpenSSF Scorecard"]
    assert img == f"https://api.scorecard.dev/projects/{repo}/badge"
    assert link == f"https://scorecard.dev/viewer/?uri={repo}"


ONE_LINE_KO = "## 나머지 도구 한 줄 예시"
ONE_LINE_EN = "### Every other tool in one line"
ONE_LINE_ROW = re.compile(r'^\| "[^"]+" \| `([^`]+)` \| .+ \|$', re.M)


def _one_line_calls():
    text = (ROOT / "docs" / "recipes.md").read_text(encoding="utf-8")
    ko = text.split(ONE_LINE_KO, 1)[1].split("\n## ", 1)[0]
    en = text.split(ONE_LINE_EN, 1)[1].split("\n### ", 1)[0]
    return ONE_LINE_ROW.findall(ko), ONE_LINE_ROW.findall(en)


def test_every_tool_has_a_recipes_example():
    """모든 도구가 docs/recipes.md 의 예시(번호 예시 또는 한 줄 예시)에 한 번은 나와야 한다. 한/영 표는 같은 호출."""
    import ast
    import asyncio

    from blender_fx_mcp import server
    ko, en = _one_line_calls()
    assert ko and ko == en, "한 줄 예시의 한/영 호출이 다름"
    _, _, numbered, _ = _recipe_sections()
    calls = [c for cs in numbered.values() for c in cs] + ko
    used = {ast.parse(c.replace("…", "x"), mode="eval").body.func.id for c in calls}
    tools = {tool.name for tool in asyncio.run(server.mcp.list_tools())}
    assert tools - used == set(), f"예시가 없는 도구: {sorted(tools - used)}"
    assert used <= tools, f"없는 도구: {sorted(used - tools)}"
    one_line = [ast.parse(c.replace("…", "x"), mode="eval").body.func.id for c in ko]
    assert len(one_line) == len(set(one_line)), "한 줄 예시에 같은 도구가 두 번"
    # 위 번호 예시에 이미 나온 도구는 한 줄 예시에 다시 적지 않는다
    assert not set(one_line) & {ast.parse(c.replace("…", "x"), mode="eval").body.func.id
                                for cs in numbered.values() for c in cs}
    text = (ROOT / "docs" / "recipes.md").read_text(encoding="utf-8")
    assert f"{len(tools)}개 도구" in text and f"{len(tools)} tools" in text


def test_one_line_examples_pass_server_checks(monkeypatch, tmp_path):
    """한 줄 예시를 그대로 불러도 서버의 목록·범위·경로 검사에 막히지 않고 블렌더까지 가야 한다."""
    import ast

    from blender_fx_mcp import bridge, server
    monkeypatch.setenv("BLENDER_FX_OUT", str(tmp_path))
    monkeypatch.setenv("BLENDER_FX_LANG", "ko")

    def reached(*args, **kwargs):
        raise bridge.BlenderError("여기까지 오면 통과")

    monkeypatch.setattr(bridge, "run_python", reached)
    monkeypatch.setattr(bridge, "ping", reached)
    local = {"doctor", "list_snapshots", "clear_snapshots"}  # 블렌더에 묻지 않고 이 컴퓨터에서 답하는 도구
    (tmp_path / "snapshots").mkdir()
    (tmp_path / "snapshots" / "before_fire.blend").write_bytes(b"x")  # restore 예시의 스냅샷(없으면 서버가 먼저 막는다)
    ko, _ = _one_line_calls()
    for call in ko:
        name = ast.parse(call.replace("…", "x"), mode="eval").body.func.id
        out = eval(call.replace("…/", f"{tmp_path.as_posix()}/"), vars(server))  # Windows 경로의 `\` 는 문자열 이스케이프가 됨
        out = tool_text(out)
        if name in local:
            assert out and not out.startswith("실패"), call
        else:
            assert out == "실패: 여기까지 오면 통과", f"{call} 이 블렌더로 가기 전에 막힘: {out}"


def test_ci_runs_server_tests_on_every_classifier_os():
    """분류자가 말하는 OS(macOS·Linux·Windows)마다 서버 시험이 돌고, OS 작업도 server-tests 와 같은 파일을 뺀다."""
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    job = ci.split("  server-tests-os:\n", 1)[1].split("\n\n", 1)[0]
    oses = set(re.search(r"os: \[([^\]]+)\]", job).group(1).replace(" ", "").split(","))
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    classifier_os = set(re.findall(r'"Operating System :: (?:Microsoft :: )?(\w+)', pyproject))
    runner = {"MacOS": "macos-latest", "Windows": "windows-latest"}
    assert classifier_os == {"MacOS", "POSIX", "Windows"}, classifier_os
    assert oses == {runner["MacOS"], runner["Windows"]}  # Linux 는 server-tests 가 돈다
    assert "fail-fast: false" in job
    highest = re.findall(r"Programming Language :: Python :: (3\.\d+)\"", pyproject)[-1]
    assert f"uv python install {highest}" in job, "OS 작업은 분류자의 최고 파이썬 판으로"
    main_run = next(line for line in ci.splitlines() if "--cov " in line)
    os_run = next(line for line in job.splitlines() if "pytest -q tests" in line)
    assert _ignored(os_run) == _ignored(main_run)
    support = (ROOT / "SUPPORT.md").read_text(encoding="utf-8")
    assert "macOS·Linux·Windows" in support and "macOS, Linux, Windows" in support


def _gen_tool_table():
    import importlib.util

    spec = importlib.util.spec_from_file_location("gen_tool_table", ROOT / "scripts" / "gen_tool_table.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_readme_tool_tables_match_server_choices():
    """README 표에 적은 `a/b/c` 값 목록이 서버의 허용 값과 같아야 한다(값이 늘거나 줄면 표도 고친다)."""
    gen = _gen_tool_table()
    assert gen.problems() == []
    assert gen.main([]) == 0
    # 검사가 실제로 값 목록을 보고 있는지(한국어 표의 destroy 행에서 5개)
    assert len(gen.SLASH_LIST.findall(gen.readme_rows("## 도구 목록")["destroy"])) == 5
    assert set(gen.TOOL_RECIPE.values()) <= set(gen.server.CHOICES)


def test_readme_tool_table_check_catches_drift(monkeypatch):
    gen = _gen_tool_table()
    real = gen.readme_rows

    def drifted(section):
        rows = dict(real(section))
        rows["camera"] = rows["camera"].replace("wide/medium", "wide/medium/fisheye")
        rows.pop("wind")
        return rows

    monkeypatch.setattr(gen, "readme_rows", drifted)
    found = gen.problems()
    assert any("`camera` 의 값 목록 wide/medium/fisheye" in p for p in found), found
    assert sum("`wind` 행이 없음" in p for p in found) == 2
    assert gen.main([]) == 1


def test_readme_tool_table_draft_uses_docstrings(capsys):
    gen = _gen_tool_table()
    assert gen.main(["--draft"]) == 0
    out = capsys.readouterr().out
    assert "| `ping_blender` | Check the socket connection to Blender and show its version. |" in out
    assert "| `ping_blender` | 블렌더 수신기와 연결되는지 확인하고 블렌더 판을 보여 준다(시험한 판이 아니면 경고). |" in out
    assert gen.main(["--bad"]) == 2
    assert "scripts/gen_tool_table.py" in (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")


def test_lowest_python_deprecation_is_announced():
    """가장 낮은 파이썬 판의 지원 종료가 CHANGELOG 맨 위 절(한/영)과 maintenance.md(한/영)에 같은 판 번호로 적혀야 한다."""
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    vers = re.findall(r"Programming Language :: Python :: (3\.\d+)\"", pyproject)
    lowest, next_lowest = vers[0], vers[1]
    _, _, body = _changelog_sections()[0]
    m = re.search(rf"^- (\d+\.\d+\.\d+) is the last release that supports Python {re.escape(lowest)} .*"
                  rf"(\d+\.\d+\.\d+) will require Python {re.escape(next_lowest)} or newer\.$", body, re.M)
    eol_soon = {"3.10": "2026-10"}  # EOL 이 다가온 판. 다음 판(3.11, 2027-10)은 그 1년 전쯤 여기에 더한다
    if not m:
        assert lowest not in eol_soon, f"Python {lowest}({eol_soon.get(lowest)} EOL) 지원 종료 예고가 CHANGELOG 영어 요약에 없음"
        return
    assert f"(end of life {eol_soon[lowest]})" in body and f"({lowest} 은 {eol_soon[lowest]} EOL)" in body
    last, dropped = m.groups()
    assert f"{last} 이 Python {lowest} 을 지원하는 마지막 판" in body
    assert f"{dropped} 부터 Python {next_lowest} 이상이 필요" in body
    text = MAINT.read_text(encoding="utf-8")
    assert f"**{last} 이 {lowest} 을 지원하는 마지막 판**" in text and f"**{dropped} 에서 뺀다**" in text
    assert f"**{last} is the last release that supports {lowest}**" in text and f"**{dropped} drops it**" in text


def test_gitattributes_keeps_lf_everywhere():
    """모든 OS 에서 줄 끝이 LF 여야 한다(Windows 체크아웃의 CRLF 가 bash 스크립트·패키지 README 를 깨뜨림)."""
    import shutil
    import subprocess

    attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
    assert "* text=auto eol=lf" in attrs and "*.sh text eol=lf" in attrs
    for ext in ("png", "gif", "blend", "mp4"):
        assert f"*.{ext} binary" in attrs, ext
    if not shutil.which("git") or not (ROOT / ".git").exists():
        pytest.skip("git 저장소가 아님(sdist 등)")
    files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.split(b"\0")
    crlf = [f.decode() for f in files if f and (ROOT / f.decode()).is_file()
            and b"\r\n" in (ROOT / f.decode()).read_bytes() and not f.endswith((b".png", b".gif", b".blend"))]
    assert not crlf, f"CRLF 줄 끝: {crlf}"


def test_source_files_carry_spdx_header():
    """배포·복사되는 코드(패키지·레시피·스크립트·예제)는 파일마다 라이선스를 적는다(REUSE 식 SPDX 한 줄)."""
    spdx = "# SPDX-License-Identifier: MIT"
    lic = re.search(r'^license = "([^"]+)"$', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
    assert spdx.endswith(lic), "SPDX 표기가 pyproject 의 license 와 다름"
    files = [*(ROOT / "src").rglob("*.py"), *(ROOT / "scripts").glob("*.py"), *(ROOT / "scripts").glob("*.sh"),
             *(ROOT / "examples").glob("*.py")]
    missing = []
    for f in files:
        lines = f.read_text(encoding="utf-8").splitlines()
        head = lines[1:2] if lines and lines[0].startswith("#!") else lines[:1]
        if head != [spdx]:
            missing.append(str(f.relative_to(ROOT)))
    assert not missing, f"첫 줄(셔뱅 다음 줄)에 '{spdx}' 가 없음: {missing}"
    # 레시피에 붙어도 블렌더로 보내는 코드가 그대로 돌고 모듈 설명(docstring)도 살아 있는지
    from blender_fx_mcp import doctor, server
    assert server.__doc__ and doctor.__doc__
    code = server.build_code("list_objects", {})
    compile(code, "<recipe>", "exec")


def test_greet_workflow_is_safe_and_links_exist():
    """첫 기여자 인사: pull_request_target 이지만 PR 코드를 체크아웃하지 않고, 안내하는 일수·문서가 실제와 같아야 한다."""
    text = (ROOT / ".github" / "workflows" / "greet.yml").read_text(encoding="utf-8")
    assert "pull_request_target" in text
    assert "checkout" not in text.split("jobs:", 1)[1], "pull_request_target 작업에서 PR 코드를 체크아웃하면 안 됨"
    assert re.findall(r"uses: ([\w/-]+)@", text) == ["actions/first-interaction"]
    support = (ROOT / "SUPPORT.md").read_text(encoding="utf-8")
    for days in sorted(set(re.findall(r"(\d+)일 안", support))):
        assert f"{days}일" in text and f"{days} days" in text, days
    for url in re.findall(r"https://github\.com/choisam4u-creator/blender-fx-mcp/blob/main/([^)#\s]+)", text):
        assert (ROOT / url).is_file(), url
    assert "(#good-first-contributions)" in (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")


def test_ci_installs_from_the_lock_file():
    """CI 의 모든 `uv sync` 는 --locked 로 uv.lock(해시 포함)과 다르면 멈춰야 한다. 조용히 다른 판을 받지 않게."""
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    assert lock.count('hash = "sha256:') > 100
    for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        for line in re.findall(r"^\s+- run: (uv sync.*)$", wf.read_text(encoding="utf-8"), re.M):
            assert "--locked" in line, f"{wf.name}: {line}"


def test_audit_workflow_checks_the_lock_file():
    """취약점 점검은 uv.lock 그대로(--locked, 개발 의존성까지)를 판 고정된 pip-audit 로, 매주와 잠금 파일이 바뀔 때 돌아야 한다."""
    text = (ROOT / ".github" / "workflows" / "audit.yml").read_text(encoding="utf-8")
    assert re.search(r"^  schedule:\n    - cron: ", text, re.M)
    assert re.search(r"^  pull_request:\n    paths: \[.*\"uv\.lock\"", text, re.M)
    export = re.search(r"- run: (uv export .*)$", text, re.M).group(1)
    for flag in ("--locked", "--all-groups", "--no-emit-project"):
        assert flag in export, flag
    assert re.search(r"uvx pip-audit@\d+\.\d+\.\d+ -r requirements-audit\.txt --disable-pip", text)
    assert "persist-credentials: false" in text


def test_codeql_workflow_scans_python_and_workflows():
    """CodeQL(정적 분석, Scorecard SAST)이 PR·main 푸시·매주 파이썬과 워크플로를 보고, 결과만 올린다."""
    text = (ROOT / ".github" / "workflows" / "codeql.yml").read_text(encoding="utf-8")
    assert re.search(r"^  push:\n    branches: \[main\]$", text, re.M)
    assert re.search(r"^  pull_request:$", text, re.M) and re.search(r"^  schedule:\n    - cron: ", text, re.M)
    assert "language: [python, actions]" in text and "build-mode: none" in text
    assert "codeql-action/init@" in text and "codeql-action/analyze@" in text
    assert "persist-credentials: false" in text and "pull_request_target" not in text
    job = re.search(r"^    permissions:\n((?:      .*\n)+)", text, re.M).group(1)
    assert set(re.findall(r"^      ([\w-]+: \w+)$", job, re.M)) == {"contents: read", "actions: read", "security-events: write"}


def test_security_supply_chain_table_matches_repo():
    """SECURITY.md 공급망 표의 파일·시험·CI 작업이 실제로 있어야 한다."""
    text = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    table = text.split("## 공급망 조치 / Supply-chain measures", 1)[1].split("\n## ", 1)[0]
    rows = re.findall(r"^\| (.+) \| (.+) \| (.+) \|$", table, re.M)[1:]  # 머리줄 빼고
    assert len(rows) >= 8
    tests = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "tests").glob("test_*.py"))
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for measure, where, check in rows:
        assert " / " in measure, f"한/영이 아님: {measure}"
        for path in re.findall(r"`([^`]+)`", where):
            path = path.split(" ")[0]
            if "/" in path or path.endswith((".lock", ".md", ".py", ".yml")):
                assert list(ROOT.glob(path)), path
        for name in re.findall(r"`(test_\w+)`", check):
            assert f"def {name}(" in tests, name
        for job in re.findall(r"CI `([\w-]+)` 작업", check):
            assert f"  {job}:" in ci, job
    assert "uv run python scripts/license_check.py" in ci and "release_check.py --dist" in ci and "twine" in ci


def test_contributing_documents_windows_skips():
    """Windows CI 에서 건너뛰는 시험(@posix_only, 시그널 흉내)의 개수가 CONTRIBUTING 한/영과 같아야 한다.
    가짜 블렌더는 conftest 의 fake_blender(파이썬 본문)라 /bin/sh 전용 가짜가 다시 생기면 안 된다."""
    srcs = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / "tests").glob("test_*.py")}
    posix = sum(src.count("\n@posix_only\n") for src in srcs.values())
    for name, src in srcs.items():
        if name == "test_repo_files.py":
            continue
        assert '"#!/bin/sh' not in src, f"{name}: 가짜 블렌더는 conftest 의 fake_blender 를 쓴다"
        assert 'pytestmark = pytest.mark.skipif(sys.platform == "win32"' not in src, name
    text = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert f"`@posix_only` {posix}개" in text and f"only {posix} `@posix_only` test" in text
    assert "fake_blender" in text


def test_bug_form_clients_match_doctor_json():
    """버그 양식의 클라이언트 선택지가 doctor --json 의 clients 이름과 같아야 그대로 골라 옮길 수 있다."""
    from blender_fx_mcp import doctor
    _, _, fields = _bug_form()
    block = fields["client"][2]
    opts = _options(block)[:-1]
    assert sorted(opts) == sorted({c for c, _ in doctor.client_configs()})
    assert "`clients`" in block and "Tools not visible in the client" in block


@pytest.mark.parametrize("title", ["### 출시 절차", "### Release procedure"])
def test_maintenance_release_procedure_matches_workflow(title):
    """출시 절차(한/영)가 release.yml 의 파일·잡·환경·artifact 이름, release_check 명령과 같아야 한다.
    워크플로 이름을 바꾸면 문서도 바꾸게."""
    text = MAINT.read_text(encoding="utf-8")
    start = text.index(title)
    section = text[start:text.index("\n### ", start + len(title))]
    wf = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    jobs = _job_bodies(wf)
    env = re.search(r"^    environment: (\S+)$", jobs["publish"], re.M).group(1)
    artifact = re.search(r"^          name: (\S+)$", jobs["build"], re.M).group(1)
    assert "](../.github/workflows/release.yml)" in section
    for job in jobs:
        assert f"`{job}`" in section, f"{title}: 잡 {job} 이 없음"
    assert f"`{env}`" in section and f"`{artifact}`" in section
    assert "release_check.py --build --tag vX.Y.Z" in section and "release_check.py --tag" in section
    assert "git push origin vX.Y.Z" in section and "git push --delete origin vX.Y.Z" in section
    assert "](registry.md)" in section and "CHANGELOG" in section
    steps = re.findall(r"^(\d+)\. ", section, re.M)
    assert steps == [str(i) for i in range(1, 9)], steps


def test_released_changelog_dates_match_git_tags():
    """출시된 절의 날짜가 그 판 태그(vX.Y.Z) 커밋 날짜와 같아야 한다. 태그가 없으면(얕은 클론·sdist) 그 판은 건너뛴다."""
    import shutil
    import subprocess

    if not shutil.which("git") or not (ROOT / ".git").exists():
        pytest.skip("git 저장소가 아님")
    checked = 0
    for version, when, _ in _changelog_sections():
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", when):
            continue  # 미출시 절
        tag = subprocess.run(["git", "log", "-1", "--format=%cs", f"v{version}", "--"], cwd=ROOT,
                             capture_output=True, text=True)
        if tag.returncode != 0 or not tag.stdout.strip():
            continue
        assert when == tag.stdout.strip(), f"{version}: CHANGELOG 날짜 {when}, 태그 v{version} 날짜 {tag.stdout.strip()}"
        checked += 1
    if not checked:
        pytest.skip("판 태그를 가져오지 않은 클론(git fetch --tags 로 확인)")


def test_readme_pypi_badge_matches_package():
    """PyPI 판 배지가 pyproject 의 패키지 이름과 그 PyPI 쪽을 가리켜야 한다(설치 경로가 PyPI 라는 첫 화면 신호)."""
    name = re.search(r'^name = "([^"]+)"$', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
    badges = {alt: (img, link) for alt, img, link in _badges()}
    img, link = badges["PyPI"]
    assert img == f"https://img.shields.io/pypi/v/{name}.svg"
    assert link == f"https://pypi.org/project/{name}/"
    # 파이썬 배지는 PyPI 분류자(출시된 판) 대신 main 의 pyproject 를 따른다: 3.10 을 뺀 뒤 출시 전까지 PyPI 쪽은 옛 판을 보인다
    assert "img.shields.io/badge/python-" in " ".join(i for i, _ in badges.values())


def test_readme_getting_help_matches_forms_and_support():
    """README 한/영 '도움 받기' 3줄의 명령·양식·응답 일수가 실제(doctor --issue, 양식 파일, SUPPORT 표)와 같아야 한다."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    ko, en = readme.split("\n## English", 1)
    support = (ROOT / "SUPPORT.md").read_text(encoding="utf-8")
    days = re.findall(r"\| 버그 / Bug \| (\d+)일 안|\| 질문·기능 요청 / Question, feature \| (\d+)일 안", support)
    bug, question = days[0][0], days[1][1]
    for part, head in ((ko, "**도움 받기**"), (en, "**Getting help**")):
        block = part[part.index(head):].split("\n\n", 1)[0]
        assert "blender-fx-doctor --issue" in block
        forms = re.findall(r"issues/new\?template=([\w.]+)\)", block)
        assert sorted(forms) == sorted(p.name for p in TEMPLATES.glob("*.yml") if p.name != "config.yml"), forms
        assert "SECURITY.md" in block
        assert (f"{bug}일" in block and f"{question}일" in block) or (f"{bug} days" in block and f"{question} days" in block)
    assert '"--issue"' in (ROOT / "src" / "blender_fx_mcp" / "doctor.py").read_text(encoding="utf-8")


ERROR_RULES_KO = ("## 오류 문장 규칙", "### Error message rules")
ERROR_RULES_EN = ("### Error message rules", "\n## 이슈 올리기 전에")


@pytest.mark.parametrize("bounds", [ERROR_RULES_KO, ERROR_RULES_EN])
def test_error_message_rules_name_real_tests(bounds):
    """CONTRIBUTING 의 '오류 문장 규칙' 절: 규칙 네 가지, 그 규칙을 지키는 시험 파일이 실제로 있고 확인 명령이 표의 파일을 모두 돌린다."""
    sec = _contributing_section(*bounds)
    assert len(re.findall(r"^[1-4]\. \*\*", sec, re.M)) == 4, "규칙 네 가지(무엇이 틀렸나·다음 할 일·실제 이름·한/영 짝)"
    listed = re.findall(r"^\| `(tests/\w+\.py)` \|", sec, re.M)
    assert len(listed) >= 5
    for f in listed:
        assert (ROOT / f).is_file(), f
    command = re.search(r"`(uv run pytest -q [^`]+)`", sec).group(1)
    assert re.findall(r"tests/\w+\.py", command) == listed, "확인 명령과 표의 시험 파일이 다름"
    for name in ("test_recipe_next_steps.py", "test_server_next_steps.py"):
        assert name in sec
    if bounds is ERROR_RULES_EN:
        assert not HANGUL_RE.search(sec), "영어 절에 한글이 섞임"
        assert "(#error-message-rules)" in (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8").split("\n## ")[0]


@pytest.mark.skipif(sys.platform == "win32" or shutil.which("bash") is None, reason="bash 스크립트(Linux·Mac)")
@pytest.mark.parametrize("name,expected", [
    (None, "BPY_WHEEL 파일이 없습니다"),
    ("bpy-4.5.0-cp311-cp311-manylinux_2_28_x86_64.whl", "bpy 5.0.1 휠이 아닙니다"),
])
def test_bpy_script_rejects_a_wrong_wheel_before_doing_anything(tmp_path, name, expected):
    """BPY_WHEEL(이미 받은 휠)이 없거나 다른 판이면 가상환경을 만들기 전에 다음 할 일과 함께 멈춘다."""
    wheel = tmp_path / "없는.whl"
    if name:
        wheel = tmp_path / name
        wheel.write_bytes(b"")
    env = {**os.environ, "BPY_WHEEL": str(wheel)}
    r = subprocess.run(["bash", str(BPY_SCRIPT)], capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 2 and expected in r.stderr, r.stderr
    assert "다시 주거나" in r.stderr or "pypi.org/project/bpy/" in r.stderr


def test_bpy_script_tells_how_long_the_first_download_takes():
    # 처음 받을 때 크기·시간을 미리 말해 멈춘 듯 보이지 않게, 이미 받은 휠을 쓰는 길도 함께
    script = BPY_SCRIPT.read_text(encoding="utf-8")
    notice = re.search(r'^BPY_NOTICE="([^"]+)"', script, re.M).group(1)
    assert re.search(r"\d+MB", notice) and re.search(r"\d+분", notice), notice
    assert '"$BPY_NOTICE"' in script or "$BPY_NOTICE" in script
    assert "BPY_WHEEL=휠경로 scripts/bpy_tests.sh" in script
    assert "BPY_WHEEL" in (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")


def test_mcp_dependency_is_capped_below_the_next_major():
    """mcp SDK 는 큰 판(2.0)에서 모듈 이름까지 바뀌었다. 다음 큰 판이 나오면 시험하기 전에 사용자 설치가 깨지지 않게 상한을 둔다.
    올릴 때는 상한을 바꾸고 uv.lock 을 다시 잠근 뒤 전체 시험을 돌린다."""
    import tomllib
    deps = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    mcp = [d for d in deps if re.match(r"mcp\b", d)]
    assert mcp and re.fullmatch(r"mcp\[cli\]>=(\d+)\.\d+,<(\d+)", mcp[0]), mcp
    low, high = map(int, re.fullmatch(r"mcp\[cli\]>=(\d+)\.\d+,<(\d+)", mcp[0]).groups())
    assert high == low + 1, f"상한은 바로 다음 큰 판: {mcp[0]}"
    assert f'specifier = ">={low}.0,<{high}"' in (ROOT / "uv.lock").read_text(encoding="utf-8"), "uv.lock 을 다시 잠그세요(uv lock)"
