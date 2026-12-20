import json

import pytest
from pydantic import BaseModel, Field

from poly_agent_harness.mcp_adapter import Registry
from poly_agent_harness.skill_registry import load_skills


class Args(BaseModel):
    count: int = Field(ge=1)


def request(args):
    return {"jsonrpc": "2.0", "method": "tools/call", "id": 0,
            "params": {"name": "repeat", "arguments": args}}


def test_list_and_call():
    tools = Registry()
    tools.register("repeat", Args, lambda a: "x" * a.count)
    listing = tools.dispatch({"jsonrpc": "2.0", "method": "tools/list", "id": "a"})
    schema = listing["result"]["tools"][0]["inputSchema"]
    assert schema["properties"]["count"]["minimum"] == 1
    assert schema["additionalProperties"] is False
    result = tools.dispatch(json.dumps(request({"count": 2})))
    assert result["id"] == 0
    assert result["result"]["content"][0]["text"] == "xx"


@pytest.mark.parametrize("args", [{}, {"count": 0}, {"count": "2"}, {"count": 1, "x": 0}, []])
def test_strict_validation(args):
    tools = Registry()
    tools.register("repeat", Args, lambda _: pytest.fail("handler should not run"))
    assert tools.dispatch(request(args))["error"]["code"] == -32602


def test_policy_enforced_before_side_effect():
    calls = []
    tools = Registry()
    tools.register("repeat", Args, calls.append, write=True)
    req = request({"count": 1})
    assert tools.dispatch(req)["error"]["code"] == -32001
    assert not calls
    tools.allow_write = True
    del req["id"]
    assert tools.dispatch(req) is None
    assert calls == [Args(count=1)]


def test_rpc_errors():
    tools = Registry()
    assert tools.dispatch("{")["error"]["code"] == -32700
    assert tools.dispatch({})["error"]["code"] == -32600
    unknown = {"method": "missing", "id": 1, "jsonrpc": "2.0"}
    assert tools.dispatch(unknown)["error"]["code"] == -32601


def test_bundled_skills():
    skills = load_skills()
    assert [s.name for s in skills if s.matches("REVIEW this experiment")] == [
        "code-review-loop", "paper-experiment-audit"]
    assert not any(s.matches("preview") for s in skills)


def test_yaml_and_duplicate_detection(tmp_path):
    content = "---\nname: test\ndescription: >\n  Multi\n  line\ntriggers: [check, c++]\n---\nRun it."
    (tmp_path / "SKILL.md").write_text(content)
    skill, = load_skills(tmp_path)
    assert skill.description == "Multi line" and skill.matches("C++")
    assert skill.instructions == "Run it."
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested/SKILL.md").write_text(content)
    with pytest.raises(ValueError, match="Duplicate"):
        load_skills(tmp_path)


def test_malformed_yaml(tmp_path):
    (tmp_path / "SKILL.md").write_text("---\nname: [\n---\nBad")
    with pytest.raises(ValueError, match="SKILL.md"):
        load_skills(tmp_path)
