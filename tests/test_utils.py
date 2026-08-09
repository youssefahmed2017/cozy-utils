import json

from cozy_utils.utils import list_dir, list_tree, search_tree


def _make_tree(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("def foo():\n    return 1\n")
    (tmp_path / "README.md").write_text("hello\n")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "app.cpython-311.pyc").write_bytes(b"\x00\x01")
    return tmp_path


def test_list_dir_auto_detects_objects_when_not_a_tty(tmp_path, capsys):
    # no as_object passed at all -- under pytest capture (never a tty),
    # this should behave like as_object=True without needing the flag.
    (tmp_path / "file.txt").write_text("hi")
    list_dir(str(tmp_path))
    [record] = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert record["name"] == "file.txt"


def test_list_dir_auto_detects_plain_grid_on_a_tty(tmp_path, capsys, force_tty, strip_ansi):
    force_tty()
    (tmp_path / "file.txt").write_text("hi")
    list_dir(str(tmp_path))
    out = strip_ansi(capsys.readouterr().out)
    assert "file.txt" in out
    assert "{" not in out


def test_list_tree_reports_names_and_counts(tmp_path, capsys, strip_ansi):
    _make_tree(tmp_path)
    list_tree(str(tmp_path), as_object=False)
    out = strip_ansi(capsys.readouterr().out)

    assert "app.py" in out
    assert "README.md" in out
    assert "1 directory, 2 files" in out


def test_list_tree_as_object_is_recursive_with_relative_paths(tmp_path, capsys):
    _make_tree(tmp_path)
    list_tree(str(tmp_path), as_object=True)
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]

    by_path = {r["path"]: r for r in lines}
    assert by_path["src"]["name"] == "src"
    assert by_path["src"]["size"] is None
    assert by_path["src/app.py"]["name"] == "app.py"
    assert by_path["src/app.py"]["size"] == (tmp_path / "src" / "app.py").stat().st_size
    assert by_path["README.md"]["name"] == "README.md"
    # default excludes/gitignore still apply under --as-objects
    assert not any(p.startswith("__pycache__") for p in by_path)


def test_list_tree_as_object_respects_gitignore(tmp_path, capsys):
    _make_tree(tmp_path)
    (tmp_path / ".gitignore").write_text("README.md\n")
    list_tree(str(tmp_path), as_object=True)
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert not any(r["name"] == "README.md" for r in lines)


def test_list_tree_default_excludes_pycache(tmp_path, capsys):
    _make_tree(tmp_path)
    list_tree(str(tmp_path), as_object=False)
    out = capsys.readouterr().out

    assert "__pycache__" not in out


def test_list_tree_respects_gitignore(tmp_path, capsys):
    _make_tree(tmp_path)
    (tmp_path / ".gitignore").write_text("README.md\n")

    list_tree(str(tmp_path), as_object=False)
    out = capsys.readouterr().out
    assert "README.md" not in out


def test_list_tree_no_gitignore_flag_includes_ignored_file(tmp_path, capsys, strip_ansi):
    _make_tree(tmp_path)
    (tmp_path / ".gitignore").write_text("README.md\n")

    list_tree(str(tmp_path), use_gitignore=False, as_object=False)
    out = strip_ansi(capsys.readouterr().out)
    assert "README.md" in out


def test_list_tree_no_connectors_omits_tree_glyphs(tmp_path, capsys):
    _make_tree(tmp_path)
    list_tree(str(tmp_path), connectors=False, as_object=False)
    out = capsys.readouterr().out
    assert "├──" not in out
    assert "└──" not in out


def test_search_tree_finds_matches_and_reports_summary(tmp_path, capsys, strip_ansi):
    _make_tree(tmp_path)
    search_tree("def foo", str(tmp_path), as_object=False)
    out = strip_ansi(capsys.readouterr().out)

    assert "app.py" in out
    assert "1 match in 1 file" in out


def test_search_tree_no_matches_reports_zero(tmp_path, capsys):
    _make_tree(tmp_path)
    search_tree("nope_not_present", str(tmp_path), as_object=False)
    out = capsys.readouterr().out
    assert "0 matches in 0 files" in out


def test_search_tree_ignore_case(tmp_path, capsys):
    _make_tree(tmp_path)
    search_tree("DEF FOO", str(tmp_path), ignore_case=True, as_object=False)
    out = capsys.readouterr().out
    assert "1 match in 1 file" in out


