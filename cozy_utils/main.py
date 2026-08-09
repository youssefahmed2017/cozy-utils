import argparse
from typing import Dict, List
import sys

from .diff import diff_files, read as read_file
from .fsops import copy_path, make_dir, make_file, move_path, remove_paths
from .mathpipes import run_expression
from .pipeline import (
    _COMPARISONS,
    emit_objects,
    measure,
    select_fields,
    select_first,
    select_last,
    sort_by,
    where_filter,
)
from .utils import list_dir, list_tree, search_tree

# Grouping is purely cosmetic (for `_print_root_help`) -- argparse's own
# subparsers have no notion of category, so this is a hand-kept list of
# (heading, [subcommand names]) rather than anything derived structurally.
_COMMAND_GROUPS = [
    ("File tools", ["tree", "search", "diff", "read", "list"]),
    ("File management", ["remove", "copy", "move", "make"]),
    ("Object pipeline", ["Where", "Sort-By", "Select", "Select-First", "Select-Last", "Measure"]),
    ("Math", ["math"]),
]

sys.stdout.reconfigure(encoding="utf-8")


class _ToolboxArgumentParser(argparse.ArgumentParser):
    """An `ArgumentParser` that prints a Rich-rendered help screen instead
    of argparse's own usage block -- the root instance gets the grouped
    command list (`_print_root_help`), every subcommand gets its own
    usage/arguments/options rendering (`_print_command_help`).
    `add_subparsers()` hands subcommands this same class (that's how
    argparse works: it defaults `parser_class` to `type(self)`), so
    `_is_root` is what distinguishes "the top-level `toolbox` parser" from
    "a per-command parser" here.
    """

    _is_root = False

    def print_help(self, file=None) -> None:
        try:
            if self._is_root:
                _print_root_help(self)
            else:
                _print_command_help(self)
        except Exception:
            # Help output must never itself crash -- fall back to the
            # plain argparse rendering if the Rich version breaks for any
            # reason (e.g. a future argparse internals change, since both
            # renderers lean on argparse's own private formatting helpers).
            super().print_help(file)


def _subcommand_help(parser: argparse.ArgumentParser) -> Dict[str, str]:
    """Pull each subcommand's `help=` string straight from the parser that
    already has it (`sub.add_parser(name, help=...)`), so `_print_root_help`
    has one source of truth instead of a second, driftable copy of every
    description."""
    for action in parser._subparsers._group_actions:
        if isinstance(action, argparse._SubParsersAction):
            return {choice.dest: (choice.help or "") for choice in action._choices_actions}
    return {}


def _print_root_help(parser: argparse.ArgumentParser) -> None:
    from rich.console import Console
    from rich.table import Table
    from rich.text import Text

    console = Console()
    help_by_name = _subcommand_help(parser)

    console.print(Text("Cozy-Utils", style="bold cyan"))
    console.print(
        Text(
            "A GNU-coreutils-style toolbox with a PowerShell-flavored object pipeline.",
            style="dim",
        )
    )
    console.print()
    console.print(Text.assemble(("Usage: ", "bold"), "toolbox <command> [options]"))

    for title, names in _COMMAND_GROUPS:
        console.print()
        console.print(Text(title, style="bold underline"))
        table = Table(show_header=False, box=None, padding=(0, 2, 0, 2))
        table.add_column(style="bold green")
        table.add_column()
        for name in names:
            table.add_row(name, help_by_name.get(name, ""))
        console.print(table)

    console.print()
    console.print(
        Text("Run `toolbox <command> --help` for details on a specific command.", style="dim")
    )


