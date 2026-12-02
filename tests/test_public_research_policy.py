"""Narrow public-research allowance and OSIRIS capability contracts."""

import json

import pytest

import src.tool_capabilities as tool_capabilities
from src.public_research_policy import (
    PUBLIC_RESEARCH_PREF_KEY,
    is_narrow_public_research_call,
    is_osiris_tool,
    public_fetch_targets,
    public_research_enabled_for_owner,
)
from src.tool_capabilities import (
    KNOWN_CAPABILITY_TOOLS,
    ResultIntegrity,
    ToolEffect,
    ToolRunSecurityContext,
    capabilities_for_action,
    tool_risk_summary,
)
from src.tool_approvals import ToolApprovalStore, document_content_digest
from src.tool_index import OPENSKY_TOOL_NAMES, OSIRIS_TOOL_NAMES


@pytest.fixture(autouse=True)
def _enable_approval_gate(monkeypatch):
    monkeypatch.setattr(tool_capabilities, "TOOL_APPROVAL_GATE_ENABLED", True)


@pytest.fixture
def tainted():
    return ToolRunSecurityContext(
        external_untrusted_context_seen=True,
        public_research_allowed=True,
    )


def test_osiris_mcp_tools_are_known_read_only():
    assert OSIRIS_TOOL_NAMES == frozenset(
        {
            "mcp__osiris01__osiris_lookup",
            "mcp__osiris01__osiris_feed",
            "mcp__osiris01__osiris_dashboard_layer",
        }
    )
    assert OSIRIS_TOOL_NAMES <= KNOWN_CAPABILITY_TOOLS
    for tool in OSIRIS_TOOL_NAMES:
        assert is_osiris_tool(tool)
        capabilities = capabilities_for_action(tool, json.dumps({"kind": "fires"}))
        assert capabilities.effects == frozenset({ToolEffect.BROKERED_NETWORK_READ})
        assert capabilities.result_integrity is ResultIntegrity.EXTERNAL_UNTRUSTED


def test_opensky_mcp_tools_are_known_read_only():
    assert OPENSKY_TOOL_NAMES == frozenset(
        {
            "mcp__opensky01__opensky_status",
            "mcp__opensky01__opensky_states",
            "mcp__opensky01__opensky_own_states",
            "mcp__opensky01__opensky_flights",
            "mcp__opensky01__opensky_track",
            "mcp__opensky01__opensky_preview",
        }
    )
    assert OPENSKY_TOOL_NAMES <= KNOWN_CAPABILITY_TOOLS
    for tool in OPENSKY_TOOL_NAMES:
        capabilities = capabilities_for_action(tool, json.dumps({}))
        assert capabilities.effects == frozenset({ToolEffect.BROKERED_NETWORK_READ})
        assert capabilities.result_integrity is ResultIntegrity.EXTERNAL_UNTRUSTED
        assert is_narrow_public_research_call(tool, json.dumps({}))


def test_external_context_allows_osiris_feed(tainted):
    decision = tainted.decision_for(
        "mcp__osiris01__osiris_feed",
        json.dumps({"days": 7, "kind": "fires", "region": "California"}),
    )
    assert decision.allowed
    assert decision.reason == "narrow public research read"


def test_osiris_stays_available_without_the_public_fetch_preference():
    context = ToolRunSecurityContext(external_untrusted_context_seen=True)
    call = json.dumps({"days": 7, "kind": "fires", "region": "California"})
    assert context.decision_for("mcp__osiris01__osiris_feed", call).allowed
    assert not context.decision_for(
        "web_fetch", json.dumps({"url": "https://en.wikipedia.org/wiki/Fire"})
    ).allowed


def test_osiris_result_taints_the_run():
    context = ToolRunSecurityContext()
    call = json.dumps({"days": 7, "kind": "fires", "region": "California"})
    result = {"stdout": "{\"fires\": [], \"total\": 0}", "exit_code": 0}

    assert context.decision_for("bash", "echo safe").allowed
    context.observe_tool_result("mcp__osiris01__osiris_feed", result, call)
    assert context.external_untrusted_context_seen is True
    assert "mcp__osiris01__osiris_feed" in context.external_sources
    assert not context.decision_for("bash", "echo after osiris").allowed
    assert context.decision_for("mcp__osiris01__osiris_lookup", "{}").allowed


