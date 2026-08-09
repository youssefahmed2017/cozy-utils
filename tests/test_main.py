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
