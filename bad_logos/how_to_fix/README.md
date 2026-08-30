# how_to_fix/

Redrawn replacements for the flagged logos — same filename as in
`../`. Each is an original composition: a compact emblem instead of the
distro name spelled out in a FIGlet font (or, for `zorin` / `redrose` /
`nexalinux`, a clean version of a broken shape). All are ≤ 11 rows,
right-edge aligned, no trailing whitespace, no stray blank rows.

Colour markers (`$1` base, `$2` accent) are in place. Suggested palettes
for `sysinfo._PALETTES`:

| logo | design | palette |
|------|--------|---------|
| `enos` | block **E** in a rounded badge | `["blue", "white"]` |
| `gobolinux` | three nested boxes → its nested-hierarchy filesystem | `["yellow", "red"]` |
| `hydroos` | a single water drop with an inner highlight | `["blue", "cyan"]` |
| `kibaos` | two fangs converging (*kiba* = fang) | `["red", "red"]` |
| `linspire` | a four-point spark (*inspire*) | `["cyan", "yellow"]` |
| `omnios` | a clean ring / **O** (*omni*) | `["blue", "blue"]` |
| `openwrt_old` | a router emitting signal waves | `["white", "cyan"]` |
| `peropesis` | a compact block **P** monogram | `["green", "green"]` |
| `unifi` | two links merging into one **U** (*unify*) | `["cyan", "cyan"]` |
| `wolfos` | a wolf head | `["bright_black", "cyan"]` |
| `zorin` | clean concentric rings (repairs the 4 blank rows) | `["blue", "blue"]` |
| `redrose` | a simple rose — bloom, stem, leaves | `["red", "green"]` |
| `nexalinux` | an **N** inside a hexagon (repairs the padding/blank row) | `["magenta", "white"]` |

## Adopting one

These live outside the package and aren't wired in. To use one:

```bash
# replace the vendored original (letter dir matches the first letter)
cp bad_logos/how_to_fix/enos.txt cozy_utils/logos/ascii/e/enos.txt
```

Then add its palette to `_PALETTES` in `cozy_utils/sysinfo.py` (otherwise
it renders with the neutral default cycle), and check it:

```bash
python -c "import sys; sys.stdout.isatty=lambda:True
from cozy_utils.main import main; main(['sysinfo','--logo','enos'])"
```

Note: replacing a vendored file means that logo is no longer byte-identical
to upstream fastfetch — worth a line in `cozy_utils/logos/README.md` if you
adopt several.
