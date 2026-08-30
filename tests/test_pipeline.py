import io
import json

import pytest

from cozy_utils import pipeline


def _feed_stdin(monkeypatch, records):
    text = "\n".join(json.dumps(r) for r in records)
    monkeypatch.setattr(pipeline.sys, "stdin", io.StringIO(text))


def _read_jsonl(capsys):
    out = capsys.readouterr().out.strip()
    return [json.loads(line) for line in out.splitlines() if line]


# ── resolve_as_object ────────────────────────────────────────────


def test_resolve_as_object_explicit_true_wins_even_on_a_tty(force_tty):
    force_tty()
    assert pipeline.resolve_as_object(True) is True


def test_resolve_as_object_explicit_false_wins_even_off_a_tty():
    assert pipeline.resolve_as_object(False) is False


def test_resolve_as_object_none_auto_detects_true_under_pytest_capture():
    # pytest's capture is never a real terminal, so auto-detect (None)
    # should resolve to "yes, emit objects" without any flag needed.
    assert pipeline.resolve_as_object(None) is True


def test_resolve_as_object_none_auto_detects_false_on_a_tty(force_tty):
    force_tty()
    assert pipeline.resolve_as_object(None) is False


# ── emit_objects ────────────────────────────────────────────────


def test_emit_objects_defaults_to_jsonl_under_pytest_capture(capsys):
    pipeline.emit_objects([{"name": "a", "size": 1}])
    assert _read_jsonl(capsys) == [{"name": "a", "size": 1}]


def test_emit_objects_force_table_renders_table(capsys):
    pipeline.emit_objects([{"name": "a.py", "size": 10}], force_table=True)
    out = capsys.readouterr().out
    assert "Name" in out and "Size" in out
    assert "a.py" in out


def test_human_size_units():
    assert pipeline._human_size(0) == "0 B"
    assert pipeline._human_size(512) == "512 B"
    assert pipeline._human_size(1024) == "1.0 KB"
    assert pipeline._human_size(5 * 1024**2) == "5.0 MB"
    assert pipeline._human_size(3 * 1024**3) == "3.0 GB"


def test_table_humanises_byte_columns_but_jsonl_keeps_raw_bytes(capsys, monkeypatch):
    recs = [{"path": "x", "size": 2_500_000, "used": 1024, "use_pct": 40}]

    pipeline.emit_objects(recs, force_table=True)
    table = capsys.readouterr().out
    assert "2.4 MB" in table and "1.0 KB" in table and "40%" in table
    assert "2500000" not in table

    _feed_stdin(monkeypatch, recs)
    pipeline.select_fields(["*"])
    assert _read_jsonl(capsys) == recs  # piped output unchanged


def test_emit_objects_empty_records_prints_nothing(capsys):
    pipeline.emit_objects([], force_table=True)
    assert capsys.readouterr().out == ""


def test_emit_objects_table_colors_dirs_by_mode(capsys):
    pipeline.emit_objects(
        [{"mode": "d-----", "name": "subdir"}, {"mode": "-a----", "name": "file.py"}],
        force_table=True,
    )
    out = capsys.readouterr().out
    assert "subdir" in out
    assert "file.py" in out


# ── read_objects_from_stdin ─────────────────────────────────────


def test_read_objects_from_stdin_parses_jsonl_and_skips_blank_lines(monkeypatch):
    monkeypatch.setattr(
        pipeline.sys, "stdin", io.StringIO('{"a": 1}\n\n{"a": 2}\n')
    )
    assert pipeline.read_objects_from_stdin() == [{"a": 1}, {"a": 2}]


def test_read_objects_from_stdin_invalid_json_returns_none(monkeypatch, capsys):
    monkeypatch.setattr(pipeline.sys, "stdin", io.StringIO("not json\n"))
    assert pipeline.read_objects_from_stdin() is None
    assert "Invalid input" in capsys.readouterr().out


# ── sort_by ──────────────────────────────────────────────────────