def _print_command_help(parser: argparse.ArgumentParser) -> None:
    """Render one subcommand's own help (`toolbox <command> --help`).

    The usage line comes straight from `parser.format_usage()` (re-styled,
    prefix stripped) rather than being hand-built, since it already
    correctly handles wrapping, `nargs` (`[comparison ...]`), and
    mutually-exclusive-group bracket/pipe syntax (`[--like L | --gt V |
    ...]`) -- all genuinely fiddly to reproduce by hand. Each
    argument/flag's left-hand column reuses argparse's own
    `HelpFormatter._format_action_invocation` for the same reason (e.g.
    "-h, --help", "--like LIKE") -- only the surrounding color/table layout
    is this project's.
    """
    from rich.console import Console
    from rich.table import Table
    from rich.text import Text

    console = Console()
    formatter = parser._get_formatter()

    # A formatter built at argparse's normal (terminal-width-derived) width
    # pre-wraps the usage line with its own indentation-aligned newlines;
    # Rich then re-wraps that independently to fit *its* width, breaking
    # the alignment. Building a second formatter at a huge width instead
    # gets one long unwrapped line, so Rich is the only thing wrapping it.
    wide_formatter = parser.formatter_class(prog=parser.prog, width=10_000)
    wide_formatter.add_usage(parser.usage, parser._actions, parser._mutually_exclusive_groups)
    usage = wide_formatter.format_help().strip()
    if usage.lower().startswith("usage:"):
        usage = usage[len("usage:") :].strip()
    console.print(Text.assemble(("Usage: ", "bold"), usage))

    if parser.description:
        console.print()
        console.print(Text(parser.description, style="dim"))

    positionals = [a for a in parser._actions if not a.option_strings]
    optionals = [a for a in parser._actions if a.option_strings]

    def _section(title: str, actions: list) -> None:
        if not actions:
            return
        console.print()
        console.print(Text(title, style="bold underline"))
        table = Table(show_header=False, box=None, padding=(0, 2, 0, 2))
        table.add_column(style="bold green")
        table.add_column()
        for action in actions:
            table.add_row(formatter._format_action_invocation(action), action.help or "")
        console.print(table)

    _section("Arguments", positionals)
    _section("Options", optionals)


