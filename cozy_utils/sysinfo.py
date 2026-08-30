"""sysinfo.py
`toolbox sysinfo` -- a neofetch/fastfetch-style system summary: an ASCII
logo on the left, a column of `Label: value` facts on the right.

Every fact is collected best-effort: each helper returns `None` (rendered
as a skipped row / a JSON `null`) rather than raising when the underlying
source isn't there, so the command degrades gracefully off Linux instead
of needing a per-platform branch. The Linux path reads `/proc` and
`/etc/os-release` directly (no third-party deps -- `rich` stays the only
runtime dependency); `shutil`/`platform`/`socket`/`getpass` cover what's
portable.

The ASCII logos are fastfetch's own, vendored verbatim under
`cozy_utils/logos/ascii/` (MIT -- see `logos/LICENSE.fastfetch`), including
their `$1..$9` colour-placeholder markup, which `_segments()` parses.
`--logo NAME` picks any of them by fastfetch's name (`arch`, `ubuntu`,
`windows_11`, ...); with no flag `_resolve_logo_name` maps the OS to one
(`/etc/os-release` `ID` on Linux, `windows_11` on `nt`). `windows-custom`
is the hand-made art from the repo's `ascii.txt`; `none` / `--no-ascii`
draws no logo.

`as_object` follows the same `Optional[bool]` / `resolve_as_object`
convention as every other pipe-aware command: object mode emits exactly
one record (all the collected fields) so `toolbox sysinfo | toolbox Select
os,kernel` composes like anything else.
"""

from __future__ import annotations

import getpass
import os
import platform
import re
import shutil
import socket
from importlib import resources
from typing import Callable, Dict, List, Optional, Tuple

from .pipeline import emit_objects, resolve_as_object

# fastfetch bakes `$1`..`$9` colour switches (and `$$` for a literal `$`)
# into its ascii files; the per-logo palettes live in its
# `src/logo/ascii/*.inc` tables. We mirror the palettes for the logos we
# lead with and fall back to a neutral cycle for every other one.
_MARKER = re.compile(r"\$([1-9])|\$\$")
_PALETTES: Dict[str, List[str]] = {
    "arch": ["cyan", "cyan"],
    "arch_small": ["cyan"],
    "linux": ["white", "yellow", "yellow"],
    "windows_11": ["blue", "blue", "blue", "blue"],
    "windows_11_small": ["blue"],
    "windows_10": ["blue", "blue", "blue", "blue"],
    "windows_8": ["cyan", "blue", "yellow", "green"],
    "windows": ["bright_red", "bright_green", "bright_blue", "bright_yellow"],
    "windows-custom": ["blue"],
    # Locally redrawn logos (see bad_logos/): the upstream fastfetch art for
    # these was just the distro name in a FIGlet font, replaced with a
    # compact emblem. Not byte-identical to upstream anymore -- noted in
    # logos/README.md.
    "enos": ["blue", "white"],
    "gobolinux": ["yellow", "red"],
    "hydroos": ["blue", "cyan"],
    "kibaos": ["red", "red"],
    "linspire": ["cyan", "yellow"],
    "omnios": ["blue", "blue"],
    "openwrt_old": ["white", "cyan"],
    "peropesis": ["green", "green"],
    "unifi": ["cyan", "cyan"],
    "wolfos": ["bright_black", "cyan"],
    "zorin": ["blue", "blue"],
    "redrose": ["red", "green"],
    "nexalinux": ["magenta", "white"],
}
_DEFAULT_PALETTE = ["cyan", "blue", "yellow", "green", "magenta", "red", "white"]

# Logos with no art file of their own: they reuse another logo's art with a
# different palette (above). fastfetch draws Windows 10 with the Windows 8
# tiles too -- we split it out so it can be all-blue rather than 4-colour.
_LOGO_ALIASES: Dict[str, str] = {
    "windows_10": "windows_8",
}

# (record key, display label), in render order. The header (user@host) and
# its underline are rendered separately, ahead of these.
_LABELS: List[Tuple[str, str]] = [
    ("os", "OS"),
    ("host", "Host"),
    ("kernel", "Kernel"),
    ("uptime", "Uptime"),
    ("shell", "Shell"),
    ("desktop", "DE"),
    ("terminal", "Terminal"),
    ("cpu", "CPU"),
    ("memory", "RAM"),
    ("swap", "Swap"),
    ("disk", "Disk (/)"),
    ("locale", "Locale"),
]


def _safe(fn: Callable, default=None):
    try:
        return fn()
    except Exception:
        return default


def _format_duration(seconds: float) -> str:
    total = int(seconds)
    days, rem = divmod(total, 86_400)
    hours, rem = divmod(rem, 3_600)
    mins = rem // 60
    parts = []
    if days:
        parts.append(f"{days} day{'s' if days != 1 else ''}")
    if hours:
        parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
    if mins or not parts:
        parts.append(f"{mins} min{'s' if mins != 1 else ''}")
    return ", ".join(parts)


