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
    import cozy_utils.diff as diff_module

    orig_console_cls = diff_module.Console
    diff_module.Console = lambda: console
    try:
        read(__file__)
    finally:
        diff_module.Console = orig_console_cls

    out = console.export_text()
    assert "def _write_pair" in out


def test_read_unknown_extension_does_not_raise(tmp_path):
    path = tmp_path / "notes.unknownext"
    path.write_text("just some text\n")
    console = Console(record=True, width=120)
    import cozy_utils.diff as diff_module

    orig_console_cls = diff_module.Console
    diff_module.Console = lambda: console
    try:
        read(str(path))
    finally:
        diff_module.Console = orig_console_cls

    assert "just some text" in console.export_text()


def test_diff_files_unified_shows_added_and_removed_lines(tmp_path):
    a, b = _write_pair(tmp_path)
    console = Console(record=True, width=120)
    diff_files(a, b, side_by_side=False, console=console)
    out = console.export_text()

    assert "return 1" in out
    assert "return 2" in out
    assert 'print("done")' in out


def test_diff_files_prints_colorized_header_with_both_paths(tmp_path):
    a, b = _write_pair(tmp_path)
    console = Console(record=True, width=200)
    diff_files(a, b, side_by_side=False, console=console)
    out = console.export_text().replace("\n", " ")

    assert f"{a} -> {b}" in out


def test_diff_files_prints_insertion_deletion_stat_summary(tmp_path):
    a, b = _write_pair(tmp_path)
    console = Console(record=True, width=120)
    diff_files(a, b, side_by_side=False, console=console)
    out = console.export_text()

    # one line changed (1 deletion + 1 addition) plus one added line
    assert "+2 -1" in out


def test_diff_files_unified_no_differences(tmp_path):
    a = tmp_path / "a.py"
    a.write_text("same\n")
    b = tmp_path / "b.py"
    b.write_text("same\n")

    console = Console(record=True, width=120)
    diff_files(str(a), str(b), side_by_side=False, console=console)
    assert "No differences" in console.export_text()


def test_diff_files_side_by_side_aligns_both_files(tmp_path):
    a, b = _write_pair(tmp_path)
    console = Console(record=True, width=120)
    diff_files(a, b, side_by_side=True, console=console)
    out = console.export_text()

    assert "a.py" in out
    assert "b.py" in out
    assert "return 1" in out
    assert "return 2" in out
    assert 'print("done")' in out


def test_diff_files_side_by_side_has_line_number_gutters(tmp_path):
    a, b = _write_pair(tmp_path)
    console = Console(record=True, width=120)
    diff_files(a, b, side_by_side=True, console=console)
    out = console.export_text()

    # one "#" gutter column per side
    assert out.count("#") == 2


def test_diff_files_side_by_side_marks_changed_rows(tmp_path):
    a, b = _write_pair(tmp_path)
    console = Console(record=True, width=120, force_terminal=True, color_system="truecolor")
    diff_files(a, b, side_by_side=True, console=console)

    # changed/added rows should carry an ANSI background-color escape
    styled = console.export_text(styles=True)
    assert "\x1b[" in styled
