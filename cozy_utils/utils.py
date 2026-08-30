"""stff.py
Utilities: list_tree and search_tree with colored output and a simple CLI.

Improvements made:
- Safe lookups in customize (ignore unknown colors/styles instead of KeyError).
- _colorize_file now matches full filenames (e.g. Dockerfile) as well as extensions.
- Prevent running search on import by adding a CLI ("tree" and "search").
- Minor robustness fixes and type hints.
"""

from __future__ import annotations

import os
import re
from datetime import datetime
from typing import List, Optional, Tuple

from .helpers import (
    _DEFAULT_EXCLUDES,
    _color_enabled,
    _load_gitignore,
    _colorize_dir,
    _walk,
    _is_binary,
    customize,
    _iter_files,
    _colorize_file,
    _highlight_line,
    _highlight_matches,
    _detect_language,
    _listdir_filtered,
    _ps_mode,
    _rich_colorize_dir,
    _rich_colorize_file,
    _walk_entries,
)
from .pipeline import emit_objects, emit_records, resolve_as_object


def list_tree(
    path: str = ".",
    connectors: bool = True,
    exclude: List[str] | None = None,
    use_gitignore: bool = True,
    as_object: Optional[bool] = None,
    level: Optional[int] = None,
    dirs_only: bool = False,
    full_path: bool = False,
) -> None:
    """Prints a directory tree like PowerShell's `tree /F`.

    The function respects `exclude` and .gitignore (when use_gitignore is True).
    `level` caps depth (`tree -L N`, 1 = immediate children), `dirs_only`
    hides files (`-d`), `full_path` labels entries with their path from the
    root (`-f`). `as_object` (default `None`: auto-detect off
    `resolve_as_object`) emits one record per entry instead of printing;
    `level`/`dirs_only` still apply there, `full_path` is moot (records
    carry `path` already).
    """
    if exclude is None:
        exclude = _DEFAULT_EXCLUDES

    gitignore = _load_gitignore(path) if use_gitignore else ([], [])

    if resolve_as_object(as_object):
        _tree_as_object(path, exclude, gitignore, level, dirs_only)
        return

    root_name = os.path.basename(os.path.abspath(path)) or path
    print(_colorize_dir(root_name))

    counts = {"dirs": 0, "files": 0}
    _walk(
        path, connectors, "", exclude, gitignore, counts,
        max_depth=level, dirs_only=dirs_only, full_path=full_path,
    )

    dir_label = "directory" if counts["dirs"] == 1 else "directories"
    file_label = "file" if counts["files"] == 1 else "files"
    print(f"\n{customize(text=str(counts['dirs']), styles=['bold'])} {dir_label}, {customize(text=str(counts['files']), styles=['bold'])} {file_label}")


def _tree_as_object(
    path: str,
    exclude: List[str],
    gitignore: Tuple[List[str], List[str]],
    level: Optional[int] = None,
    dirs_only: bool = False,
) -> None:
    """Build one record per entry across the whole tree and hand off to
    `pipeline.emit_objects`. Shares `list_dir`'s `{"mode", "modified",
    "size", "name"}` shape, plus `path` (the entry's `/`-separated path
    relative to the walked root) since `name` alone isn't unique once
    multiple directories are involved."""
    records = []
    for rel, name, is_dir, full in _walk_entries(
        path, exclude, gitignore, max_depth=level, dirs_only=dirs_only
    ):
        try:
            st = os.stat(full)
        except OSError:
            continue
        records.append(
            {
                "mode": _ps_mode(full, is_dir),
                "modified": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                "size": None if is_dir else st.st_size,
                "name": name,
                "path": rel,
            }
        )

    emit_objects(records)


def _sort_entries(
    entries: List[Tuple[str, bool]], path: str, sort_by: Optional[str], reverse: bool
) -> List[Tuple[str, bool]]:
    """Re-order `_listdir_filtered`'s `(name, is_dir)` list. `sort_by` is
    `None` (keep dirs-first-then-name), `"time"` (mtime, newest first, like
    `ls -t`) or `"size"` (largest first, `ls -S`); `reverse` flips the
    result last (`ls -r`)."""
    if sort_by == "time":
        entries = sorted(entries, key=lambda e: _entry_stat(path, e[0], "mtime"), reverse=True)
    elif sort_by == "size":
        entries = sorted(entries, key=lambda e: _entry_stat(path, e[0], "size"), reverse=True)
    if reverse:
        entries = list(reversed(entries))
    return entries


def _entry_stat(path: str, name: str, field: str) -> float:
    try:
        st = os.stat(os.path.join(path, name))
        return st.st_mtime if field == "mtime" else st.st_size
    except OSError:
        return 0.0


