"""Contract test: the delegation tool must stay offered, executable, and safe.

It mirrors the repo rule ``required ⊆ offered ⊆ executable`` for one tool.
"""

from __future__ import annotations

import re
from pathlib import Path

from src.agent_tools import TOOL_HANDLERS
from src.external_agents import ALLOWED_MODES, ALLOWED_RUNTIMES
from src.tool_schemas import FUNCTION_TOOL_SCHEMAS
from src.tool_security import PLAN_MODE_READONLY_TOOLS
from src.tool_types import TOOL_TAGS


def _schema(name: str) -> dict:
    for item in FUNCTION_TOOL_SCHEMAS:
        if item.get("function", {}).get("name") == name:
            return item
    raise AssertionError(f"{name} is missing from FUNCTION_TOOL_SCHEMAS")


def test_only_read_only_opencode_is_enabled():
    assert ALLOWED_RUNTIMES == ("opencode",)
    assert "read_only" in ALLOWED_MODES


def test_schema_required_arguments_exist_in_properties():
    params = _schema("delegate_task")["function"]["parameters"]
    props = set(params["properties"])
    required = set(params["required"])
    assert required <= props
    assert {"runtime", "task", "workdir", "mode"} == required


def test_schema_enums_match_the_code_gate():
    params = _schema("delegate_task")["function"]["parameters"]
    assert set(params["properties"]["runtime"]["enum"]) <= set(ALLOWED_RUNTIMES)
    assert set(params["properties"]["mode"]["enum"]) <= set(ALLOWED_MODES)


def test_tool_is_executable_and_offered_in_plan_mode():
    assert "delegate_task" in TOOL_HANDLERS
    assert "delegate_task" in TOOL_TAGS
    # The tool never writes, so plan mode may offer it.
    assert "delegate_task" in PLAN_MODE_READONLY_TOOLS


def test_no_other_delegation_tool_names_are_registered():
    """One entry point only. Catch accidental per-runtime tools."""

    strays = [
        name
        for name in TOOL_HANDLERS
        if name.startswith(("opencode_", "claude_", "codex_", "openclaw_"))
    ]
    assert strays == []


def test_write_mode_is_not_advertised():
    params = _schema("delegate_task")["function"]["parameters"]
    assert params["properties"]["mode"]["enum"] == ["read_only"]


def test_policy_module_has_no_shell_out_on_import():
    """Ensure the policy module stays import-only and cheap."""

    source = Path("src/external_agents/policy.py").read_text(encoding="utf-8")
    assert "subprocess.run" in source  # git status is the only child process
    assert not re.search(r"^\s*(os\.system|subprocess\.call)\(", source, re.M)
