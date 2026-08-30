# Vendored ASCII logos

`toolbox sysinfo` renders one of these next to the system facts.

## `ascii/` — fastfetch logos (vendored verbatim)

The entire `src/logo/ascii/` tree from
[fastfetch](https://github.com/fastfetch-cli/fastfetch), copied unmodified.
Every `<letter>/<name>.txt` is a distro/OS logo; `toolbox sysinfo --logo <name>`
selects one by that name. The files keep fastfetch's `$1`..`$9`
colour-placeholder markup, which `cozy_utils/sysinfo.py` parses at render
time (`_segments`); the per-logo palettes fastfetch stores in the sibling
`*.inc` C tables are mirrored for the common logos in `sysinfo._PALETTES`
and default to a neutral cycle otherwise.

Licensed **MIT** — see `LICENSE.fastfetch`. To refresh: re-clone fastfetch,
re-copy `src/logo/ascii/`, and keep `LICENSE.fastfetch` in sync.

### Locally redrawn (not byte-identical to upstream)

These 13 files were replaced with compact original emblems — upstream's art
for each was just the distro name in a FIGlet font, or a broken shape. A
refresh from fastfetch must re-apply them (source kept in
`bad_logos/how_to_fix/`):

`e/enos` · `g/gobolinux` · `h/hydroos` · `k/kibaos` · `l/linspire` ·
`n/nexalinux` · `o/omnios` · `o/openwrt_old` · `p/peropesis` · `r/redrose` ·
`u/unifi` · `w/wolfos` · `z/zorin`

## `windows-custom.txt` — hand-made

The Windows flag art from this repo's root `ascii.txt`. Part of cozy-utils,
selected with `--logo windows-custom`.
