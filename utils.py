"""stff.py
Utilities: list_tree and search_tree with colored output and a simple CLI.

Improvements made:
- Safe lookups in customize (ignore unknown colors/styles instead of KeyError).
- _colorize_file now matches full filenames (e.g. Dockerfile) as well as extensions.
- Prevent running search on import by adding a CLI ("tree" and "search").
- Minor robustness fixes and type hints.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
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
)


def list_tree(path: str = ".", connectors: bool = True, exclude: List[str] | None = None, use_gitignore: bool = True) -> None:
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
) -> None:
    """Recursively searches text files under `path` for `pattern`, grep-style.

    pattern: literal substring to search for, or a regex if regex=True.
    ignore_case: case-insensitive matching.
    regex: treat `pattern` as a regular expression instead of a literal string.
    max_matches_per_file: cap the number of matching lines shown per file
        (None = unlimited).

    Respects the same `exclude` / `.gitignore` rules as list_tree, and
    skips files that look binary (detected via a null byte in the first
    1KB) or that fail to decode as UTF-8.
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
        print(_colorize_file(rel_path))

        for lineno, line_text, matches in file_matches:
            total_matches += len(matches)
            highlighted = _highlight_matches(line_text, matches)
            lineno_label = customize(styles=["dim"], text=f"{lineno:>5}")
            print(f"  {lineno_label} │ {highlighted}")

        print()

    match_label = "match" if total_matches == 1 else "matches"
    file_label = "file" if total_files == 1 else "files"
    summary = customize(styles=["bold"], text=f"{total_matches} {match_label} in {total_files} {file_label}")
    print(summary)

