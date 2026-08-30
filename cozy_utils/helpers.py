from __future__ import annotations

import argparse
import os
import re
import fnmatch
import stat
import sys
from typing import Iterable, Iterator, List, Tuple

_FG = {
    "black": "30",
    "red": "31",
    "green": "32",
    "yellow": "33",
    "blue": "34",
    "magenta": "35",
    "cyan": "36",
    "white": "37",
    "bright_black": "90",
    "bright_red": "91",
    "bright_green": "92",
    "bright_yellow": "93",
    "bright_blue": "94",
    "bright_magenta": "95",
    "bright_cyan": "96",
    "bright_white": "97",
}
_BG = {
    "black_bg": "40",
    "red_bg": "41",
    "green_bg": "42",
    "yellow_bg": "43",
    "blue_bg": "44",
    "magenta_bg": "45",
    "cyan_bg": "46",
    "white_bg": "47",
    "bright_black_bg": "100",
    "bright_red_bg": "101",
    "bright_green_bg": "102",
    "bright_yellow_bg": "103",
    "bright_blue_bg": "104",
    "bright_magenta_bg": "105",
    "bright_cyan_bg": "106",
    "bright_white_bg": "107",
}
_ST = {"bold": "1", "dim": "2", "italic": "3", "underline": "4", "blink": "5"}

# `None` -> decide by `sys.stdout.isatty()` (the default). `True`/`False`
# -> force colour on/off regardless. `main()` sets this once per run from
# the `--render` flag, so `toolbox tree --render | less -R` still colours
# even though stdout isn't a terminal.
_color_override: "bool | None" = None


def set_color_override(value: "bool | None") -> None:
    global _color_override
    _color_override = value


def _color_enabled() -> bool:
    if _color_override is not None:
        return _color_override
    return sys.stdout.isatty()


def customize(
    fg: str | None = None,
    bg: str | None = None,
    styles: List[str] | None = None,
    text: str = " ",
    force: bool = False,
) -> str:
    """Wrap `text` in ANSI codes for the requested fg/bg/styles.

    Unknown color/style names are ignored (no KeyError).
    Colors are emitted when `force=True`, or when `_color_enabled()` (the
    `--render` override, else stdout being a TTY).
    """
    if not force and not _color_enabled():
        return text

    codes: List[str] = []

    if styles:
        for style in styles:
            key = style.lower().replace(" ", "_").replace("-", "_")
            code = _ST.get(key)
            if code:
                codes.append(code)

    if fg:
        key = fg.lower().replace(" ", "_").replace("-", "_")
        code = _FG.get(key)
        if code:
            codes.append(code)

    if bg:
        key = bg.lower().replace(" ", "_").replace("-", "_")
        if not key.endswith("_bg"):
            key += "_bg"
        code = _BG.get(key)
        if code:
            codes.append(code)

    if not codes:
        return text

    return f"\033[{';'.join(codes)}m{text}\033[0m"


_RESET = "\033[0m"

_EXT_COLORS = {
    ".py": [(75, 139, 190), (255, 212, 59)],
    ".pyi": [(75, 139, 190), (255, 212, 59)],
    ".pyc": [(75, 139, 190), (255, 212, 59)],
    ".pyd": [(75, 139, 190), (255, 212, 59)],
    ".java": [(190, 30, 45), (30, 60, 190)],
    ".html": [(255, 140, 0), (200, 90, 0)],
    ".htm": [(255, 140, 0), (200, 90, 0)],
    ".css": [(70, 130, 240), (30, 60, 150)],
    ".c": [(160, 160, 160), (90, 90, 90)],
    ".cs": [(170, 90, 220), (100, 40, 150)],
    ".cpp": [(70, 130, 240), (30, 60, 150)],
    ".cc": [(70, 130, 240), (30, 60, 150)],
    ".cxx": [(70, 130, 240), (30, 60, 150)],
    ".hpp": [(70, 130, 240), (30, 60, 150)],
}

