# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`cozy-utils` is a small, standalone GNU-coreutils-style bundle of CLI tools written in Python, exposed through a single `toolbox` argparse entry point (`cozy_utils/main.py`). It has its own git repo, independent of the parent CozyTUI project it happens to live under (`_internal/` in that project is git-ignored scratch space — this directory is not part of the `cozy_tui` package and does not import from it).

## Commands

```bash
pip install -e ".[dev]"      # editable install; pulls in rich + pytest
python -m pytest -q          # run the whole suite
python -m pytest tests/test_utils.py -q            # one file
python -m pytest tests/test_utils.py::test_name    # one test

toolbox tree [path] [--no-connectors] [--no-gitignore]
toolbox search <pattern> [path] [--no-gitignore] [--ignore-case] [--regex] [--max-per-file N]
toolbox diff <file_a> <file_b> [--side-by-side]
python -m cozy_utils <same subcommands>   # equivalent to the toolbox script
```

Packaged via `pyproject.toml` (setuptools backend); the only runtime dependency is `rich`, `pytest` is dev-only.

## Architecture

- `cozy_utils/main.py` — the `toolbox` CLI: builds the argparse subparser tree (one subcommand per tool) and dispatches to `utils.py`/`diff.py`. Add a new tool by adding a subparser here and a corresponding function in `utils.py` or `diff.py`.
- `cozy_utils/utils.py` — the public entry point for each tool's behavior (`list_tree`, `search_tree`). These are plain functions callable independent of the CLI, not just argparse handlers.
- `cozy_utils/helpers.py` — shared, tool-agnostic internals used across the package: ANSI color codes (`customize`, `_FG`/`_BG`/`_ST`), gitignore parsing/matching (`_load_gitignore`, `_is_gitignored`), exclude-list filtering (`_DEFAULT_EXCLUDES`, `_is_excluded`), directory walking (`_walk` for `tree`, `_iter_files` for `search`), binary-file detection (`_is_binary`), Pygments lexer name lookup (`_detect_language`) for Rich syntax highlighting, and `_highlight_line` (a single line of source -> a Rich `Text` via `rich.Syntax`, capturing through a headless `Console`). New tools should pull shared file-walking/filtering/coloring/highlighting logic from here rather than reimplementing it — `search_tree` and `diff.py` both build on `_highlight_line`.
- `cozy_utils/diff.py` — `read()` prints one file with syntax highlighting (language resolved via `_detect_language`, not a raw extension guess, so it never raises on an unrecognized one); `diff_files()` is the `diff` subcommand's implementation, in unified mode (a standard unified diff rendered through Pygments' `diff` lexer, boxed in a `Panel`) or `side_by_side=True` mode (two line-numbered columns in a bordered `Table`, aligned via `difflib.SequenceMatcher.get_opcodes()`, each side highlighted in its own file's language, with a background color per inserted/deleted/replaced row). Both modes share a colorized `path_a -> path_b` header (`_diff_header`, via `_rich_colorize_file`) and a trailing `+N -M` line-count summary (`_diff_stats`/`_stat_summary`) computed once from a shared `difflib.unified_diff` pass — so the counts agree between modes even though the rendering differs. The header uses `" -> "` rather than a Unicode arrow deliberately, see the legacy-Windows note below.

### `search_tree`'s dual rendering path

`search_tree` (`utils.py`) prefers `rich.Syntax` (via `helpers._highlight_line`) for per-line syntax highlighting keyed off `_detect_language()`'s extension→Pygments-lexer table, then overlays match highlighting with `Text.stylize(...)`. If `rich` isn't importable, or a file's language isn't recognized, it falls back to the plain ANSI path (`helpers._highlight_matches` + `customize`). Keep both paths working when touching this function — the fallback is what makes the tool usable without Rich installed at all.

### Gitignore handling

`_load_gitignore` only reads the `.gitignore` directly in the given root (not parent directories or nested ones) and does not honor negation (`!pattern`) lines — those are skipped. It returns separate file-pattern and dir-pattern lists (from trailing `/`), matched via `fnmatch` in `_is_gitignored`. `_DEFAULT_EXCLUDES` (venvs, `__pycache__`, `.git`, `node_modules`, `.idea`, `.mypy_cache`) is applied independently of and in addition to `.gitignore`.

## Testing notes

Tests are pure-Python, driving the public functions (`list_tree`/`search_tree`/`diff_files`/`read`/`main`) directly and reading output via pytest's `capsys` or a `rich.console.Console(record=True)` passed into `diff_files(..., console=...)`. A `strip_ansi` fixture (`tests/conftest.py`) is needed wherever an assertion checks a filename: `_colorize_file`/`_rich_colorize_file` split the name in half and paint each half a different truecolor escape, so the raw string never has the filename contiguous — strip codes first, don't just search around them.

`rich.Console(force_terminal=True, color_system="truecolor")` (used by `search_tree` and worth reusing deliberately in diff-highlighting tests) is otherwise a Windows-specific footgun: run directly against a real (non-UTF-8) legacy Windows console, Rich detects "legacy Windows" mode and writes through a win32-console code path that fails to encode box-drawing/Unicode characters under the console's active codepage. This does **not** reproduce under pytest (its stdout capture isn't a real console, so Rich never takes that branch) — if you need to manually smoke-test `search_tree`/`diff_files` from a shell, redirect through a `Console(record=True)` and `.export_text()` instead of relying on real terminal output.
