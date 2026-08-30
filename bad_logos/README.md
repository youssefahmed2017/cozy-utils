# bad_logos/

Logos from the vendored fastfetch set (`cozy_utils/logos/ascii/`) that read
poorly at terminal size. These are **copies** — the originals are untouched
and `toolbox sysinfo --logo <name>` still uses them. This folder is a
review/rework area, outside the Python package (not shipped in the wheel).

Reviewed against: broken alignment / ragged · unrecognizable as the brand ·
poor contrast or proportions. (Small-but-fine logos were left alone — size
alone was not a disqualifier.)

## Flagged

### Name spelled out in block text, not an icon
These aren't logos so much as the OS name in a FIGlet-style font — wide,
low-information, and they don't depict a mark.

| file | notes |
|------|-------|
| `enos.txt` | "ENOS" in figlet, 35×6 |
| `gobolinux.txt` | "Gobo" in figlet, 26×6 |
| `hydroos.txt` | "HydroOS" in figlet, 44×8 — widest of the set |
| `kibaos.txt` | "KibaOS" in figlet, 32×5 + a trailing blank row |
| `linspire.txt` | "Linspire" in an `M`-stroke banner font, 63 cols wide |
| `omnios.txt` | "OMNIOS community edition" in figlet, 33×8 |
| `openwrt_old.txt` | "OpenWrt" in two stacked figlet words |
| `peropesis.txt` | "PEROPESIS" in `#` block letters, 48 cols wide |
| `unifi.txt` | "UniFi" in figlet, 30×6 |
| `wolfos.txt` | "WolfOS" in figlet, 34×5 + trailing whitespace |

### Broken / ragged shape
| file | notes |
|------|-------|
| `zorin.txt` | 4 fully-blank rows inside the art fracture the ring shape |
| `redrose.txt` | garbled — doesn't resolve into a rose or any recognizable form |
| `nexalinux.txt` | blank leading row + every line right-padded with spaces; the burst shape itself is OK but the file is sloppy |

## Rework — done, adopted

All 13 were redrawn as compact original emblems in `how_to_fix/` and
**adopted into the package** — the files in `cozy_utils/logos/ascii/<letter>/`
now hold the redrawn art, each with a palette in `sysinfo._PALETTES`. The
copies here (`../<name>.txt`) are kept as the "before"; `how_to_fix/README.md`
documents each design.

Because these 13 no longer match upstream fastfetch, a re-vendor from
fastfetch must re-apply them from `how_to_fix/` (also noted in
`cozy_utils/logos/README.md`).
