import io
import json
import sys

import pytest

from cozy_utils.main import _build_parser, main


def test_build_parser_tree_defaults():
    ns = _build_parser().parse_args(["tree"])
    assert ns.cmd == "tree"
    assert ns.path == "."
    assert ns.connectors is True
    assert ns.use_gitignore is True


def test_build_parser_tree_flags():
    ns = _build_parser().parse_args(["tree", "some/dir", "--no-connectors", "--no-gitignore"])
    assert ns.path == "some/dir"
    assert ns.connectors is False
    assert ns.use_gitignore is False


def test_build_parser_search_flags():
    ns = _build_parser().parse_args(
        ["search", "pat", "some/dir", "--ignore-case", "--regex", "--max-per-file", "3"]
    )
    assert ns.pattern == "pat"
    assert ns.path == "some/dir"
    assert ns.ignore_case is True
    assert ns.regex is True
    assert ns.max_matches_per_file == 3


def test_build_parser_diff_defaults():
    ns = _build_parser().parse_args(["diff", "a.py", "b.py"])
    assert ns.cmd == "diff"
    assert ns.file_a == "a.py"
    assert ns.file_b == "b.py"
    assert ns.side_by_side is False


def test_build_parser_diff_side_by_side_flag():
    ns = _build_parser().parse_args(["diff", "a.py", "b.py", "--side-by-side"])
    assert ns.side_by_side is True


def test_main_no_command_prints_help_and_returns_1(capsys):
    assert main([]) == 1
    out = capsys.readouterr().out
    assert "usage" in out.lower()


def test_main_tree_returns_0(tmp_path, capsys):
    (tmp_path / "file.txt").write_text("hi\n")
    assert main(["tree", str(tmp_path)]) == 0
    assert "file.txt" in capsys.readouterr().out