_EXT_COLORS.update(
    {
        ".js": [(240, 219, 79), (180, 160, 30)],
        ".mjs": [(240, 219, 79), (180, 160, 30)],
        ".cjs": [(240, 219, 79), (180, 160, 30)],
        ".jsx": [(97, 218, 251), (240, 219, 79)],
        ".ts": [(49, 120, 198), (25, 70, 130)],
        ".tsx": [(97, 218, 251), (49, 120, 198)],
        ".xml": [(255, 140, 0), (200, 90, 0)],
        ".json": [(200, 200, 200), (120, 120, 120)],
        ".yaml": [(180, 60, 60), (110, 30, 30)],
        ".yml": [(180, 60, 60), (110, 30, 30)],
        ".toml": [(150, 90, 200), (90, 50, 130)],
        ".md": [(90, 160, 230), (255, 255, 255)],
        ".scss": [(200, 100, 160), (120, 50, 90)],
        ".sass": [(200, 100, 160), (120, 50, 90)],
        ".less": [(40, 60, 100), (20, 30, 60)],
        ".kt": [(160, 100, 220), (90, 60, 150)],
        ".kts": [(160, 100, 220), (90, 60, 150)],
        ".scala": [(200, 40, 40), (120, 20, 20)],
        ".rb": [(200, 40, 40), (100, 20, 20)],
        ".php": [(120, 100, 170), (70, 60, 110)],
        ".sh": [(70, 70, 70), (30, 30, 30)],
        ".bash": [(70, 70, 70), (30, 30, 30)],
        ".ps1": [(40, 60, 130), (20, 30, 80)],
        ".lua": [(40, 60, 130), (200, 200, 200)],
        ".pl": [(70, 130, 180), (30, 70, 100)],
        ".rs": [(222, 165, 132), (60, 40, 30)],
        ".go": [(0, 173, 216), (0, 100, 130)],
        ".swift": [(240, 81, 56), (150, 40, 20)],
        ".zig": [(247, 164, 29), (140, 90, 10)],
        ".h": [(160, 160, 160), (90, 90, 90)],
        ".hh": [(70, 130, 240), (30, 60, 150)],
        ".hs": [(90, 70, 160), (50, 40, 100)],
        ".ml": [(230, 130, 30), (140, 80, 10)],
        ".ex": [(110, 74, 124), (60, 40, 70)],
        ".exs": [(110, 74, 124), (60, 40, 70)],
        ".clj": [(90, 160, 90), (40, 90, 40)],
        ".erl": [(160, 30, 30), (90, 20, 20)],
        ".sql": [(240, 140, 30), (150, 80, 10)],
        ".r": [(30, 100, 165), (10, 50, 90)],
        ".dart": [(0, 180, 200), (0, 100, 120)],
        ".vue": [(65, 184, 131), (30, 100, 70)],
        ".dockerfile": [(0, 130, 200), (0, 70, 110)],
    }
)

_DEFAULT_EXCLUDES = [
    ".venv",
    "venv",
    "__pycache__",
    ".git",
    "node_modules",
    ".idea",
    ".mypy_cache",
]


def _truecolor_fg(r: int, g: int, b: int) -> str:
    return f"\033[38;2;{r};{g};{b}m"


def _half_color(
    name: str, colors: Tuple[Tuple[int, int, int], Tuple[int, int, int]]
) -> str:
    mid = len(name) // 2 or 1
    first, second = name[:mid], name[mid:]
    (r1, g1, b1), (r2, g2, b2) = colors
    return (
        f"{_truecolor_fg(r1, g1, b1)}{first}{_truecolor_fg(r2, g2, b2)}{second}{_RESET}"
    )


def _colorize_dir(name: str) -> str:
    return customize(bg="blue_bg", text=name)


def _rich_colorize_dir(name: str):
    """Rich-`Text` equivalent of `_colorize_dir`, for widgets (Columns/Table)
    that need a real renderable rather than a string with raw ANSI baked in
    -- those measure cell width off the text itself and would miscount escape
    bytes as printable characters."""
    from rich.text import Text
    from rich.style import Style

    return Text(name, style=Style(bgcolor="blue"))


