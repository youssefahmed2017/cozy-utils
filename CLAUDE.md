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
toolbox list [path] [--no-gitignore] [--as-objects]
python -m cozy_utils <same subcommands>   # equivalent to the toolbox script

# object pipeline (reads/writes JSON Lines; each stage also works standalone)
toolbox list --as-objects | toolbox Where size ">" 1000 | toolbox Sort-By size,name --descending | toolbox Select name,size
toolbox list --as-objects | toolbox Where size --gt 1000   # same filter, no quoting needed (incl. on PowerShell)
toolbox list --as-objects | toolbox Select-First 5
toolbox list --as-objects | toolbox Where name --like "*.py"

toolbox math "pipe(5).add(36).undo().mul(36).branch().add(46)"
toolbox math "pipe(5).add(36).undo().mul(36).branch().add(46)" | toolbox Where value --gt 200 | toolbox Select branch,value
```

Packaged via `pyproject.toml` (setuptools backend); the only runtime dependency is `rich`, `pytest` is dev-only.

## Architecture

- `cozy_utils/main.py` — the `toolbox` CLI: builds the argparse subparser tree (one subcommand per tool) and dispatches to `utils.py`/`diff.py`. Add a new tool by adding a subparser here and a corresponding function in `utils.py` or `diff.py`.
- `cozy_utils/utils.py` — the public entry point for each tool's behavior (`list_tree`, `search_tree`). These are plain functions callable independent of the CLI, not just argparse handlers.
- `cozy_utils/helpers.py` — shared, tool-agnostic internals used across the package: ANSI color codes (`customize`, `_FG`/`_BG`/`_ST`), gitignore parsing/matching (`_load_gitignore`, `_is_gitignored`), exclude-list filtering (`_DEFAULT_EXCLUDES`, `_is_excluded`), directory walking (`_walk` for `tree`, `_iter_files` for `search`), binary-file detection (`_is_binary`), Pygments lexer name lookup (`_detect_language`) for Rich syntax highlighting, and `_highlight_line` (a single line of source -> a Rich `Text` via `rich.Syntax`, capturing through a headless `Console`). New tools should pull shared file-walking/filtering/coloring/highlighting logic from here rather than reimplementing it — `search_tree` and `diff.py` both build on `_highlight_line`.
- `cozy_utils/diff.py` — `read()` prints one file with syntax highlighting (language resolved via `_detect_language`, not a raw extension guess, so it never raises on an unrecognized one); `diff_files()` is the `diff` subcommand's implementation, in unified mode (a standard unified diff rendered through Pygments' `diff` lexer, boxed in a `Panel`) or `side_by_side=True` mode (two line-numbered columns in a bordered `Table`, aligned via `difflib.SequenceMatcher.get_opcodes()`, each side highlighted in its own file's language, with a background color per inserted/deleted/replaced row). Both modes share a colorized `path_a -> path_b` header (`_diff_header`, via `_rich_colorize_file`) and a trailing `+N -M` line-count summary (`_diff_stats`/`_stat_summary`) computed once from a shared `difflib.unified_diff` pass — so the counts agree between modes even though the rendering differs. The header uses `" -> "` rather than a Unicode arrow deliberately, see the legacy-Windows note below.
- `cozy_utils/pipeline.py` — a small PowerShell-flavored object pipeline layered on top of `list`. Not itself file-walking logic, so it's a separate module from `utils.py`, but it's what `list --as-objects` renders through and what `Where`/`Sort-By`/`Select`/`Select-First`/`Select-Last` are built from. See "The object pipeline" below.
- `cozy_utils/mathpipes.py` — a `Math`/`Pipe` fluent arithmetic DSL (arithmetic/bitwise/comparison ops, unit conversion, list ops like `map`/`filter`/`reduce`), wired into the CLI as `toolbox math <expression>` (`run_expression()`), the pipeline's second record source alongside `list --as-objects`. See "`math` and the expression parser" below — the wiring is the interesting part, since the expression is an untrusted CLI argument.

### `list` and the object pipeline

`list_dir()` (`utils.py`) is the `list` subcommand — `ls` for this toolbox, non-recursive (only `_listdir_filtered()`'s one level, not `_walk`'s recursion), sharing the same exclude/gitignore filtering `tree`/`search` use. Plain mode (`_list_plain`) prints a colorized `rich.columns.Columns` grid, falling back to one name per line without Rich — the same has-Rich/plain-ANSI dual path as `search_tree`. `--as-object`/`--as-objects` (both spellings accepted; same `dest`) mode (`_list_as_object`) builds one `{"mode", "modified", "size", "name"}` dict per entry (`modified` is ISO 8601, not a locale-formatted string, specifically so `Sort-By modified` sorts correctly as plain text) and hands the list to `pipeline.emit_objects()`.

`emit_objects()` is the crux of the pipeline: it prints JSON Lines if `sys.stdout.isatty()` is false (piped/redirected), or a `rich.Table` if stdout is a real terminal — the exact same tty-auto-detection convention `helpers.customize()` already uses for color. Because each pipeline command is a separate `toolbox` process (there's no shared in-process object model the way real PowerShell has), `Where`/`Sort-By`/`Select`/`Select-First`/`Select-Last` all read JSON Lines back in via `read_objects_from_stdin()` and re-emit through the same `emit_objects()` — so a chain like `list --as-objects | Where ... | Sort-By ... | Select ...` auto-renders a table only at whichever end lands on an actual terminal, and prints a clear "expected JSON Lines" message (rather than a raw traceback) if a stage is run against non-JSONL input, e.g. forgetting the upstream `--as-objects`.

`Sort-By fields[,more_fields]` sorts by multiple fields in order (`_sort_key`, tiebreak like SQL `ORDER BY`); a missing field sorts after present ones in ascending order and before them under `--descending` (reversing flips which end nulls land on — the same split Postgres's `NULLS LAST`/`NULLS FIRST` defaults make). The sort key embeds `(value is None, value or "")` per field rather than sorting on `(value is None, value)` directly — two records both missing the same field would otherwise reach `None < None` once their equal `is_missing` flags fall through to the second tuple element, which raises `TypeError`.

`Where field <op> value` supports `< <= > >= == !=` (`pipeline._COMPARISONS`, via `operator`) plus `--like <glob>` (via `fnmatch`); `_coerce_pair()` decides whether to compare `value` (always a raw argv string) numerically or as text based on the actual field's JSON type. The bare-symbol form needs the operator **quoted** (`Where size ">" 1000`) in bash, zsh, *and* PowerShell alike — an unquoted `>`/`<` is redirection in all of them, so it never reaches argv as an argument at all; `main.py` also exposes `--gt`/`--ge`/`--lt`/`--le`/`--eq`/`--ne` as real argparse flags (translated to the canonical symbol before calling `where_filter`) that need no quoting anywhere, since they're recognized options rather than positional tokens. That distinction is also why they can't just be positional aliases like `-gt`: argparse classifies *any* positional token starting with `-` as option-like unless it matches a negative-number pattern, so `Where size -gt 1000` fails with "unrecognized arguments" even fully quoted — `-gt` has to be a registered flag, not a value `Where` receives positionally. The comparison-source group (`comparison` positional, `--like`, six operator flags) is deliberately not one argparse mutually-exclusive group (positionals don't fit cleanly into one), so `main.py` checks for more than one supplied source itself and errors out rather than silently picking one. `Select fields` projects to a comma-separated field list, with `Select *` short-circuiting to a pass-through rather than literally selecting a `"*"` key. `Select-First`/`Select-Last` slice the record list.

### `math` and the expression parser

`toolbox math "pipe(5).add(1)..."` evaluates a chain of calls against `mathpipes.Math`/`Pipe` and emits the resulting `Pipe.history` as pipeline records (`{"branch", "op", "value"}`) through the same `pipeline.emit_objects()` everything else uses — so `toolbox math ... | toolbox Where ... | toolbox Select ...` composes exactly like `list --as-objects` does.

The expression string is an **untrusted CLI argument**, so `run_expression()` never `eval`s it — `_parse_chain()` parses it structurally with `ast.parse(expr, mode="eval")`, unwraps the nested `Call`/`Attribute` nodes into a flat `[("pipe", [5]), ("add", [1]), ...]` step list, and validates every argument through `ast.literal_eval` (so `pipe(5).add(__import__('os'))` is rejected outright — `__import__(...)` isn't a literal). This is the same convention as this project's other structural-only parsers — the aquarium example's Cheat Console (`examples/aquarium/termquarium/console.py` in the parent CozyTUI repo) and cozy_tui's own DevTools live-edit snippet parser. Method names are additionally checked against an allow-list (`math_obj.ops` plus a curated `_PIPE_METHODS` set of zero/literal-arg `Pipe` methods) *before* any `getattr` — `map`/`filter`/`reduce`/`apply`/`tap`/`repeat` are deliberately excluded since they need a real function argument, which can never parse as a literal anyway, but the explicit exclusion means a rejection reads as "unknown operation" rather than a confusing arity `TypeError`. A per-step `except Exception` around the actual call (division by zero, `sqrt` of a negative, an unknown unit) prints a clean message instead of a traceback — same "boundary crossing, expected failure mode" reasoning as `pipeline.read_objects_from_stdin`.

`Pipe.branch(func=None)` had to change to make the CLI DSL's bare `.branch()` (no function argument) valid at all — it now just bumps `self.branch_id` and records a `"branch"` history entry tagged with the new id, with the chain continuing on `self` afterward; passing `func` still runs it against a `clone()` as a scoped detour that doesn't affect `self`; either way every subsequent history entry through `_record` carries whatever `branch_id` was active when it was appended, which is what lets `Select branch,value` mean something. Wiring this up surfaced two more pre-existing bugs, fixed alongside it: `OperatorNotKnownError` was a plain `Exception`, not an `AttributeError`, which broke `copy.deepcopy` (and therefore `clone()`/`branch(func=...)`) since `hasattr`/`getattr(..., default)`/deepcopy's own reconstruction all specifically catch `AttributeError` to mean "not found"; and even after that fix, `__getattr__` read `self.ops` before checking whether the probed name was a dunder, which recursed forever against a `copy.deepcopy`-constructed instance where `ops` isn't set yet (deepcopy builds via `__new__`, not `__init__`) — both `Pipe.__getattr__`/`Math.__getattr__` now raise `AttributeError` immediately for any `__dunder__` name, before touching `self.ops` at all.

### `search_tree`'s dual rendering path

`search_tree` (`utils.py`) prefers `rich.Syntax` (via `helpers._highlight_line`) for per-line syntax highlighting keyed off `_detect_language()`'s extension→Pygments-lexer table, then overlays match highlighting with `Text.stylize(...)`. If `rich` isn't importable, or a file's language isn't recognized, it falls back to the plain ANSI path (`helpers._highlight_matches` + `customize`). Keep both paths working when touching this function — the fallback is what makes the tool usable without Rich installed at all.

### Gitignore handling

`_load_gitignore` only reads the `.gitignore` directly in the given root (not parent directories or nested ones) and does not honor negation (`!pattern`) lines — those are skipped. It returns separate file-pattern and dir-pattern lists (from trailing `/`), matched via `fnmatch` in `_is_gitignored`. `_DEFAULT_EXCLUDES` (venvs, `__pycache__`, `.git`, `node_modules`, `.idea`, `.mypy_cache`) is applied independently of and in addition to `.gitignore`.

## Testing notes

Tests are pure-Python, driving the public functions (`list_tree`/`search_tree`/`list_dir`/`diff_files`/`read`/`main`) directly and reading output via pytest's `capsys` or a `rich.console.Console(record=True)` passed into `diff_files(..., console=...)`. A `strip_ansi` fixture (`tests/conftest.py`) is needed wherever an assertion checks a filename: `_colorize_file`/`_rich_colorize_file` split the name in half and paint each half a different truecolor escape, so the raw string never has the filename contiguous — strip codes first, don't just search around them. `_list_plain` forces `Console(force_terminal=True, ...)` like `search_tree` does, so its tests need `strip_ansi` too; `_list_as_object`/pipeline commands never force a terminal, so under plain pytest capture (not a tty) they always emit JSON Lines — parse each output line with `json.loads` instead.

Pipeline tests (`tests/test_pipeline.py`) feed stdin via `monkeypatch.setattr(pipeline.sys, "stdin", io.StringIO(...))` (JSON Lines in) and read `capsys`' stdout back as JSON Lines out; `emit_objects(..., force_table=True)` bypasses the tty auto-detection where a test specifically wants the table path. `tests/test_main.py::test_main_pipeline_end_to_end` chains four `main()` calls this way (each stage's captured stdout monkeypatched in as the next stage's stdin) to exercise the whole `list | Where | Sort-By | Select` flow the way a real shell pipe would, without actually shelling out.

`rich.Console(force_terminal=True, color_system="truecolor")` (used by `search_tree` and worth reusing deliberately in diff-highlighting tests) is otherwise a Windows-specific footgun: run directly against a real (non-UTF-8) legacy Windows console, Rich detects "legacy Windows" mode and writes through a win32-console code path that fails to encode box-drawing/Unicode characters under the console's active codepage. This does **not** reproduce under pytest (its stdout capture isn't a real console, so Rich never takes that branch) — if you need to manually smoke-test `search_tree`/`diff_files` from a shell, redirect through a `Console(record=True)` and `.export_text()` instead of relying on real terminal output.
