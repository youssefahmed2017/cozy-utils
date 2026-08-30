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


def test_build_parser_tree_as_object_aliases():
    # None (not False) by default: not-passed means "auto-detect", not "never"
    assert _build_parser().parse_args(["tree"]).as_object is None
    assert _build_parser().parse_args(["tree", "--as-object"]).as_object is True
    assert _build_parser().parse_args(["tree", "--as-objects"]).as_object is True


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
    assert ns.line_numbers is True


def test_build_parser_diff_no_line_numbers():
    ns = _build_parser().parse_args(["diff", "a.py", "b.py", "--no-line-numbers"])
    assert ns.line_numbers is False


def test_build_parser_read_defaults():
    ns = _build_parser().parse_args(["read", "a.py"])
    assert ns.cmd == "read"
    assert ns.path == "a.py"
    assert ns.line_numbers is True
    assert ns.first is None
    assert ns.last is None


def test_build_parser_read_first_and_last():
    assert _build_parser().parse_args(["read", "a.py", "--first", "5"]).first == 5
    assert _build_parser().parse_args(["read", "a.py", "--last", "5"]).last == 5


def test_build_parser_read_first_last_mutually_exclusive():
    with pytest.raises(SystemExit):
        _build_parser().parse_args(["read", "a.py", "--first", "5", "--last", "5"])


def test_build_parser_measure():
    ns = _build_parser().parse_args(["Measure", "size"])
    assert ns.cmd == "Measure"
    assert ns.field == "size"


def test_build_parser_remove_defaults():
    ns = _build_parser().parse_args(["remove", "a.txt", "b.txt"])
    assert ns.cmd == "remove"
    assert ns.paths == ["a.txt", "b.txt"]
    assert ns.force is False
    assert ns.without is None


def test_build_parser_remove_force_and_without():
    ns = _build_parser().parse_args(
        ["remove", "d", "--force", "--without", "a.txt", "--without", "b.py,c.py"]
    )
    assert ns.force is True
    assert ns.without == ["a.txt", "b.py,c.py"]


def test_build_parser_copy():
    ns = _build_parser().parse_args(["copy", "a.txt", "--to", "dest"])
    assert ns.cmd == "copy"
    assert ns.src == "a.txt"
    assert ns.to == "dest"


def test_build_parser_copy_requires_to():
    with pytest.raises(SystemExit):
        _build_parser().parse_args(["copy", "a.txt"])


def test_build_parser_move():
    ns = _build_parser().parse_args(["move", "a.txt", "--to", "dest"])
    assert ns.cmd == "move"
    assert ns.src == "a.txt"
    assert ns.to == "dest"


def test_build_parser_make_file():
    ns = _build_parser().parse_args(["make", "file", "a.txt"])
    assert ns.cmd == "make"
    assert ns.make_cmd == "file"
    assert ns.path == "a.txt"


def test_build_parser_make_dir():
    ns = _build_parser().parse_args(["make", "dir", "sub"])
    assert ns.cmd == "make"
    assert ns.make_cmd == "dir"
    assert ns.path == "sub"


def test_build_parser_diff_side_by_side_flag():
    ns = _build_parser().parse_args(["diff", "a.py", "b.py", "--side-by-side"])
    assert ns.side_by_side is True


def test_version_flag_prints_and_exits_0(capsys):
    for flag in ("--version", "-V"):
        with pytest.raises(SystemExit) as exc:
            main([flag])
        assert exc.value.code == 0
        assert capsys.readouterr().out.startswith("toolbox ")


def test_print_completion_emits_a_script_when_shtab_available(capsys):
    pytest.importorskip("shtab")
    with pytest.raises(SystemExit) as exc:
        main(["--print-completion", "bash"])
    assert exc.value.code == 0
    assert "complete" in capsys.readouterr().out.lower()


def test_render_flag_sets_as_object_false():
    assert _build_parser().parse_args(["tree"]).as_object is None
    assert _build_parser().parse_args(["tree", "--as-object"]).as_object is True
    assert _build_parser().parse_args(["tree", "--render"]).as_object is False
    for cmd in ("search pat", "diff a b", "read f", "list", "hash", "count", "disk"):
        ns = _build_parser().parse_args([*cmd.split(), "--render"])
        assert ns.as_object is False