def _colorize_file(name: str) -> str:
    # prefer exact filename match (e.g. Dockerfile) before extension-based match
    lname = name.lower()
    colors = _EXT_COLORS.get(lname) or _EXT_COLORS.get(
        os.path.splitext(name)[1].lower()
    )
    return _half_color(name, colors) if colors else name


def _is_excluded(name: str, exclude: Iterable[str]) -> bool:
    return any(fnmatch.fnmatch(name, pattern) for pattern in exclude)


def _load_gitignore(root: str) -> Tuple[List[str], List[str]]:
    gitignore_path = os.path.join(root, ".gitignore")
    file_patterns: List[str] = []
    dir_patterns: List[str] = []

    if not os.path.isfile(gitignore_path):
        return file_patterns, dir_patterns

    try:
        with open(gitignore_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                # ignore negations for now (lines starting with '!')
                if line.startswith("!"):
                    continue
                pattern = line.lstrip("/")
                if pattern.endswith("/"):
                    dir_patterns.append(pattern.rstrip("/"))
                else:
                    file_patterns.append(pattern)
    except (PermissionError, UnicodeDecodeError):
        pass

    return file_patterns, dir_patterns


def _is_gitignored(
    name: str, is_dir: bool, file_patterns: List[str], dir_patterns: List[str]
) -> bool:
    patterns = dir_patterns + file_patterns if is_dir else file_patterns
    return any(fnmatch.fnmatch(name, pattern) for pattern in patterns)


def _listdir_filtered(
    path: str, exclude: Iterable[str], gitignore: Tuple[List[str], List[str]]
) -> List[Tuple[str, bool]]:
    """List `path`'s immediate children as `(name, is_dir)`, sorted dirs-first
    then case-insensitively, after applying `exclude` and `.gitignore`.

    Shared by `_walk` (which recurses into each directory itself) and
    `list_dir` (which only ever needs this one level) so both tools agree on
    what "excluded" means without duplicating the filtering.
    """
    try:
        entries = sorted(
            os.listdir(path),
            key=lambda e: (not os.path.isdir(os.path.join(path, e)), e.lower()),
        )
    except (PermissionError, FileNotFoundError):
        return []

    file_patterns, dir_patterns = gitignore

    filtered: List[Tuple[str, bool]] = []
    for e in entries:
        full = os.path.join(path, e)
        is_dir = os.path.isdir(full)
        if _is_excluded(e, exclude):
            continue
        if _is_gitignored(e, is_dir, file_patterns, dir_patterns):
            continue
        filtered.append((e, is_dir))

    return filtered


def _walk_entries(
    path: str,
    exclude: Iterable[str],
    gitignore: Tuple[List[str], List[str]],
    _root: str | None = None,
    max_depth: int | None = None,
    dirs_only: bool = False,
    _depth: int = 1,
) -> Iterator[Tuple[str, str, bool, str]]:
    """Recursively yield `(rel_path, name, is_dir, full_path)` for every
    filtered entry under `path`, depth-first, a directory yielded just
    before its own children -- the record-collecting sibling of `_walk`
    (which prints instead of yielding), used by `tree --as-objects`.
    `rel_path` uses `/` regardless of platform, so the JSON Lines output is
    stable across OSes. `max_depth` caps recursion (1 = immediate children
    only); `dirs_only` drops file entries (`tree -d`).
    """
    root = _root if _root is not None else path
    for name, is_dir in _listdir_filtered(path, exclude, gitignore):
        if dirs_only and not is_dir:
            continue
        full = os.path.join(path, name)
        rel = os.path.relpath(full, root).replace(os.sep, "/")
        yield rel, name, is_dir, full
        if is_dir and (max_depth is None or _depth < max_depth):
            yield from _walk_entries(
                full, exclude, gitignore, root, max_depth, dirs_only, _depth + 1
            )


def _walk(
    path: str,
    connectors: bool,
    prefix: str,
    exclude: Iterable[str],
    gitignore: Tuple[List[str], List[str]],
    counts: dict,
    max_depth: int | None = None,
    dirs_only: bool = False,
    full_path: bool = False,
    _depth: int = 1,
    _rel: str = "",
) -> None:
    """`tree`'s printer. `max_depth` caps recursion (`-L N`), `dirs_only`
    hides files (`-d`), `full_path` labels each entry with its path from
    the walked root (`-f`)."""
    filtered = _listdir_filtered(path, exclude, gitignore)
    if dirs_only:
        filtered = [(n, d) for n, d in filtered if d]

    for i, (entry, is_dir) in enumerate(filtered):
        child_full = os.path.join(path, entry)
        child_rel = f"{_rel}/{entry}" if _rel else entry
        is_last = i == len(filtered) - 1

        connector = ("└── " if is_last else "├── ") if connectors else ""
        shown = child_rel if full_path else entry
        label = _colorize_dir(shown) if is_dir else _colorize_file(shown)
        print(f"{prefix}{connector}{label}")

        if is_dir:
            counts["dirs"] += 1
            if max_depth is None or _depth < max_depth:
                extension = ("    " if is_last else "│   ") if connectors else ""
                _walk(
                    child_full, connectors, prefix + extension, exclude, gitignore,
                    counts, max_depth, dirs_only, full_path, _depth + 1, child_rel,
                )
        else:
            counts["files"] += 1


def _iter_files(
    path: str, exclude: Iterable[str], gitignore: Tuple[List[str], List[str]]
) -> Iterator[str]:
    """Recursively yields file paths under `path`, pruning excluded/ignored dirs."""
    file_patterns, dir_patterns = gitignore
    try:
        entries = sorted(os.listdir(path))
    except (PermissionError, FileNotFoundError):
        return

    for entry in entries:
        full = os.path.join(path, entry)
        is_dir = os.path.isdir(full)

        if _is_excluded(entry, exclude):
            continue
        if _is_gitignored(entry, is_dir, file_patterns, dir_patterns):
            continue

        if is_dir:
            yield from _iter_files(full, exclude, gitignore)
        else:
            yield full


def _is_binary(filepath: str, blocksize: int = 1024) -> bool:
    """Heuristic: a null byte in the first chunk means treat it as binary."""
    try:
        with open(filepath, "rb") as f:
            chunk = f.read(blocksize)
        return b"\x00" in chunk
    except (PermissionError, FileNotFoundError):
        # treat unreadable files as binary so we skip them
        return True


def _highlight_matches(line: str, matches: List[re.Match]) -> str:
    result: List[str] = []
    last_end = 0
    for m in matches:
        result.append(line[last_end : m.start()])
        result.append(
            customize(bg="yellow_bg", fg="black", text=line[m.start() : m.end()])
        )
        last_end = m.end()
    result.append(line[last_end:])
    return "".join(result)


def _detect_language(filepath: str) -> str | None:
    """Return a Pygments lexer name for rich.Syntax, or None if unknown."""
    basename = os.path.basename(filepath).lower()
    ext = os.path.splitext(filepath)[1].lower()

    # Exact filename matches
    if basename == "dockerfile":
        return "dockerfile"
    if basename == "makefile":
        return "makefile"
    if basename in ("gemfile", "rakefile", "guardfile"):
        return "ruby"
    if basename in ("cargo.toml", "cargo.lock"):
        return "toml"

    # Extension → Pygments lexer
    return {
        ".py": "python",
        ".pyw": "python",
        ".pyi": "python",
        ".pyd": "python",
        ".pyo": "python",
        ".pyc": "python",
        ".js": "javascript",
        ".mjs": "javascript",
        ".cjs": "javascript",
        ".jsx": "jsx",
        ".ts": "typescript",
        ".tsx": "tsx",
        ".json": "json",
        ".html": "html",
        ".htm": "html",
        ".css": "css",
        ".scss": "scss",
        ".sass": "sass",
        ".less": "less",
        ".xml": "xml",
        ".yaml": "yaml",
        ".yml": "yaml",
        ".toml": "toml",
        ".md": "markdown",
        ".rst": "rst",
        ".sh": "bash",
        ".bash": "bash",
        ".zsh": "zsh",
        ".fish": "fish",
        ".ps1": "powershell",
        ".c": "c",
        ".h": "c",
        ".cpp": "cpp",
        ".hpp": "cpp",
        ".cc": "cpp",
        ".cxx": "cpp",
        ".cs": "csharp",
        ".java": "java",
        ".kt": "kotlin",
        ".kts": "kotlin",
        ".scala": "scala",
        ".rs": "rust",
        ".go": "go",
        ".swift": "swift",
        ".rb": "ruby",
        ".php": "php",
        ".lua": "lua",
        ".pl": "perl",
        ".pm": "perl",
        ".r": "r",
        ".dart": "dart",
        ".vue": "vue",
        ".sql": "sql",
        ".ex": "elixir",
        ".exs": "elixir",
        ".erl": "erlang",
        ".hrl": "erlang",
        ".clj": "clojure",
        ".cljs": "clojure",
        ".hs": "haskell",
        ".ml": "ocaml",
        ".mli": "ocaml",
        ".zig": "zig",
        ".ini": "ini",
        ".cfg": "ini",
        ".vim": "vim",
        ".vimrc": "vim",
    }.get(ext)

def _highlight_line(console, line_text: str, lang: str | None, theme: str = "monokai"):
    """Render a single line of code as a Rich `Text` via Pygments/`rich.Syntax`.

    Renders through `console.capture()` and reparses the ANSI back into a
    `Text` (rather than a raw string) so callers can layer additional styling
    (e.g. match highlighting, diff row backgrounds) on top with `.stylize()`.
    Falls back to a plain, unstyled `Text` when `lang` is unknown/None so
    callers never need a separate no-highlighting branch.
    """
    from rich.syntax import Syntax
    from rich.text import Text

    if not lang:
        return Text(line_text)

    syntax = Syntax(
        line_text, lang, theme=theme, line_numbers=False, word_wrap=False, padding=0
    )
    with console.capture() as capture:
        console.print(syntax, end="")
    return Text.from_ansi(capture.get().rstrip("\n"))


def _rich_colorize_file(name: str):
    """Return a Rich Text object with the same half-color styling as _colorize_file."""
    from rich.text import Text
    from rich.style import Style

    lname = name.lower()
    colors = _EXT_COLORS.get(lname) or _EXT_COLORS.get(os.path.splitext(name)[1].lower())
    if not colors:
        return Text(name)

    mid = len(name) // 2 or 1
    first, second = name[:mid], name[mid:]
    (r1, g1, b1), (r2, g2, b2) = colors

    text = Text()
    text.append(first, style=Style(color=f"rgb({r1},{g1},{b1})"))
    text.append(second, style=Style(color=f"rgb({r2},{g2},{b2})"))
    return text


def _ps_mode(path: str, is_dir: bool) -> str:
    """A 6-character PowerShell-`Get-ChildItem`-style Mode string: d/a/r/h/s/l
    flags for Directory/Archive/ReadOnly/Hidden/System/ReparsePoint.

    On Windows, `os.stat` exposes the real file attribute bits
    (`st_file_attributes`), so this matches what `dir` itself would print.
    Elsewhere there's no equivalent bitmask, so it's approximated from what
    POSIX does have: write permission for `r`, a leading dot for `h`, and
    `os.path.islink` for `l` -- close enough to be useful, not a faithful
    reproduction of NTFS attributes.
    """
    st = os.stat(path)
    attrs = getattr(st, "st_file_attributes", None)
    if attrs is not None:
        flags = (
            ("d", stat.FILE_ATTRIBUTE_DIRECTORY),
            ("a", stat.FILE_ATTRIBUTE_ARCHIVE),
            ("r", stat.FILE_ATTRIBUTE_READONLY),
            ("h", stat.FILE_ATTRIBUTE_HIDDEN),
            ("s", stat.FILE_ATTRIBUTE_SYSTEM),
            ("l", stat.FILE_ATTRIBUTE_REPARSE_POINT),
        )
        return "".join(letter if attrs & bit else "-" for letter, bit in flags)

    d = "d" if is_dir else "-"
    a = "-" if is_dir else "a"
    r = "-" if os.access(path, os.W_OK) else "r"
    h = "h" if os.path.basename(path).startswith(".") else "-"
    l = "l" if os.path.islink(path) else "-"
    return f"{d}{a}{r}{h}-{l}"



