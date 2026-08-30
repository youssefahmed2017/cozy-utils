import re

from cozy_utils import helpers


def test_customize_no_tty_returns_plain_text(monkeypatch):
    monkeypatch.setattr(helpers.sys.stdout, "isatty", lambda: False)
    assert helpers.customize(fg="red", styles=["bold"], text="hi") == "hi"


def test_color_override_forces_colour_without_a_tty(monkeypatch):
    monkeypatch.setattr(helpers.sys.stdout, "isatty", lambda: False)
    helpers.set_color_override(True)
    try:
        assert helpers.customize(fg="red", text="hi") == "\033[31mhi\033[0m"
    finally:
        helpers.set_color_override(None)


def test_color_override_false_suppresses_colour_on_a_tty(monkeypatch):
    monkeypatch.setattr(helpers.sys.stdout, "isatty", lambda: True)
    helpers.set_color_override(False)
    try:
        assert helpers.customize(fg="red", text="hi") == "hi"
    finally:
        helpers.set_color_override(None)


def test_customize_force_wraps_in_ansi():
    out = helpers.customize(fg="red", styles=["bold"], text="hi", force=True)
    assert out == "\033[1;31mhi\033[0m"


def test_customize_unknown_color_ignored():
    assert helpers.customize(fg="not-a-color", text="hi", force=True) == "hi"


def test_customize_bg_normalizes_suffix():
    out = helpers.customize(bg="red", text="x", force=True)
    assert out == "\033[41mx\033[0m"


def test_is_excluded():
    assert helpers._is_excluded("__pycache__", helpers._DEFAULT_EXCLUDES)
    assert helpers._is_excluded("foo.pyc", ["*.pyc"])
    assert not helpers._is_excluded("main.py", helpers._DEFAULT_EXCLUDES)


def test_load_gitignore_splits_files_and_dirs(tmp_path):
    (tmp_path / ".gitignore").write_text(
        "\n".join(
            [
                "# a comment",
                "",
                "*.log",
                "build/",
                "!kept.log",
                "/rooted.txt",
            ]
        )
    )
    file_patterns, dir_patterns = helpers._load_gitignore(str(tmp_path))
    assert "*.log" in file_patterns
    assert "rooted.txt" in file_patterns
    assert "build" in dir_patterns
    # negations are skipped entirely, not turned into an allow-list
    assert "kept.log" not in file_patterns
    assert "!kept.log" not in file_patterns


def test_load_gitignore_missing_file_returns_empty(tmp_path):
    assert helpers._load_gitignore(str(tmp_path)) == ([], [])


def test_is_gitignored():
    file_patterns, dir_patterns = ["*.log"], ["build"]
    assert helpers._is_gitignored("debug.log", False, file_patterns, dir_patterns)
    assert helpers._is_gitignored("build", True, file_patterns, dir_patterns)
    assert not helpers._is_gitignored("main.py", False, file_patterns, dir_patterns)


def test_colorize_file_known_extension_adds_truecolor(strip_ansi):
    out = helpers._colorize_file("main.py")
    assert strip_ansi(out) == "main.py"
    assert "\033[38;2;" in out


def test_colorize_file_unknown_extension_is_plain():
    assert helpers._colorize_file("README.unknownext") == "README.unknownext"


def test_is_binary_detects_null_byte(tmp_path):
    binary = tmp_path / "bin.dat"
    binary.write_bytes(b"\x00\x01\x02")
    text = tmp_path / "text.txt"
    text.write_text("hello")

    assert helpers._is_binary(str(binary)) is True
    assert helpers._is_binary(str(text)) is False


def test_is_binary_missing_file_treated_as_binary(tmp_path):
    assert helpers._is_binary(str(tmp_path / "missing.txt")) is True


def test_highlight_matches_preserves_text_without_tty(monkeypatch):
    monkeypatch.setattr(helpers.sys.stdout, "isatty", lambda: False)
    line = "foo bar foo"
    matches = list(re.finditer("foo", line))
    assert helpers._highlight_matches(line, matches) == line


def test_detect_language_by_extension():
    assert helpers._detect_language("app.py") == "python"
    assert helpers._detect_language("app.tsx") == "tsx"
    assert helpers._detect_language("script.unknownext") is None


def test_detect_language_by_filename():
    assert helpers._detect_language("Dockerfile") == "dockerfile"
    assert helpers._detect_language("path/to/Makefile") == "makefile"


def test_rich_colorize_file_known_extension_has_style_spans():
    text = helpers._rich_colorize_file("main.py")
    assert text.plain == "main.py"
    assert len(text.spans) == 2


def test_rich_colorize_file_unknown_extension_has_no_spans():
    text = helpers._rich_colorize_file("README.unknownext")
    assert text.plain == "README.unknownext"
    assert text.spans == []


def test_highlight_line_unknown_lang_returns_plain_text():
    from rich.console import Console
    from rich.text import Text

    console = Console()
    result = helpers._highlight_line(console, "print(1)", None)
    assert isinstance(result, Text)
    assert result.plain == "print(1)"


def test_highlight_line_known_lang_preserves_content():
    from rich.console import Console

    console = Console(record=True, width=200)
    result = helpers._highlight_line(console, "def foo(): pass", "python")
    # Syntax pads the line to the console width with the theme background,
    # so trailing padding is expected -- only the content itself matters.
    assert result.plain.rstrip() == "def foo(): pass"
