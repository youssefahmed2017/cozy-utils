from rich.syntax import Syntax
from rich.console import Console


def read(path: str, line_numbers: bool = True):
    with open(path, "r", encoding="utf-8") as f:
        code = f.read()

    syntax = Syntax(
        code, lexer=path.split(".")[-1], line_numbers=line_numbers, theme="monokai"
    )
    Console().print(syntax)
