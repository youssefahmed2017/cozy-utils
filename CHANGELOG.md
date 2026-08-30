# Changelog

All notable changes to this project are documented here. The format is based
on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **`toolbox sysinfo`** — a neofetch/fastfetch-style system summary: an ASCII
  logo beside a column of `Label: value` facts, or one record when piped.
  `--logo NAME` selects any of the ~500 vendored fastfetch logos (MIT),
  `--no-ascii` hides it. Windows 10 and a hand-made `windows-custom` logo are
  included; 13 low-quality logos were locally redrawn.
- **Inspection commands** that emit one record per file/entry:
  - `toolbox hash [path]` — `sha256`/`md5`/`sha1`/`sha512`/`blake2b` digests
    (`-a`), plus `-c FILE` to verify a `sha256sum`-format checksum file.
  - `toolbox count [path]` — `wc`-style line/word/char/byte counts.
  - `toolbox disk [path]` — `du` (recursive sizes, largest first, `-d`/`-s`)
    or `df` (`--filesystems`).
  - `toolbox env [glob]` — environment variables as `{name, value}` records.
- **Object pipeline verbs**: `Group-By` (with `--measure` / `--items`),
  `Distinct`, `ConvertTo` / `ConvertFrom` (csv/tsv/json/table), `Format-List`.
- **`toolbox --version` / `-V`.**
- **`--render` / `-R`** on every read command — force the human view even
  when piped (`toolbox tree --render | less -R`); colour survives the pipe.
- **GNU short flags** across the board: `search -iEwvlcC -m`, `tree -Ldf`,
  `list -lrtS`, `read -Nn`, `diff -yN`, `hash -ac`, `disk -ds`, `remove -f`,
  `copy`/`move -t`, `Sort-By -dr`, `Group-By -m`, cross-cutting `-o`/`-R`.
  GNU-style bundling works (`toolbox search -iw pat`).
- Byte columns render as `12.4 MB` in table views (raw integers stay in the
  piped JSON Lines, so `Where`/`Sort-By`/`Measure` still compare numbers).
- Optional shell completion via `shtab`: `toolbox --print-completion bash`
  (`pip install cozy-utils[completion]`).

### Fixed

- `diff`'s no-line-numbers panel-width test (stale box-drawing character).

## [0.1.0]

Initial toolbox: `tree`, `search`, `diff`, `read`, `list`, `remove`, `copy`,
`move`, `make`, `math`, and the `Where` / `Sort-By` / `Select` / `Select-First`
/ `Select-Last` / `Measure` object pipeline with universal piped-stdout
auto-detection and a custom Rich help renderer.
