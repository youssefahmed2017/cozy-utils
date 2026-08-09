# ============== IMPORTS ==============
import ast
import operator
import math
import random
import copy
from functools import reduce
from typing import Any, Dict, List, Optional


# ============== ERRORS ==============
class OperatorNotKnownError(AttributeError):
    """Subclasses AttributeError (not plain Exception) because it's raised
    from `__getattr__` -- Python's attribute protocol (copy.deepcopy,
    hasattr, getattr(..., default), pickling) relies on that specific type
    to mean "attribute not found"; a bare Exception here made copy.deepcopy
    (and therefore Pipe.clone()/branch(func=...)) crash on every instance.
    """


class NotSupportedTypeError(Exception):
    pass


class UnitNotKnownError(Exception):
    pass


# ============== UNIT CONVERTER ==============


class UnitConverter:
    # ============== CATEGORIES ==============

    LENGTH = {
        "mm": 0.001,
        "cm": 0.01,
        "m": 1,
        "km": 1000,
    }

    TIME = {
        "sec": 1,
        "min": 60,
        "hour": 3600,
        "day": 86400,
        "week": 604800,
    }

    STORAGE = {
        "byte": 1,
        "kb": 1024,
        "mb": 1024**2,
        "gb": 1024**3,
        "tb": 1024**4,
    }

    TEMP_TO_C = {
        "c": lambda x: x,
        "f": lambda x: (x - 32) * 5 / 9,
        "k": lambda x: x - 273.15,
    }

    C_TO_TEMP = {
        "c": lambda x: x,
        "f": lambda x: x * 9 / 5 + 32,
        "k": lambda x: x + 273.15,
    }

    CATEGORIES = {"length": LENGTH, "time": TIME, "storage": STORAGE}

    def __find_category(self, unit):
        for category, units in self.CATEGORIES.items():
            if unit in units:
                return category

        raise UnitNotKnownError(f"Unknown unit: {unit}")

    def __convert_temperature(self, value, from_unit, to_unit):
        celsius = self.TEMP_TO_C[from_unit](value)

        return self.C_TO_TEMP[to_unit](celsius)

    def convert(self, value, from_unit, to_unit):
        # Temperature
        if from_unit in self.TEMP_TO_C and to_unit in self.C_TO_TEMP:
            return self.__convert_temperature(value, from_unit, to_unit)

        from_cat = self.__find_category(from_unit)
        to_cat = self.__find_category(to_unit)

        if from_cat != to_cat:
            raise ValueError(f"Cannot convert {from_unit} to {to_unit}")

        units = self.CATEGORIES[from_cat]

        base = value * units[from_unit]

        return base / units[to_unit]


