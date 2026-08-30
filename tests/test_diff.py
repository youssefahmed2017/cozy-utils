import json

from rich.console import Console

from cozy_utils.diff import diff_files, read


def _write_pair(tmp_path):
    a = tmp_path / "a.py"
    b = tmp_path / "b.py"
    a.write_text("def foo():\n    return 1\n\nprint(foo())\n")
    b.write_text('def foo():\n    return 2\n\nprint(foo())\nprint("done")\n')
    return str(a), str(b)


def test_read_highlights_known_language():
    console = Console(record=True, width=120)
    read(__file__, console=console, as_object=False)
    assert "def _write_pair" in console.export_text()


def test_read_unknown_extension_does_not_raise(tmp_path):
    path = tmp_path / "notes.unknownext"
    path.write_text("just some text\n")
    console = Console(record=True, width=120)
    read(str(path), console=console, as_object=False)
    assert "just some text" in console.export_text()


def test_read_default_shows_line_numbers(tmp_path):
    path = tmp_path / "f.txt"
    path.write_text("a\nb\nc\n")
    console = Console(record=True, width=120)
    read(str(path), console=console, as_object=False)
    out = console.export_text()
    assert "1" in out and "2" in out and "3" in out


def test_read_no_line_numbers_omits_gutter(tmp_path):
    path = tmp_path / "f.txt"
    path.write_text("a\nb\nc\n")
    console = Console(record=True, width=120)
    read(str(path), console=console, line_numbers=False, as_object=False)
    out = console.export_text()
    # with no gutter, only the file's own three one-character lines remain
    assert [l.strip() for l in out.splitlines() if l.strip()] == ["a", "b", "c"]


def test_read_first_shows_only_first_n_lines_with_real_line_numbers(tmp_path):
    path = tmp_path / "f.txt"
    path.write_text("\n".join(f"line{i}" for i in range(1, 21)) + "\n")
    console = Console(record=True, width=120)
    read(str(path), console=console, first=3, as_object=False)
    out = console.export_text()

    assert "line1 " in out or "line1\n" in out or out.strip().startswith("1")
    assert "line3" in out
    assert "line4" not in out
    assert "line20" not in out


def test_read_last_shows_only_last_n_lines_with_real_line_numbers(tmp_path):
    path = tmp_path / "f.txt"
    path.write_text("\n".join(f"line{i}" for i in range(1, 21)) + "\n")
    console = Console(record=True, width=120)
    read(str(path), console=console, last=3, as_object=False)
    out = console.export_text()

    assert "line18" in out
    assert "line19" in out
    assert "line20" in out
    assert "line17" not in out
    # gutter should show the real (not renumbered-from-1) line numbers
    assert "18" in out and "20" in out


def test_read_first_and_last_together_raises():
    import pytest

    with pytest.raises(ValueError):
        read(__file__, first=1, last=1)


def test_diff_files_unified_shows_added_and_removed_lines(tmp_path):
    a, b = _write_pair(tmp_path)
    console = Console(record=True, width=120)
    diff_files(a, b, side_by_side=False, console=console, as_object=False)
    out = console.export_text()

    assert "return 1" in out
    assert "return 2" in out
    assert 'print("done")' in out


def test_diff_files_prints_colorized_header_with_both_paths(tmp_path):
    a, b = _write_pair(tmp_path)
    console = Console(record=True, width=200)
    diff_files(a, b, side_by_side=False, console=console, as_object=False)
    out = console.export_text().replace("\n", " ")

    assert f"{a} -> {b}" in out


def test_diff_files_prints_insertion_deletion_stat_summary(tmp_path):
    a, b = _write_pair(tmp_path)
    console = Console(record=True, width=120)
    diff_files(a, b, side_by_side=False, console=console, as_object=False)
    out = console.export_text()

    # one line changed (1 deletion + 1 addition) plus one added line
    assert "+2 -1" in out


def test_diff_files_unified_no_differences(tmp_path):
    a = tmp_path / "a.py"
    a.write_text("same\n")
    b = tmp_path / "b.py"
    b.write_text("same\n")

    console = Console(record=True, width=120)
    diff_files(str(a), str(b), side_by_side=False, console=console, as_object=False)
    assert "No differences" in console.export_text()


def test_diff_files_side_by_side_aligns_both_files(tmp_path):
    a, b = _write_pair(tmp_path)
    console = Console(record=True, width=120)
    diff_files(a, b, side_by_side=True, console=console, as_object=False)
    out = console.export_text()

    assert "a.py" in out
    assert "b.py" in out
    assert "return 1" in out
    assert "return 2" in out
    assert 'print("done")' in out