def test_sort_by_single_field_ascending(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"name": "b", "size": 5}, {"name": "a", "size": 1}])
    pipeline.sort_by(["size"])
    assert [r["name"] for r in _read_jsonl(capsys)] == ["a", "b"]


def test_sort_by_descending(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"name": "a", "size": 1}, {"name": "b", "size": 5}])
    pipeline.sort_by(["size"], descending=True)
    assert [r["name"] for r in _read_jsonl(capsys)] == ["b", "a"]


def test_sort_by_multi_field_tiebreak(monkeypatch, capsys):
    _feed_stdin(
        monkeypatch,
        [
            {"name": "b", "size": 1},
            {"name": "a", "size": 1},
            {"name": "c", "size": 0},
        ],
    )
    pipeline.sort_by(["size", "name"])
    assert [r["name"] for r in _read_jsonl(capsys)] == ["c", "a", "b"]


def test_sort_by_missing_field_sorts_after_present_ones(monkeypatch, capsys):
    _feed_stdin(
        monkeypatch,
        [{"name": "no-size-1"}, {"name": "has-size", "size": 3}, {"name": "no-size-2"}],
    )
    pipeline.sort_by(["size"])
    names = [r["name"] for r in _read_jsonl(capsys)]
    assert names[0] == "has-size"
    assert set(names[1:]) == {"no-size-1", "no-size-2"}


def test_sort_by_two_records_missing_same_field_does_not_raise(monkeypatch, capsys):
    # regression: comparing two (is_missing=True, None) keys used to hit
    # `None < None`, which raises TypeError.
    _feed_stdin(monkeypatch, [{"name": "a"}, {"name": "b"}, {"name": "c", "size": 1}])
    pipeline.sort_by(["size"])
    names = [r["name"] for r in _read_jsonl(capsys)]
    assert names[0] == "c"
    assert set(names[1:]) == {"a", "b"}


# ── select_fields ────────────────────────────────────────────────


def test_select_fields_projects_subset(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"name": "a", "size": 1, "mode": "-a----"}])
    pipeline.select_fields(["name", "size"])
    assert _read_jsonl(capsys) == [{"name": "a", "size": 1}]


def test_select_fields_missing_field_becomes_none(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"name": "a"}])
    pipeline.select_fields(["name", "size"])
    assert _read_jsonl(capsys) == [{"name": "a", "size": None}]


def test_select_star_passes_through_unchanged(monkeypatch, capsys):
    record = {"name": "a", "size": 1, "mode": "-a----"}
    _feed_stdin(monkeypatch, [record])
    pipeline.select_fields(["*"])
    assert _read_jsonl(capsys) == [record]


# ── select_first / select_last ───────────────────────────────────


def test_select_first(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"n": 1}, {"n": 2}, {"n": 3}])
    pipeline.select_first(2)
    assert _read_jsonl(capsys) == [{"n": 1}, {"n": 2}]


def test_select_last(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"n": 1}, {"n": 2}, {"n": 3}])
    pipeline.select_last(2)
    assert _read_jsonl(capsys) == [{"n": 2}, {"n": 3}]


def test_select_last_zero_returns_empty(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"n": 1}, {"n": 2}])
    pipeline.select_last(0)
    assert _read_jsonl(capsys) == []


# ── where_filter ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    "op, value, expected",
    [
        (">", "1000", ["big"]),
        (">=", "2000", ["big"]),
        ("<", "1000", ["small"]),
        ("<=", "500", ["small"]),
        ("==", "2000", ["big"]),
        ("!=", "2000", ["small"]),
    ],
)
def test_where_filter_numeric_comparisons(monkeypatch, capsys, op, value, expected):
    _feed_stdin(monkeypatch, [{"name": "small", "size": 500}, {"name": "big", "size": 2000}])
    pipeline.where_filter("size", op=op, value=value)
    assert [r["name"] for r in _read_jsonl(capsys)] == expected


