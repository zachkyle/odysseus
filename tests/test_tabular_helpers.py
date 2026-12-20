"""Unit tests for the shared pandas-backed tool helpers."""
from src.agent_tools import tabular


def _legacy_rows(words):
    """The hand-written rowing loop the PDF table reader used before."""
    grouped = {}
    for word in words:
        grouped.setdefault(round(float(word["top"]) / 3) * 3, []).append(word)
    return [
        (top, sorted(row_words, key=lambda item: float(item["x0"])))
        for top, row_words in grouped.items()
    ]


def _words():
    return [
        {"text": "Qwen3", "top": 10.1, "x0": 60.0},
        {"text": "MMLU", "top": 10.3, "x0": 210.5},
        {"text": "78.2", "top": 10.4, "x0": 330.0},
        {"text": "Table", "top": 4.0, "x0": 10.0},
        {"text": "Qwen3", "top": 20.4, "x0": 60.2},
        {"text": "MMLU", "top": 20.6, "x0": 210.0},
        {"text": "80.1", "top": 20.9, "x0": 330.4},
        {"text": "3", "top": 4.1, "x0": 45.0},
    ]


def test_words_to_rows_matches_legacy_banding():
    words = _words()
    rows = tabular.words_to_rows(words)
    legacy = _legacy_rows(words)
    assert [row_words for _top, row_words in rows] == [
        row_words for _top, row_words in legacy
    ]
    # Original dict objects are preserved, not copies.
    returned = [word for _top, row_words in rows for word in row_words]
    assert all(any(word is original for original in words) for word in returned)


def test_words_to_rows_orders_each_row_left_to_right():
    rows = tabular.words_to_rows(_words())
    for _top, row_words in rows:
        xs = [float(word["x0"]) for word in row_words]
        assert xs == sorted(xs)


def test_words_to_rows_first_seen_band_order():
    words = [
        {"text": "bottom", "top": 30.0, "x0": 1.0},
        {"text": "top", "top": 3.0, "x0": 1.0},
        {"text": "middle", "top": 15.0, "x0": 1.0},
    ]
    rows = tabular.words_to_rows(words)
    assert [row_words[0]["text"] for _top, row_words in rows] == [
        "bottom", "top", "middle",
    ]


def test_words_to_rows_empty_and_missing_coordinates():
    assert tabular.words_to_rows([]) == []
    assert tabular.words_to_rows([{"text": "no coordinates"}]) == []


def test_row_texts_joins_words():
    rows = tabular.words_to_rows(_words())
    texts = tabular.row_texts(rows)
    assert "Qwen3 MMLU 78.2" in texts


def test_rank_records_sorts_numerically_and_missing_last():
    records = [
        {"id": "a", "downloads": "100", "likes": 1},
        {"id": "b", "downloads": 5, "likes": 9},
        {"id": "c"},
        {"id": "d", "downloads": 50, "likes": 2},
    ]
    ranked = tabular.rank_records(records, ["downloads", "likes"])
    assert [record["id"] for record in ranked] == ["a", "d", "b", "c"]


def test_rank_records_keeps_text_order_for_text_columns():
    records = [{"id": "b", "name": "beta"}, {"id": "a", "name": "alpha"}]
    ranked = tabular.rank_records(records, ["name"], ascending=True)
    assert [record["id"] for record in ranked] == ["a", "b"]


def test_compact_records_bounds_rows_and_reports_remainder():
    records = [{"i": index, "value": "x" * 100} for index in range(5)]
    text = tabular.compact_records(records, columns=["i", "value"], max_rows=2, max_colwidth=10)
    assert "0" in text and "1" in text
    assert "[...3 more row(s)]" in text
    assert "x" * 100 not in text


def test_compact_records_empty():
    assert tabular.compact_records([]) == ""