def _build_parser() -> argparse.ArgumentParser:
    parser = _ToolboxArgumentParser(prog="toolbox", description="Cozy-Utils")
    parser._is_root = True
    sub = parser.add_subparsers(dest="cmd")

    p_tree = sub.add_parser("tree", help="Print directory tree")
    p_tree.add_argument("path", nargs="?", default=".")
    p_tree.add_argument(
        "--no-connectors",
        dest="connectors",
        action="store_false",
        help="Don't draw connector characters",
    )
    p_tree.add_argument(
        "--no-gitignore",
        dest="use_gitignore",
        action="store_false",
        help="Ignore .gitignore",
    )
    p_tree.add_argument(
        "--as-object",
        "--as-objects",
        dest="as_object",
        action="store_true",
        default=None,
        help="Force record output (auto-detected already: a table on a terminal, JSON Lines when piped)",
    )

    p_search = sub.add_parser("search", help="Search files for pattern")
    p_search.add_argument("pattern")
    p_search.add_argument("path", nargs="?", default=".")
    p_search.add_argument("--no-gitignore", dest="use_gitignore", action="store_false")
    p_search.add_argument("--ignore-case", action="store_true")
    p_search.add_argument("--regex", action="store_true")
    p_search.add_argument("--max-per-file", type=int, dest="max_matches_per_file")
    p_search.add_argument(
        "--as-object",
        "--as-objects",
        dest="as_object",
        action="store_true",
        default=None,
        help="Force record output (auto-detected already: a table on a terminal, JSON Lines when piped)",
    )

    p_diff = sub.add_parser("diff", help="Show a syntax-highlighted diff between two files")
    p_diff.add_argument("file_a")
    p_diff.add_argument("file_b")
    p_diff.add_argument(
        "--side-by-side",
        dest="side_by_side",
        action="store_true",
        help="Render the diff as two aligned columns instead of unified",
    )
    p_diff.add_argument(
        "--no-line-numbers",
        dest="line_numbers",
        action="store_false",
        help="Don't show line numbers",
    )
    p_diff.add_argument(
        "--as-object",
        "--as-objects",
        dest="as_object",
        action="store_true",
        default=None,
        help="Force record output (auto-detected already: a table on a terminal, JSON Lines when piped)",
    )

    p_read = sub.add_parser("read", help="Print a file with syntax highlighting")
    p_read.add_argument("path")
    p_read.add_argument(
        "--no-line-numbers",
        dest="line_numbers",
        action="store_false",
        help="Don't show line numbers",
    )
    p_read_range = p_read.add_mutually_exclusive_group()
    p_read_range.add_argument("--first", type=int, metavar="N", help="Show only the first N lines")
    p_read_range.add_argument("--last", type=int, metavar="N", help="Show only the last N lines")
    p_read.add_argument(
        "--as-object",
        "--as-objects",
        dest="as_object",
        action="store_true",
        default=None,
        help="Force record output (auto-detected already: a table on a terminal, JSON Lines when piped)",
    )

    p_list = sub.add_parser("list", help="List directory contents (like ls)")
    p_list.add_argument("path", nargs="?", default=".")
    p_list.add_argument("--no-gitignore", dest="use_gitignore", action="store_false")
    p_list.add_argument(
        "--as-object",
        "--as-objects",
        dest="as_object",
        action="store_true",
        default=None,
        help="Force record output (auto-detected already: a table on a terminal, JSON Lines when piped)",
    )

    p_remove = sub.add_parser(
        "remove", help="Remove files/directories, asking first for a non-empty directory"
    )
    p_remove.add_argument("paths", nargs="+", metavar="path")
    p_remove.add_argument(
        "--force",
        action="store_true",
        help="Recursively remove non-empty directories without asking",
    )
    p_remove.add_argument(
        "--without",
        action="append",
        metavar="NAME",
        help="Preserve these top-level names when removing with --force "
        "(repeatable, and/or comma-separated)",
    )

    p_copy = sub.add_parser("copy", help="Copy a file or directory")
    p_copy.add_argument("src")
    p_copy.add_argument("--to", required=True, metavar="DEST")

    p_move = sub.add_parser("move", help="Move/rename a file or directory")
    p_move.add_argument("src")
    p_move.add_argument("--to", required=True, metavar="DEST")

    p_make = sub.add_parser("make", help="Create a file or directory")
    make_sub = p_make.add_subparsers(dest="make_cmd")
    p_make_file = make_sub.add_parser("file", help="Create an empty file (like touch)")
    p_make_file.add_argument("path")
    p_make_dir = make_sub.add_parser("dir", help="Create a directory, including parents")
    p_make_dir.add_argument("path")

    p_where = sub.add_parser(
        "Where", help="Filter piped JSON-Lines records by a condition (reads stdin)"
    )
    p_where.add_argument("field")
    p_where.add_argument(
        "comparison",
        nargs="*",
        help=(
            "<op> <value>, e.g. size \">\" 1000 -- one of > >= < <= == != "
            "(quote the operator -- bash/zsh/PowerShell all treat a bare > or < as "
            "redirection; on PowerShell, --gt/--ge/--lt/--le/--eq/--ne need no quoting)"
        ),
    )
    p_where_op = p_where.add_mutually_exclusive_group()
    p_where_op.add_argument(
        "--like", dest="like", help="Glob pattern to match instead of a comparison, e.g. *.py"
    )
    p_where_op.add_argument("--gt", metavar="VALUE", help="field > VALUE")
    p_where_op.add_argument("--ge", metavar="VALUE", help="field >= VALUE")
    p_where_op.add_argument("--lt", metavar="VALUE", help="field < VALUE")
    p_where_op.add_argument("--le", metavar="VALUE", help="field <= VALUE")
    p_where_op.add_argument("--eq", metavar="VALUE", help="field == VALUE")
    p_where_op.add_argument("--ne", metavar="VALUE", help="field != VALUE")

    p_sort = sub.add_parser(
        "Sort-By", help="Sort piped JSON-Lines records by one or more fields (reads stdin)"
    )
    p_sort.add_argument("fields", help="Comma-separated field names, e.g. size,name")
    p_sort_order = p_sort.add_mutually_exclusive_group()
    p_sort_order.add_argument("--descending", action="store_true")
    p_sort_order.add_argument("--ascending", action="store_true")

    p_select = sub.add_parser(
        "Select", help="Project piped JSON-Lines records to given fields (reads stdin)"
    )
    p_select.add_argument("fields", help="Comma-separated field names, or * for all, e.g. name,size")

    p_select_first = sub.add_parser(
        "Select-First", help="Keep only the first N piped JSON-Lines records (reads stdin)"
    )
    p_select_first.add_argument("count", type=int)

    p_select_last = sub.add_parser(
        "Select-Last", help="Keep only the last N piped JSON-Lines records (reads stdin)"
    )
    p_select_last.add_argument("count", type=int)

    p_measure = sub.add_parser(
        "Measure",
        help="Aggregate a numeric field over piped JSON-Lines records (reads stdin): "
        "count/sum/average/min/max",
    )
    p_measure.add_argument("field")

    p_math = sub.add_parser(
        "math", help="Evaluate a Pipe/Math expression, e.g. pipe(5).add(1).mul(2)"
    )
    p_math.add_argument("expression")

    return parser