def list_dir(
    path: str = ".",
    exclude: List[str] | None = None,
    use_gitignore: bool = True,
    as_object: Optional[bool] = None,
    long: bool = False,
    sort_by: Optional[str] = None,
    reverse: bool = False,
) -> None:
    """Lists `path`'s immediate contents -- the `ls`/`dir` of this toolbox.

    Three views: the plain colorized name grid (default terminal), the
    `{"mode", "modified", "size", "name"}` record table (`long`/`-l`, or a
    real terminal with `as_object`), and JSON Lines (piped, or `as_object`
    explicitly). `sort_by` (`"time"`/`"size"`) and `reverse` are `ls -t /
    -S / -r`.
    """
    if exclude is None:
        exclude = _DEFAULT_EXCLUDES

    gitignore = _load_gitignore(path) if use_gitignore else ([], [])
    entries = _sort_entries(
        _listdir_filtered(path, exclude, gitignore), path, sort_by, reverse
    )

    if long and as_object is not True:
        _list_as_object(path, entries, as_object=False)  # ls -l: the table, even piped
    elif resolve_as_object(as_object):
        _list_as_object(path, entries, as_object)
    else:
        _list_plain(path, entries)


def _list_plain(path: str, entries: List[Tuple[str, bool]]) -> None:
    try:
        from rich.console import Console
        from rich.columns import Columns

        console = Console(force_terminal=True, color_system="truecolor")
        renderables = [
            _rich_colorize_dir(name) if is_dir else _rich_colorize_file(name)
            for name, is_dir in entries
        ]
        console.print(Columns(renderables, padding=(0, 2)))
    except ImportError:
        for name, is_dir in entries:
            print(_colorize_dir(name) if is_dir else _colorize_file(name))


def _list_as_object(
    path: str, entries: List[Tuple[str, bool]], as_object: Optional[bool] = None
) -> None:
    """Build one record per entry and hand off to `pipeline.emit_records`
    (`as_object=False` from `-l` forces the table even when piped).

    `modified` is ISO 8601, not the locale-formatted timestamp a real
    PowerShell `dir` shows, because `Sort-By modified` needs it to sort
    correctly as a plain string -- the table view is still readable with it.
    """
    records = []
    for name, is_dir in entries:
        full = os.path.join(path, name)
        try:
            st = os.stat(full)
        except OSError:
            continue
        records.append(
            {
                "mode": _ps_mode(full, is_dir),
                "modified": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
                "size": None if is_dir else st.st_size,
                "name": name,
            }
        )

    emit_records(records, as_object)


def _iter_search_matches(
    compiled: re.Pattern,
    path: str,
    exclude: List[str],
    gitignore,
    max_matches_per_file: int | None,
    invert: bool = False,
):
    """Shared match-collection core for `search_tree`'s rendering *and*
    `--as-objects` output: yields `(rel_path, lineno, line_text, matches)`
    per matching line. Takes an already-`re.compile`d pattern rather than
    compiling it itself -- regex-compile-error handling stays in
    `search_tree`, which needs to return immediately (printing nothing
    else, not even a zero-match summary) on a bad pattern; a generator
    can't communicate "stop, and don't treat this like a normal empty
    result" to its caller, only "yield nothing".

    `path` may be a single file as well as a directory -- exclude/gitignore
    filtering only makes sense for a directory walk (`_iter_files`), so a
    file target searches that exact file regardless of them, the same way
    naming it directly to `grep` would.
    """
    single_file = os.path.isfile(path)
    filepaths = [path] if single_file else _iter_files(path, exclude, gitignore)

    for filepath in filepaths:
        if _is_binary(filepath):
            continue

        try:
            with open(filepath, "r", encoding="utf-8") as f:
                lines = f.readlines()
        except (UnicodeDecodeError, PermissionError):
            continue

        rel_path = os.path.basename(filepath) if single_file else os.path.relpath(filepath, path)
        count = 0
        for lineno, line in enumerate(lines, start=1):
            line_text = line.rstrip("\n")
            matches = list(compiled.finditer(line_text))
            hit = (not matches) if invert else bool(matches)
            if hit:
                yield rel_path, lineno, line_text, ([] if invert else matches)
                count += 1
                if max_matches_per_file and count >= max_matches_per_file:
                    break