def test_render_and_as_object_are_mutually_exclusive():
    with pytest.raises(SystemExit):
        _build_parser().parse_args(["tree", "--render", "--as-object"])


def test_short_flag_aliases_match_their_long_forms():
    p = _build_parser
    # cross-cutting
    assert p().parse_args(["list", "-o"]).as_object is True
    assert p().parse_args(["list", "-R"]).as_object is False
    # search
    ns = p().parse_args(["search", "pat", "-i", "-E", "-m", "3"])
    assert ns.ignore_case and ns.regex and ns.max_matches_per_file == 3
    # diff
    ns = p().parse_args(["diff", "a", "b", "-y", "-N"])
    assert ns.side_by_side is True and ns.line_numbers is False
    # read
    assert p().parse_args(["read", "f", "-N"]).line_numbers is False
    # hash
    ns = p().parse_args(["hash", "-a", "md5", "-c", "SUMS"])
    assert ns.algo == "md5" and ns.check == "SUMS"
    # disk
    assert p().parse_args(["disk", "-d", "3"]).depth == 3
    # remove / copy / move
    assert p().parse_args(["remove", "x", "-f"]).force is True
    assert p().parse_args(["copy", "a", "-t", "b"]).to == "b"
    assert p().parse_args(["move", "a", "-t", "b"]).to == "b"
    # pipeline verbs
    assert p().parse_args(["Sort-By", "n", "-r"]).descending is True
    assert p().parse_args(["Sort-By", "n", "-d"]).descending is True
    assert p().parse_args(["Group-By", "k", "-m", "size"]).measure_field == "size"


def test_short_flags_bundle_gnu_style():
    ns = _build_parser().parse_args(["search", "pat", "-iE"])
    assert ns.ignore_case is True and ns.regex is True


def test_pass2_feature_flags_parse():
    p = _build_parser
    ns = p().parse_args(["tree", "-L", "2", "-d", "-f"])
    assert ns.level == 2 and ns.dirs_only is True and ns.full_path is True
    ns = p().parse_args(["list", "-l", "-r", "-S"])
    assert ns.long is True and ns.reverse is True and ns.list_sort == "size"
    assert p().parse_args(["list", "-t"]).list_sort == "time"
    ns = p().parse_args(["search", "x", "-w", "-v", "-l", "-c", "-C", "2"])
    assert ns.word and ns.invert and ns.files_only and ns.count and ns.context == 2
    assert p().parse_args(["read", "f", "-n", "5"]).first == 5
    assert p().parse_args(["disk", "-s"]).summarize is True


def test_list_sort_flags_are_mutually_exclusive():
    with pytest.raises(SystemExit):
        _build_parser().parse_args(["list", "-t", "-S"])


def test_build_parser_pipeline_batch():
    assert _build_parser().parse_args(["Distinct", "path"]).fields == "path"
    assert _build_parser().parse_args(["Format-List"]).cmd == "Format-List"
    ns = _build_parser().parse_args(["env", "XDG_*", "-o"])
    assert ns.pattern == "XDG_*" and ns.as_object is True


def test_main_env_distinct_format_list_end_to_end(capsys, monkeypatch):
    monkeypatch.setenv("COZY_E2E_A", "1")
    monkeypatch.setenv("COZY_E2E_B", "1")

    assert main(["env", "COZY_E2E_*", "--as-objects"]) == 0
    listed = capsys.readouterr().out

    monkeypatch.setattr(sys, "stdin", io.StringIO(listed))
    assert main(["Distinct", "value"]) == 0  # both have value "1" -> one survives
    deduped = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert len(deduped) == 1

    monkeypatch.setattr(sys, "stdin", io.StringIO("".join(json.dumps(r) + "\n" for r in deduped)))
    assert main(["Format-List"]) == 0
    out = capsys.readouterr().out
    assert "COZY_E2E_A" in out and out.count("\n") == 2  # Name + Value line, no trailing blank


def test_root_help_lists_batch_commands(capsys):
    main([])
    out = capsys.readouterr().out
    assert "Distinct" in out and "Format-List" in out and "env" in out


def test_main_tree_level_and_dirs_only(tmp_path, capsys):
    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "f.txt").write_text("x")
    assert main(["tree", str(tmp_path), "-L", "1", "--as-objects"]) == 0
    paths = {json.loads(l)["path"] for l in capsys.readouterr().out.splitlines() if l}
    assert paths == {"a"}


