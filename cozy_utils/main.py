import argparse
from typing import Dict, List
import sys

from . import helpers
from .diff import diff_files, read as read_file
from .fsops import copy_path, make_dir, make_file, move_path, remove_paths
from .inspection import count_paths, disk_usage, env_vars, hash_paths
from .mathpipes import run_expression
from .sysinfo import system_info
from .pipeline import (
    _COMPARISONS,
    convert_from,
    convert_to,
    distinct,
    emit_objects,
    format_list,
    group_by,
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
    ("Inspection", ["hash", "count", "disk", "env"]),
    ("File management", ["remove", "copy", "move", "make"]),
    ("Object pipeline", [
        "Where", "Sort-By", "Group-By", "Distinct", "Select", "Select-First",
        "Select-Last", "Measure", "ConvertTo", "ConvertFrom", "Format-List",
    ]),
    ("Math", ["math"]),
    ("System", ["sysinfo"]),
    # `sysinfo.py` is the only module here that isn't file-walking or
    # pipeline logic -- it collects host facts (best-effort, `None` on any
    # source that isn't present) and renders them beside an ASCII logo, or
    # emits one record when piped like every other pipe-aware command.
]

sys.stdout.reconfigure(encoding="utf-8")


def _version() -> str:
    try:
        from importlib.metadata import PackageNotFoundError, version

        try:
            return version("cozy-utils")
        except PackageNotFoundError:
            return "0.1.0"
    except ImportError:  # pragma: no cover - importlib.metadata is stdlib on 3.8+
        return "0.1.0"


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