def search_tree(
    pattern: str,
    path: str = ".",
    exclude: List[str] | None = None,
    use_gitignore: bool = True,
    ignore_case: bool = False,
    regex: bool = False,
    max_matches_per_file: int | None = None,
    syntax_highlight: bool = True,
    theme: str = "monokai",
    as_object: Optional[bool] = None,
    word: bool = False,
    invert: bool = False,
    files_only: bool = False,
    count: bool = False,
    context: int = 0,
) -> None:
    """Recursively searches text files under `path` for `pattern`, grep-style.

    Matching lines are rendered with Rich syntax highlighting; falls back to
    the plain highlighter without Rich. `as_object` (default `None`:
    auto-detect) emits one record per *match*: `{"path", "line", "column",
    "match", "text"}`.

    GNU-style modifiers: `word` (`-w`, whole-word), `invert` (`-v`,
    non-matching lines -> `{"path", "line", "text"}`), `files_only` (`-l`,
    print just the matching filenames -- plain names for `xargs`, not
    records), `count` (`-c`, `{"path", "count"}` per file), `context` (`-C
    N`, N lines around each match; render-only).
    """
    if exclude is None:
        exclude = _DEFAULT_EXCLUDES

    gitignore = _load_gitignore(path) if use_gitignore else ([], [])

    raw = pattern if regex else re.escape(pattern)
    if word:
        raw = r"\b(?:" + raw + r")\b"
    flags = re.IGNORECASE if ignore_case else 0
    try:
        compiled = re.compile(raw, flags)
    except re.error as e:
        print(f"Invalid regex: {e}")
        return

    matches_iter = _iter_search_matches(
        compiled, path, exclude, gitignore, max_matches_per_file, invert
    )

    if files_only:
        seen: List[str] = []
        for rel_path, *_ in matches_iter:
            if rel_path not in seen:
                seen.append(rel_path)
        colorize = _color_enabled()  # plain names when piped, so `-l | xargs` works
        for rel_path in seen:
            print(_colorize_file(rel_path) if colorize else rel_path)
        return

    if count:
        tally: dict = {}
        order: List[str] = []
        for rel_path, *_ in matches_iter:
            if rel_path not in tally:
                tally[rel_path] = 0
                order.append(rel_path)
            tally[rel_path] += 1
        emit_objects([{"path": p, "count": tally[p]} for p in order])
        return

    if resolve_as_object(as_object):
        records = []
        for rel_path, lineno, line_text, matches in matches_iter:
            if invert:
                records.append({"path": rel_path, "line": lineno, "text": line_text})
                continue
            for m in matches:
                records.append(
                    {
                        "path": rel_path,
                        "line": lineno,
                        "column": m.start(),
                        "match": m.group(0),
                        "text": line_text,
                    }
                )
        emit_objects(records)
        return

    # ── Rich setup ──────────────────────────────────────────────
    try:
        from rich.console import Console
        from rich.text import Text

        console = Console(force_terminal=True, color_system="truecolor")
        has_rich = True
    except ImportError:
        has_rich = False
        console = None

    total_matches = 0
    total_files = 0
    current_path = None
    file_lines: List[str] = []
    printed_through = 0  # last file-line number already emitted (context dedup)

    def _emit_context(lo: int, hi: int) -> None:
        """Emit `file_lines[lo:hi]` (1-indexed inclusive) dimmed, skipping
        lines already printed and inserting a `--` before a gap."""
        nonlocal printed_through
        lo = max(lo, 1)
        hi = min(hi, len(file_lines))
        if lo <= printed_through:
            lo = printed_through + 1
        if lo > hi:
            return
        if printed_through and lo > printed_through + 1:
            console.print(Text("--", style="dim")) if has_rich else print("--")
        for n in range(lo, hi + 1):
            body = file_lines[n - 1]
            if has_rich:
                console.print(
                    Text.assemble((f"  {n:>5}", "dim"), (" ┊ ", "dim"), (body, "dim"))
                )
            else:
                print(f"  {customize(styles=['dim'], text=f'{n:>5}')} ┊ {body}")
        printed_through = hi

    for rel_path, lineno, line_text, matches in matches_iter:
        if rel_path != current_path:
            if current_path is not None:
                console.print() if has_rich else print()
            current_path = rel_path
            total_files += 1
            filepath = path if os.path.isfile(path) else os.path.join(path, rel_path)
            lang = _detect_language(filepath) if syntax_highlight and has_rich else None
            printed_through = 0
            if context:
                try:
                    file_lines = open(filepath, "r", encoding="utf-8").read().splitlines()
                except OSError:
                    file_lines = []

            if has_rich:
                console.print(_rich_colorize_file(rel_path))
            else:
                print(_colorize_file(rel_path))

        total_matches += len(matches)

        if context:
            _emit_context(lineno - context, lineno - 1)
            printed_through = max(printed_through, lineno)  # the match line, printed next

        if lang:
            # ── Rich + rich.Syntax path ─────────────────────────
            text = _highlight_line(console, line_text, lang, theme)
            for m in matches:
                text.stylize("bold on bright_yellow", m.start(), m.end())

            prefix = Text.assemble(
                ("  ", ""),
                (f"{lineno:>5}", "dim"),
                (" │ ", "dim"),
            )
            console.print(prefix + text)

        else:
            # ── Original fallback path ──────────────────────────
            highlighted = _highlight_matches(line_text, matches)
            lineno_label = customize(styles=["dim"], text=f"{lineno:>5}")
            print(f"  {lineno_label} │ {highlighted}")

        if context:
            _emit_context(lineno + 1, lineno + context)

    if current_path is not None:
        console.print() if has_rich else print()

    # Summary
    match_label = "match" if total_matches == 1 else "matches"
    file_label = "file" if total_files == 1 else "files"
    summary_text = f"{total_matches} {match_label} in {total_files} {file_label}"

    if has_rich:
        console.print(Text(summary_text, style="bold"))
    else:
        print(customize(styles=["bold"], text=summary_text))


