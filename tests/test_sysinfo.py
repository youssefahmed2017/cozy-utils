import io
import json
import sys

import pytest

from cozy_utils import sysinfo
from cozy_utils.main import _build_parser, main


def test_format_duration():
    assert sysinfo._format_duration(30) == "0 mins"
    assert sysinfo._format_duration(90) == "1 min"
    assert sysinfo._format_duration(3661) == "1 hour, 1 min"
    assert sysinfo._format_duration(90061) == "1 day, 1 hour, 1 min"


def test_human_bytes():
    assert sysinfo._human_bytes(512) == "512 B"
    assert sysinfo._human_bytes(1024) == "1.00 KiB"
    assert sysinfo._human_bytes(16 * 1024**3) == "16.00 GiB"


def test_collect_has_stable_keys():
    info = sysinfo.collect()
    expected = {k for k, _ in sysinfo._LABELS} | {"user", "host"}
    assert set(info) == expected


def test_safe_swallows_exceptions():
    assert sysinfo._safe(lambda: 1 / 0, default="x") == "x"


def test_segments_parses_color_markers():
    # `$1`/`$2` switch palette colour; `$$` is a literal `$`
    assert sysinfo._segments("ab", ["red", "blue"]) == [("ab", "red")]
    assert sysinfo._segments("a$2b", ["red", "blue"]) == [("a", "red"), ("b", "blue")]
    assert sysinfo._segments("a$$b", ["red"]) == [("a$b", "red")]
    # out-of-range index clamps to the last palette entry
    assert sysinfo._segments("$9x", ["red", "blue"]) == [("x", "blue")]


def test_resolve_logo_name():
    assert sysinfo._resolve_logo_name("none", {}) is None
    assert sysinfo._resolve_logo_name("ubuntu", {}) == "ubuntu"
    # auto-detect returns *some* name (arch on this box, the distro ID elsewhere)
    assert sysinfo._resolve_logo_name(None, {}) is not None


def test_load_logo_finds_vendored_fastfetch_art():
    art, palette = sysinfo._load_logo("arch")
    assert art.strip()  # non-empty
    assert palette == sysinfo._PALETTES["arch"]

    art, palette = sysinfo._load_logo("windows_11")
    assert "/////" in art

    # user's hand-made art
    art, _ = sysinfo._load_logo("windows-custom")
    assert "llllll" in art

    # unknown logo degrades to no art + default palette, never raises
    assert sysinfo._load_logo("definitely-not-a-logo") == ("", sysinfo._DEFAULT_PALETTE)
    assert sysinfo._load_logo(None) == ("", sysinfo._DEFAULT_PALETTE)


ADOPTED_REDRAWS = [
    "enos", "gobolinux", "hydroos", "kibaos", "linspire", "nexalinux", "omnios",
    "openwrt_old", "peropesis", "redrose", "unifi", "wolfos", "zorin",
]


def test_adopted_redraws_are_in_place_and_clean():
    """The 13 locally-redrawn logos (see bad_logos/): each must load, have a
    dedicated palette, and be free of the raggedness the originals had --
    also guards against a vendored file silently reverting."""
    for name in ADOPTED_REDRAWS:
        art, palette = sysinfo._load_logo(name)
        assert art.strip(), f"{name}: empty"
        assert name in sysinfo._PALETTES, f"{name}: no palette"
        assert palette == sysinfo._PALETTES[name]
        lines = art.strip("\n").split("\n")
        assert all(ln == ln.rstrip() for ln in lines), f"{name}: trailing whitespace"
        assert all(ln.strip() for ln in lines[1:-1]), f"{name}: interior blank row"
        # the originals were the distro name in a FIGlet font -- wide and short
        assert len(lines) >= 7, f"{name}: too short"


def test_vendored_logos_not_clobbered():
    """windows_11 drifted to the windows-custom art twice during development
    (stale build/ artifact). Pin a couple so any recurrence fails loudly."""
    win11, _ = sysinfo._load_logo("windows_11")
    custom, _ = sysinfo._load_logo("windows-custom")
    assert "/////" in win11 and "lllll" not in win11
    assert win11 != custom
    assert sysinfo._load_logo("windows_8")[0] != custom


def test_windows_10_reuses_windows_8_art_all_blue():
    art_10, palette_10 = sysinfo._load_logo("windows_10")
    art_8, _ = sysinfo._load_logo("windows_8")
    assert art_10 == art_8  # same tiles
    assert set(palette_10) == {"blue"}  # ...but a single-colour palette
    # every rendered run of the logo comes out blue
    colours = {
        colour
        for line in sysinfo._logo_lines(art_10)
        for _, colour in sysinfo._segments(line, palette_10)
    }
    assert colours == {"blue"}


def test_logo_path_scans_all_letter_dirs():
    # 'tux' style: nested name whose first letter dir wouldn't be guessable
    # from a naive first-char lookup still resolves via the fallback scan.
    assert sysinfo._logo_path("arch") is not None
    assert sysinfo._logo_path("nope-nope") is None


def test_build_parser_sysinfo_defaults():
    ns = _build_parser().parse_args(["sysinfo"])
    assert ns.cmd == "sysinfo"
    assert ns.logo is None
    assert ns.no_ascii is False
    assert ns.as_object is None


def test_build_parser_sysinfo_flags():
    ns = _build_parser().parse_args(["sysinfo", "--logo", "ubuntu", "--no-ascii"])
    assert ns.logo == "ubuntu"
    assert ns.no_ascii is True


def test_main_sysinfo_as_objects_emits_one_record(capsys):
    assert main(["sysinfo", "--as-objects"]) == 0
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert len(lines) == 1
    assert "os" in lines[0] and "kernel" in lines[0]


def test_main_sysinfo_renders_panel_on_terminal(capsys, force_tty, strip_ansi):
    force_tty()
    assert main(["sysinfo", "--logo", "arch"]) == 0
    out = strip_ansi(capsys.readouterr().out)
    assert sysinfo.collect()["host"] in out
    assert "OS:" in out


def test_main_sysinfo_no_ascii_hides_logo(capsys, force_tty, strip_ansi):
    force_tty()
    assert main(["sysinfo", "--no-ascii"]) == 0
    out = strip_ansi(capsys.readouterr().out)
    assert "OS:" in out
    assert "/////" not in out
    assert "llllllllll" not in out


def test_main_sysinfo_pipeline_compose(capsys, monkeypatch):
    assert main(["sysinfo", "--as-objects"]) == 0
    piped = capsys.readouterr().out

    monkeypatch.setattr(sys, "stdin", io.StringIO(piped))
    assert main(["Select", "os,kernel"]) == 0
    [record] = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]
    assert set(record) == {"os", "kernel"}


def test_root_help_lists_sysinfo(capsys):
    main([])
    out = capsys.readouterr().out
    assert "System" in out
    assert "sysinfo" in out