def _human_bytes(n: float) -> str:
    step = 1024.0
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(n) < step or unit == "TiB":
            return f"{int(n)} B" if unit == "B" else f"{n:.2f} {unit}"
        n /= step
    return f"{n:.2f} PiB"  # unreachable, keeps type checkers happy


def _read_kv(path: str) -> Dict[str, str]:
    """Parse a simple `KEY=value` / `KEY: value` file (os-release, meminfo)."""
    data: Dict[str, str] = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            for sep in ("=", ":"):
                if sep in line:
                    key, _, value = line.partition(sep)
                    data[key.strip()] = value.strip().strip('"')
                    break
    return data


def _os_name() -> str:
    pretty = _safe(lambda: _read_kv("/etc/os-release").get("PRETTY_NAME"))
    machine = platform.machine()
    if pretty:
        return f"{pretty} {machine}".strip()
    return f"{platform.system()} {platform.release()} {machine}".strip()


def _kernel() -> Optional[str]:
    joined = " ".join(p for p in (platform.system(), platform.release()) if p)
    return joined or None


def _uptime() -> Optional[str]:
    try:
        with open("/proc/uptime", "r", encoding="utf-8") as f:
            return _format_duration(float(f.read().split()[0]))
    except (OSError, ValueError):
        return None


def _shell() -> Optional[str]:
    sh = os.environ.get("SHELL") or os.environ.get("COMSPEC")
    return os.path.basename(sh) if sh else None


def _desktop() -> Optional[str]:
    return (
        os.environ.get("XDG_CURRENT_DESKTOP")
        or os.environ.get("DESKTOP_SESSION")
        or None
    )


def _terminal() -> Optional[str]:
    return os.environ.get("TERM_PROGRAM") or os.environ.get("TERM") or None


