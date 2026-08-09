"""diff.py
Syntax-highlighted file printing and diffing (unified or side-by-side).
"""

from __future__ import annotations

import difflib
import os
from typing import List, Optional

from rich.console import Console
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from .helpers import _detect_language, _highlight_line

_THEME = "monokai"

_DELETE_STYLE = "on rgb(65,20,20)"
_INSERT_STYLE = "on rgb(20,60,25)"
_REPLACE_STYLE = "on rgb(60,55,20)"


def read(path: str, line_numbers: bool = True) -> None:
    """Print a single file with syntax highlighting.

    Language is resolved via `helpers._detect_language` (extension/filename
    -> Pygments lexer name) rather than a raw file-extension guess, so it
    covers the same filenames/extensions `search_tree` recognizes and never
    raises for one it doesn't -- unhighlighted plain text is the fallback.
    """
    with open(path, "r", encoding="utf-8") as f:
        code = f.read()

    lang = _detect_language(path) or "text"
    syntax = Syntax(code, lang, line_numbers=line_numbers, theme=_THEME)
    Console().print(syntax)


def _read_lines(path: str) -> List[str]:
    with open(path, "r", encoding="utf-8") as f:
        return f.read().splitlines()


def diff_files(
    path_a: str,
    path_b: str,
    side_by_side: bool = False,
    theme: str = _THEME,
    console: Optional[Console] = None,
) -> None:
    """Print a syntax-highlighted diff between two files.

    Unified mode renders a standard unified diff through Pygments' own
    "diff" lexer, so +/-/@@ lines get colored the same way any other
    language does here. Side-by-side mode aligns both files into two
    columns via `difflib.SequenceMatcher`, highlighting each side in its
    own language (resolved independently per file) with a background color
    per row for inserted/deleted/replaced lines.
    """
    lines_a = _read_lines(path_a)
    lines_b = _read_lines(path_b)
    console = console or Console()

    if side_by_side:
        _print_side_by_side(console, path_a, path_b, lines_a, lines_b, theme)
    else:
        _print_unified(console, path_a, path_b, lines_a, lines_b, theme)


def _print_unified(
    console: Console,
    path_a: str,
    path_b: str,
    lines_a: List[str],
    lines_b: List[str],
    theme: str,
) -> None:
    diff_lines = list(
        difflib.unified_diff(
            lines_a, lines_b, fromfile=path_a, tofile=path_b, lineterm=""
        )
    )
    if not diff_lines:
        console.print(Text("No differences", style="dim"))
        return

    text = "\n".join(diff_lines)
    console.print(Syntax(text, "diff", theme=theme, line_numbers=False, word_wrap=False))


def _print_side_by_side(
    console: Console,
    path_a: str,
    path_b: str,
    lines_a: List[str],
    lines_b: List[str],
    theme: str,
) -> None:
    lang_a = _detect_language(path_a)
    lang_b = _detect_language(path_b)

    table = Table(show_header=True, header_style="bold", box=None, padding=(0, 1))
    table.add_column(os.path.basename(path_a), overflow="fold", no_wrap=True, ratio=1)
    table.add_column(os.path.basename(path_b), overflow="fold", no_wrap=True, ratio=1)

    row_style = {
        "delete": _DELETE_STYLE,
        "insert": _INSERT_STYLE,
        "replace": _REPLACE_STYLE,
    }

    matcher = difflib.SequenceMatcher(None, lines_a, lines_b, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        a_slice = lines_a[i1:i2]
        b_slice = lines_b[j1:j2]
        style = row_style.get(tag)

        for i in range(max(len(a_slice), len(b_slice))):
            a_line = a_slice[i] if i < len(a_slice) else None
            b_line = b_slice[i] if i < len(b_slice) else None

            left = (
                _highlight_line(console, a_line, lang_a, theme)
                if a_line is not None
                else Text("")
            )
            right = (
                _highlight_line(console, b_line, lang_b, theme)
                if b_line is not None
                else Text("")
            )

            if style:
                if a_line is not None:
                    left.stylize(style)
                if b_line is not None:
                    right.stylize(style)

            table.add_row(left, right)

    console.print(table)
