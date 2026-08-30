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

import csv
import fnmatch
import io
import json
import operator
import re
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


def emit_records(records: List[Dict[str, Any]], as_object: Optional[bool] = None) -> None:
    """`emit_objects` with the same `Optional[bool]` override the pipe-aware
    *source* commands take: `None` auto-detects (table on a terminal, JSON
    Lines when piped), `True`/`False` force one regardless. For commands
    whose human-facing output simply *is* the record table -- `hash`,
    `count`, `disk`, `env` -- rather than a bespoke renderer like `tree`'s.
    `--render` (`as_object=False`) also forces a real-terminal console so
    the table keeps its colour through a pipe (`toolbox disk --render | less -R`).
    """
    if as_object is False:
        from rich.console import Console

        emit_objects(
            records,
            force_table=True,
            console=Console(force_terminal=True, color_system="truecolor"),
        )
        return
    emit_objects(records, force_table=None if as_object is None else not as_object)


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


# Byte-count columns are shown as "12.4 MB" in the *table* view (like `ls
# -lh` / `du -h`). JSON Lines keeps the raw integer, so `Where`/`Sort-By`/
# `Measure` still work -- the humanising is display-only.
_HUMAN_COLS = {"size", "used", "available", "free", "bytes"}
_NUMERIC_COLS = _HUMAN_COLS | {"count", "files", "lines", "words", "chars", "use_pct"}


def _human_size(n: float) -> str:
    """1024-based, `du -h`-style short units (KB/MB/GB, no 'i')."""
    v = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if abs(v) < 1024 or unit == "PB":
            return f"{int(v)} B" if unit == "B" else f"{v:.1f} {unit}"
        v /= 1024
    return f"{v:.1f} PB"


def _cell(col: str, value: Any) -> str:
    if value is None:
        return ""
    is_number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if is_number and col in _HUMAN_COLS:
        return _human_size(value)
    if is_number and col == "use_pct":
        return f"{value}%"
    return str(value)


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
                col.replace("_", " ").title(),
                justify="right" if col in _NUMERIC_COLS else "left",
            )

        for record in records:
            row = []
            for col in columns:
                if col == "name":
                    row.append(_colored_name(record, rich=True))
                else:
                    row.append(_cell(col, record.get(col)))
            table.add_row(*row)

        (console or Console()).print(table)
    except ImportError:
        widths = {
            col: max(len(col), *(len(_cell(col, r.get(col))) for r in records)) for col in columns
        }
        print("  ".join(col.title().ljust(widths[col]) for col in columns))
        print("  ".join("-" * widths[col] for col in columns))
        for record in records:
            cells = []
            for col in columns:
                if col == "name":
                    text = _colored_name(record, rich=False)
                    text = "" if text is None else str(text)
                else:
                    text = _cell(col, record.get(col))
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


def distinct(fields: List[str]) -> None:
    """Drop duplicate records, keeping the first of each. `fields` is the
    key (comma-separated, like `Select`); `["*"]` keys on the whole record.
    Input order is preserved. LINQ's `Distinct` / SQL `DISTINCT` / `uniq`
    without the sorted-input requirement."""
    records = read_objects_from_stdin()
    if records is None:
        return
    seen = set()
    out = []
    for r in records:
        if fields == ["*"]:
            key = json.dumps(r, sort_keys=True)
        else:
            key = tuple(json.dumps(r.get(f), sort_keys=True) for f in fields)
        if key not in seen:
            seen.add(key)
            out.append(r)
    emit_objects(out)


def format_list() -> None:
    """Render piped records as PowerShell's `Format-List` -- one
    `Field : value` per line, a blank line between records. The tall view
    for records too wide for the auto table (a 64-char `hash`, `sysinfo
    --as-object`). A sink, like `ConvertTo` -- its output is text, not
    records."""
    records = read_objects_from_stdin()
    if records is None or not records:
        return

    def rows(rec):
        width = max((len(k) for k in rec), default=0)
        return [(k.replace("_", " ").title().ljust(width), _cell(k, rec.get(k))) for k in rec]

    try:
        from rich.console import Console
        from rich.text import Text

        console = Console()
        for i, rec in enumerate(records):
            if i:
                console.print()
            for label, value in rows(rec):
                console.print(Text.assemble((label, "bold cyan"), (" : ", "dim"), (value, "")))
    except ImportError:
        for i, rec in enumerate(records):
            if i:
                print()
            for label, value in rows(rec):
                print(f"{label} : {value}")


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


