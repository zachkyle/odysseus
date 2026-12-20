"""Tabular data inspection and analysis tools.

``data_summary`` turns an arbitrary local data file into a bounded,
model-readable profile: shape, column quality, numeric distributions,
correlations, findings and concrete next steps. The same tool can answer a
structured ``query`` (group by, aggregate, filter, sort, top-N) without
executing model-authored code.

All loading goes through the workspace path resolver, the same confinement
``read_file`` uses. pandas is imported lazily inside the entry points so
startup and unrelated tools do not pay for it.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any, Dict, Iterable, Optional

# Tabular suffix -> loader kind. Excel and Parquet loaders are optional: they
# report the missing package instead of failing the whole tool.
_CSV_SUFFIXES = {".csv", ".tsv", ".tab", ".txt"}
_JSON_SUFFIXES = {".json"}
_JSONL_SUFFIXES = {".jsonl", ".ndjson"}
_EXCEL_SUFFIXES = {".xlsx", ".xlsm", ".xls"}
_PARQUET_SUFFIXES = {".parquet", ".pq"}

_MAX_FILE_BYTES = 250 * 1024 * 1024
_DEFAULT_MAX_ROWS = 50_000
_HARD_MAX_ROWS = 500_000
_AGG_FUNCS = {"sum", "mean", "median", "min", "max", "count", "std", "nunique"}

_DATE_NAME_RE = re.compile(
    r"(^|_)(date|datetime|timestamp|time|day|month|year|created|updated)(_|$)",
    re.I,
)
_DATE_LIKE_RE = re.compile(
    r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}|^\d{1,2}[-/]\d{1,2}[-/]\d{4}|\d{4}-\d{2}-\d{2}T",
    re.I,
)
_ID_NAME_RE = re.compile(r"(^|_)(id|uuid|guid|key|code)$", re.I)


def _infer_datetimes(frame: Any) -> Any:
    """Convert date-like text columns to datetime, conservatively.

    Only columns whose name or sampled values look like dates are converted,
    and only when at least 90% of the non-null values parse. This keeps
    identifiers and free text as text.
    """
    pd = _pd()
    for name in list(frame.columns):
        series = frame[name]
        if not (pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series)):
            continue
        sample = series.dropna().head(50).astype(str)
        if sample.empty:
            continue
        looks = float(sample.str.match(_DATE_LIKE_RE).mean())
        named = bool(_DATE_NAME_RE.search(str(name)))
        if not ((named and looks >= 0.5) or looks >= 0.9):
            continue
        converted = pd.to_datetime(series, errors="coerce", format="mixed")
        if converted.notna().mean() >= 0.9:
            frame[name] = converted
    return frame


def _pd():
    import pandas as pd

    return pd


def _read_delimiter(path: str, sep: Optional[str]) -> Optional[str]:
    if sep:
        return sep
    if path.lower().endswith((".tsv", ".tab")):
        return "\t"
    try:
        import csv

        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            sample = handle.read(8192)
        if sample:
            return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except Exception:
        pass
    return None


def load_frame(
    path: str,
    *,
    max_rows: int = _DEFAULT_MAX_ROWS,
    sheet: Optional[str] = None,
    sep: Optional[str] = None,
) -> tuple[Any, Dict[str, Any]]:
    """Load a supported file into a DataFrame with a bounded row count.

    Returns ``(frame, meta)`` where meta records the format, truncation and
    size facts used in the tool output. Raises ValueError with a readable
    message for unsupported or unreadable input.
    """
    pd = _pd()
    suffix = os.path.splitext(path)[1].lower()
    max_rows = max(1, min(int(max_rows or _DEFAULT_MAX_ROWS), _HARD_MAX_ROWS))
    size = os.path.getsize(path)
    if size > _MAX_FILE_BYTES:
        raise ValueError(
            f"file is {size:,} bytes; the data_summary limit is {_MAX_FILE_BYTES:,}"
        )
    meta: Dict[str, Any] = {
        "path": path,
        "bytes": size,
        "format": suffix.lstrip(".") or "text",
        "row_limit": max_rows,
        "truncated": False,
    }
    if suffix in _CSV_SUFFIXES:
        delimiter = _read_delimiter(path, sep)
        frame = pd.read_csv(
            path,
            nrows=max_rows + 1,
            sep=delimiter,
            engine="python" if delimiter is None else "c",
            on_bad_lines="skip",
            low_memory=False,
        )
    elif suffix in _JSONL_SUFFIXES:
        frame = pd.read_json(path, lines=True)
        frame = frame.head(max_rows + 1)
    elif suffix in _JSON_SUFFIXES:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            payload = json.load(handle)
        if isinstance(payload, list) and payload and isinstance(payload[0], dict):
            frame = pd.json_normalize(payload)
        elif (
            isinstance(payload, dict)
            and len(payload) == 1
            and isinstance(next(iter(payload.values())), list)
            and next(iter(payload.values()))
            and isinstance(next(iter(payload.values()))[0], dict)
        ):
            # {"items": [{...}, {...}]} -> one row per item.
            frame = pd.json_normalize(next(iter(payload.values())))
        elif isinstance(payload, dict):
            # A dict of columns or a single record; normalize nested keys.
            frame = pd.json_normalize(payload) if not all(
                isinstance(value, (list, dict)) for value in payload.values()
            ) else pd.DataFrame(payload)
        else:
            frame = pd.DataFrame(payload)
        frame = frame.head(max_rows + 1)
    elif suffix in _EXCEL_SUFFIXES:
        try:
            frame = pd.read_excel(path, sheet_name=sheet or 0, nrows=max_rows + 1)
        except ImportError as exc:
            raise ValueError(
                "Excel input needs the optional openpyxl package in this runtime "
                f"({exc})"
            ) from exc
    elif suffix in _PARQUET_SUFFIXES:
        try:
            frame = pd.read_parquet(path)
        except ImportError as exc:
            raise ValueError(
                "Parquet input needs the optional pyarrow package in this runtime "
                f"({exc})"
            ) from exc
        frame = frame.head(max_rows + 1)
    else:
        raise ValueError(
            "unsupported data format"
            + (f" {suffix!r}" if suffix else "")
            + "; use CSV/TSV, JSON/JSONL"
        )
    if len(frame) > max_rows:
        frame = frame.head(max_rows)
        meta["truncated"] = True
    frame = _infer_datetimes(frame)
    meta["rows"] = int(len(frame))
    meta["columns"] = int(len(frame.columns))
    return frame, meta


def _normalize(value: Any) -> str:
    import re

    return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())


def _top_values(series: Any, count: int = 3) -> list[str]:
    try:
        values = series.dropna().value_counts().head(count)
    except TypeError:  # unhashable cell values
        return []
    return [
        f"{str(index)[:28]} ({int(number)})" for index, number in values.items()
    ]


def _column_profile(frame: Any) -> list[Dict[str, Any]]:
    pd = _pd()
    total = max(len(frame), 1)
    rows: list[Dict[str, Any]] = []
    for name in frame.columns:
        series = frame[name]
        non_null = int(series.notna().sum())
        try:
            unique = int(series.nunique(dropna=True))
        except TypeError:
            unique = -1
        row: Dict[str, Any] = {
            "column": str(name)[:40],
            "dtype": str(series.dtype),
            "non_null": non_null,
            "null_%": round(100.0 * (total - non_null) / total, 1),
            "unique": unique,
        }
        if pd.api.types.is_numeric_dtype(series):
            clean = series.dropna()
            if len(clean):
                row["mean"] = round(float(clean.mean()), 4)
                row["median"] = round(float(clean.median()), 4)
                row["std"] = round(float(clean.std()), 4) if len(clean) > 1 else 0.0
                row["min"] = clean.min() if not hasattr(clean.min(), "item") else clean.min().item()
                row["max"] = clean.max() if not hasattr(clean.max(), "item") else clean.max().item()
        elif pd.api.types.is_datetime64_any_dtype(series):
            clean = series.dropna()
            if len(clean):
                row["min"] = str(clean.min())[:19]
                row["max"] = str(clean.max())[:19]
        else:
            row["top"] = "; ".join(_top_values(series))
        rows.append(row)
    return rows


def _correlations(frame: Any, threshold: float = 0.5, limit: int = 5) -> list[str]:
    pd = _pd()
    numeric = frame.select_dtypes(include="number")
    if numeric.shape[1] < 2 or len(numeric) < 3:
        return []
    corr = numeric.corr(numeric_only=True)
    pairs: list[tuple[float, str, str]] = []
    columns = list(corr.columns)
    for i, left in enumerate(columns):
        for right in columns[i + 1:]:
            value = corr.at[left, right]
            if pd.notna(value) and abs(float(value)) >= threshold:
                pairs.append((abs(float(value)), str(left), str(right)))
    pairs.sort(reverse=True)
    seen: set[str] = set()
    lines: list[str] = []
    for strength, left, right in pairs:
        if left in seen or right in seen:
            continue
        seen.update({left, right})
        lines.append(f"{left} <-> {right}: r={corr.at[left, right]:.2f}")
        if len(lines) >= limit:
            break
    return lines


def profile_frame(
    frame: Any,
    *,
    focus: str = "",
    path_label: str = "",
    meta: Optional[Dict[str, Any]] = None,
    sample: int = 3,
) -> Dict[str, Any]:
    """Build the bounded profile payload used by the tool output."""
    pd = _pd()
    from src.agent_tools.tabular import compact_records

    meta = meta or {}
    rows, columns = int(len(frame)), int(len(frame.columns))
    memory = int(frame.memory_usage(deep=True).sum())
    duplicates = int(frame.duplicated().sum())
    focus_norm = _normalize(focus)
    column_rows = _column_profile(frame)
    focus_applied = False
    if focus_norm:
        matched = [
            row for row in column_rows
            if focus_norm in _normalize(row["column"])
        ]
        if matched:
            column_rows = matched
            focus_applied = True

    numeric = frame.select_dtypes(include="number")
    findings: list[str] = []
    recommendations: list[str] = []

    for row in column_rows:
        name, null_pct, dtype = row["column"], row["null_%"], row["dtype"]
        if null_pct >= 50:
            findings.append(f"{name}: {null_pct}% missing ({dtype}).")
            recommendations.append(f"Drop or impute {name} before analysis; it is more than half empty.")
        elif null_pct >= 10:
            findings.append(f"{name}: {null_pct}% missing.")
            recommendations.append(f"Check why {name} is missing; impute only if the gap is random.")
        if row["unique"] == 1 and rows > 1:
            recommendations.append(f"Drop {name}: it has one value and carries no signal.")
        elif _ID_NAME_RE.search(name):
            recommendations.append(f"{name} looks like an identifier; exclude it from grouping and models.")
        elif row["unique"] > max(50, rows * 0.9) and "top" in row:
            recommendations.append(f"Treat {name} as an identifier, not a category; exclude it from grouping.")
    if duplicates:
        findings.append(f"{duplicates} duplicate row(s).")
        recommendations.append("Deduplicate rows before aggregating.")
    if rows < 30:
        recommendations.append(f"Only {rows} rows: treat differences as noise, not evidence.")

    for line in _correlations(frame):
        findings.append(f"Correlated columns: {line}.")
        recommendations.append(f"{line.split(' <-> ')[0]} and {line.split(' <-> ')[1].split(':')[0]} move together; do not treat both as independent evidence.")

    if not numeric.empty:
        for name in numeric.columns:
            series = numeric[name].dropna()
            if len(series) < 8:
                continue
            q1, q3 = series.quantile([0.25, 0.75])
            spread = q3 - q1
            if spread > 0:
                outliers = int(((series < q1 - 1.5 * spread) | (series > q3 + 1.5 * spread)).sum())
                if outliers:
                    findings.append(f"{name}: {outliers} outlier(s) outside 1.5x IQR.")
                    recommendations.append(f"Clip or log-scale {name} before comparing averages.")

    datetime_columns = [
        str(name) for name in frame.columns
        if pd.api.types.is_datetime64_any_dtype(frame[name])
    ]
    if datetime_columns:
        recommendations.append(
            "Group by month on " + ", ".join(datetime_columns[:2]) + " to see the trend over time."
        )

    # Concrete query examples keep the recommendation actionable.
    categorical = [
        name for name in frame.columns
        if (pd.api.types.is_string_dtype(frame[name]) or str(frame[name].dtype) == "category")
        and 1 < frame[name].nunique(dropna=True) <= 50
    ]
    if numeric.shape[1] and categorical:
        recommendations.append(
            'Example: {"action": "query", "path": "<same path>", '
            f'"group_by": "{categorical[0]}", "agg": {{"{numeric.columns[0]}": "mean"}}, '
            '"top": 10}'
        )
    if focus_applied:
        recommendations.insert(0, f"Focus {focus!r} was applied to column selection.")

    output: list[str] = []
    size = f"{meta.get('bytes', 0):,} bytes"
    output.append(
        f"Dataset: {path_label or meta.get('path', '')} ({meta.get('format', '?')}, {size})"
        f" -> {rows:,} rows x {columns} columns, {memory:,} bytes in memory"
        + (f" (limited to {meta.get('row_limit'):,} rows)" if meta.get("truncated") else "")
    )
    output.append("")
    output.append("Column profile:")
    output.append(compact_records(column_rows, max_rows=40, max_colwidth=48))
    if not numeric.empty:
        describe = numeric.describe().T
        rows_out = []
        for name, record in describe.iterrows():
            rows_out.append({
                "column": str(name)[:32],
                "count": int(record.get("count") or 0),
                "mean": round(float(record.get("mean") or 0), 4),
                "std": round(float(record.get("std") or 0), 4),
                "min": round(float(record.get("min") or 0), 4),
                "50%": round(float(record.get("50%") or 0), 4),
                "max": round(float(record.get("max") or 0), 4),
            })
        output.append("")
        output.append("Numeric summary:")
        output.append(compact_records(rows_out, max_rows=30, max_colwidth=40))
    if sample > 0 and rows:
        output.append("")
        output.append(f"Sample ({min(sample, rows)} row(s)):")
        preview = frame.head(sample).astype(str)
        output.append(compact_records(preview.to_dict("records"), max_rows=sample, max_colwidth=40))
    if findings:
        output.append("")
        output.append("Findings:")
        output.extend(f"- {line}" for line in findings[:12])
    output.append("")
    output.append("Recommendations:")
    output.extend(f"- {line}" for line in list(dict.fromkeys(recommendations))[:10])
    if not recommendations:
        output.append("- Data looks clean; proceed with a grouped query to test a hypothesis.")
    return {
        "output": "\n".join(output),
        "rows": rows,
        "columns": columns,
        "duplicates": duplicates,
        "column_profile": column_rows,
        "findings": findings,
        "recommendations": list(dict.fromkeys(recommendations)),
        "exit_code": 0,
    }


def _coerce(value: Any, series: Any) -> Any:
    if value is None:
        return None
    try:
        if str(series.dtype).startswith(("int", "float")):
            return float(value)
        if "datetime" in str(series.dtype):
            import pandas as pd

            return pd.to_datetime(value)
    except (TypeError, ValueError):
        return value
    return value


def _apply_where(frame: Any, where: Any) -> Any:
    """Apply ANDed {column, op, value} conditions without evaluating code."""
    conditions = where if isinstance(where, list) else [where] if where else []
    for condition in conditions:
        if not isinstance(condition, dict):
            raise ValueError("where entries must be objects with column/op/value")
        column = condition.get("column")
        if column not in frame.columns:
            raise ValueError(f"where column not found: {column!r}")
        op = str(condition.get("op") or "==").lower()
        value = _coerce(condition.get("value"), frame[column])
        series = frame[column]
        if op in {"==", "eq"}:
            mask = series == value
        elif op in {"!=", "ne"}:
            mask = series != value
        elif op in {">", "gt"}:
            mask = series > value
        elif op in {">=", "gte"}:
            mask = series >= value
        elif op in {"<", "lt"}:
            mask = series < value
        elif op in {"<=", "lte"}:
            mask = series <= value
        elif op in {"contains", "has"}:
            mask = series.astype(str).str.contains(str(value), case=False, na=False, regex=False)
        elif op in {"in", "one_of"}:
            values = value if isinstance(value, list) else [value]
            mask = series.isin(values)
        elif op in {"notna", "exists"}:
            mask = series.notna()
        elif op in {"isna", "missing"}:
            mask = series.isna()
        else:
            raise ValueError(f"unsupported where op: {op!r}")
        frame = frame[mask]
    return frame


def run_query(
    frame: Any,
    *,
    group_by: Any = None,
    agg: Any = None,
    where: Any = None,
    columns: Any = None,
    sort_by: str = "",
    ascending: bool = False,
    top: int = 20,
) -> Dict[str, Any]:
    """Run a structured, code-free query over the loaded frame."""
    from src.agent_tools.tabular import compact_records

    top = max(1, min(int(top or 20), 100))
    working = _apply_where(frame, where)
    if columns:
        wanted = [column for column in columns if column in working.columns]
        if wanted:
            working = working[wanted]
    if group_by:
        keys = [group_by] if isinstance(group_by, str) else list(group_by)
        missing = [key for key in keys if key not in working.columns]
        if missing:
            raise ValueError("group_by column(s) not found: " + ", ".join(map(str, missing)))
        if isinstance(agg, dict) and agg:
            spec = {}
            for column, func in agg.items():
                if column not in working.columns:
                    raise ValueError(f"agg column not found: {column!r}")
                if str(func).lower() not in _AGG_FUNCS:
                    raise ValueError(f"unsupported agg function: {func!r}")
                spec[column] = str(func).lower()
            result = working.groupby(keys, dropna=False).agg(spec).reset_index()
        else:
            result = working.groupby(keys, dropna=False).size().reset_index(name="count")
    elif isinstance(agg, dict) and agg:
        spec = {
            column: str(func).lower()
            for column, func in agg.items()
            if column in working.columns and str(func).lower() in _AGG_FUNCS
        }
        if spec:
            result = working.agg(spec).to_frame("value").reset_index().rename(columns={"index": "column"})
        else:
            result = working
    else:
        result = working
    if sort_by and sort_by in result.columns:
        result = result.sort_values(sort_by, ascending=ascending, kind="stable")
    total = len(result)
    result = result.head(top)
    return {
        "output": (
            f"Query result ({total:,} row(s), showing {len(result):,}"
            + (f", top {top}" if total > len(result) else "")
            + "):\n" + compact_records(result.to_dict("records"), max_rows=top, max_colwidth=48)
        ),
        "rows": total,
        "returned": int(len(result)),
        "table": result.to_dict("records"),
        "exit_code": 0,
    }


def _escape_xml(value: Any) -> str:
    import html

    return html.escape(str(value or ""), quote=True)


def render_chart(
    frame: Any,
    *,
    x: str = "",
    y: str = "",
    chart_type: str = "bar",
    top: int = 20,
    title: str = "",
    width: int = 720,
    height: int = 320,
) -> Dict[str, Any]:
    """Render a small dependency-free SVG chart from a frame.

    ``bar`` and ``line`` need an x label column and a numeric y column.
    ``hist`` needs only one numeric column. Returns the SVG text plus a
    compact text summary; the caller can write the SVG to disk and render it
    with inspect_media.
    """
    pd = _pd()
    chart_type = (chart_type or "bar").strip().lower()
    if chart_type not in {"bar", "line", "hist"}:
        raise ValueError(f"unsupported chart_type {chart_type!r} (bar|line|hist)")
    top = max(1, min(int(top or 20), 50))
    if chart_type == "hist":
        column = y or x
        if column not in frame.columns:
            raise ValueError(f"hist needs a numeric column; {column!r} not found")
        series = pd.to_numeric(frame[column], errors="coerce").dropna()
        if series.empty:
            raise ValueError(f"column {column!r} has no numeric values")
        binned = pd.cut(series, bins=10)
        category_counts = binned.value_counts(sort=False)
        labels = [
            f"{interval.left:.3g}..{interval.right:.3g}"
            for interval in category_counts.index
        ]
        values = [int(value) for value in category_counts.tolist()]
        title = title or f"Distribution of {column}"
        x_label = column
    else:
        if x not in frame.columns:
            raise ValueError(f"chart x column not found: {x!r}")
        if y not in frame.columns:
            raise ValueError(f"chart y column not found: {y!r}")
        working = frame[[x, y]].copy()
        working[y] = pd.to_numeric(working[y], errors="coerce")
        working = working.dropna(subset=[y])
        if working.empty:
            raise ValueError(f"no numeric {y!r} values to chart")
        if chart_type == "bar":
            working = working.groupby(x, dropna=False)[y].mean().reset_index()
            working = working.sort_values(y, ascending=False).head(top)
        elif len(working) > top:
            # Keep the trend across the whole range: sample evenly instead of
            # dropping the tail the way a head() would.
            step = (len(working) - 1) / (top - 1) if top > 1 else 0
            indexes = sorted({round(index * step) for index in range(top)}) if top > 1 else [0]
            working = working.iloc[indexes]
        labels = [str(value) for value in working[x].tolist()]
        values = [float(value) for value in working[y].tolist()]
        title = title or f"{y} by {x}"
        x_label = x
    if not values:
        raise ValueError("nothing to chart")

    # Layout: margins leave room for labels and the value axis.
    left, right, top_margin, bottom = 110, 20, 34, 34
    plot_w = max(120, width - left - right)
    plot_h = max(80, height - top_margin - bottom)
    vmax = max(values) or 1.0
    vmin = min(min(values), 0.0)
    span = (vmax - vmin) or 1.0

    def y_of(value: float) -> float:
        return top_margin + plot_h - (value - vmin) / span * plot_h

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="sans-serif" font-size="11">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{width / 2:.1f}" y="20" text-anchor="middle" font-size="14" '
        f'font-weight="bold">{_escape_xml(title)}</text>',
        f'<line x1="{left}" y1="{top_margin}" x2="{left}" y2="{top_margin + plot_h}" stroke="#333"/>',
        f'<line x1="{left}" y1="{top_margin + plot_h}" x2="{left + plot_w}" '
        f'y2="{top_margin + plot_h}" stroke="#333"/>',
        f'<text x="{left}" y="{top_margin + plot_h + 16}" font-size="10" '
        f'fill="#555">{_escape_xml(x_label)}</text>',
        f'<text x="{left - 8}" y="{top_margin - 8}" text-anchor="end" font-size="10" '
        f'fill="#555">{_escape_xml(f"{vmax:.4g}")}</text>',
        f'<text x="{left - 8}" y="{top_margin + plot_h}" text-anchor="end" font-size="10" '
        f'fill="#555">{_escape_xml(f"{vmin:.4g}")}</text>',
    ]
    if chart_type == "line":
        step = plot_w / max(len(values) - 1, 1)
        points = " ".join(
            f"{left + index * step:.1f},{y_of(value):.1f}"
            for index, value in enumerate(values)
        )
        parts.append(f'<polyline points="{points}" fill="none" stroke="#2f6fdb" stroke-width="2"/>')
        for index, (label, value) in enumerate(zip(labels, values)):
            if len(labels) <= 12:
                parts.append(
                    f'<text x="{left + index * step:.1f}" y="{top_margin + plot_h + 16}" '
                    f'text-anchor="middle" font-size="9" fill="#555">{_escape_xml(label[:14])}</text>'
                )
    else:
        slot = plot_w / max(len(values), 1)
        bar_w = max(2.0, slot * 0.7)
        for index, (label, value) in enumerate(zip(labels, values)):
            x0 = left + index * slot + (slot - bar_w) / 2
            y0 = y_of(max(value, vmin))
            bar_h = abs(y_of(vmin) - y0)
            color = "#2f6fdb" if chart_type == "bar" else "#7a4fd0"
            parts.append(
                f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" fill="{color}"/>'
            )
            if len(labels) <= 25:
                parts.append(
                    f'<text x="{x0 + bar_w / 2:.1f}" y="{top_margin + plot_h + 13}" '
                    f'text-anchor="middle" font-size="8" fill="#444">{_escape_xml(label[:12])}</text>'
                )
            if len(labels) <= 15:
                parts.append(
                    f'<text x="{x0 + bar_w / 2:.1f}" y="{max(y0 - 3, 10):.1f}" '
                    f'text-anchor="middle" font-size="8" fill="#333">{_escape_xml(f"{value:.4g}")}</text>'
                )
    parts.append("</svg>")
    svg = "\n".join(parts)
    summary = (
        f"{chart_type} chart: {title} ({len(values)} point(s)); "
        + "; ".join(f"{label}={value:.4g}" for label, value in list(zip(labels, values))[:10])
        + ("; ..." if len(values) > 10 else "")
    )
    return {"svg": svg, "summary": summary, "points": len(values), "chart_type": chart_type}


def export_table(
    frame: Any,
    *,
    fmt: str = "csv",
    max_rows: int = 200,
) -> Dict[str, Any]:
    """Serialize a frame as CSV or a Markdown table for the model to save.

    This tool is read-only, so it returns the text; write_file persists it.
    """
    fmt = (fmt or "csv").strip().lower()
    max_rows = max(1, min(int(max_rows or 200), 1000))
    total = len(frame)
    working = frame.head(max_rows)
    if fmt in {"csv", "tsv"}:
        text = working.to_csv(index=False, sep="," if fmt == "csv" else "\t")
    elif fmt in {"md", "markdown", "table"}:
        headers = [str(column) for column in working.columns]
        lines = [
            "| " + " | ".join(headers) + " |",
            "|" + "|".join("---" for _ in headers) + "|",
        ]
        for record in working.astype(str).to_dict("records"):
            lines.append(
                "| " + " | ".join(str(record.get(header, "")).replace("|", "\\|") for header in working.columns) + " |"
            )
        text = "\n".join(lines)
    else:
        raise ValueError(f"unsupported export format {fmt!r} (csv|markdown)")
    note = f"\n[...{total - len(working)} more row(s) not exported]" if total > len(working) else ""
    return {
        "output": text + note,
        "format": fmt,
        "rows": total,
        "exported": int(len(working)),
        "exit_code": 0,
    }


def join_frames(
    left: Any,
    right: Any,
    *,
    on: Any = None,
    left_on: Any = None,
    right_on: Any = None,
    how: str = "inner",
    columns: Any = None,
    max_rows: int = 50_000,
) -> Dict[str, Any]:
    """Join two frames on shared keys and return the result with match facts."""
    how = (how or "inner").strip().lower()
    if how not in {"inner", "left", "right", "outer"}:
        raise ValueError(f"unsupported join how {how!r} (inner|left|right|outer)")
    if on:
        left_keys = right_keys = [on] if isinstance(on, str) else list(on)
    else:
        left_keys = [left_on] if isinstance(left_on, str) else list(left_on or [])
        right_keys = [right_on] if isinstance(right_on, str) else list(right_on or left_keys)
    if not left_keys or not right_keys or len(left_keys) != len(right_keys):
        raise ValueError("join needs matching keys: on, or left_on + right_on")
    for key in left_keys:
        if key not in left.columns:
            raise ValueError(f"left key not found: {key!r}")
    for key in right_keys:
        if key not in right.columns:
            raise ValueError(f"right key not found: {key!r}")
    joined = left.merge(
        right,
        how=how,
        left_on=left_keys,
        right_on=right_keys,
        suffixes=("_x", "_y"),
    )
    matched_keys = left[left_keys].drop_duplicates().merge(
        right[right_keys].drop_duplicates(), how="inner",
        left_on=left_keys, right_on=right_keys,
    )
    meta = {
        "how": how,
        "left_rows": int(len(left)),
        "right_rows": int(len(right)),
        "joined_rows": int(len(joined)),
        "left_keys": left_keys,
        "right_keys": right_keys,
        "unmatched_left": int(len(left[left_keys].drop_duplicates())) - int(len(matched_keys)),
        "truncated": len(joined) > max_rows,
    }
    joined = joined.head(max_rows)
    if columns:
        wanted = [column for column in columns if column in joined.columns]
        if wanted:
            joined = joined[wanted]
    return {"frame": joined, "meta": meta}


def _join_output(
    joined: Dict[str, Any], left_label: str, right_label: str, *, sample: int = 3
) -> Dict[str, Any]:
    """Render join match facts, joined column quality and recommendations."""
    from src.agent_tools.tabular import compact_records

    frame, meta = joined["frame"], joined["meta"]
    keys = ", ".join(f"{a}={b}" for a, b in zip(meta["left_keys"], meta["right_keys"]))
    lines = [
        f"Join: {left_label} + {right_label} on {keys} ({meta['how']})",
        f"- left rows {meta['left_rows']:,}; right rows {meta['right_rows']:,}; joined rows {meta['joined_rows']:,}",
        f"- unmatched left keys: {meta['unmatched_left']:,}",
        f"- columns after join: {len(frame.columns)}",
    ]
    if meta.get("truncated"):
        lines.append("- result truncated to the row limit")
    lines.append("")
    lines.append("Joined column profile:")
    lines.append(compact_records(_column_profile(frame), max_rows=40, max_colwidth=44))
    recommendations: list[str] = []
    if meta["unmatched_left"]:
        recommendations.append("Some left rows did not match; check key case, whitespace and leading zeros.")
    if int(frame.duplicated().sum()):
        recommendations.append("Joined rows contain duplicates; the right table may have repeated keys.")
    correlations = _correlations(frame)
    if correlations:
        lines.append("")
        lines.append("Correlations:")
        lines.extend(f"- {line}" for line in correlations)
        recommendations.append("Correlated columns move together; do not treat both as independent evidence.")
    if sample and len(frame):
        lines.append("")
        lines.append(f"Preview ({min(sample, len(frame))} row(s)):")
        lines.append(
            compact_records(
                frame.head(sample).astype(str).to_dict("records"),
                max_rows=sample,
                max_colwidth=36,
            )
        )
    lines.append("")
    lines.append("Recommendations:")
    final = list(dict.fromkeys(recommendations))[:8] or [
        "Join looks clean; profile the joined file for deeper checks."
    ]
    lines.extend(f"- {line}" for line in final)
    return {"output": "\n".join(lines), **meta, "exit_code": 0}


class DataSummaryTool:
    """Profile or query a local tabular data file."""

    async def execute(self, content: str, ctx: dict) -> dict:
        from src.tool_execution import _resolve_tool_path

        text = (content or "").strip()
        args: Dict[str, Any] = {}
        if text.startswith("{"):
            try:
                args = json.loads(text)
            except json.JSONDecodeError as exc:
                return {"error": f"data_summary: arguments must be JSON: {exc}", "exit_code": 1}
            if not isinstance(args, dict):
                return {"error": "data_summary: arguments must be a JSON object", "exit_code": 1}
        else:
            args = {"path": text}
        action = str(args.get("action") or "profile").strip().lower()
        if action in {"summary", "analyse", "analyze", "describe"}:
            action = "profile"
        if action not in {"profile", "query", "chart", "join", "export"}:
            return {"error": f"data_summary: unsupported action {action!r} (profile|query|chart|join|export)", "exit_code": 1}
        raw_path = str(args.get("path") or "").strip()
        if not raw_path:
            return {"error": "data_summary: path is required", "exit_code": 1}
        try:
            path = _resolve_tool_path(raw_path)
        except ValueError as exc:
            return {"error": f"data_summary: {exc}", "exit_code": 1}
        if not os.path.isfile(path):
            return {"error": f"data_summary: {path}: not found", "exit_code": 1}
        join_path = ""
        if action == "join":
            join_path = str(args.get("join_path") or "").strip()
            if not join_path:
                return {"error": "data_summary: join_path is required for action=join", "exit_code": 1}
            try:
                right_path = _resolve_tool_path(join_path)
            except ValueError as exc:
                return {"error": f"data_summary: {exc}", "exit_code": 1}
            if not os.path.isfile(right_path):
                return {"error": f"data_summary: {right_path}: not found", "exit_code": 1}
        try:
            max_rows = int(args.get("max_rows") or _DEFAULT_MAX_ROWS)
            sample = max(0, min(int(args.get("sample", 3)), 10))
            export_rows = int(args.get("export_rows") or 200)
        except (TypeError, ValueError):
            return {"error": "data_summary: max_rows/sample/export_rows must be integers", "exit_code": 1}

        def _work() -> dict:
            frame, meta = load_frame(
                path, max_rows=max_rows,
                sheet=args.get("sheet") or None,
                sep=args.get("sep") or None,
            )
            if action == "profile":
                return profile_frame(
                    frame, focus=str(args.get("focus") or ""),
                    path_label=raw_path, meta=meta, sample=sample,
                )
            if action == "query":
                return run_query(
                    frame,
                    group_by=args.get("group_by"),
                    agg=args.get("agg"),
                    where=args.get("where") or args.get("filter"),
                    columns=args.get("columns"),
                    sort_by=str(args.get("sort_by") or ""),
                    ascending=bool(args.get("ascending")),
                    top=int(args.get("top") or 20),
                )
            if action == "chart":
                chart = render_chart(
                    frame,
                    x=str(args.get("x") or ""),
                    y=str(args.get("y") or ""),
                    chart_type=str(args.get("chart_type") or "bar"),
                    top=int(args.get("top") or 20),
                    title=str(args.get("title") or ""),
                )
                return {
                    "output": (
                        chart["summary"]
                        + "\n\n```svg\n" + chart["svg"] + "\n```\n"
                        + "Save it with write_file, then render it with inspect_media."
                    ),
                    "svg": chart["svg"],
                    "points": chart["points"],
                    "exit_code": 0,
                }
            if action == "export":
                if args.get("group_by") or args.get("agg"):
                    query = run_query(
                        frame,
                        group_by=args.get("group_by"),
                        agg=args.get("agg"),
                        where=args.get("where") or args.get("filter"),
                        columns=args.get("columns"),
                        sort_by=str(args.get("sort_by") or ""),
                        ascending=bool(args.get("ascending")),
                        top=int(args.get("top") or 20),
                    )
                    import pandas as _pd
                    table = _pd.DataFrame(query.get("table") or [])
                    return export_table(table, fmt=str(args.get("format") or "csv"), max_rows=export_rows)
                working = _apply_where(frame, args.get("where") or args.get("filter"))
                if args.get("columns"):
                    wanted = [column for column in args["columns"] if column in working.columns]
                    if wanted:
                        working = working[wanted]
                return export_table(working, fmt=str(args.get("format") or "csv"), max_rows=export_rows)
            right, _right_meta = load_frame(
                right_path, max_rows=max_rows,
                sheet=args.get("join_sheet") or None,
            )
            joined = join_frames(
                frame, right,
                on=args.get("on"),
                left_on=args.get("left_on"),
                right_on=args.get("right_on"),
                how=str(args.get("how") or "inner"),
                columns=args.get("columns"),
                max_rows=max_rows,
            )
            return _join_output(joined, raw_path, join_path, sample=sample)

        try:
            return await asyncio.to_thread(_work)
        except (ValueError, OSError) as exc:
            return {"error": f"data_summary: {exc}", "exit_code": 1}