def _cpu() -> Optional[str]:
    try:
        with open("/proc/cpuinfo", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("model name"):
                    name = line.split(":", 1)[1].strip()
                    cores = os.cpu_count()
                    return f"{name} ({cores})" if cores else name
    except OSError:
        pass
    return platform.processor() or None


def _meminfo_bytes() -> Dict[str, int]:
    raw = _read_kv("/proc/meminfo")  # values look like "16337844 kB"
    out: Dict[str, int] = {}
    for key, value in raw.items():
        try:
            out[key] = int(value.split()[0]) * 1024
        except (ValueError, IndexError):
            continue
    return out


def _memory() -> Optional[str]:
    mem = _safe(_meminfo_bytes) or {}
    total, avail = mem.get("MemTotal"), mem.get("MemAvailable")
    if total and avail is not None:
        return f"{_human_bytes(total - avail)} / {_human_bytes(total)}"
    return None


def _swap() -> Optional[str]:
    mem = _safe(_meminfo_bytes) or {}
    total, free = mem.get("SwapTotal"), mem.get("SwapFree")
    if total and free is not None:
        return f"{_human_bytes(total - free)} / {_human_bytes(total)}"
    return None


def _disk_root() -> Optional[str]:
    try:
        usage = shutil.disk_usage(os.path.abspath(os.sep))
    except OSError:
        return None
    pct = round(usage.used / usage.total * 100) if usage.total else 0
    return f"{_human_bytes(usage.used)} / {_human_bytes(usage.total)} ({pct}%)"


def _locale() -> Optional[str]:
    return os.environ.get("LANG") or os.environ.get("LC_ALL") or None


def collect() -> Dict[str, object]:
    """Every fact `sysinfo` knows, as one flat dict. Missing facts are
    `None` rather than absent, so the record shape is stable across
    machines (a piped `toolbox sysinfo | toolbox Select swap` never sees a
    KeyError)."""
    return {
        "user": _safe(getpass.getuser),
        "host": _safe(socket.gethostname),
        "os": _os_name(),
        "kernel": _kernel(),
        "uptime": _uptime(),
        "shell": _shell(),
        "desktop": _desktop(),
        "terminal": _terminal(),
        "cpu": _cpu(),
        "memory": _memory(),
        "swap": _swap(),
        "disk": _disk_root(),
        "locale": _locale(),
    }


# ── logo loading & colour markup ────────────────────────────────────────


def _logos_root():
    return resources.files("cozy_utils") / "logos"


def _resolve_logo_name(explicit: Optional[str], info: Dict[str, object]) -> Optional[str]:
    """`None` -> auto-detect from the OS; `"none"` -> no logo; anything
    else is taken as a fastfetch logo name verbatim."""
    if explicit == "none":
        return None
    if explicit:
        return explicit
    if os.name == "nt":
        return "windows_11"
    distro = _safe(lambda: _read_kv("/etc/os-release").get("ID", "").lower().strip())
    return distro or "linux"


def _logo_path(name: str):
    """Locate `<name>.txt`: `windows-custom` is our own file at the logos
    root, everything else is one of fastfetch's under `logos/ascii/<letter>/`
    (checked directly first, then across every letter dir as a fallback)."""
    root = _logos_root()
    if name == "windows-custom":
        p = root / "windows-custom.txt"
        return p if p.is_file() else None

    name = _LOGO_ALIASES.get(name, name)
    ascii_root = root / "ascii"
    direct = ascii_root / name[0].lower() / f"{name}.txt"
    if direct.is_file():
        return direct
    for letter in ascii_root.iterdir():
        if letter.is_dir():
            cand = letter / f"{name}.txt"
            if cand.is_file():
                return cand
    return None


def _load_logo(name: Optional[str]) -> Tuple[str, List[str]]:
    """Return `(art, palette)` for `name` -- `("", default palette)` when
    `name` is falsy or unknown, so callers never branch on 'no logo'."""
    if not name:
        return "", _DEFAULT_PALETTE
    path = _safe(lambda: _logo_path(name))
    if path is None:
        return "", _DEFAULT_PALETTE
    art = _safe(lambda: path.read_text(encoding="utf-8"), default="") or ""
    return art, _PALETTES.get(name, _DEFAULT_PALETTE)


def _segments(line: str, palette: List[str]) -> List[Tuple[str, Optional[str]]]:
    """Split one logo line into `(text, colour)` runs, applying fastfetch's
    `$N` colour switches (`$$` -> literal `$`). A line with no markers is a
    single run in the palette's first colour."""
    out: List[Tuple[str, Optional[str]]] = []
    idx = 0
    pos = 0
    buf: List[str] = []

    def colour() -> Optional[str]:
        if not palette:
            return None
        return palette[idx] if idx < len(palette) else palette[-1]

    def flush() -> None:
        text = "".join(buf)
        buf.clear()
        if text:
            out.append((text, colour()))

    for m in _MARKER.finditer(line):
        buf.append(line[pos : m.start()])
        if m.group(0) == "$$":
            buf.append("$")
        else:
            flush()
            idx = int(m.group(1)) - 1
        pos = m.end()
    buf.append(line[pos:])
    flush()
    return out


def _logo_lines(art: str) -> List[str]:
    return art.strip("\n").splitlines() if art.strip() else []


def _info_rows(info: Dict[str, object]) -> List[Tuple[str, str]]:
    return [(label, str(info[key])) for key, label in _LABELS if info.get(key) is not None]


def _render_rich(info: Dict[str, object], art: str, palette: List[str]) -> None:
    from rich.console import Console
    from rich.table import Table
    from rich.text import Text

    accent = palette[0] if palette else "cyan"
    header = f"{info.get('user')}@{info.get('host')}"

    right: List[Text] = [
        Text(header, style=f"bold {accent}"),
        Text("-" * len(header), style="dim"),
    ]
    right += [
        Text.assemble((f"{label}: ", f"bold {accent}"), (value, ""))
        for label, value in _info_rows(info)
    ]

    left: List[Text] = []
    for line in _logo_lines(art):
        t = Text()
        for text, colour in _segments(line, palette):
            t.append(text, style=f"bold {colour}" if colour else "bold")
        left.append(t)

    if not left:
        console = Console(force_terminal=True, color_system="truecolor")
        for line in right:
            console.print(line)
        return

    table = Table(show_header=False, box=None, padding=(0, 3, 0, 0))
    table.add_column(no_wrap=True)
    table.add_column(no_wrap=True)
    for i in range(max(len(left), len(right))):
        table.add_row(
            left[i] if i < len(left) else "",
            right[i] if i < len(right) else "",
        )

    # Size the console to the content so a wide logo is never clipped to
    # the host terminal's width (Rich would otherwise truncate with an
    # ellipsis given `no_wrap`).
    art_w = max((line.cell_len for line in left), default=0)
    text_w = max((t.cell_len for t in right), default=0)
    width = art_w + 3 + text_w + 8
    Console(force_terminal=True, color_system="truecolor", width=width).print(table)


def _render_plain(info: Dict[str, object], art: str, palette: List[str]) -> None:
    from .helpers import customize

    lines = _logo_lines(art)
    if lines:
        for line in lines:
            print(
                "".join(
                    customize(fg=colour, styles=["bold"], text=text)
                    for text, colour in _segments(line, palette)
                )
            )
        print()

    header = f"{info.get('user')}@{info.get('host')}"
    print(customize(styles=["bold"], text=header))
    print("-" * len(header))
    for label, value in _info_rows(info):
        print(f"{customize(styles=['bold'], text=label)}: {value}")


def system_info(
    as_object: Optional[bool] = None,
    logo: Optional[str] = None,
    no_ascii: bool = False,
) -> None:
    """`toolbox sysinfo`. Prints the logo+facts panel on a terminal, or a
    single JSON-Lines record (all `collect()` fields) when piped/redirected
    or given `--as-object`. `logo` is any fastfetch logo name,
    `"windows-custom"`, `"none"`, or `None` to auto-detect from the OS;
    `no_ascii` forces `"none"`."""
    info = collect()

    if resolve_as_object(as_object):
        emit_objects([info])
        return

    name = _resolve_logo_name("none" if no_ascii else logo, info)
    art, palette = _load_logo(name)
    try:
        _render_rich(info, art, palette)
    except ImportError:
        _render_plain(info, art, palette)