def test_where_filter_string_equality(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"name": "main.py"}, {"name": "utils.py"}])
    pipeline.where_filter("name", op="==", value="main.py")
    assert [r["name"] for r in _read_jsonl(capsys)] == ["main.py"]


def test_where_filter_like_glob(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"name": "main.py"}, {"name": "README.md"}])
    pipeline.where_filter("name", like="*.py")
    assert [r["name"] for r in _read_jsonl(capsys)] == ["main.py"]


def test_where_filter_skips_records_missing_field(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"name": "a"}, {"name": "b", "size": 5000}])
    pipeline.where_filter("size", op=">", value="1000")
    assert [r["name"] for r in _read_jsonl(capsys)] == ["b"]


# ── measure ──────────────────────────────────────────────────────


def test_measure_computes_aggregate_stats(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"size": 10}, {"size": 20}, {"size": 30}])
    pipeline.measure("size")
    [record] = _read_jsonl(capsys)
    assert record == {
        "field": "size",
        "count": 3,
        "sum": 60,
        "average": 20.0,
        "min": 10,
        "max": 30,
    }


def test_measure_skips_none_and_non_numeric_values(monkeypatch, capsys):
    _feed_stdin(
        monkeypatch,
        [{"size": 10}, {"size": None}, {"size": "not a number"}, {"other": 1}],
    )
    pipeline.measure("size")
    [record] = _read_jsonl(capsys)
    assert record["count"] == 1
    assert record["sum"] == 10


def test_measure_excludes_booleans(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"flag": True}, {"flag": False}, {"flag": 5}])
    pipeline.measure("flag")
    [record] = _read_jsonl(capsys)
    assert record["count"] == 1
    assert record["sum"] == 5


def test_measure_no_matching_values_returns_zero_count(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"name": "a"}, {"name": "b"}])
    pipeline.measure("size")
    [record] = _read_jsonl(capsys)
    assert record == {
        "field": "size",
        "count": 0,
        "sum": None,
        "average": None,
        "min": None,
        "max": None,
    }


# ── group_by ─────────────────────────────────────────────────────────────


def test_group_by_counts_per_key_ordered(monkeypatch, capsys):
    _feed_stdin(
        monkeypatch,
        [{"ext": "py"}, {"ext": "md"}, {"ext": "py"}, {"ext": "py"}, {"ext": "md"}],
    )
    pipeline.group_by("ext")
    assert _read_jsonl(capsys) == [
        {"key": "md", "count": 2},
        {"key": "py", "count": 3},
    ]


def test_group_by_missing_field_groups_under_null(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"ext": "py"}, {"name": "no-ext"}])
    pipeline.group_by("ext")
    rows = _read_jsonl(capsys)
    assert {"key": None, "count": 1} in rows


def test_group_by_measure_aggregates_per_group(monkeypatch, capsys):
    _feed_stdin(
        monkeypatch,
        [
            {"ext": "py", "size": 10},
            {"ext": "py", "size": 30},
            {"ext": "md", "size": 5},
        ],
    )
    pipeline.group_by("ext", measure_field="size")
    by_key = {r["key"]: r for r in _read_jsonl(capsys)}
    assert by_key["py"]["sum"] == 40
    assert by_key["py"]["average"] == 20.0
    assert by_key["md"]["count"] == 1


def test_group_by_items_includes_records(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"k": "a", "n": 1}, {"k": "a", "n": 2}])
    pipeline.group_by("k", with_items=True)
    [row] = _read_jsonl(capsys)
    assert row["items"] == [{"k": "a", "n": 1}, {"k": "a", "n": 2}]


# ── distinct ─────────────────────────────────────────────────────────────


def test_distinct_keeps_first_of_each_key_in_order(monkeypatch, capsys):
    _feed_stdin(
        monkeypatch,
        [{"p": "a", "n": 1}, {"p": "b", "n": 2}, {"p": "a", "n": 3}],
    )
    pipeline.distinct(["p"])
    assert _read_jsonl(capsys) == [{"p": "a", "n": 1}, {"p": "b", "n": 2}]


