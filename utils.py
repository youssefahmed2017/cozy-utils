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
from typing import List, Tuple

from helpers import (
    _DEFAULT_EXCLUDES,
    _load_gitignore,
    _colorize_dir,
    _walk,
    _is_binary,
    customize,
    _iter_files,
    _colorize_file,
    _highlight_matches,
    _detect_language,
    _rich_colorize_file,
)


def list_tree(
    path: str = ".",
    connectors: bool = True,
    exclude: List[str] | None = None,
    use_gitignore: bool = True,
) -> None:
    """Prints a directory tree like PowerShell's `tree /F`.

    The function respects `exclude` and .gitignore (when use_gitignore is True).
    """
    if exclude is None:
        exclude = _DEFAULT_EXCLUDES

    gitignore = _load_gitignore(path) if use_gitignore else ([], [])

    root_name = os.path.basename(os.path.abspath(path)) or path
    print(_colorize_dir(root_name))

    counts = {"dirs": 0, "files": 0}
    _walk(path, connectors, "", exclude, gitignore, counts)

    dir_label = "directory" if counts["dirs"] == 1 else "directories"
    file_label = "file" if counts["files"] == 1 else "files"
    print(f"\n{counts['dirs']} {dir_label}, {counts['files']} {file_label}")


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
) -> None:
    """Recursively searches text files under `path` for `pattern`, grep-style.

    Matching lines are rendered with Rich syntax highlighting (rich.Syntax)
    when the file type is recognized.  Falls back to the original plain
    highlighter if Rich is not installed.
    """
    if exclude is None:
        exclude = _DEFAULT_EXCLUDES

    gitignore = _load_gitignore(path) if use_gitignore else ([], [])

    flags = re.IGNORECASE if ignore_case else 0
    try:
        compiled = re.compile(pattern if regex else re.escape(pattern), flags)
    except re.error as e:
        print(f"Invalid regex: {e}")
        return

    # ── Rich setup ──────────────────────────────────────────────
    try:
        from rich.console import Console
        from rich.syntax import Syntax
        from rich.text import Text

        console = Console(force_terminal=True, color_system="truecolor")
        has_rich = True
    except ImportError:
        has_rich = False
        console = None

    total_matches = 0
    total_files = 0

    for filepath in _iter_files(path, exclude, gitignore):
        if _is_binary(filepath):
            continue

        try:
            with open(filepath, "r", encoding="utf-8") as f:
                lines = f.readlines()
        except (UnicodeDecodeError, PermissionError):
            continue

        file_matches: List[Tuple[int, str, List[re.Match]]] = []
        for lineno, line in enumerate(lines, start=1):
            line_text = line.rstrip("\n")
            matches = list(compiled.finditer(line_text))
            if matches:
                file_matches.append((lineno, line_text, matches))
                if max_matches_per_file and len(file_matches) >= max_matches_per_file:
                    break

        if not file_matches:
            continue

        total_files += 1
        rel_path = os.path.relpath(filepath, path)

        # File header
        if has_rich:
            console.print(_rich_colorize_file(rel_path))
        else:
            print(_colorize_file(rel_path))

        lang = _detect_language(filepath) if syntax_highlight and has_rich else None

        for lineno, line_text, matches in file_matches:
            total_matches += len(matches)

            if lang:
                # ── Rich + rich.Syntax path ─────────────────────────
                syntax = Syntax(
                    line_text,
                    lang,
                    theme=theme,
                    line_numbers=False,
                    word_wrap=False,
                    padding=0,
                )
                with console.capture() as capture:
                    console.print(syntax, end="")
                ansi_str = capture.get().rstrip("\n")

                text = Text.from_ansi(ansi_str)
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

        if has_rich:
            console.print()
        else:
            print()

    # Summary
    match_label = "match" if total_matches == 1 else "matches"
    file_label = "file" if total_files == 1 else "files"
    summary_text = f"{total_matches} {match_label} in {total_files} {file_label}"

    if has_rich:
        console.print(Text(summary_text, style="bold"))
    else:
        print(customize(styles=["bold"], text=summary_text))


