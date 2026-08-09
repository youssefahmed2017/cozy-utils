import re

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
