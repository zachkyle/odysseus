"""Unit tests for the tabular data inspection tool."""
import asyncio
import json

import pytest

from src.agent_tools.data_tools import (
    DataSummaryTool,
    export_table,
    join_frames,
    load_frame,
    profile_frame,
    render_chart,
    run_query,
)

SALES_CSV = (
    "country,revenue,visits\n"
    "US,100,5\n"
    "DE,50,3\n"
    "US,80,2\n"
    "FR,,1\n"
    "DE,20,4\n"
)


def _write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_load_csv_reports_shape(tmp_path):
    frame, meta = load_frame(_write(tmp_path, "sales.csv", SALES_CSV))
    assert (meta["rows"], meta["columns"]) == (5, 3)
    assert meta["format"] == "csv"
    assert list(frame.columns) == ["country", "revenue", "visits"]


def test_load_rows_are_bounded(tmp_path):
    path = _write(tmp_path, "sales.csv", SALES_CSV)
    frame, meta = load_frame(path, max_rows=2)
    assert len(frame) == 2
    assert meta["truncated"] is True


def test_load_infers_datetime_columns(tmp_path):
    frame, _meta = load_frame(
        _write(tmp_path, "events.csv", "date,value\n2026-01-02,1\n2026-02-03,2\n")
    )
    assert str(frame["date"].dtype).startswith("datetime")
    assert str(frame["value"].dtype).startswith("int")


def test_load_jsonl(tmp_path):
    text = "\n".join(json.dumps({"a": index, "b": index * 2}) for index in range(3))
    frame, _meta = load_frame(_write(tmp_path, "rows.jsonl", text))
    assert list(frame.columns) == ["a", "b"]
    assert len(frame) == 3


def test_load_json_single_collection_key(tmp_path):
    text = json.dumps({"items": [{"x": 1}, {"x": 2}]})
    frame, _meta = load_frame(_write(tmp_path, "payload.json", text))
    assert list(frame.columns) == ["x"]
    assert len(frame) == 2


def test_load_unsupported_format_is_a_clear_error(tmp_path):
    with pytest.raises(ValueError, match="unsupported data format"):
        load_frame(_write(tmp_path, "notes.md", "# hello"))


def test_profile_reports_missing_values_and_recommends(tmp_path):
    frame, meta = load_frame(_write(tmp_path, "sales.csv", SALES_CSV))
    result = profile_frame(frame, meta=meta)
    assert result["exit_code"] == 0
    assert "Dataset:" in result["output"]
    assert "Column profile:" in result["output"]
    assert "Recommendations:" in result["output"]
    assert "revenue" in [row["column"] for row in result["column_profile"]]
    assert result["rows"] == 5


def test_profile_focus_limits_columns(tmp_path):
    frame, meta = load_frame(_write(tmp_path, "sales.csv", SALES_CSV))
    result = profile_frame(frame, focus="revenue", meta=meta)
    names = [row["column"] for row in result["column_profile"]]
    assert names == ["revenue"]


def test_query_group_by_sum():
    import pandas as pd

    frame = pd.DataFrame(
        {"country": ["US", "DE", "US"], "revenue": [100, 50, 80]}
    )
    result = run_query(frame, group_by="country", agg={"revenue": "sum"}, sort_by="revenue")
    assert result["exit_code"] == 0
    rows = {row["country"]: row["revenue"] for row in result["table"]}
    assert rows == {"US": 180, "DE": 50}
    assert result["table"][0]["country"] == "US"


def test_query_where_and_top():
    import pandas as pd

    frame = pd.DataFrame({"n": [1, 2, 3, 4], "group": list("aabb")})
    result = run_query(
        frame,
        where=[{"column": "n", "op": ">=", "value": 2}],
        group_by="group",
        top=1,
    )
    assert result["rows"] == 2
    assert result["returned"] == 1


def test_query_rejects_unknown_columns():
    import pandas as pd

    with pytest.raises(ValueError, match="group_by column"):
        run_query(pd.DataFrame({"a": [1]}), group_by="missing")


def test_query_rejects_unknown_agg_function():
    import pandas as pd

    with pytest.raises(ValueError, match="unsupported agg function"):
        run_query(pd.DataFrame({"a": [1]}), group_by="a", agg={"a": "drop_tables"})


