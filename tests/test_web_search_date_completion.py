import src.agent_loop as agent_loop


DATE_EVIDENCE = (
    "CURRENT TIME RESULT\n"
    "Query: current utc date only current utc date\n"
    "[1] Current UTC time from time.foo: 2026-11-26T19:31:25.093Z\n"
    "Current UTC date: 2026-11-26. Current UTC time: 19:31:25. "
    "Full ISO timestamp: 2026-11-26T19:31:25+00:00.\n"
)


def test_date_only_answer_uses_evidence_when_model_answer_fails():
    out = agent_loop._web_search_date_only_postprocess(
        "Search the web and tell me the current UTC date. Give the date only.",
        "I was unable to retrieve a current UTC date using my current workspace.",
        DATE_EVIDENCE,
    )
    assert out == "2026-11-26"


def test_date_only_answer_prefers_date_in_model_answer():
    out = agent_loop._web_search_date_only_postprocess(
        "Tell me the current UTC date. Date only.",
        "The current UTC date is 2026-11-25.",
        DATE_EVIDENCE,
    )
    assert out == "2026-11-25"


def test_date_only_answer_ignores_evidence_for_other_requests():
    out = agent_loop._web_search_date_only_postprocess(
        "What time is it in UTC?",
        "19:31 UTC",
        DATE_EVIDENCE,
    )
    assert out == "19:31 UTC"


def test_date_only_failure_detector_requires_both_failure_and_dated_evidence():
    user = "Tell me the current UTC date. Date only."
    failed = "I was unable to retrieve a current UTC date from the search results."
    assert agent_loop._web_search_date_only_evidence_failure(
        user, failed, DATE_EVIDENCE
    )
    assert not agent_loop._web_search_date_only_evidence_failure(
        user, "2026-11-26", DATE_EVIDENCE
    )
    assert not agent_loop._web_search_date_only_evidence_failure(
        "What is the weather?", failed, DATE_EVIDENCE
    )
    assert not agent_loop._web_search_date_only_evidence_failure(
        user, failed, "No dated result was returned."
    )
