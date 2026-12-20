"""Small pandas-backed helpers for tool data processing.

pandas is a declared dependency, but it is imported lazily: the app must
start, and unrelated tools must run, without paying its import cost. These
helpers keep DataFrame work in one place so a tool opts in with a
function-local import and a tested, shared implementation.
"""

from __future__ import annotations

from typing import Any, Iterable, Sequence


def _pd():
    import pandas as pd

    return pd


def words_to_rows(
    words: Iterable[dict[str, Any]], band: float = 3.0
) -> list[tuple[float, list[dict[str, Any]]]]:
    """Group positioned words into visual text rows.

    Words whose ``top`` coordinate falls in the same ``band``-sized bucket
    form one row, and each row is ordered left to right by ``x0``. This is
    the rowing rule the PDF table reader used as a hand-written loop; it
    lives here so it is shared and testable.

    The original word dicts are returned unchanged, in first-seen bucket
    order, so callers that read other coordinates keep working.
    """
    pd = _pd()
    items = list(words)
    if not items:
        return []
    frame = pd.DataFrame(items)
    if frame.empty or "top" not in frame.columns or "x0" not in frame.columns:
        return []
    frame["top"] = pd.to_numeric(frame["top"], errors="coerce").fillna(0.0).astype(float)
    frame["x0"] = pd.to_numeric(frame["x0"], errors="coerce").fillna(0.0).astype(float)
    frame["_band"] = (frame["top"] / float(band)).round() * float(band)
    rows: list[tuple[float, list[dict[str, Any]]]] = []
    for top, group in frame.groupby("_band", sort=False):
        ordered = group.sort_values("x0", kind="stable")
        rows.append((float(top), [items[index] for index in ordered.index]))
    return rows


def row_texts(rows: Iterable[tuple[float, list[dict[str, Any]]]]) -> list[str]:
    """Join each row's words into its display text."""
    return [
        " ".join(str(word.get("text") or "") for word in words)
        for _top, words in rows
    ]


def rank_records(
    records: Iterable[dict[str, Any]],
    sort_by: Sequence[str],
    ascending: bool = False,
) -> list[dict[str, Any]]:
    """Sort records by the given keys, keeping missing values last.

    Sort columns are compared numerically when every present value converts
    to a number (HF download/like counts are sometimes strings); otherwise
    the original values are compared as-is.
    """
    pd = _pd()
    items = list(records)
    if not items:
        return []
    frame = pd.DataFrame(items)
    keys = [key for key in sort_by if key in frame.columns]
    if keys:
        frame = frame.copy()
        for key in keys:
            converted = pd.to_numeric(frame[key], errors="coerce")
            present = frame[key].notna()
            if present.any() and converted[present].notna().all():
                frame[key] = converted
        frame = frame.sort_values(
            keys, ascending=ascending, kind="stable", na_position="last"
        )
    return frame.to_dict("records")


def compact_records(
    records: Iterable[dict[str, Any]],
    columns: Sequence[str] | None = None,
    max_rows: int = 20,
    max_colwidth: int = 60,
) -> str:
    """Render records as a bounded fixed-width table for tool output.

    Keeps model-facing output small: at most ``max_rows`` rows and a short
    hint about how many were dropped. Returns an empty string for no data.
    """
    pd = _pd()
    items = list(records)
    if not items:
        return ""
    frame = pd.DataFrame(items)
    if columns:
        frame = frame[[column for column in columns if column in frame.columns]]
    total = len(frame)
    frame = frame.head(max(1, int(max_rows)))
    text = frame.to_string(index=False, max_colwidth=max_colwidth)
    if total > len(frame):
        text += f"\n[...{total - len(frame)} more row(s)]"
    return text