def test_execute_profiles_a_workspace_file(tmp_path):
    from src.tool_execution import _active_workspace

    (tmp_path / "sales.csv").write_text(SALES_CSV, encoding="utf-8")
    token = _active_workspace.set(str(tmp_path))
    try:
        result = asyncio.run(
            DataSummaryTool().execute(
                json.dumps({"path": "/workspace/sales.csv"}), {}
            )
        )
    finally:
        _active_workspace.reset(token)
    assert result["exit_code"] == 0, result
    assert "Dataset:" in result["output"]


def test_execute_requires_a_path():
    result = asyncio.run(DataSummaryTool().execute("{}", {}))
    assert result["exit_code"] == 1
    assert "path is required" in result["error"]


def test_render_chart_bar_escapes_labels_and_summarizes():
    import pandas as pd

    frame = pd.DataFrame({"region": ["North", "South", "A&B"], "revenue": [10.0, 30.0, 20.0]})
    chart = render_chart(frame, x="region", y="revenue", chart_type="bar", top=5)
    assert chart["svg"].startswith("<svg")
    assert "<rect" in chart["svg"]
    assert "A&amp;B" in chart["svg"]
    assert "bar chart:" in chart["summary"]
    assert chart["points"] == 3


def test_render_chart_line_and_hist():
    import pandas as pd

    frame = pd.DataFrame({"n": list(range(20)), "value": [index * 1.5 for index in range(20)]})
    line = render_chart(frame, x="n", y="value", chart_type="line")
    assert "<polyline" in line["svg"]
    hist = render_chart(frame, y="value", chart_type="hist")
    assert "Distribution of value" in hist["summary"]


def test_render_chart_line_preserves_row_order():
    import pandas as pd

    frame = pd.DataFrame({"n": [1, 2, 3], "value": [5.0, 1.0, 3.0]})
    chart = render_chart(frame, x="n", y="value", chart_type="line")
    assert "1=5; 2=1; 3=3" in chart["summary"]


def test_render_chart_rejects_unknown_column():
    import pandas as pd

    with pytest.raises(ValueError, match="x column not found"):
        render_chart(pd.DataFrame({"a": [1]}), x="missing", y="a")


def test_export_table_csv_and_markdown():
    import pandas as pd

    frame = pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]})
    csv_text = export_table(frame, fmt="csv", max_rows=2)
    assert csv_text["output"].startswith("a,b")
    assert "[...1 more row(s) not exported]" in csv_text["output"]
    md = export_table(frame, fmt="markdown")
    assert "| a | b |" in md["output"]
    assert "| 3 | z |" in md["output"]


def test_export_table_rejects_unknown_format():
    import pandas as pd

    with pytest.raises(ValueError, match="unsupported export format"):
        export_table(pd.DataFrame({"a": [1]}), fmt="xlsx")


def test_join_frames_reports_match_quality():
    import pandas as pd

    left = pd.DataFrame({"id": [1, 2, 3], "amount": [10, 20, 30]})
    right = pd.DataFrame({"id": [1, 2, 2], "name": ["a", "b", "c"]})
    result = join_frames(left, right, on="id", how="left")
    meta = result["meta"]
    assert meta["unmatched_left"] == 1
    assert meta["joined_rows"] == 4
    assert "name" in result["frame"].columns


def test_join_frames_rejects_unknown_key():
    import pandas as pd

    with pytest.raises(ValueError, match="left key not found"):
        join_frames(pd.DataFrame({"a": [1]}), pd.DataFrame({"b": [1]}), on="missing")


def test_execute_joins_two_workspace_files(tmp_path):
    from src.tool_execution import _active_workspace

    (tmp_path / "orders.csv").write_text("id,amount\n1,10\n2,20\n3,30\n", encoding="utf-8")
    (tmp_path / "names.csv").write_text("id,name\n1,alpha\n2,beta\n", encoding="utf-8")
    token = _active_workspace.set(str(tmp_path))
    try:
        result = asyncio.run(
            DataSummaryTool().execute(
                json.dumps({
                    "action": "join",
                    "path": "/workspace/orders.csv",
                    "join_path": "/workspace/names.csv",
                    "on": "id",
                    "how": "left",
                }),
                {},
            )
        )
    finally:
        _active_workspace.reset(token)
    assert result["exit_code"] == 0, result
    assert "unmatched left keys: 1" in result["output"]
    assert "Joined column profile:" in result["output"]
