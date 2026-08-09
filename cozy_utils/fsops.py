"""fsops.py
File-management commands: remove/copy/move/make.

Read-only/inspection tools (`tree`/`search`/`diff`/`read`/`list`) let a bad
path raise a normal traceback -- that's fine for a dev tool reading files.
These are destructive/mutating instead, so `remove_paths()` treats a
missing path and a non-empty directory as expected, common cases with
their own clean handling rather than crashing; `copy_path`/`move_path`/
`make_file`/`make_dir` stay as plain as `shutil`/`os` already are, since a
permission error or an existing destination is exactly what `shutil`'s own
exception already says.
"""

from __future__ import annotations

import os
import shutil
from typing import Iterable, List, Optional, Set

from .helpers import _colorize_dir, _colorize_file


def _resolve_destination(src: str, to: str) -> str:
    """`cp`/`mv`-style destination resolution: copying/moving *into* an
    existing directory keeps the source's own basename; anything else is
    treated as the exact target path/name."""
    if os.path.isdir(to):
        return os.path.join(to, os.path.basename(os.path.normpath(src)))
    return to


def copy_path(src: str, to: str) -> None:
    """Copy a file or directory (`toolbox copy <src> --to <dest>`)."""
    dest = _resolve_destination(src, to)
    if os.path.isdir(src):
        shutil.copytree(src, dest)
    else:
        shutil.copy2(src, dest)


def move_path(src: str, to: str) -> None:
    """Move/rename a file or directory (`toolbox move <src> --to <dest>`)."""
    shutil.move(src, _resolve_destination(src, to))


def make_file(path: str) -> None:
    """Create an empty file if it doesn't already exist -- `touch` minus
    the refresh-mtime-on-an-existing-file behavior, since a `make` verb
    creating something should never touch what's already there. Creates
    any missing parent directories first."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    if not os.path.exists(path):
        open(path, "a", encoding="utf-8").close()


def make_dir(path: str) -> None:
    """Create a directory, including any missing parents. A no-op if it
    already exists."""
    os.makedirs(path, exist_ok=True)


def _describe_entries(path: str) -> List[str]:
    """A tree-style one-level listing of `path`'s immediate contents, for
    the non-empty-directory confirmation prompt. Deliberately every entry
    with no exclude/`.gitignore` filtering -- hiding an entry from this
    listing while still deleting it would be actively misleading."""
    entries = sorted(
        os.listdir(path),
        key=lambda e: (not os.path.isdir(os.path.join(path, e)), e.lower()),
    )
    lines = []
    for i, name in enumerate(entries):
        is_dir = os.path.isdir(os.path.join(path, name))
        connector = "└── " if i == len(entries) - 1 else "├── "
        label = _colorize_dir(name + os.sep) if is_dir else _colorize_file(name)
        lines.append(f"{connector}{label}")
    return lines


def _force_remove(path: str, without: Set[str]) -> None:
    """Recursively remove `path`'s contents, preserving any top-level name
    in `without`. `path` itself is left in place (containing only the
    preserved entries) -- `remove --force --without X` means "delete
    everything except X", not "delete this directory except for X, which
    somehow survives without a directory to live in"."""
    if not without:
        shutil.rmtree(path)
        return

    for name in os.listdir(path):
        if name in without:
            continue
        full = os.path.join(path, name)
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full)
        else:
            os.remove(full)


def remove_paths(
    paths: Iterable[str],
    force: bool = False,
    without: Optional[Iterable[str]] = None,
    prompt=input,
) -> bool:
    """Remove each of `paths` (`toolbox remove <path>...`).

    A plain file is removed outright, `--force` or not. An *empty*
    directory is removed outright too. A *non-empty* directory without
    `--force` asks first: it shows the directory's own contents and a
    [D]on't-ask-again/[Y]es/[N]o choice, since silently recursing into an
    unexpectedly non-empty directory is the one surprising case here.
    [D] only suppresses further prompts *for the rest of this call*
    (tracked in a local flag, never written anywhere) -- a persistent
    "always force" setting would make some *future*, unrelated `remove`
    invocation silently skip confirmation too, which is worse than asking
    once more than strictly necessary.

    `--force` skips all of that and always removes non-empty directories
    recursively; combined with `without`, it preserves the named top-level
    entries inside the directory instead of deleting everything. `without`
    without `force` raises `ValueError` -- it has no meaning without it,
    and silently ignoring it would hide the mistake instead.

    `prompt` is the confirmation input function (swappable for tests). If
    it raises `EOFError` (no interactive input available, e.g. running
    under a script with stdin closed), that directory is skipped rather
    than guessed at either way.

    Returns whether every path was removed without error -- a user
    declining removal via [N] is not an error.
    """
    without_set = set(without or ())
    if without_set and not force:
        raise ValueError("`without` requires `force`")

    dont_ask_again = False
    ok = True

    for path in paths:
        if not os.path.exists(path):
            print(f"remove: no such file or directory: {path}")
            ok = False
            continue

        if not os.path.isdir(path):
            os.remove(path)
            continue

        if force:
            _force_remove(path, without_set)
            continue

        if not os.listdir(path):
            os.rmdir(path)
            continue

        if dont_ask_again:
            shutil.rmtree(path)
            continue

        print("Directory is not empty:\n")
        print(f"{path}{os.sep}")
        for line in _describe_entries(path):
            print(line)
        print()
        print("[D] Remove and don't ask again")
        print("[Y] Remove")
        print("[N] Don't remove")
        print()

        choice = None
        while choice not in ("d", "y", "n"):
            try:
                choice = prompt("Choice: ").strip().lower()
            except EOFError:
                print(f"No input available -- skipping: {path}")
                choice = "n"

        if choice == "n":
            print(f"Skipped: {path}")
            continue

        shutil.rmtree(path)
        if choice == "d":
            dont_ask_again = True

    return ok
