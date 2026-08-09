"""pipeline.py
A tiny PowerShell-flavored object pipeline.

Every pipe-aware command in this toolbox (`tree`, `search`, `diff`, `read`,
`list`, `math`, and every verb below) takes an `as_object: Optional[bool]`
that defaults to `None` -- "auto-detect" -- rather than `False` -- "never".
`resolve_as_object()` is the one place that auto-detection rule lives:
`None` picks object output whenever stdout isn't a real terminal (piped
into another command, redirected to a file), same as `emit_objects()`
already decides JSON-Lines-vs-table on its own. `--as-object`/
`--as-objects` on the CLI still forces object mode explicitly when passed
(handy in scripts/tests where stdout being a pipe isn't guaranteed) but is
no longer required for the common case, so

    toolbox tree | toolbox Where size --gt 1000 | toolbox Sort-By size,name | toolbox Select name,size
    toolbox search "###" README.md                       # highlighted matches on a terminal
    toolbox search "###" README.md | toolbox Select path,line,text   # records once piped

both just work without naming the mode. `Where`/`Sort-By`/`Select`/
`Select-First`/`Select-Last`/`Measure` read that same JSON Lines format
from stdin, transform it, and re-emit it the same way -- so a whole
pipeline works as a chain of separate processes (there's no shared
in-process object model like real PowerShell has), while each command
still works standalone and prints something readable.
"""

from __future__ import annotations

import fnmatch
import json
import operator
import sys
from typing import Any, Dict, List, Optional

from .helpers import _colorize_dir, _colorize_file, _rich_colorize_dir, _rich_colorize_file

_COMPARISONS = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
}


def resolve_as_object(explicit: Optional[bool]) -> bool:
    """`explicit` wins if given (the `--as-object`/`--as-objects` CLI flag,
    or a caller passing `True`/`False` directly); otherwise auto-detect
    from whether stdout is a real terminal -- the same tty-detection
    `helpers.customize()` already uses to decide whether to emit color,
    now the shared rule every pipe-aware command's `as_object=None`
    default resolves through."""
    if explicit is not None:
        return explicit
    return not sys.stdout.isatty()


def emit_objects(
    records: List[Dict[str, Any]],
    force_table: Optional[bool] = None,
    console=None,
) -> None:
    """Print `records` as JSON Lines if stdout is piped/redirected, or as a
    human-readable table if it's a real terminal (`resolve_as_object`,
    inverted -- a table is wanted exactly when object output is not).
    `force_table`/`console` bypass the tty auto-detection (for tests, or a
    caller that wants one behavior regardless of where stdout points).
    """
    explicit_as_object = None if force_table is None else not force_table
    if resolve_as_object(explicit_as_object):
        for record in records:
            print(json.dumps(record))
    else:
        _print_table(records, console=console)


def _print_table(records: List[Dict[str, Any]], console=None) -> None:
    if not records:
        return

    columns = list(records[0].keys())
    has_mode = "mode" in columns

    def _colored_name(record: Dict[str, Any], rich: bool):
        name = record.get("name")
        if not has_mode:
            return name
        is_dir = str(record.get("mode", "")).startswith("d")
        if rich:
            return _rich_colorize_dir(name) if is_dir else _rich_colorize_file(name)
        return _colorize_dir(name) if is_dir else _colorize_file(name)

    try:
        from rich.console import Console
        from rich.table import Table
        from rich.box import ROUNDED

        table = Table(box=ROUNDED, header_style="bold", padding=(0, 1))
        for col in columns:
            table.add_column(
                col.replace("_", " ").title(), justify="right" if col == "size" else "left"
            )

        for record in records:
            row = []
            for col in columns:
                if col == "name":
                    row.append(_colored_name(record, rich=True))
                else:
                    value = record.get(col)
                    row.append("" if value is None else str(value))
            table.add_row(*row)

        Console().print(table)
    except ImportError:
        widths = {
            col: max(len(col), *(len(str(r.get(col, ""))) for r in records)) for col in columns
        }
        print("  ".join(col.title().ljust(widths[col]) for col in columns))
        print("  ".join("-" * widths[col] for col in columns))
        for record in records:
            cells = []
            for col in columns:
                text = _colored_name(record, rich=False) if col == "name" else record.get(col)
                text = "" if text is None else str(text)
                cells.append(text.ljust(widths[col]))
            print("  ".join(cells))


def read_objects_from_stdin() -> Optional[List[Dict[str, Any]]]:
    """Parse JSON Lines from stdin, returning `None` (after printing why) on
    malformed input rather than raising -- the pipeline crosses a process
    boundary here, so a stage run without an upstream `--as-objects` is a
    real, expected failure mode, not a "can't happen"."""
    records: List[Dict[str, Any]] = []
    for lineno, line in enumerate(sys.stdin, start=1):
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            print(
                f"Invalid input on line {lineno}: expected JSON Lines "
                "(pipe from `toolbox list --as-objects` or another pipeline command)"
            )
            return None
    return records