def _add_object_flags(p: argparse.ArgumentParser) -> None:
    """The pair every pipe-aware *source* command carries, mutually
    exclusive, both writing `as_object`:
      --as-object / --as-objects  -> True  (force JSON Lines, even on a tty)
      --render                    -> False (force the human view, even piped)
    Not passing either leaves it `None` (auto-detect from `stdout.isatty()`).
    """
    g = p.add_mutually_exclusive_group()
    g.add_argument(
        "--as-object",
        "--as-objects",
        "-o",
        dest="as_object",
        action="store_const",
        const=True,
        default=None,
        help="Force JSON Lines records, even on a terminal",
    )
    g.add_argument(
        "--render",
        "-R",
        dest="as_object",
        action="store_const",
        const=False,
        help="Force the human-readable view, even when piped or redirected "
        "(e.g. `toolbox tree --render | less -R`)",
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = _ToolboxArgumentParser(prog="toolbox", description="Cozy-Utils")
    parser._is_root = True
    parser.add_argument(
        "--version", "-V", action="version", version=f"toolbox {_version()}"
    )
    try:
        # `toolbox --print-completion bash|zsh|tcsh` -> a completion script.
        # Optional: `pip install cozy-utils[completion]`.
        import shtab

        shtab.add_argument_to(parser, ["--print-completion"], parent=parser)
    except ImportError:
        pass
    sub = parser.add_subparsers(dest="cmd")

    p_tree = sub.add_parser("tree", help="Print directory tree")
    p_tree.add_argument("path", nargs="?", default=".")
    p_tree.add_argument(
        "--level", "-L", type=int, metavar="N", dest="level",
        help="Descend at most N directory levels (like `tree -L`)",
    )
    p_tree.add_argument(
        "--dirs-only", "-d", action="store_true", dest="dirs_only",
        help="List directories only (like `tree -d`)",
    )
    p_tree.add_argument(
        "--full-path", "-f", action="store_true", dest="full_path",
        help="Prefix each entry with its path from the root (like `tree -f`)",
    )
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
    _add_object_flags(p_tree)

    p_search = sub.add_parser("search", help="Search files for pattern")
    p_search.add_argument("pattern")
    p_search.add_argument("path", nargs="?", default=".")
    p_search.add_argument("--no-gitignore", dest="use_gitignore", action="store_false")
    p_search.add_argument(
        "--ignore-case", "-i", action="store_true", help="Case-insensitive match"
    )
    p_search.add_argument(
        "--regex", "-E", action="store_true", help="Treat the pattern as a regular expression"
    )
    p_search.add_argument(
        "--max-per-file",
        "-m",
        type=int,
        dest="max_matches_per_file",
        metavar="N",
        help="Stop after N matches in any one file",
    )
    p_search.add_argument(
        "--word", "-w", action="store_true", help="Match whole words only (like `grep -w`)"
    )
    p_search.add_argument(
        "--invert", "-v", action="store_true",
        help="Show non-matching lines instead (like `grep -v`)",
    )
    p_search.add_argument(
        "--files-with-matches", "-l", dest="files_only", action="store_true",
        help="Print just the matching filenames (like `grep -l`)",
    )
    p_search.add_argument(
        "--count", "-c", action="store_true",
        help="Print a match count per file (like `grep -c`)",
    )
    p_search.add_argument(
        "--context", "-C", type=int, default=0, metavar="N",
        help="Show N lines of context around each match (like `grep -C`)",
    )
    _add_object_flags(p_search)

    p_diff = sub.add_parser("diff", help="Show a syntax-highlighted diff between two files")
    p_diff.add_argument("file_a")
    p_diff.add_argument("file_b")
    p_diff.add_argument(
        "--side-by-side",
        "-y",
        dest="side_by_side",
        action="store_true",
        help="Render the diff as two aligned columns instead of unified",
    )
    p_diff.add_argument(
        "--no-line-numbers",
        "-N",
        dest="line_numbers",
        action="store_false",
        help="Don't show line numbers",
    )
    _add_object_flags(p_diff)

    p_read = sub.add_parser("read", help="Print a file with syntax highlighting")
    p_read.add_argument("path")
    p_read.add_argument(
        "--no-line-numbers",
        "-N",
        dest="line_numbers",
        action="store_false",
        help="Don't show line numbers",
    )
    p_read_range = p_read.add_mutually_exclusive_group()
    p_read_range.add_argument(
        "--first", "-n", type=int, metavar="N", help="Show only the first N lines (like `head -n`)"
    )
    p_read_range.add_argument("--last", type=int, metavar="N", help="Show only the last N lines")
    _add_object_flags(p_read)

    p_list = sub.add_parser("list", help="List directory contents (like ls)")
    p_list.add_argument("path", nargs="?", default=".")
    p_list.add_argument(
        "--long", "-l", action="store_true",
        help="Detailed table: mode, size, modified, name (like `ls -l`)",
    )
    p_list.add_argument(
        "--reverse", "-r", action="store_true", help="Reverse the order (like `ls -r`)"
    )
    p_list_sort = p_list.add_mutually_exclusive_group()
    p_list_sort.add_argument(
        "--sort-time", "-t", dest="list_sort", action="store_const", const="time",
        help="Sort by modification time, newest first (like `ls -t`)",
    )
    p_list_sort.add_argument(
        "--sort-size", "-S", dest="list_sort", action="store_const", const="size",
        help="Sort by size, largest first (like `ls -S`)",
    )
    p_list.add_argument("--no-gitignore", dest="use_gitignore", action="store_false")
    _add_object_flags(p_list)

    p_hash = sub.add_parser("hash", help="Hash files (sha256/md5/...) like sha256sum / Get-FileHash")
    p_hash.add_argument("path", nargs="?", default=".")
    p_hash.add_argument(
        "--algo", "-a", default="sha256", metavar="NAME",
        help="Digest algorithm: sha256 (default), md5, sha1, sha512, blake2b",
    )
    p_hash.add_argument(
        "--check", "-c", metavar="FILE",
        help="Verify against a sha256sum-format checksum file instead of hashing",
    )
    p_hash.add_argument("--no-gitignore", dest="use_gitignore", action="store_false")
    _add_object_flags(p_hash)

    p_count = sub.add_parser("count", help="Count lines/words/chars/bytes per file, like wc")
    p_count.add_argument("path", nargs="?", default=".")
    p_count.add_argument("--no-gitignore", dest="use_gitignore", action="store_false")
    _add_object_flags(p_count)

    p_env = sub.add_parser(
        "env", help="List environment variables as {name, value} records, like printenv"
    )
    p_env.add_argument(
        "pattern", nargs="?", help="Optional glob to filter names, e.g. 'XDG_*'"
    )
    _add_object_flags(p_env)

    p_disk = sub.add_parser("disk", help="Directory sizes (du) or filesystem usage (df)")
    p_disk.add_argument("path", nargs="?", default=".")
    p_disk.add_argument(
        "--depth", "-d", type=int, default=1, metavar="N",
        help="Report entries down to N levels deep (default 1: immediate children)",
    )
    p_disk.add_argument(
        "--summarize", "-s", action="store_true",
        help="Show only the grand total (like `du -s`)",
    )
    p_disk.add_argument(
        "--filesystems", action="store_true",
        help="Show mounted filesystem usage (df) instead of directory sizes (du)",
    )
    p_disk.add_argument("--no-gitignore", dest="use_gitignore", action="store_false")
    _add_object_flags(p_disk)

    p_remove = sub.add_parser(
        "remove", help="Remove files/directories, asking first for a non-empty directory"
    )
    p_remove.add_argument("paths", nargs="+", metavar="path")
    p_remove.add_argument(
        "--force",
        "-f",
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
    p_copy.add_argument("--to", "-t", required=True, metavar="DEST")

    p_move = sub.add_parser("move", help="Move/rename a file or directory")
    p_move.add_argument("src")
    p_move.add_argument("--to", "-t", required=True, metavar="DEST")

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
    p_sort_order.add_argument(
        "--descending", "-d", "-r", action="store_true", help="Sort largest/last first"
    )
    p_sort_order.add_argument("--ascending", action="store_true")

    p_group = sub.add_parser(
        "Group-By",
        help="Group piped JSON-Lines records by a field, one record per group "
        "with a count (reads stdin)",
    )
    p_group.add_argument("field")
    p_group.add_argument(
        "--measure",
        "-m",
        dest="measure_field",
        metavar="FIELD",
        help="Also emit sum/average/min/max of this numeric field per group",
    )
    p_group.add_argument(
        "--items",
        dest="with_items",
        action="store_true",
        help="Include the grouped records themselves under an 'items' key",
    )

    p_distinct = sub.add_parser(
        "Distinct",
        help="Drop duplicate piped JSON-Lines records, keyed on given fields (reads stdin)",
    )
    p_distinct.add_argument(
        "fields", help="Comma-separated field names, or * for the whole record, e.g. path"
    )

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

    p_convert_to = sub.add_parser(
        "ConvertTo",
        help="Convert piped JSON-Lines records to csv/tsv/json/table (reads stdin)",
    )
    p_convert_to.add_argument("format", choices=["csv", "tsv", "json", "table"])

    p_convert_from = sub.add_parser(
        "ConvertFrom",
        help="Parse csv/tsv/json from stdin into JSON-Lines for the pipeline",
    )
    p_convert_from.add_argument("format", choices=["csv", "tsv", "json"])

    sub.add_parser(
        "Format-List",
        help="Render piped JSON-Lines records as a tall field-per-line list (reads stdin)",
    )

    p_math = sub.add_parser(
        "math", help="Evaluate a Pipe/Math expression, e.g. pipe(5).add(1).mul(2)"
    )
    p_math.add_argument("expression")

    p_sysinfo = sub.add_parser(
        "sysinfo", help="Show system information beside an ASCII logo (neofetch-style)"
    )
    p_sysinfo.add_argument(
        "--logo",
        metavar="NAME",
        default=None,
        help="ASCII logo to show: any fastfetch logo name (arch, ubuntu, "
        "windows_11, ...), 'windows-custom', or 'none' (default: auto-detect from the OS)",
    )
    p_sysinfo.add_argument(
        "--no-ascii",
        dest="no_ascii",
        action="store_true",
        help="Hide the ASCII logo (same as --logo none)",
    )
    _add_object_flags(p_sysinfo)

    return parser


def main(argv: List[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    parser = _build_parser()
    ns = parser.parse_args(argv)

    # `--render` forces the human view even when piped -- make `customize`'s
    # tty-gated colour follow suit, so `toolbox tree --render | less -R`
    # keeps its colour. Set every call (never leaks between them).
    helpers.set_color_override(True if getattr(ns, "as_object", None) is False else None)

    if ns.cmd == "tree":
        list_tree(
            ns.path,
            connectors=ns.connectors,
            use_gitignore=ns.use_gitignore,
            as_object=ns.as_object,
            level=ns.level,
            dirs_only=ns.dirs_only,
            full_path=ns.full_path,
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
            word=ns.word,
            invert=ns.invert,
            files_only=ns.files_only,
            count=ns.count,
            context=ns.context,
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
        list_dir(
            ns.path,
            use_gitignore=ns.use_gitignore,
            as_object=ns.as_object,
            long=ns.long,
            sort_by=ns.list_sort,
            reverse=ns.reverse,
        )
        return 0
    if ns.cmd == "hash":
        ok = hash_paths(
            ns.path,
            algo=ns.algo,
            check=ns.check,
            use_gitignore=ns.use_gitignore,
            as_object=ns.as_object,
        )
        return 0 if ok else 1
    if ns.cmd == "count":
        count_paths(ns.path, use_gitignore=ns.use_gitignore, as_object=ns.as_object)
        return 0
    if ns.cmd == "env":
        env_vars(ns.pattern, as_object=ns.as_object)
        return 0
    if ns.cmd == "disk":
        disk_usage(
            ns.path,
            depth=ns.depth,
            filesystems=ns.filesystems,
            summarize=ns.summarize,
            use_gitignore=ns.use_gitignore,
            as_object=ns.as_object,
        )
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
    if ns.cmd == "Group-By":
        group_by(ns.field, measure_field=ns.measure_field, with_items=ns.with_items)
        return 0
    if ns.cmd == "Distinct":
        distinct([f.strip() for f in ns.fields.split(",") if f.strip()])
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
    if ns.cmd == "ConvertTo":
        convert_to(ns.format)
        return 0
    if ns.cmd == "ConvertFrom":
        convert_from(ns.format)
        return 0
    if ns.cmd == "Format-List":
        format_list()
        return 0
    if ns.cmd == "sysinfo":
        system_info(as_object=ns.as_object, logo=ns.logo, no_ascii=ns.no_ascii)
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

