import json

from src.agent_loop import (
    _osiris_preemptive_summary,
    _parse_explicit_osiris_tool_call,
    _parse_natural_osiris_feed_request,
)


def test_explicit_osiris_feed_call_is_parsed():
    message = (
        'Call mcp__osiris01__osiris_feed now with '
        '{"kind":"fires","days":7,"region":"California"}. '
        'Do not call any other tool.'
    )
    parsed = _parse_explicit_osiris_tool_call(message)
    assert parsed is not None
    tool, args = parsed
    assert tool == "mcp__osiris01__osiris_feed"
    assert json.loads(args) == {"kind": "fires", "days": 7, "region": "California"}


def test_explicit_osiris_lookup_and_layer_calls_are_parsed():
    lookup = _parse_explicit_osiris_tool_call(
        'run mcp__osiris01__osiris_lookup {"kind":"cve","subject":"CVE-2026-0001"}'
    )
    assert lookup is not None
    assert lookup[0] == "mcp__osiris01__osiris_lookup"

    layer = _parse_explicit_osiris_tool_call(
        'use mcp__osiris01__osiris_dashboard_layer {"layer":"fires","region":"California"}'
    )
    assert layer is not None
    assert layer[0] == "mcp__osiris01__osiris_dashboard_layer"


def test_natural_language_and_multiple_tool_names_are_not_parsed():
    assert _parse_explicit_osiris_tool_call(
        "Pull wildfire data for California from OSIRIS."
    ) is None
    assert _parse_explicit_osiris_tool_call(
        "Call mcp__osiris01__osiris_feed and mcp__osiris01__osiris_lookup "
        '{"kind":"fires"}'
    ) is None
    assert _parse_explicit_osiris_tool_call(
        "Explain mcp__osiris01__osiris_feed {\"kind\":\"fires\"}"
    ) is None


def test_natural_osiris_wildfire_request_is_parsed():
    parsed = _parse_natural_osiris_feed_request(
        "access Osiris AI and pull information about wildfires in California"
    )
    assert parsed is not None
    tool, args = parsed
    assert tool == "mcp__osiris01__osiris_feed"
    assert json.loads(args) == {"kind": "fires", "days": 7, "region": "California"}

    parsed_days = _parse_natural_osiris_feed_request(
        "Use OSIRIS to show active fires in Oregon over the last 3 days"
    )
    assert parsed_days is not None
    assert json.loads(parsed_days[1]) == {"kind": "fires", "days": 3, "region": "Oregon"}


def test_california_wildfire_phrase_without_preposition_is_parsed():
    parsed = _parse_natural_osiris_feed_request(
        "show me the data on california wild fires though osiris"
    )
    assert parsed is not None
    assert json.loads(parsed[1]) == {"kind": "fires", "days": 7, "region": "California"}


def test_natural_osiris_parser_stays_scoped():
    assert _parse_natural_osiris_feed_request(
        "Pull wildfire data for California"
    ) is None
    assert _parse_natural_osiris_feed_request(
        "Use OSIRIS to email California wildfire updates"
    ) is None
    assert _parse_natural_osiris_feed_request(
        "Use OSIRIS to show earthquakes in California"
    ) is None


def test_invalid_or_missing_arguments_are_not_parsed():
    assert _parse_explicit_osiris_tool_call(
        "Call mcp__osiris01__osiris_feed"
    ) is None
    assert _parse_explicit_osiris_tool_call(
        "Call mcp__osiris01__osiris_feed {not json}"
    ) is None
    assert _parse_explicit_osiris_tool_call(
        "Call mcp__osiris01__osiris_feed {}"
    ) is None


def test_osiris_summary_reports_rows_and_viewer_caps():
    envelope = {
        "ok": True,
        "status": 200,
        "url": "https://osirisai.live/api/fires?days=7&region=California",
        "characters": 14014,
        "truncated": True,
        "result": json.dumps({"fires": [{"lat": 1, "lng": 2}] * 65}),
    }
    summary = _osiris_preemptive_summary(json.dumps(envelope))
    assert "65 fires" in summary
    assert "200 markers" in summary
    assert "50 rows" in summary
    assert "truncated" in summary


def test_osiris_summary_salvages_truncated_result():
    envelope = (
        '{\n  "ok": true,\n  "status": 200,\n'
        '  "truncated": true,\n'
        '  "result": "{\\"fires\\":[{\\"lat\\":1,\\"lng\\":2},'
        '{\\"lat\\":3,\\"lng\\":4}]... (truncated, 65 total characters)"\n}'
    )
    summary = _osiris_preemptive_summary(envelope)
    assert "OSIRIS returned 2 fires" in summary
    assert "truncated" in summary


def test_osiris_summary_separates_upstream_and_recovered_counts():
    rows = [
        {
            "lat": 1 + index / 1000,
            "lng": 2,
            "brightness": 300,
            "confidence": 85,
            "frp": 1.5,
            "date": "2026-11-27",
            "time": "12:00:00",
        }
        for index in range(112)
    ]
    envelope = {
        "ok": True,
        "status": 200,
        "url": "https://osirisai.live/api/fires?days=7&bbox=-124.4%2C32.5%2C-114.1%2C42.0",
        "characters": 14014,
        "truncated": True,
        "result": json.dumps({"fires": rows}),
    }
    summary = _osiris_preemptive_summary(json.dumps(envelope))

    assert "OSIRIS returned 112 fires." in summary
    assert "viewer recovered" in summary
    assert "complete rows" in summary
    assert "200 markers" in summary
    assert "50 rows" in summary


def test_osiris_summary_names_requested_region():
    envelope = {
        "ok": True,
        "region_requested": "California",
        "matched_total": 0,
        "result": json.dumps({"fires": []}),
    }
    summary = _osiris_preemptive_summary(json.dumps(envelope))
    assert "Requested region: California." in summary
    assert "Rows inside the requested box: 0." in summary


def test_osiris_summary_reports_failure():
    summary = _osiris_preemptive_summary(
        json.dumps({"ok": False, "error": "unknown_kind"})
    )
    assert "OSIRIS request failed" in summary
    assert "unknown_kind" in summary


def test_osiris_summary_reports_empty_failed_result():
    result = {
        "ok": False,
        "exit_code": 1,
        "stderr": "Error: HTTP 403 from https://osirisai.live/api/fires",
        "stdout": "",
    }
    summary = _osiris_preemptive_summary("", result)
    assert "OSIRIS request failed" in summary
    assert "HTTP 403" in summary