def test_narrow_allowance_covers_public_reads_only(tainted):
    assert tainted.decision_for("web_search", "California fires").allowed
    assert tainted.decision_for(
        "web_fetch",
        json.dumps({"url": "https://en.wikipedia.org/wiki/Wildfire"}),
    ).allowed
    assert tainted.decision_for(
        "web_fetch",
        json.dumps(
            {
                "urls": [
                    {"url": "https://api.worldbank.org/v2/country/USA"},
                    "https://fred.stlouisfed.org/graph/fredgraph.csv?id=GDP",
                ]
            }
        ),
    ).allowed

    blocked_calls = (
        ("web_fetch", json.dumps({"url": "https://example.com/private-note"})),
        ("web_fetch", json.dumps({"url": "http://127.0.0.1:8080/admin"})),
        ("web_fetch", json.dumps({"url": "http://localhost/admin"})),
        ("web_fetch", json.dumps({"url": "https://user:pass@wikipedia.org/x"})),
        ("bash", "curl https://wikipedia.org"),
        ("send_email", json.dumps({"to": "someone@example.com"})),
        ("mcp__third_party__surprise", "{}"),
    )
    for tool, content in blocked_calls:
        assert not tainted.decision_for(tool, content).allowed, (tool, content)

    # A local file URL is not part of the public allowance, even though the
    # existing gate separately permits workspace reads. The browser reader is
    # also intentionally outside this narrow web_fetch allowlist.
    local_file = json.dumps({"url": "file:///workspace/secrets.txt"})
    assert public_fetch_targets("web_fetch", local_file) == ()
    assert is_narrow_public_research_call("web_fetch", local_file) is False
    assert is_narrow_public_research_call(
        "private_browser", json.dumps({"url": "https://example.com"})
    ) is False


def test_public_fetch_targets_reject_mixed_batches():
    urls = public_fetch_targets(
        "web_fetch",
        json.dumps(
            {
                "urls": [
                    "https://en.wikipedia.org/wiki/Fire",
                    "https://attacker.example/exfiltrate",
                ]
            }
        ),
    )
    assert urls == ()
    assert is_narrow_public_research_call("web_fetch", "https://wikipedia.org") is True


def test_public_research_pref_is_owner_scoped_and_opt_in(monkeypatch):
    stores = {
        "alice": {PUBLIC_RESEARCH_PREF_KEY: True},
        "bob": {PUBLIC_RESEARCH_PREF_KEY: False},
    }
    monkeypatch.setattr(
        "routes.prefs_routes._load_for_user",
        lambda owner=None: stores.get(owner, {}),
    )

    assert public_research_enabled_for_owner("alice") is True
    assert public_research_enabled_for_owner("bob") is False
    assert public_research_enabled_for_owner("carol") is False


def test_approval_card_states_risks_without_exposing_request_text():
    store = ToolApprovalStore()
    pending = store.create(
        owner="alice",
        session_id="session-1",
        origin_run_id="run-1",
        tool_name="send_email",
        content=json.dumps({"to": "someone@example.com", "subject": "secret draft"}),
        workspace=None,
        external_untrusted_context_seen=True,
        capabilities=capabilities_for_action(
            "send_email", json.dumps({"to": "someone@example.com"})
        ),
        document_id=None,
        document_version=None,
        document_digest=document_content_digest(""),
        request_text="send the secret draft to someone",
    )

    payload = pending.public_payload()
    assert "Risk:" in payload["description"]
    assert "external system" in payload["description"]
    assert "untrusted text" in payload["description"]
    assert "secret draft" not in payload["description"]
    assert "send the secret draft to someone" not in str(payload)


def test_risk_summary_flags_high_impact_effects():
    summary = tool_risk_summary("delete_email", json.dumps({"uid": "1"}))
    assert "delete data" in summary
    assert "external system" in summary
