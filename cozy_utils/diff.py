"""diff.py
Syntax-highlighted file printing and diffing (unified or side-by-side).
"""

from __future__ import annotations

import difflib
import os
from typing import List, Optional, Tuple

from rich.box import ROUNDED
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from .helpers import _detect_language, _highlight_line, _rich_colorize_file
from .pipeline import emit_objects, resolve_as_object

_THEME = "monokai"


def _console(console: Optional[Console], as_object: Optional[bool]) -> Console:
    """The caller's console if given; otherwise a fresh one -- forced into
    real-terminal mode when `--render` (`as_object is False`) asked for the
    rendered view explicitly, so syntax colour survives a pipe."""
    if console is not None:
        return console
    if as_object is False:
        return Console(force_terminal=True, color_system="truecolor")
    return Console()

_DELETE_STYLE = "on rgb(65,20,20)"
_INSERT_STYLE = "on rgb(20,60,25)"
_REPLACE_STYLE = "on rgb(60,55,20)"

_ROW_STYLE = {"delete": _DELETE_STYLE, "insert": _INSERT_STYLE, "replace": _REPLACE_STYLE}


def read(
    path: str,
    line_numbers: bool = True,
    first: Optional[int] = None,
    last: Optional[int] = None,
    console: Optional[Console] = None,
    as_object: Optional[bool] = None,
) -> None:
    """Print a single file with syntax highlighting.

    Language is resolved via `helpers._detect_language` (extension/filename
    -> Pygments lexer name) rather than a raw file-extension guess, so it
    covers the same filenames/extensions `search_tree` recognizes and never
    raises for one it doesn't -- unhighlighted plain text is the fallback.

    `first`/`last` (mutually exclusive) show only that many lines from the
    start/end, via `Syntax`'s own `line_range` -- so the gutter still shows
    each line's real position in the file rather than renumbering from 1,
    the same way `head`/`tail` would if this used ranges of a full file
    rather than head/tail's own line-count semantics.

    `as_object` (default `None`: auto-detect via `resolve_as_object`, so
    piping/redirecting `toolbox read` needs no flag) emits `{"line",
    "text"}` per line (respecting `first`/`last`) through the object
    pipeline instead of rendering.
    """
    if first is not None and last is not None:
        raise ValueError("first and last are mutually exclusive")

    with open(path, "r", encoding="utf-8") as f:
        code = f.read()

    all_lines = code.splitlines()
    total = len(all_lines)

    start, end = 1, total
    if first is not None:
        end = min(total, first)
    elif last is not None:
        start = max(1, total - last + 1)

    if resolve_as_object(as_object):
        emit_objects(
            [{"line": n, "text": all_lines[n - 1]} for n in range(start, end + 1)]
        )
        return

    lang = _detect_language(path) or "text"
    line_range = (start, end) if (first is not None or last is not None) else None

    syntax = Syntax(
        code, lang, line_numbers=line_numbers, theme=_THEME, line_range=line_range
    )
    _console(console, as_object).print(syntax)


def _read_lines(path: str) -> List[str]:
    with open(path, "r", encoding="utf-8") as f:
        return f.read().splitlines()


def _diff_header(path_a: str, path_b: str) -> Text:
    return Text.assemble(
        _rich_colorize_file(path_a), Text(" -> ", style="dim"), _rich_colorize_file(path_b)
    )


def _diff_stats(diff_lines: List[str]) -> Tuple[int, int]:
    additions = sum(1 for l in diff_lines if l.startswith("+") and not l.startswith("+++"))
    deletions = sum(1 for l in diff_lines if l.startswith("-") and not l.startswith("---"))
    return additions, deletions


def _stat_summary(additions: int, deletions: int) -> Text:
    return Text.assemble(
        (f"+{additions}", "bold green"), " ", (f"-{deletions}", "bold red")
    )


