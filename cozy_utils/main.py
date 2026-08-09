import argparse
from typing import List
import sys

from .diff import diff_files
from .mathpipes import run_expression
from .pipeline import (
    _COMPARISONS,
    emit_objects,
    select_fields,
    select_first,
    select_last,
    sort_by,
    where_filter,
)
from .utils import list_dir, list_tree, search_tree


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="toolbox", description="Cozy-Utils")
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

    p_search = sub.add_parser("search", help="Search files for pattern")
    p_search.add_argument("pattern")
    p_search.add_argument("path", nargs="?", default=".")
    p_search.add_argument("--no-gitignore", dest="use_gitignore", action="store_false")
    p_search.add_argument("--ignore-case", action="store_true")
    p_search.add_argument("--regex", action="store_true")
    p_search.add_argument("--max-per-file", type=int, dest="max_matches_per_file")

    p_diff = sub.add_parser("diff", help="Show a syntax-highlighted diff between two files")
    p_diff.add_argument("file_a")
    p_diff.add_argument("file_b")
    p_diff.add_argument(
        "--side-by-side",
        dest="side_by_side",
        action="store_true",
        help="Render the diff as two aligned columns instead of unified",
    )

    p_list = sub.add_parser("list", help="List directory contents (like ls)")
    p_list.add_argument("path", nargs="?", default=".")
    p_list.add_argument("--no-gitignore", dest="use_gitignore", action="store_false")
    p_list.add_argument(
        "--as-object",
        "--as-objects",
        dest="as_object",
        action="store_true",
        help="Emit records (a table on a terminal, JSON Lines when piped) instead of a name grid",
    )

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
        list_tree(ns.path, connectors=ns.connectors, use_gitignore=ns.use_gitignore)
        return 0
    if ns.cmd == "search":
        search_tree(
            ns.pattern,
            path=ns.path,
            use_gitignore=ns.use_gitignore,
            ignore_case=ns.ignore_case,
            regex=ns.regex,
            max_matches_per_file=ns.max_matches_per_file,
        )
        return 0
    if ns.cmd == "diff":
        diff_files(ns.file_a, ns.file_b, side_by_side=ns.side_by_side)
        return 0
    if ns.cmd == "list":
        list_dir(ns.path, use_gitignore=ns.use_gitignore, as_object=ns.as_object)
        return 0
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

