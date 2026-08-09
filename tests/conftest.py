import re
import sys

import pytest

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def _strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)


@pytest.fixture
def strip_ansi():
    """Return a helper that removes ANSI escape codes from captured output.

    Several colorizers (`_colorize_file`/`_rich_colorize_file`) split a
    filename in half to paint each half a different color, inserting an
    escape sequence *inside* the name -- so tests that check a filename
    appears in output need the codes stripped first, or the substring check
    never lines up.
    """
    return _strip_ansi


@pytest.fixture
def force_tty(monkeypatch):
    """Return a zero-arg callable that, when invoked *inside the test body*,
    makes `sys.stdout.isatty()` report True from then on.

    `tree`/`search`/`diff`/`read`/`list`'s `as_object` defaults to `None`
    ("auto-detect"), which resolves to True (object/JSON output) under
    plain pytest capture -- capsys's stdout is never a real terminal. A
    CLI-level test (`main([...])`, no `--as-object` flag -- there's no CLI
    way to force `False`) that wants to exercise the pretty-rendering path
    specifically needs to call this, or it silently ends up testing the
    JSON path instead while its assertions coincidentally still pass (JSON
    text often still contains the substring being checked for).

    This has to be a callable the test invokes itself, not a fixture that
    patches `sys.stdout` during its own setup: pytest hands each test phase
    (setup/call/teardown) its own fresh capture object, so a patch applied
    during *this fixture's* setup lands on a `sys.stdout` instance that's
    already gone by the time the test body (the call phase) runs.
    """

    def _apply() -> None:
        monkeypatch.setattr(sys.stdout, "isatty", lambda: True)

    return _apply