def test_main_search_returns_0(tmp_path, capsys):
    (tmp_path / "file.txt").write_text("needle\n")
    assert main(["search", "needle", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "1 match in 1 file" in out


def test_main_diff_unified_returns_0(tmp_path, capsys):
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("one\n")
    b.write_text("two\n")
    assert main(["diff", str(a), str(b)]) == 0
    out = capsys.readouterr().out
    assert "one" in out and "two" in out


def test_main_diff_side_by_side_returns_0(tmp_path, capsys):
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("one\n")
    b.write_text("two\n")
    assert main(["diff", str(a), str(b), "--side-by-side"]) == 0
    out = capsys.readouterr().out
    assert "a.txt" in out and "b.txt" in out


def test_build_parser_list_defaults():
    ns = _build_parser().parse_args(["list"])
    assert ns.cmd == "list"
    assert ns.path == "."
    assert ns.as_object is False


def test_build_parser_list_as_object_aliases():
    assert _build_parser().parse_args(["list", "--as-object"]).as_object is True
    assert _build_parser().parse_args(["list", "--as-objects"]).as_object is True


def test_build_parser_where_comparison():
    ns = _build_parser().parse_args(["Where", "size", ">", "1000"])
    assert ns.field == "size"
    assert ns.comparison == [">", "1000"]
    assert ns.like is None


def test_build_parser_where_like():
    ns = _build_parser().parse_args(["Where", "name", "--like", "*.py"])
    assert ns.field == "name"
    assert ns.comparison == []
    assert ns.like == "*.py"


def test_build_parser_where_gt_flag_no_quoting_needed():
    # regression: a bare `-gt` as a *positional* token is rejected by
    # argparse outright (looks option-like); it must be a real flag.
    ns = _build_parser().parse_args(["Where", "size", "--gt", "1000"])
    assert ns.field == "size"
    assert ns.gt == "1000"
    assert ns.comparison == []


def test_build_parser_where_comparison_flags_are_mutually_exclusive():
    with pytest.raises(SystemExit):
        _build_parser().parse_args(["Where", "size", "--gt", "1", "--lt", "2"])


def test_build_parser_sort_by_fields_and_flags():
    ns = _build_parser().parse_args(["Sort-By", "size,name", "--descending"])
    assert ns.fields == "size,name"
    assert ns.descending is True
    assert ns.ascending is False


def test_build_parser_select_fields():
    ns = _build_parser().parse_args(["Select", "name,size"])
    assert ns.fields == "name,size"


def test_build_parser_select_first_and_last():
    assert _build_parser().parse_args(["Select-First", "5"]).count == 5
    assert _build_parser().parse_args(["Select-Last", "5"]).count == 5


def test_build_parser_math():
    ns = _build_parser().parse_args(["math", "pipe(5).add(1)"])
    assert ns.cmd == "math"
    assert ns.expression == "pipe(5).add(1)"


def test_main_list_returns_0(tmp_path, capsys):
    (tmp_path / "file.txt").write_text("hi\n")
    assert main(["list", str(tmp_path)]) == 0
    assert "file.txt" in capsys.readouterr().out


def test_main_list_as_objects_returns_0(tmp_path, capsys):
    (tmp_path / "file.txt").write_text("hi\n")
    assert main(["list", str(tmp_path), "--as-objects"]) == 0
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert lines[0]["name"] == "file.txt"


def test_main_where_unknown_operator_returns_1(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"size": 1}\n'))
    assert main(["Where", "size", "~=", "1"]) == 1
    assert "Unknown operator" in capsys.readouterr().out


def test_main_where_missing_comparison_returns_1(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"size": 1}\n'))
    assert main(["Where", "size"]) == 1
    assert "Usage" in capsys.readouterr().out


def test_main_where_gt_flag_returns_0(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"size": 1}\n{"size": 2000}\n'))
    assert main(["Where", "size", "--gt", "1000"]) == 0
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert lines == [{"size": 2000}]


def test_main_where_quoted_operator_returns_0(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"size": 1}\n{"size": 2000}\n'))
    assert main(["Where", "size", ">", "1000"]) == 0
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert lines == [{"size": 2000}]


def test_main_where_conflicting_sources_returns_1(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"size": 1}\n'))
    assert main(["Where", "size", ">", "1", "--gt", "1"]) == 1
    assert "exactly one" in capsys.readouterr().out


def test_main_pipeline_end_to_end(tmp_path, capsys, monkeypatch):
    (tmp_path / "small.txt").write_text("x")
    (tmp_path / "big.txt").write_text("x" * 100)

    assert main(["list", str(tmp_path), "--as-objects"]) == 0
    listed = capsys.readouterr().out

    monkeypatch.setattr(sys, "stdin", io.StringIO(listed))
    assert main(["Where", "size", ">", "10"]) == 0
    filtered = capsys.readouterr().out

    monkeypatch.setattr(sys, "stdin", io.StringIO(filtered))
    assert main(["Sort-By", "size"]) == 0
    sorted_out = capsys.readouterr().out

    monkeypatch.setattr(sys, "stdin", io.StringIO(sorted_out))
    assert main(["Select", "name,size"]) == 0
    final = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]

    assert final == [{"name": "big.txt", "size": 100}]


def test_main_math_returns_0(capsys):
    assert main(["math", "pipe(5).add(1)"]) == 0
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert lines[-1] == {"branch": 0, "op": "add", "value": 6}


def test_main_math_invalid_expression_returns_1(capsys):
    assert main(["math", "pipe(5).nonexistent(1)"]) == 1
    assert "Invalid expression" in capsys.readouterr().out


def test_main_math_pipeline_end_to_end(capsys, monkeypatch):
    assert main(["math", "pipe(5).add(36).undo().mul(36).branch().add(46)"]) == 0
    math_out = capsys.readouterr().out

    monkeypatch.setattr(sys, "stdin", io.StringIO(math_out))
    assert main(["Where", "value", ">", "200"]) == 0
    filtered = capsys.readouterr().out

    monkeypatch.setattr(sys, "stdin", io.StringIO(filtered))
    assert main(["Select", "branch,value"]) == 0
    final = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]

    assert final == [{"branch": 1, "value": 226}]