class Pipe:
    def __init__(self, value, ops, debug=False):
        self.value = value
        self.ops = ops
        self.debug = debug
        self.branch_id = 0
        self.history = [(None, value, self.branch_id)]
        if self.debug:
            print(f"START: {self.value}")

    def __getattr__(self, name):
        # Dunder probes (__deepcopy__, __setstate__, __reduce__, ...) must
        # raise plain AttributeError immediately: `self.ops` isn't set yet
        # on a freshly-`__new__`'d, not-yet-`__init__`'d instance (as
        # `copy.deepcopy` creates during `clone()`), so reading it here
        # would recurse into this same `__getattr__` forever.
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        if name not in self.ops:
            raise OperatorNotKnownError(f"Unknown operation: {name}")

        def wrapper(*args):
            op = self.ops[name]

            if name == "convert":
                self.value = op(self.value, *args)
            else:
                if isinstance(self.value, list):
                    self.value = [op(x, *args) for x in self.value]
                else:
                    self.value = op(self.value, *args)

            self.__record(name)

            if self.debug:
                print(f"DEBUG: {name} -> {self.value}")

            return self

        return wrapper

    def __record(self, operation):
        self.history.append((operation, self.value, self.branch_id))

        if self.debug:
            print(f"DEBUG: {operation} -> {self.value}")

    def clone(self):
        return copy.deepcopy(self)

    def reduce(self, func):
        if not isinstance(self.value, list):
            raise NotSupportedTypeError("reduce() only works on lists")

        self.value = reduce(func, self.value)

        self.__record("reduce")

        return self

    def undo(self):
        if len(self.history) <= 1:
            return self

        self.history.pop()
        self.value = self.history[-1][1]
        return self

    def peek(self):
        print(self.value)
        return self

    def reset(self):
        self.value = self.history[0][1]
        self.history = [self.history[0]]
        self.branch_id = 0
        return self

    def export_history(self):
        return self.history.copy()

    def filter(self, func):
        if not isinstance(self.value, list):
            raise NotSupportedTypeError("filter() only works on lists")

        self.value = [x for x in self.value if func(x)]

        self.__record("filter")

        return self

    def map(self, func):
        if not isinstance(self.value, list):
            raise NotSupportedTypeError("map() only works on lists")

        self.value = [func(x) for x in self.value]

        self.__record("map")

        return self

    def apply(self, func):
        self.value = func(self.value)
        self.__record("apply")
        return self

    def tap(self, func):
        func(self.value)
        self.__record("tap")
        return self

    def repeat(self, count, func):
        for _ in range(count):
            func(self)

        self.__record("repeat")
        return self

    def flatten(self):
        if not isinstance(self.value, list):
            raise NotSupportedTypeError("flatter() only works on lists")

        def _flatten(obj):
            for item in obj:
                if isinstance(item, list):
                    yield from _flatten(item)
                else:
                    yield item

        self.value = list(_flatten(self.value))

        self.__record("flatten")

        return self

    def unique(self, sort: bool = True):
        if not isinstance(self.value, list):
            raise NotSupportedTypeError("unique() only works on lists")

        if sort:
            self.value = list(dict.fromkeys(self.value))

        else:
            self.value = list(set(self.value))

        self.__record("unique")

        return self

    def sum(self):
        self.value = sum(self.value)
        self.__record("sum")
        return self

    def avg(self, name: str = "avg"):
        self.value = sum(self.value) // len(self.value)
        self.__record(name)
        return self

    def mean(self):
        self.avg("mean")
        return self

    def min(self):
        self.value = min(self.value)
        self.__record("min")
        return self

    def max(self):
        self.value = max(self.value)
        self.__record("max")
        return self

    def count(self):
        self.value = len(self.value)
        self.__record("count")
        return self

    def branch(self, func=None):
        """Mark a new branch: bumps `branch_id` so every subsequent history
        entry (from this call onward, on `self`) is tagged with it. `func`
        (optional) additionally runs against a `clone()` -- a scoped detour
        that never affects `self` -- kept for that original use case; a bare
        `.branch()` is just the checkpoint marker, and the chain continues
        on `self` normally afterward."""
        if func is not None:
            clone = self.clone()
            func(clone)

        self.branch_id += 1
        self.__record("branch")

        return self

    def trace(self):
        # "->" rather than a Unicode arrow deliberately -- plain print() on a
        # legacy (non-UTF-8) Windows console codepage can't encode U+2192,
        # the same failure mode diff.py's header hit for the same reason.
        for i, (op, val, branch) in enumerate(self.history):
            if op is None:
                print(f"[0] START -> {val}")
            else:
                print(f"[{i}] (branch {branch}) {op} -> {val}")

        print("END\n")
        return self

    def __repr__(self):
        return f"Pipe(value={self.value!r}, " f"steps={len(self.history) - 1})"

    def __str__(self):
        return str(self.value)


class Math:
    RANDOM_COMPATIBLE_OPS = {"add", "sub", "mul", "div", "floordiv", "mod", "pow"}

    def __init__(self, debug: bool = False):
        self.ops = {}
        self.debug = debug
        self.converter = UnitConverter()

        # Arithmetic
        self.ops.update(
            {
                "add": operator.add,
                "sub": operator.sub,
                "mul": operator.mul,
                "div": operator.truediv,
                "floordiv": operator.floordiv,
                "mod": operator.mod,
                "pow": operator.pow,
                "matmul": operator.matmul,
            }
        )

        # Bitwise
        self.ops.update(
            {
                "and_": operator.and_,
                "or_": operator.or_,
                "xor": operator.xor,
                "lshift": operator.lshift,
                "rshift": operator.rshift,
                "invert": operator.invert,
            }
        )

        # Comparison
        self.ops.update(
            {
                "eq": operator.eq,
                "gt": operator.gt,
                "ge": operator.ge,
                "lt": operator.lt,
                "le": operator.le,
                "ne": operator.ne,
            }
        )

        # Math extras
        self.ops.update(
            {
                "fact": math.factorial,
                "sqrt": math.sqrt,
                "cbrt": lambda x: x ** (1 / 3),
                "sin": math.sin,
                "abs": abs,
            }
        )

        # Converter Implementation
        self.ops.update(
            {
                "convert": self.converter.convert,
            }
        )

        base_ops = dict(self.ops)

        for name, func in base_ops.items():
            if name in self.RANDOM_COMPATIBLE_OPS:
                self.ops[f"rand_{name}"] = self.make_random_op(func)

    def __getattr__(self, name):
        if name.startswith("__") and name.endswith("__"):
            raise AttributeError(name)
        if name not in self.ops:
            raise OperatorNotKnownError(f"Unknown operation: {name}")

        return self.ops[name]

    def make_random_op(self, op):
        def random_op(x, low, high):
            return op(x, random.randint(low, high))

        return random_op

    def pipe(self, value: int | list[int]):
        return Pipe(value, self.ops, debug=self.debug)