def test_search_tree_regex(tmp_path, capsys):
    _make_tree(tmp_path)
    search_tree(r"return \d", str(tmp_path), regex=True, as_object=False)
    out = capsys.readouterr().out
    assert "1 match in 1 file" in out


def test_search_tree_invalid_regex_reports_error(tmp_path, capsys):
    search_tree("(unclosed", str(tmp_path), regex=True, as_object=False)
    out = capsys.readouterr().out
    assert "Invalid regex" in out


def test_search_tree_max_matches_per_file(tmp_path, capsys):
    (tmp_path / "many.py").write_text("foo\n" * 5)
    search_tree("foo", str(tmp_path), max_matches_per_file=2, as_object=False)
    out = capsys.readouterr().out
    assert "2 matches in 1 file" in out


def test_search_tree_skips_binary_files(tmp_path, capsys):
    (tmp_path / "data.bin").write_bytes(b"foo\x00bar")
    search_tree("foo", str(tmp_path), as_object=False)
    out = capsys.readouterr().out
    assert "0 matches in 0 files" in out


def test_search_tree_accepts_a_single_file_path(tmp_path, capsys, strip_ansi):
    path = tmp_path / "notes.md"
    path.write_text("### heading\nplain text\n### another\n")
    search_tree("###", str(path), as_object=False)
    out = strip_ansi(capsys.readouterr().out)
    assert "notes.md" in out
    assert "2 matches in 1 file" in out


def test_search_tree_as_object_single_file_uses_basename_as_path(tmp_path, capsys):
    nested = tmp_path / "sub"
    nested.mkdir()
    path = nested / "notes.md"
    path.write_text("### heading\n")
    search_tree("###", str(path), as_object=True)
    [record] = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert record["path"] == "notes.md"


def test_search_tree_as_object_emits_one_record_per_match(tmp_path, capsys):
    (tmp_path / "a.py").write_text("foo bar foo\nbaz\n")
    search_tree("foo", str(tmp_path), as_object=True)
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]

    assert lines == [
        {"path": "a.py", "line": 1, "column": 0, "match": "foo", "text": "foo bar foo"},
        {"path": "a.py", "line": 1, "column": 8, "match": "foo", "text": "foo bar foo"},
    ]


def test_search_tree_as_object_invalid_regex_emits_nothing(tmp_path, capsys):
    search_tree("(unclosed", str(tmp_path), regex=True, as_object=True)
    out = capsys.readouterr().out
    assert "Invalid regex" in out
    assert "{" not in out


def test_search_tree_invalid_regex_prints_no_summary(tmp_path, capsys):
    # regression: search_tree used to return immediately on a bad regex;
    # a refactor sharing the file-walk with --as-objects must not let a
    # spurious "0 matches in 0 files" summary slip out afterward.
    search_tree("(unclosed", str(tmp_path), regex=True)
    out = capsys.readouterr().out
    assert "matches in" not in out


def test_list_dir_plain_lists_immediate_names(tmp_path, capsys, strip_ansi):
    _make_tree(tmp_path)
    list_dir(str(tmp_path), as_object=False)
    out = strip_ansi(capsys.readouterr().out)

    assert "src" in out
    assert "README.md" in out
    # non-recursive, unlike list_tree: app.py lives under src/, not at this level
    assert "app.py" not in out


def test_list_dir_plain_default_excludes_pycache(tmp_path, capsys, strip_ansi):
    _make_tree(tmp_path)
    list_dir(str(tmp_path), as_object=False)
    out = strip_ansi(capsys.readouterr().out)
    assert "__pycache__" not in out


def test_list_dir_plain_respects_gitignore(tmp_path, capsys, strip_ansi):
    _make_tree(tmp_path)
    (tmp_path / ".gitignore").write_text("README.md\n")
    list_dir(str(tmp_path), as_object=False)
    out = strip_ansi(capsys.readouterr().out)
    assert "README.md" not in out


def test_list_dir_as_object_emits_jsonl_records(tmp_path, capsys):
    (tmp_path / "file.txt").write_text("hello")
    (tmp_path / "sub").mkdir()

    list_dir(str(tmp_path), as_object=True)
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]

    by_name = {r["name"]: r for r in lines}
    assert by_name["file.txt"]["size"] == 5
    assert by_name["file.txt"]["mode"].startswith("-")
    assert by_name["sub"]["size"] is None
    assert by_name["sub"]["mode"].startswith("d")
    assert "modified" in by_name["file.txt"]