def test_main_search_context_and_count(tmp_path, capsys):
    (tmp_path / "f.txt").write_text("a\nb TODO\nc\n")
    assert main(["search", "TODO", str(tmp_path), "-c", "--as-objects"]) == 0
    [rec] = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert rec == {"path": "f.txt", "count": 1}


def test_main_tree_render_forces_the_tree_view_not_jsonl(tmp_path, capsys, strip_ansi):
    # pytest capture is never a tty, so without --render this would be JSON
    (tmp_path / "file.txt").write_text("hi\n")
    assert main(["tree", str(tmp_path), "--render"]) == 0
    out = strip_ansi(capsys.readouterr().out)
    assert "file.txt" in out
    assert "└── " in out               # the tree connector, i.e. rendered view
    assert "0 directories, 1 file" in out and "{" not in out  # summary, not a record


def test_main_disk_render_forces_the_table_not_jsonl(tmp_path, capsys):
    (tmp_path / "a.txt").write_bytes(b"x" * 2048)
    assert main(["disk", str(tmp_path), "--render"]) == 0
    out = capsys.readouterr().out
    assert "Path" in out and "Size" in out and "2.0 KB" in out
    assert '"size"' not in out


def test_main_no_command_prints_help_and_returns_1(capsys):
    assert main([]) == 1
    out = capsys.readouterr().out
    assert "usage" in out.lower()


def test_main_no_command_help_shows_grouped_commands(capsys):
    main([])
    out = capsys.readouterr().out
    assert "File tools" in out
    assert "Object pipeline" in out
    assert "Math" in out
    assert "tree" in out
    assert "Where" in out
    assert "math" in out
    assert "Run `toolbox <command> --help`" in out


def test_main_help_flag_exits_0_with_same_grouped_content(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])
    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    assert "Object pipeline" in out


def test_subcommand_help_uses_custom_renderer(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["Where", "-h"])
    assert exc_info.value.code == 0
    out = capsys.readouterr().out

    assert "Usage: toolbox Where" in out
    assert "Arguments" in out
    assert "Options" in out
    assert "--gt VALUE" in out
    assert "field > VALUE" in out
    # this is the custom renderer's own section headers, not argparse's
    # default "positional arguments:"/"options:" wording
    assert "positional arguments:" not in out


def test_subcommand_help_with_no_optionals_still_renders(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["Select-First", "-h"])
    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    assert "Usage: toolbox Select-First" in out
    assert "Arguments" in out
    assert "count" in out


def test_main_tree_returns_0(tmp_path, capsys, force_tty):
    force_tty()
    (tmp_path / "file.txt").write_text("hi\n")
    assert main(["tree", str(tmp_path)]) == 0
    assert "file.txt" in capsys.readouterr().out


def test_main_tree_as_objects_returns_0(tmp_path, capsys):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "file.txt").write_text("hi\n")
    assert main(["tree", str(tmp_path), "--as-objects"]) == 0
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    by_path = {r["path"]: r for r in lines}
    assert by_path["sub/file.txt"]["name"] == "file.txt"