# ============== CLI EXPRESSION PARSER ==============
# Parses `pipe(5).add(1)...` structurally -- ast.parse(mode="eval") +
# ast.literal_eval, the same "never eval/exec" rule this project's other
# expression parsers already follow (the aquarium example's Cheat Console,
# cozy_tui's DevTools live-edit snippet parser). An argv string handed to
# `toolbox math` is attacker-controlled by definition, so it can only ever
# resolve to an allow-listed method name called with plain-literal
# arguments -- never to eval() on the raw text itself.

_PIPE_METHODS = {
    "undo",
    "branch",
    "clone",
    "reset",
    "sum",
    "avg",
    "mean",
    "min",
    "max",
    "count",
    "flatten",
    "unique",
    "peek",
    "trace",
}


class MathExpressionError(Exception):
    pass


def _parse_chain(expr: str) -> List[tuple]:
    """Parse `pipe(<literal>).op(<literals>)...` into
    `[("pipe", [value]), (name, [args]), ...]`."""
    try:
        node = ast.parse(expr, mode="eval").body
    except SyntaxError as e:
        raise MathExpressionError(f"invalid syntax ({e.msg})") from e

    steps: List[tuple] = []
    while True:
        if not isinstance(node, ast.Call):
            raise MathExpressionError("expected a chain of calls, e.g. pipe(5).add(1)")
        if node.keywords:
            raise MathExpressionError("keyword arguments are not supported")
        try:
            args = [ast.literal_eval(a) for a in node.args]
        except ValueError:
            raise MathExpressionError("arguments must be literals (numbers/strings)")

        func = node.func
        if isinstance(func, ast.Name):
            if func.id != "pipe":
                raise MathExpressionError(
                    f"expected pipe(...) as the entry point, got {func.id}(...)"
                )
            steps.append((func.id, args))
            break
        elif isinstance(func, ast.Attribute):
            steps.append((func.attr, args))
            node = func.value
        else:
            raise MathExpressionError("unsupported expression")

    steps.reverse()
    return steps


def run_expression(expr: str, debug: bool = False) -> Optional[List[Dict[str, Any]]]:
    """Evaluate a `pipe(value).op(args)...` expression and return its
    history as `{"branch", "op", "value"}` records -- `toolbox math`'s
    implementation. Returns `None` (after printing why) on anything
    invalid, matching `pipeline.read_objects_from_stdin`'s convention: a
    raw CLI argument is a real, expected failure mode here, not a "can't
    happen".
    """
    try:
        (_entry, entry_args), *calls = _parse_chain(expr)
    except MathExpressionError as e:
        print(f"Invalid expression: {e}")
        return None

    if len(entry_args) != 1:
        print("Invalid expression: pipe(...) takes exactly one starting value")
        return None

    math_obj = Math(debug=debug)
    obj = math_obj.pipe(entry_args[0])

    for name, args in calls:
        if name not in math_obj.ops and name not in _PIPE_METHODS:
            print(f"Invalid expression: unknown operation {name!r}")
            return None
        try:
            obj = getattr(obj, name)(*args)
        except Exception as e:
            print(f"Error evaluating {name}(...): {e}")
            return None

    return [
        {"branch": branch, "op": op or "start", "value": value} for op, value, branch in obj.history
    ]