def _stats(values: List[Any]) -> Dict[str, Any]:
    """`count`/`sum`/`average`/`min`/`max` over the numeric members of
    `values`. Non-numeric and `None` are dropped rather than raising (a
    directory's `size` is `None`); booleans are excluded too -- `bool` is
    an `int` subclass in Python, but a mix of `True`/`False` isn't a
    "number" a caller measuring `size` expects averaged in. No numeric
    members -> a zero-count summary with `None` stats.
    """
    nums = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not nums:
        return {"count": 0, "sum": None, "average": None, "min": None, "max": None}
    total = sum(nums)
    return {
        "count": len(nums),
        "sum": total,
        "average": total / len(nums),
        "min": min(nums),
        "max": max(nums),
    }


def measure(field: str) -> None:
    """Aggregate a numeric `field` across piped records into one summary
    record (`_stats`), PowerShell's `Measure-Object` -- the pipeline's one
    aggregating verb over the *whole* stream. `Group-By --measure` runs the
    same aggregation per group.
    """
    records = read_objects_from_stdin()
    if records is None:
        return
    emit_objects([{"field": field, **_stats([r.get(field) for r in records])}])


def _group_key(value: Any) -> tuple:
    """Order groups by key, `None` last -- keys can be mixed types across a
    malformed stream, so compare on `str()` rather than the raw value
    (which would raise `str() < int()`)."""
    return (value is None, "" if value is None else str(value))


def group_by(
    field: str, measure_field: Optional[str] = None, with_items: bool = False
) -> None:
    """Group piped records by `field`'s value, PowerShell's `Group-Object`
    (GNU's `sort | uniq -c`). One record per group, ordered by key:
    `{"key", "count"}`, plus `_stats` of `measure_field` per group when
    given, plus the grouped records under `"items"` with `--items`.
    Records missing `field` group under key `null`.
    """
    records = read_objects_from_stdin()
    if records is None:
        return

    groups: Dict[Any, List[Dict[str, Any]]] = {}
    for r in records:
        groups.setdefault(r.get(field), []).append(r)

    out = []
    for key in sorted(groups, key=_group_key):
        members = groups[key]
        rec: Dict[str, Any] = {"key": key, "count": len(members)}
        if measure_field is not None:
            rec.update(_stats([m.get(measure_field) for m in members]))
        if with_items:
            rec["items"] = members
        out.append(rec)

    emit_objects(out)


_DELIMS = {"csv": ",", "tsv": "\t"}


def _coerce_scalar(text: str) -> Any:
    """CSV/TSV cells arrive as strings; nudge the obvious ones back to
    typed values so `ConvertFrom csv | Sort-By size` and a round-trip
    through `ConvertTo csv` behave. Conservative on purpose -- only exact
    integer / decimal / bool / empty forms, so `"007"` or `"1e5"` stay
    strings."""
    if text == "":
        return None
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?\d+\.\d+", text):
        return float(text)
    low = text.lower()
    if low in ("true", "false"):
        return low == "true"
    return text


def convert_to(fmt: str) -> None:
    """Sink verb: piped JSON-Lines records -> `csv` / `tsv` / `json` (one
    array, pretty) / `table` (the Rich view, forced). PowerShell's
    `ConvertTo-Csv` / `ConvertTo-Json` family; the bridge *out* of the
    object pipeline."""
    records = read_objects_from_stdin()
    if records is None:
        return

    if fmt == "table":
        emit_objects(records, force_table=True)
        return
    if fmt == "json":
        print(json.dumps(records, indent=2))
        return

    columns: List[str] = []
    for r in records:
        for k in r:
            if k not in columns:
                columns.append(k)
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=_DELIMS[fmt], lineterminator="\n")
    writer.writerow(columns)
    for r in records:
        writer.writerow(["" if r.get(c) is None else r.get(c) for c in columns])
    sys.stdout.write(buf.getvalue())


def convert_from(fmt: str) -> None:
    """Source verb: `csv` / `tsv` / `json` on stdin -> JSON-Lines into the
    pipeline. PowerShell's `Import-Csv` / `ConvertFrom-Json`; the bridge
    *into* the object pipeline. JSON accepts either one array or JSON
    Lines. CSV/TSV cells are coerced via `_coerce_scalar`."""
    raw = sys.stdin.read()

    if fmt == "json":
        raw = raw.strip()
        if not raw:
            emit_objects([])
            return
        try:
            data = json.loads(raw)
            records = data if isinstance(data, list) else [data]
        except json.JSONDecodeError:
            records = []
            for lineno, line in enumerate(raw.splitlines(), start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    print(f"Invalid JSON on line {lineno}: expected an array or JSON Lines")
                    return
        emit_objects(records)
        return

    reader = csv.DictReader(io.StringIO(raw), delimiter=_DELIMS[fmt])
    emit_objects([{k: _coerce_scalar(v) for k, v in row.items() if k is not None} for row in reader])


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