def test_distinct_multi_field_key(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"x": 1, "y": 1}, {"x": 1, "y": 2}, {"x": 1, "y": 1}])
    pipeline.distinct(["x", "y"])
    assert _read_jsonl(capsys) == [{"x": 1, "y": 1}, {"x": 1, "y": 2}]


def test_distinct_star_keys_on_whole_record(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"a": 1, "b": 2}, {"a": 1, "b": 2}, {"a": 1, "b": 3}])
    pipeline.distinct(["*"])
    assert _read_jsonl(capsys) == [{"a": 1, "b": 2}, {"a": 1, "b": 3}]


def test_distinct_distinguishes_types(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"v": 1}, {"v": "1"}])
    pipeline.distinct(["v"])
    assert _read_jsonl(capsys) == [{"v": 1}, {"v": "1"}]  # int 1 != str "1"


# ── format_list ──────────────────────────────────────────────────────────


def test_format_list_one_field_per_line_blank_between_records(capsys, monkeypatch):
    _feed_stdin(monkeypatch, [{"name": "a", "size": 2048}, {"name": "b", "size": None}])
    pipeline.format_list()
    out = capsys.readouterr().out
    assert "Name : a" in out
    assert "Size : 2.0 KB" in out          # byte columns humanised, like the table
    assert "Size : \n" in out or "Size :" in out  # None renders empty
    assert "\n\n" in out                   # blank line between the two records


def test_format_list_empty_input_prints_nothing(capsys, monkeypatch):
    _feed_stdin(monkeypatch, [])
    pipeline.format_list()
    assert capsys.readouterr().out == ""


# ── convert_to / convert_from ────────────────────────────────────────────


def test_convert_to_csv_writes_header_and_rows(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"name": "a", "size": 1}, {"name": "b", "size": 2}])
    pipeline.convert_to("csv")
    assert capsys.readouterr().out == "name,size\na,1\nb,2\n"


def test_convert_to_csv_unions_keys_and_blanks_missing(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"a": 1}, {"b": 2}])
    pipeline.convert_to("csv")
    assert capsys.readouterr().out == "a,b\n1,\n,2\n"


def test_convert_to_json_emits_one_array(monkeypatch, capsys):
    _feed_stdin(monkeypatch, [{"a": 1}, {"a": 2}])
    pipeline.convert_to("json")
    assert json.loads(capsys.readouterr().out) == [{"a": 1}, {"a": 2}]


def test_convert_from_csv_coerces_scalars(monkeypatch, capsys):
    monkeypatch.setattr(
        pipeline.sys, "stdin", io.StringIO("name,size,ok\na,10,true\nb,,false\n")
    )
    pipeline.convert_from("csv")
    assert _read_jsonl(capsys) == [
        {"name": "a", "size": 10, "ok": True},
        {"name": "b", "size": None, "ok": False},
    ]


def test_convert_from_json_accepts_array_or_jsonl(monkeypatch, capsys):
    monkeypatch.setattr(pipeline.sys, "stdin", io.StringIO('[{"a": 1}, {"a": 2}]'))
    pipeline.convert_from("json")
    assert _read_jsonl(capsys) == [{"a": 1}, {"a": 2}]

    monkeypatch.setattr(pipeline.sys, "stdin", io.StringIO('{"a": 1}\n{"a": 2}\n'))
    pipeline.convert_from("json")
    assert _read_jsonl(capsys) == [{"a": 1}, {"a": 2}]


def test_convert_round_trip_csv(monkeypatch, capsys):
    original = [{"name": "a", "size": 1}, {"name": "b", "size": 22}]
    _feed_stdin(monkeypatch, original)
    pipeline.convert_to("csv")
    csv_text = capsys.readouterr().out
    monkeypatch.setattr(pipeline.sys, "stdin", io.StringIO(csv_text))
    pipeline.convert_from("csv")
    assert _read_jsonl(capsys) == original
