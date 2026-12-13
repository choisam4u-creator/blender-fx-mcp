# 도구 인자 스키마의 enum·minimum·maximum 이 서버가 실제로 막는 값과 같은지. 블렌더 없이 공식 클라이언트(메모리 연결)로 돈다.
# 스키마는 CHOICES·RANGES 에서 만들어지므로, 여기서는 "스키마가 말한 대로 서버가 막는다" 와 "기본값이 스키마 안" 을 본다.
import anyio
import pytest
from mcp import Client

from blender_fx_mcp import bridge, server
from blender_fx_mcp.bridge import BlenderError


async def _list():
    async with Client(server.mcp) as client:
        return (await client.list_tools()).tools


TOOLS = {t.name: t for t in anyio.run(_list)}
LIMITED = [(t.name, arg, prop) for t in TOOLS.values() for arg, prop in t.input_schema.get("properties", {}).items()
           if {"enum", "minimum", "maximum"} & prop.keys()]


def _base_args(tool):
    """필수 인자와 target 을 연습 건물 이름으로(explode 는 target 이 있을 때만 조각내기 인자를 쓰고 검사한다)."""
    schema = TOOLS[tool].input_schema
    names = set(schema.get("required", [])) | ({"target"} & schema.get("properties", {}).keys())
    return dict.fromkeys(names, "Building")


def test_schema_lists_every_server_choice_a_tool_takes():
    """CHOICES 의 목록 인자 중 도구가 받는(기본값이 목록 안인) 것은 모두 스키마 enum 에 있다 — 도구와 레시피 이름 짝(TOOL_RECIPES)이 빠지지 않게."""
    shown = {(tool, arg) for tool, arg, prop in LIMITED if "enum" in prop}
    missing = []
    for tool, t in TOOLS.items():
        props = t.input_schema.get("properties", {})
        for recipe in server.TOOL_RECIPES.get(tool, (tool,)):
            for arg, allowed in server.CHOICES.get(recipe, {}).items():
                if arg in props and props[arg].get("default", allowed[0]) in allowed and (tool, arg) not in shown:
                    missing.append((tool, arg))
    assert not missing, missing
    assert len(shown) >= 20, sorted(shown)


@pytest.mark.parametrize(("tool", "arg", "prop"), LIMITED, ids=[f"{t}.{a}" for t, a, _ in LIMITED])
def test_default_is_inside_the_schema(tool, arg, prop):
    if "default" not in prop:
        return
    default = prop["default"]
    assert "enum" not in prop or default in prop["enum"]
    assert "minimum" not in prop or default >= prop["minimum"]
    assert "maximum" not in prop or default <= prop["maximum"]


@pytest.mark.parametrize(("tool", "arg", "prop"), LIMITED, ids=[f"{t}.{a}" for t, a, _ in LIMITED])
def test_server_rejects_what_the_schema_excludes(monkeypatch, tmp_path, tool, arg, prop):
    """스키마 밖 값을 주면 블렌더에 닿기 전에 그 인자 이름과 가능한 값을 말하는 실패가 난다(스키마를 무시하는 클라이언트라도)."""
    monkeypatch.setenv("BLENDER_FX_OUT", str(tmp_path))
    monkeypatch.setenv("BLENDER_FX_LANG", "en")

    def reached(*a, **k):
        raise BlenderError("reached Blender")

    monkeypatch.setattr(bridge, "run_python", reached)
    if "enum" in prop:
        bad, said = "zzz", "Choose one of: " + " / ".join(prop["enum"])
    elif "maximum" in prop:
        bad, said = prop["maximum"] + 1, "out of range"
    else:
        bad, said = prop["minimum"] - 1, "out of range"

    async def call():
        async with Client(server.mcp) as client:
            return await client.call_tool(tool, {**_base_args(tool), arg: bad})

    result = anyio.run(call)
    text = result.content[0].text
    assert text.startswith("Failed:") and "reached Blender" not in text and arg in text and said in text, text