def test_diff_files_side_by_side_has_line_number_gutters(tmp_path):
    a, b = _write_pair(tmp_path)
    console = Console(record=True, width=120)
    diff_files(a, b, side_by_side=True, console=console, as_object=False)
    out = console.export_text()

    # one "#" gutter column per side
    assert out.count("#") == 2


def test_diff_files_side_by_side_marks_changed_rows(tmp_path):
    a, b = _write_pair(tmp_path)
    console = Console(record=True, width=120, force_terminal=True, color_system="truecolor")
    diff_files(a, b, side_by_side=True, console=console, as_object=False)

    # changed/added rows should carry an ANSI background-color escape
    styled = console.export_text(styles=True)
    assert "\x1b[" in styled


def test_diff_files_side_by_side_no_line_numbers_omits_gutter(tmp_path):
    a, b = _write_pair(tmp_path)
    console = Console(record=True, width=120)
    diff_files(a, b, side_by_side=True, console=console, line_numbers=False, as_object=False)
    out = console.export_text()
    assert "#" not in out


def test_diff_files_unified_default_shows_line_numbers(tmp_path):
    a, b = _write_pair(tmp_path)
    console = Console(record=True, width=120)
    diff_files(a, b, side_by_side=False, console=console, as_object=False)
    out = console.export_text()
    # the unified diff's own line-number gutter (1-indexed hunk header line)
    assert "1 @@" in out


def test_diff_files_unified_no_line_numbers(tmp_path):
    a, b = _write_pair(tmp_path)
    console_with = Console(record=True, width=120)
    diff_files(a, b, side_by_side=False, console=console_with, as_object=False)

    console_without = Console(record=True, width=120)
    diff_files(
        a, b, side_by_side=False, console=console_without, line_numbers=False, as_object=False
    )

    def _panel_top_border(console):
        return next(
            l
            for l in console.export_text().splitlines()
            if l.lstrip().startswith(("╭", "┌"))  # ROUNDED or square box
        )

    # same content, but the no-line-numbers panel is narrower without a gutter
    assert len(_panel_top_border(console_without)) < len(_panel_top_border(console_with))


def test_diff_files_auto_detects_objects_when_not_a_tty(tmp_path, capsys):
    # no as_object passed -- under pytest capture (never a tty), this
    # should behave like as_object=True without needing the flag.
    a = tmp_path / "a.py"
    b = tmp_path / "b.py"
    a.write_text("x = 1\n")
    b.write_text("x = 2\n")
    diff_files(str(a), str(b))
    records = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert records[0]["tag"] == "delete"


def test_read_auto_detects_objects_when_not_a_tty(tmp_path, capsys):
    path = tmp_path / "f.txt"
    path.write_text("a\nb\n")
    read(str(path))
    records = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert records == [{"line": 1, "text": "a"}, {"line": 2, "text": "b"}]


def test_diff_files_as_object_emits_context_and_change_records(tmp_path, capsys):
    a = tmp_path / "a.py"
    b = tmp_path / "b.py"
    a.write_text("x = 1\ny = 2\n")
    b.write_text("x = 1\ny = 20\nz = 3\n")

    diff_files(str(a), str(b), as_object=True)
    records = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]

    assert records == [
        {"tag": "context", "line_a": 1, "line_b": 1, "text": "x = 1"},
        {"tag": "delete", "line_a": 2, "line_b": None, "text": "y = 2"},
        {"tag": "insert", "line_a": None, "line_b": 2, "text": "y = 20"},
        {"tag": "insert", "line_a": None, "line_b": 3, "text": "z = 3"},
    ]


def test_diff_files_as_object_no_differences_emits_all_context(tmp_path, capsys):
    a = tmp_path / "a.py"
    b = tmp_path / "b.py"
    a.write_text("same\n")
    b.write_text("same\n")

    diff_files(str(a), str(b), as_object=True)
    records = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert records == [{"tag": "context", "line_a": 1, "line_b": 1, "text": "same"}]


def test_read_as_object_emits_one_record_per_line(tmp_path, capsys):
    path = tmp_path / "f.txt"
    path.write_text("a\nb\nc\n")
    read(str(path), as_object=True)
    records = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert records == [{"line": 1, "text": "a"}, {"line": 2, "text": "b"}, {"line": 3, "text": "c"}]


def test_read_as_object_respects_first(tmp_path, capsys):
    path = tmp_path / "f.txt"
    path.write_text("a\nb\nc\n")
    read(str(path), as_object=True, first=2)
    records = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert records == [{"line": 1, "text": "a"}, {"line": 2, "text": "b"}]


def test_read_as_object_respects_last(tmp_path, capsys):
    path = tmp_path / "f.txt"
    path.write_text("a\nb\nc\n")
    read(str(path), as_object=True, last=2)
    records = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert records == [{"line": 2, "text": "b"}, {"line": 3, "text": "c"}]