def _sort_key(record: Dict[str, Any], fields: List[str]):
    # `(is_missing, value)` per field, with a same-typed placeholder instead
    # of a bare `None` -- two records both missing a field would otherwise
    # reach `None < None` once their (equal) `is_missing` flags compare
    # equal, which raises TypeError rather than treating them as a tie.
    key = []
    for f in fields:
        value = record.get(f)
        key.append((value is None, value if value is not None else ""))
    return tuple(key)


def sort_by(fields: List[str], descending: bool = False) -> None:
    """Sort by `fields` in order -- later fields break ties among earlier
    ones, like a SQL `ORDER BY a, b`. A record missing a field sorts after
    ones that have it in ascending order; `--descending` reverses the whole
    ordering, so missing values land first instead (same convention as
    Postgres's default `NULLS LAST`/`NULLS FIRST` split)."""
    records = read_objects_from_stdin()
    if records is None:
        return
    records.sort(key=lambda r: _sort_key(r, fields), reverse=descending)
    emit_objects(records)


def select_fields(fields: List[str]) -> None:
    """Project each record to `fields`. `["*"]` is a pass-through -- it
    re-emits records unchanged rather than a literal `{"*": None}` field."""
    records = read_objects_from_stdin()
    if records is None:
        return
    if fields == ["*"]:
        emit_objects(records)
        return
    emit_objects([{field: r.get(field) for field in fields} for r in records])


def select_last(count: int) -> None:
    records = read_objects_from_stdin()
    if records is None:
        return
    emit_objects(records[-count:] if count > 0 else [])


def select_first(count: int) -> None:
    records = read_objects_from_stdin()
    if records is None:
        return
    emit_objects(records[:count])


def measure(field: str) -> None:
    """Aggregate a numeric `field` across piped records into one summary
    record -- `count`/`sum`/`average`/`min`/`max`, PowerShell's
    `Measure-Object` -- the pipeline's one aggregating verb, everything
    else here filters/reorders/reshapes without collapsing records
    together. Non-numeric and missing values (e.g. `size` on a directory
    record, which is `None`) are dropped before aggregating rather than
    raising -- explicit booleans are excluded too (`bool` is a subclass of
    `int` in Python, but a mix of `True`/`False` isn't a "number" a caller
    asking to measure `size` would expect to see averaged in).
    """
    records = read_objects_from_stdin()
    if records is None:
        return

    values = [
        r.get(field)
        for r in records
        if isinstance(r.get(field), (int, float)) and not isinstance(r.get(field), bool)
    ]

    if not values:
        emit_objects(
            [{"field": field, "count": 0, "sum": None, "average": None, "min": None, "max": None}]
        )
        return

    total = sum(values)
    emit_objects(
        [
            {
                "field": field,
                "count": len(values),
                "sum": total,
                "average": total / len(values),
                "min": min(values),
                "max": max(values),
            }
        ]
    )


def _coerce_pair(actual: Any, target_text: str):
    """Coerce `target_text` (always a raw argv string) to compare sensibly
    against `actual` (a JSON-decoded value: str/int/float/bool/None).

    A numeric `actual` compares numerically if `target_text` parses as a
    number; a string `actual` is compared as a number if *both* sides parse
    that way (so `size > 1000` compares numbers but `name == "10"` still
    compares text); anything else compares as plain strings.
    """
    if isinstance(actual, bool):
        return actual, target_text.strip().lower() in ("true", "1")
    if isinstance(actual, (int, float)):
        try:
            return actual, type(actual)(target_text)
        except ValueError:
            return actual, target_text
    try:
        return float(actual), float(target_text)
    except (TypeError, ValueError):
        return actual, target_text


def where_filter(
    field: str,
    op: Optional[str] = None,
    value: Optional[str] = None,
    like: Optional[str] = None,
) -> None:
    """Filter piped records by a comparison (`op` one of `_COMPARISONS`) or
    a glob `like` pattern -- exactly one of the two must be given."""
    records = read_objects_from_stdin()
    if records is None:
        return

    if like is not None:
        filtered = [r for r in records if fnmatch.fnmatch(str(r.get(field, "")), like)]
    else:
        compare = _COMPARISONS[op]
        filtered = []
        for r in records:
            actual = r.get(field)
            if actual is None:
                continue
            a, b = _coerce_pair(actual, value)
            try:
                if compare(a, b):
                    filtered.append(r)
            except TypeError:
                continue

    emit_objects(filtered)