def main(argv: List[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    parser = _build_parser()
    ns = parser.parse_args(argv)

    if ns.cmd == "tree":
        list_tree(
            ns.path,
            connectors=ns.connectors,
            use_gitignore=ns.use_gitignore,
            as_object=ns.as_object,
        )
        return 0
    if ns.cmd == "search":
        search_tree(
            ns.pattern,
            path=ns.path,
            use_gitignore=ns.use_gitignore,
            ignore_case=ns.ignore_case,
            regex=ns.regex,
            max_matches_per_file=ns.max_matches_per_file,
            as_object=ns.as_object,
        )
        return 0
    if ns.cmd == "diff":
        diff_files(
            ns.file_a,
            ns.file_b,
            side_by_side=ns.side_by_side,
            line_numbers=ns.line_numbers,
            as_object=ns.as_object,
        )
        return 0
    if ns.cmd == "read":
        read_file(
            ns.path,
            line_numbers=ns.line_numbers,
            first=ns.first,
            last=ns.last,
            as_object=ns.as_object,
        )
        return 0
    if ns.cmd == "list":
        list_dir(ns.path, use_gitignore=ns.use_gitignore, as_object=ns.as_object)
        return 0
    if ns.cmd == "remove":
        without = []
        for group in ns.without or []:
            without.extend(n.strip() for n in group.split(",") if n.strip())
        if without and not ns.force:
            print("remove: --without requires --force")
            return 1
        ok = remove_paths(ns.paths, force=ns.force, without=without)
        return 0 if ok else 1
    if ns.cmd == "copy":
        copy_path(ns.src, ns.to)
        return 0
    if ns.cmd == "move":
        move_path(ns.src, ns.to)
        return 0
    if ns.cmd == "make":
        if ns.make_cmd == "file":
            make_file(ns.path)
            return 0
        if ns.make_cmd == "dir":
            make_dir(ns.path)
            return 0
        print("Usage: toolbox make file <path>  OR  toolbox make dir <path>")
        return 1
    if ns.cmd == "Where":
        flag_op = {"gt": ">", "ge": ">=", "lt": "<", "le": "<=", "eq": "==", "ne": "!="}
        flag_hits = [(op, getattr(ns, attr)) for attr, op in flag_op.items() if getattr(ns, attr) is not None]

        sources = int(ns.like is not None) + len(flag_hits) + int(bool(ns.comparison))
        if sources > 1:
            print("Usage: pass exactly one of <op> <value>, --like, or --gt/--ge/--lt/--le/--eq/--ne")
            return 1

        if ns.like is not None:
            where_filter(ns.field, like=ns.like)
        elif flag_hits:
            op, value = flag_hits[0]
            where_filter(ns.field, op=op, value=value)
        elif len(ns.comparison) == 2:
            op, value = ns.comparison
            if op not in _COMPARISONS:
                print(
                    f"Unknown operator {op!r} -- expected one of "
                    "< <= > >= == != (or --gt/--ge/--lt/--le/--eq/--ne)"
                )
                return 1
            where_filter(ns.field, op=op, value=value)
        else:
            print(
                "Usage: toolbox Where <field> \"<op>\" <value>  OR  "
                "toolbox Where <field> --gt/--ge/--lt/--le/--eq/--ne <value>  OR  "
                "toolbox Where <field> --like <pattern>"
            )
            return 1
        return 0
    if ns.cmd == "Sort-By":
        sort_by(
            [f.strip() for f in ns.fields.split(",") if f.strip()],
            descending=ns.descending,
        )
        return 0
    if ns.cmd == "Select":
        select_fields([f.strip() for f in ns.fields.split(",") if f.strip()])
        return 0
    if ns.cmd == "Select-First":
        select_first(ns.count)
        return 0
    if ns.cmd == "Select-Last":
        select_last(ns.count)
        return 0
    if ns.cmd == "Measure":
        measure(ns.field)
        return 0
    if ns.cmd == "math":
        records = run_expression(ns.expression)
        if records is None:
            return 1
        emit_objects(records)
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