def _diff_opcodes(lines_a: List[str], lines_b: List[str]):
    """Walk `difflib.SequenceMatcher` opcodes and yield one
    `(tag, a_idx, b_idx, a_line, b_line)` per aligned row -- `a_idx`/`b_idx`
    (0-indexed) and `a_line`/`b_line` are `None` on whichever side has no
    line at that row (an insert/delete). Shared by `_print_side_by_side`
    (which builds highlighted `Text` cells from each row) and
    `_diff_records` (which builds plain dict records) so the row-alignment
    logic itself -- the fiddly part -- exists exactly once.
    """
    matcher = difflib.SequenceMatcher(None, lines_a, lines_b, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        for i in range(max(i2 - i1, j2 - j1)):
            a_idx, b_idx = i1 + i, j1 + i
            a_line = lines_a[a_idx] if a_idx < i2 else None
            b_line = lines_b[b_idx] if b_idx < j2 else None
            yield tag, a_idx, b_idx, a_line, b_line


def _diff_records(lines_a: List[str], lines_b: List[str]) -> List[dict]:
    """One record per aligned row from `_diff_opcodes`: `{"tag", "line_a",
    "line_b", "text"}`. A "replace" row (a line changed into a different
    line) becomes two records -- a "delete" of the old line and an
    "insert" of the new one -- rather than one row holding both, so every
    record has exactly one `text`."""
    records = []
    for tag, a_idx, b_idx, a_line, b_line in _diff_opcodes(lines_a, lines_b):
        if tag == "equal":
            records.append({"tag": "context", "line_a": a_idx + 1, "line_b": b_idx + 1, "text": a_line})
            continue
        if a_line is not None:
            records.append({"tag": "delete", "line_a": a_idx + 1, "line_b": None, "text": a_line})
        if b_line is not None:
            records.append({"tag": "insert", "line_a": None, "line_b": b_idx + 1, "text": b_line})
    return records


def diff_files(
    path_a: str,
    path_b: str,
    side_by_side: bool = False,
    theme: str = _THEME,
    console: Optional[Console] = None,
    line_numbers: bool = True,
    as_object: Optional[bool] = None,
) -> None:
    """Print a syntax-highlighted diff between two files.

    Unified mode renders a standard unified diff through Pygments' own
    "diff" lexer, boxed in a panel, so +/-/@@ lines get colored the same
    way any other language does here. Side-by-side mode aligns both files
    into two columns via `difflib.SequenceMatcher`, highlighting each side
    in its own language (resolved independently per file) with a
    background color per row for inserted/deleted/replaced lines. Both
    modes share the same colorized file header and a trailing `+N -M`
    line-count summary, matching the look of `tree`/`search`.

    `line_numbers` (on by default, matching `read()`) numbers the unified
    diff's own lines via `Syntax`; in side-by-side mode it instead toggles
    the two "#" gutter columns, since each side's `Syntax` there renders a
    single isolated line at a time and has no numbering of its own to turn
    on -- the table supplies it.

    `as_object` (default `None`: auto-detect via `resolve_as_object`, so
    piping/redirecting `toolbox diff` needs no flag) emits `_diff_records()`
    (one record per aligned row, context included) through the object
    pipeline instead of rendering either mode -- `side_by_side`/
    `line_numbers` don't apply to it.
    """
    lines_a = _read_lines(path_a)
    lines_b = _read_lines(path_b)

    if resolve_as_object(as_object):
        emit_objects(_diff_records(lines_a, lines_b))
        return

    console = _console(console, as_object)

    console.print(_diff_header(path_a, path_b))

    diff_lines = list(difflib.unified_diff(lines_a, lines_b, lineterm=""))
    if not diff_lines:
        console.print(Text("No differences", style="dim"))
        return

    if side_by_side:
        _print_side_by_side(console, path_a, path_b, lines_a, lines_b, theme, line_numbers)
    else:
        _print_unified(console, diff_lines, theme, line_numbers)

    additions, deletions = _diff_stats(diff_lines)
    console.print(_stat_summary(additions, deletions))


def _print_unified(console: Console, diff_lines: List[str], theme: str, line_numbers: bool) -> None:
    # diff_lines[:2] are the "--- "/"+++ " file markers from unified_diff();
    # skip them since `_diff_header` already shows both paths, colorized.
    text = "\n".join(diff_lines[2:])
    syntax = Syntax(
        text, "diff", theme=theme, line_numbers=line_numbers, word_wrap=False, padding=(0, 1)
    )
    console.print(Panel(syntax, box=ROUNDED, border_style="dim", expand=False))


def _print_side_by_side(
    console: Console,
    path_a: str,
    path_b: str,
    lines_a: List[str],
    lines_b: List[str],
    theme: str,
    line_numbers: bool,
) -> None:
    lang_a = _detect_language(path_a)
    lang_b = _detect_language(path_b)

    table = Table(box=ROUNDED, show_header=True, header_style="bold", padding=(0, 1), expand=True)
    if line_numbers:
        table.add_column("#", style="dim", justify="right", no_wrap=True)
    table.add_column(_rich_colorize_file(os.path.basename(path_a)), overflow="fold", no_wrap=True, ratio=1)
    if line_numbers:
        table.add_column("#", style="dim", justify="right", no_wrap=True)
    table.add_column(_rich_colorize_file(os.path.basename(path_b)), overflow="fold", no_wrap=True, ratio=1)

    for tag, a_idx, b_idx, a_line, b_line in _diff_opcodes(lines_a, lines_b):
        style = _ROW_STYLE.get(tag)

        left = _highlight_line(console, a_line, lang_a, theme) if a_line is not None else Text("")
        right = _highlight_line(console, b_line, lang_b, theme) if b_line is not None else Text("")

        if style:
            if a_line is not None:
                left.stylize(style)
            if b_line is not None:
                right.stylize(style)

        row = []
        if line_numbers:
            row.append(str(a_idx + 1) if a_line is not None else "")
        row.append(left)
        if line_numbers:
            row.append(str(b_idx + 1) if b_line is not None else "")
        row.append(right)
        table.add_row(*row)

    console.print(table)
