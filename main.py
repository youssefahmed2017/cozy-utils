import argparse
from utils import list_tree, search_tree
from typing import List
import sys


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

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