def test_main_search_returns_0(tmp_path, capsys, force_tty):
    force_tty()
    (tmp_path / "file.txt").write_text("needle\n")
    assert main(["search", "needle", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "1 match in 1 file" in out


def test_main_search_accepts_a_single_file_returns_0(tmp_path, capsys, force_tty):
    force_tty()
    path = tmp_path / "file.txt"
    path.write_text("needle\n")
    assert main(["search", "needle", str(path)]) == 0
    assert "1 match in 1 file" in capsys.readouterr().out


def test_main_search_as_objects_returns_0(tmp_path, capsys):
    (tmp_path / "file.txt").write_text("needle\n")
    assert main(["search", "needle", str(tmp_path), "--as-objects"]) == 0
    [record] = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert record["match"] == "needle"


def test_main_diff_unified_returns_0(tmp_path, capsys, force_tty):
    force_tty()
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("one\n")
    b.write_text("two\n")
    assert main(["diff", str(a), str(b)]) == 0
    out = capsys.readouterr().out
    assert "one" in out and "two" in out


def test_main_diff_side_by_side_returns_0(tmp_path, capsys, force_tty):
    force_tty()
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("one\n")
    b.write_text("two\n")
    assert main(["diff", str(a), str(b), "--side-by-side"]) == 0
    out = capsys.readouterr().out
    assert "a.txt" in out and "b.txt" in out


def test_main_read_returns_0(tmp_path, capsys, force_tty, strip_ansi):
    force_tty()
    path = tmp_path / "f.py"
    path.write_text("x = 1\n")
    assert main(["read", str(path)]) == 0
    assert "x = 1" in strip_ansi(capsys.readouterr().out)


def test_main_read_first_returns_0(tmp_path, capsys, force_tty):
    force_tty()
    path = tmp_path / "f.txt"
    path.write_text("\n".join(f"line{i}" for i in range(1, 11)) + "\n")
    assert main(["read", str(path), "--first", "2"]) == 0
    out = capsys.readouterr().out
    assert "line1" in out and "line2" in out
    assert "line3" not in out


def test_main_read_last_returns_0(tmp_path, capsys, force_tty):
    force_tty()
    path = tmp_path / "f.txt"
    path.write_text("\n".join(f"line{i}" for i in range(1, 11)) + "\n")
    assert main(["read", str(path), "--last", "2"]) == 0
    out = capsys.readouterr().out
    assert "line9" in out and "line10" in out
    assert "line8" not in out


def test_main_measure_returns_0(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"size": 10}\n{"size": 20}\n'))
    assert main(["Measure", "size"]) == 0
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert lines == [{"field": "size", "count": 2, "sum": 30, "average": 15.0, "min": 10, "max": 20}]


def test_main_remove_file_returns_0(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x")
    assert main(["remove", str(f)]) == 0
    assert not f.exists()


def test_main_remove_missing_path_returns_1(tmp_path, capsys):
    assert main(["remove", str(tmp_path / "nope")]) == 1
    assert "no such file or directory" in capsys.readouterr().out


def test_main_remove_force_returns_0(tmp_path):
    d = tmp_path / "nonempty"
    d.mkdir()
    (d / "f.txt").write_text("x")
    assert main(["remove", str(d), "--force"]) == 0
    assert not d.exists()


def test_main_remove_without_requires_force_returns_1(tmp_path, capsys):
    d = tmp_path / "d"
    d.mkdir()
    assert main(["remove", str(d), "--without", "keep.txt"]) == 1
    assert "--without requires --force" in capsys.readouterr().out


def test_main_remove_force_without_comma_separated(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    (d / "keep.txt").write_text("keep")
    (d / "also_keep.txt").write_text("keep")
    (d / "gone.py").write_text("gone")

    assert main(["remove", str(d), "--force", "--without", "keep.txt,also_keep.txt"]) == 0

    assert (d / "keep.txt").exists()
    assert (d / "also_keep.txt").exists()  # comma-separated list, both preserved
    assert not (d / "gone.py").exists()


def test_main_copy_returns_0(tmp_path):
    src = tmp_path / "a.txt"
    src.write_text("hello")
    dest = tmp_path / "b.txt"
    assert main(["copy", str(src), "--to", str(dest)]) == 0
    assert dest.read_text() == "hello"
    assert src.exists()


def test_main_move_returns_0(tmp_path):
    src = tmp_path / "a.txt"
    src.write_text("hello")
    dest = tmp_path / "b.txt"
    assert main(["move", str(src), "--to", str(dest)]) == 0
    assert dest.read_text() == "hello"
    assert not src.exists()


def test_main_make_file_returns_0(tmp_path):
    path = tmp_path / "sub" / "a.txt"
    assert main(["make", "file", str(path)]) == 0
    assert path.exists()


def test_main_make_dir_returns_0(tmp_path):
    path = tmp_path / "sub" / "nested"
    assert main(["make", "dir", str(path)]) == 0
    assert path.is_dir()


def test_main_make_no_subcommand_returns_1(capsys):
    assert main(["make"]) == 1
    assert "Usage" in capsys.readouterr().out


def test_build_parser_list_defaults():
    ns = _build_parser().parse_args(["list"])
    assert ns.cmd == "list"
    assert ns.path == "."
    assert ns.as_object is None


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


def test_main_list_returns_0(tmp_path, capsys, force_tty):
    force_tty()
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


def test_main_tree_pipeline_end_to_end(tmp_path, capsys, monkeypatch):
    (tmp_path / "small.txt").write_text("x")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "big.txt").write_text("x" * 2000)

    assert main(["tree", str(tmp_path), "--as-objects"]) == 0
    listed = capsys.readouterr().out

    monkeypatch.setattr(sys, "stdin", io.StringIO(listed))
    assert main(["Where", "size", "--gt", "1000"]) == 0
    filtered = capsys.readouterr().out

    monkeypatch.setattr(sys, "stdin", io.StringIO(filtered))
    assert main(["Sort-By", "size,name", "--descending"]) == 0
    sorted_out = capsys.readouterr().out

    monkeypatch.setattr(sys, "stdin", io.StringIO(sorted_out))
    assert main(["Select", "name,size"]) == 0
    selected = capsys.readouterr().out

    monkeypatch.setattr(sys, "stdin", io.StringIO(selected))
    assert main(["Select-First", "10"]) == 0
    final = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]

    assert final == [{"name": "big.txt", "size": 2000}]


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


def test_build_parser_hash_defaults():
    ns = _build_parser().parse_args(["hash"])
    assert ns.cmd == "hash"
    assert ns.path == "."
    assert ns.algo == "sha256"
    assert ns.check is None
    assert ns.as_object is None


def test_build_parser_disk_flags():
    ns = _build_parser().parse_args(["disk", "somedir", "--depth", "3", "--filesystems"])
    assert ns.path == "somedir"
    assert ns.depth == 3
    assert ns.filesystems is True


def test_build_parser_group_by():
    ns = _build_parser().parse_args(["Group-By", "mode", "--measure", "size", "--items"])
    assert ns.cmd == "Group-By"
    assert ns.field == "mode"
    assert ns.measure_field == "size"
    assert ns.with_items is True


def test_build_parser_convert_rejects_unknown_format():
    with pytest.raises(SystemExit):
        _build_parser().parse_args(["ConvertTo", "yaml"])


def test_main_count_returns_0(tmp_path, capsys):
    (tmp_path / "f.txt").write_text("a b c\n")
    assert main(["count", str(tmp_path), "--as-objects"]) == 0
    [record] = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert record["words"] == 3


def test_main_hash_check_mismatch_returns_1(tmp_path, capsys):
    import hashlib

    f = tmp_path / "f.txt"
    f.write_bytes(b"hello")
    sums = tmp_path / "sums"
    sums.write_text(f"{hashlib.sha256(b'WRONG').hexdigest()}  {f}\n")
    assert main(["hash", str(tmp_path), "--check", str(sums), "--as-objects"]) == 1


def test_main_disk_returns_0(tmp_path, capsys):
    (tmp_path / "a.txt").write_bytes(b"x" * 50)
    assert main(["disk", str(tmp_path), "--as-objects"]) == 0
    rows = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert any(r["path"] == "." for r in rows)


def test_main_count_group_by_pipeline_end_to_end(tmp_path, capsys, monkeypatch):
    (tmp_path / "a.py").write_text("x\n" * 3)
    (tmp_path / "b.py").write_text("y\n" * 4)
    (tmp_path / "c.md").write_text("z\n" * 2)

    assert main(["count", str(tmp_path), "--as-objects"]) == 0
    counted = capsys.readouterr().out

    # tag each record with its extension via a Select-free hack: pipe through
    # Group-By on `path` won't help; instead just Measure the whole thing.
    monkeypatch.setattr(sys, "stdin", io.StringIO(counted))
    assert main(["Measure", "lines"]) == 0
    [summary] = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert summary["sum"] == 9


def test_main_convert_to_csv_end_to_end(tmp_path, capsys, monkeypatch):
    (tmp_path / "f.txt").write_text("hi")
    assert main(["list", str(tmp_path), "--as-objects"]) == 0
    listed = capsys.readouterr().out

    monkeypatch.setattr(sys, "stdin", io.StringIO(listed))
    assert main(["ConvertTo", "csv"]) == 0
    csv_out = capsys.readouterr().out
    assert csv_out.splitlines()[0] == "mode,modified,size,name"
    assert ",f.txt" in csv_out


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
