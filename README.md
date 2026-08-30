# cozy-utils

> A GNU-coreutils-style CLI toolbox written in Python — ANSI color, Rich
> rendering, and a PowerShell-flavored object pipeline, all behind a single
> `toolbox` command.

`ls` gives you plain white text. `grep` gives you plain white text. `cozy-utils`
gives you color, icons, syntax highlighting, **and** a structured object pipeline
you can filter / sort / group — and it picks which one to show based on whether
you're piping.

```console
$ toolbox tree              # a colored tree on your terminal
$ toolbox tree | jq         # …the same command emits JSON Lines when piped
```

**Requires:** Python 3.10+ · [rich](https://github.com/Textualize/rich)

---

## Install

Not on PyPI. Install from the repo:

```bash
pip install "git+https://github.com/youssefahmed2017/cozy-utils.git"
```

or from a clone (use `-e` for a live checkout):

```bash
git clone https://github.com/youssefahmed2017/cozy-utils.git
cd cozy-utils
pip install -e .
```

Either way the `toolbox` command lands on your `PATH`:

```bash
toolbox --help
toolbox --version        # or -V
```

**Shell completion** (optional — `pip install "cozy-utils[completion]"` for `shtab`):

```bash
toolbox --print-completion bash | sudo tee /etc/bash_completion.d/toolbox
toolbox --print-completion zsh  > "${fpath[1]}/_toolbox"
```

---

## The two-faced output model

Every *read* command has two output modes and picks automatically:

| stdout is… | you get |
|---|---|
| a terminal | the colored human view (tree, table, syntax-highlighted diff…) |
| a pipe or file | **JSON Lines** — one record per line, ready for the pipeline or `jq` |

Force it either way:

- `--as-object` / `-o` — records even on a terminal
- `--render` / `-R` — the colored view even through a pipe (`toolbox tree -R | less -R`); color survives

The pipeline verbs (`Where`, `Sort-By`, `Group-By`, …) read those JSON Lines
from stdin, transform them, and emit the same format — so a chain renders a
human-readable table only at whichever end lands on a real terminal.

Flags follow GNU wherever GNU has a letter (`search -i`, `diff -y`, `hash -c`,
`du -d`, `rm -f`) and bundle GNU-style (`toolbox search -iw pat`); long flags
also take unambiguous prefixes (`Sort-By --desc`).

---

## Cheat sheet

| you want… | GNU | PowerShell | cozy-utils |
|---|---|---|---|
| list a dir | `ls -lah` | `Get-ChildItem` | `toolbox list -la` |
| recursive tree | `tree -L 2` | — | `toolbox tree -L 2` |
| search text | `grep -rin` | `Select-String` | `toolbox search -i pat` |
| show a file | `cat -n` | `Get-Content` | `toolbox read` |
| diff files | `diff -u` / `diff -y` | `Compare-Object` | `toolbox diff` / `-y` |
| checksums | `sha256sum` | `Get-FileHash` | `toolbox hash` |
| line counts | `wc -l` | `Measure-Object -Line` | `toolbox count` |
| disk usage | `du -sh *` | `Get-Volume` | `toolbox disk` / `-s` |
| env vars | `printenv` | `gci Env:` | `toolbox env` |
| filter rows | `awk '$3>1000'` | `Where-Object` | `… \| toolbox Where size --gt 1000` |
| sort rows | `sort -k3 -rn` | `Sort-Object` | `… \| toolbox Sort-By size -r` |
| group + count | `sort \| uniq -c` | `Group-Object` | `… \| toolbox Group-By ext` |
| dedupe | `sort -u` | `Get-Unique` | `… \| toolbox Distinct path` |
| aggregate | `awk '{s+=$3}END{print s}'` | `Measure-Object -Sum` | `… \| toolbox Measure size` |
| to CSV | — | `ConvertTo-Csv` | `… \| toolbox ConvertTo csv` |
| pretty sysinfo | `neofetch` | `Get-ComputerInfo` | `toolbox sysinfo` |

---

## Commands

### File Tools

#### `toolbox list [path]`
List directory contents with colors and icons — like `ls` but readable.

```bash
toolbox list
toolbox list ./src
toolbox list -l                     # --long: mode/size/modified table (like `ls -l`)
toolbox list -lS                    # long, sorted by size (like `ls -lS`)
toolbox list -lrt                   # long, oldest first (by mtime, reversed)
toolbox list --as-object | toolbox Sort-By size -r
```

`-t` sorts by mtime (newest first), `-S` by size (largest first), `-r` reverses.

---

#### `toolbox tree [path]`
Print a full directory tree — like `tree /F` in PowerShell.

```bash
toolbox tree
toolbox tree ./my-project
toolbox tree -L 2                   # descend at most 2 levels (like `tree -L`)
toolbox tree -d                     # directories only (like `tree -d`)
toolbox tree -f                     # label entries with their full path
toolbox tree --no-connectors
```

Respects `.gitignore` by default. Pipe it into the object pipeline:
```bash
toolbox tree --as-object | toolbox Where size --gt 10000
```

---

#### `toolbox search <pattern> [path]`
Search files for a pattern with syntax-highlighted results — like `grep` but pretty.

```bash
toolbox search "def main"
toolbox search "TODO" ./src
toolbox search "error" -i           # --ignore-case
toolbox search "^\d+" -E            # --regex
toolbox search "main" -w            # --word: whole word only (like `grep -w`)
toolbox search "TODO" -v            # --invert: non-matching lines (like `grep -v`)
toolbox search "TODO" -l            # --files-with-matches: just filenames, for xargs
toolbox search "TODO" -c            # --count: {path, count} per file
toolbox search "raise" -C 2         # --context: 2 lines around each match
toolbox search "import" -m 3        # --max-per-file
toolbox search -iw "todo" ./src     # short flags bundle, GNU-style
```

Pipe into the object pipeline:
```bash
toolbox search "TODO" --as-object | toolbox Measure line
```

---

#### `toolbox read <path>`
Print a file with full syntax highlighting and line numbers — like `cat` but readable.

```bash
toolbox read main.py
toolbox read README.md -N          # --no-line-numbers
toolbox read app.py -n 20          # --first (like `head -n 20`)
toolbox read app.py --last 10
```

---

#### `toolbox diff <file_a> <file_b>`
Show a syntax-highlighted diff between two files.

```bash
toolbox diff old.py new.py
toolbox diff old.py new.py -y        # --side-by-side (like `diff -y`)
toolbox diff old.py new.py -N        # --no-line-numbers
```

---

### Inspection

Like `list`/`tree`, these emit one record per file when piped — compose them
with `Where`/`Sort-By`/`Group-By`/`Measure`.

#### `toolbox hash [path]`
Hash files — like `sha256sum` / `Get-FileHash`.

```bash
toolbox hash ./dist
toolbox hash file.iso -a md5                   # --algo
toolbox hash ./release -c SHA256SUMS           # --check (like `sha256sum -c`), exit 1 on mismatch
```

Algorithms: `sha256` (default), `md5`, `sha1`, `sha512`, `blake2b`.

#### `toolbox count [path]`
Count lines / words / chars / bytes per text file — like `wc`.

```bash
toolbox count ./src
toolbox count ./src | toolbox Measure lines                       # total LOC
toolbox count ./src | toolbox Sort-By lines --descending | toolbox Select-First 5
```

#### `toolbox disk [path]`
Directory sizes (`du`) or filesystem usage (`df`).

```bash
toolbox disk ~
toolbox disk ~ | toolbox Sort-By size -r | toolbox Select-First 10
toolbox disk ./project -d 2                     # --depth (like `du -d 2`)
toolbox disk ./project -s                       # --summarize: just the total (like `du -s`)
toolbox disk --filesystems                      # df: mount, size, used, use_pct
```

Rows are recursive totals, **sorted largest first** (like `du | sort -rh`); a `.` grand-total row comes last.

#### `toolbox env [glob]`
Environment variables as `{name, value}` records — like `printenv` / `Get-ChildItem Env:`.

```bash
toolbox env
toolbox env "XDG_*"
toolbox env | toolbox Where value --like "*python*"
```

---

### File Management

#### `toolbox copy <src> --to <dest>`
Copy a file or directory.

```bash
toolbox copy config.json --to config.backup.json
toolbox copy ./src --to ./src_backup
```

---

#### `toolbox move <src> --to <dest>`
Move or rename a file or directory.

```bash
toolbox move old_name.py --to new_name.py
toolbox move ./build --to ./dist
```

---

#### `toolbox make file <path>`
Create an empty file, including any missing parent directories.

```bash
toolbox make file notes.txt
toolbox make file src/utils/helpers.py
```

---

#### `toolbox make dir <path>`
Create a directory, including any missing parents.

```bash
toolbox make dir ./output/results
```

---

#### `toolbox remove <path...>`
Remove files or directories. Asks for confirmation before deleting a non-empty directory.

```bash
toolbox remove old_file.txt
toolbox remove ./build -f                       # --force (like `rm -f`)
toolbox remove ./dist -f --without .gitkeep
```

Options:
- `-f`, `--force` — recursively remove non-empty directories without asking
- `--without <name>` — preserve specific top-level entries when using `--force` (repeatable)

---

### Object Pipeline

cozy-utils has a **PowerShell-style object pipeline**. Commands with `--as-object` (or when piped) emit JSON Lines records instead of pretty output. You can then filter, sort, and aggregate them with pipeline commands.

Byte counts (`size`, `used`, …) render as `12.4 MB` in the on-screen table but stay raw integers in the piped JSON Lines, so `Where`/`Sort-By`/`Measure` still compare numbers. To page the *table* instead of the records, end the chain with `toolbox ConvertTo table` (or use `--render` on a single command).

#### `toolbox Where <field> <op> <value>`
Filter records by a condition.

```bash
toolbox list --as-object | toolbox Where size --gt 1000
toolbox tree --as-object | toolbox Where name --like "*.py"
toolbox search "TODO" --as-object | toolbox Where line --lt 50
```

Operators: `--gt`, `--ge`, `--lt`, `--le`, `--eq`, `--ne`, `--like` (glob)

---

#### `toolbox Sort-By <fields>`
Sort records by one or more fields.

```bash
toolbox list --as-object | toolbox Sort-By size
toolbox list --as-object | toolbox Sort-By size -r      # --descending (or -d)
toolbox list --as-object | toolbox Sort-By name,size
```

---

#### `toolbox Group-By <field>`
Group records by a field — like `Group-Object` (or `sort | uniq -c`). One
record per group, ordered by key.

```bash
toolbox tree --as-object | toolbox Group-By mode                     # {key, count}
toolbox list --as-object | toolbox Group-By name --measure size      # + sum/avg/min/max per group
toolbox search "TODO" --as-object | toolbox Group-By path --items
```

---

#### `toolbox Distinct <fields>`
Drop duplicate records, keeping the first of each — like `DISTINCT` / `uniq`
(but no need to sort first). `Distinct *` keys on the whole record.

```bash
toolbox tree --as-object | toolbox Distinct name
toolbox search "import" --as-object | toolbox Distinct path      # which files import anything
```

---

#### `toolbox ConvertTo <csv|tsv|json|table>` / `toolbox ConvertFrom <csv|tsv|json>`
Bridge the object pipeline to/from other formats — like `ConvertTo-Csv` /
`Import-Csv`.

```bash
toolbox list --as-object | toolbox ConvertTo csv > files.csv
toolbox disk ~ --as-object | toolbox ConvertTo json | jq '.[0]'
cat data.csv | toolbox ConvertFrom csv | toolbox Where size --gt 1000
```

---

#### `toolbox Format-List`
Render records as a tall `Field : value` list, one per line — like
`Format-List`. For records too wide for the auto table.

```bash
toolbox sysinfo --as-object | toolbox Format-List
toolbox hash ./dist --as-object | toolbox Format-List
```

---

#### `toolbox Select <fields>`
Project records to specific fields only.

```bash
toolbox list --as-object | toolbox Select name,size
toolbox tree --as-object | toolbox Select name,path
```

---

#### `toolbox Select-First <n>`
Keep only the first N records.

```bash
toolbox list --as-object | toolbox Sort-By size --descending | toolbox Select-First 5
```

---

#### `toolbox Select-Last <n>`
Keep only the last N records.

```bash
toolbox list --as-object | toolbox Sort-By modified | toolbox Select-Last 3
```

---

#### `toolbox Measure <field>`
Aggregate a numeric field: count, sum, average, min, max.

```bash
toolbox list --as-object | toolbox Measure size
toolbox search "TODO" --as-object | toolbox Measure line
```

---

### Math

#### `toolbox math <expression>`
Evaluate a Pipe/Math expression with a chainable API.

```bash
toolbox math "pipe(5).add(1).mul(2)"
toolbox math "pipe(100).sub(20).div(4)"
```

Supports unit conversions:
```bash
toolbox math "pipe(5).convert('km', 'm')"
toolbox math "pipe(100).convert('c', 'f')"
toolbox math "pipe(1).convert('gb', 'mb')"
```

---

### System

#### `toolbox sysinfo`
Show system information beside an ASCII logo — neofetch/fastfetch style.

```bash
toolbox sysinfo
toolbox sysinfo --logo ubuntu
toolbox sysinfo --logo windows-custom
toolbox sysinfo --no-ascii
toolbox sysinfo --as-object | toolbox Select os,kernel,uptime
```

`--logo NAME` takes any [fastfetch](https://github.com/fastfetch-cli/fastfetch)
logo name (`arch`, `ubuntu`, `windows_11`, …), `windows_10` (the Windows 8
tiles in all-blue), `windows-custom` (hand-made), or `none`. With no flag the logo is auto-detected from the OS. Facts are
collected best-effort — anything unavailable on the host is simply omitted.

The ASCII logos under `cozy_utils/logos/ascii/` are fastfetch's own,
vendored verbatim under the MIT license (see `cozy_utils/logos/LICENSE.fastfetch`).

---

## Full examples

### 1. What's eating my home directory?

```console
$ toolbox disk ~ | toolbox Sort-By size -r | toolbox Select-First 5
╭──────────────┬──────────┬────────╮
│ Path         │     Size │  Files │
├──────────────┼──────────┼────────┤
│ .cache       │  4.2 GB  │  38194 │
│ Videos       │  2.9 GB  │     47 │
│ .local       │  1.1 GB  │  22087 │
│ Downloads    │  812 MB  │    355 │
│ Projects     │  486 MB  │   9120 │
╰──────────────┴──────────┴────────╯
```

The table shows on your terminal; drop `| less -R` in and each stage would
have been JSON Lines until the last.

### 2. Lines of code

```console
$ toolbox count ./src | toolbox Measure lines
{"field": "lines", "count": 214, "sum": 48123, "average": 224.9, "min": 1, "max": 1902}

$ toolbox count ./src -o | toolbox Where path --like "*.py" | toolbox Measure lines
{"field": "lines", "count": 96, "sum": 21044, "average": 219.2, "min": 3, "max": 1902}
```

### 3. The 10 biggest Python files in a project

```bash
toolbox tree -o \
  | toolbox Where name --like "*.py" \
  | toolbox Sort-By size -r \
  | toolbox Select name,path,size \
  | toolbox Select-First 10
```

### 4. Verify a download against its checksums

```console
$ toolbox hash ./release -c SHA256SUMS
╭──────────────┬──────────────────┬──────────────────┬──────╮
│ Path         │ Expected         │ Actual           │ Ok   │
├──────────────┼──────────────────┼──────────────────┼──────┤
│ app-1.2.tgz  │ 9f2c…            │ 9f2c…            │ True │
│ app-1.2.sig  │ a10b…            │ a10b…            │ True │
╰──────────────┴──────────────────┴──────────────────┴──────╯
$ echo $?
0                      # non-zero if any line failed
```

### 5. Which files contain a TODO, for a follow-up pass

```bash
toolbox search "TODO" ./src -l | xargs $EDITOR      # -l prints plain filenames
```

### 6. Count matches per file, worst offenders first

```console
$ toolbox search "TODO" ./src -c | toolbox Sort-By count -r | toolbox Select-First 3
```

### 7. Grep with context, syntax-highlighted

```bash
toolbox search "def _walk" cozy_utils/helpers.py -C 2
```

### 8. Export a file listing to a spreadsheet

```bash
toolbox list ./data -o | toolbox ConvertTo csv > files.csv
```

### 9. Round-trip through the pipeline from a CSV someone sent you

```bash
cat report.csv | toolbox ConvertFrom csv | toolbox Where revenue --gt 10000 | toolbox Sort-By revenue -r
```

### 10. A wide record is easier to read as a list

```console
$ toolbox sysinfo -o | toolbox Format-List
User     : you
Host     : workstation
Os       : Arch Linux x86_64
Kernel   : Linux 6.9.4
Uptime   : 3 hours, 12 mins
…
```

### 11. Env vars matching a pattern

```bash
toolbox env "*PROXY*"
toolbox env | toolbox Where value --like "*/nix/*"
```

### 12. Just the directories, two levels deep

```bash
toolbox tree -d -L 2
```

---

## Record fields

What each command emits in JSON-Lines / `--as-object` mode:

| command | fields |
|---|---|
| `list` | `mode`, `modified`, `size`, `name` |
| `tree` | `mode`, `modified`, `size`, `name`, `path` |
| `search` | `path`, `line`, `column`, `match`, `text` — one per *match* |
| `search -v` | `path`, `line`, `text` — one per non-matching line |
| `search -c` | `path`, `count` |
| `diff` | `tag` (`context`/`delete`/`insert`), `line_a`, `line_b`, `text` |
| `read` | `line`, `text` |
| `hash` | `path`, `algorithm`, `hash`, `size` |
| `hash -c` | `path`, `expected`, `actual`, `ok` |
| `count` | `path`, `lines`, `words`, `chars`, `bytes` |
| `disk` | `path`, `size`, `files` (a `.` grand-total row last) |
| `disk --filesystems` | `mount`, `filesystem`, `fstype`, `size`, `used`, `available`, `use_pct` |
| `env` | `name`, `value` |
| `sysinfo` | `user`, `host`, `os`, `kernel`, `uptime`, `shell`, `desktop`, `terminal`, `cpu`, `memory`, `swap`, `disk`, `locale` — one record |
| `math` | `branch`, `op`, `value` — one per step |
| `Group-By` | `key`, `count` (+ `sum`/`average`/`min`/`max` with `--measure`, `items` with `--items`) |
| `Measure` | `field`, `count`, `sum`, `average`, `min`, `max` — one record |

`size` (and `used`/`available`/`bytes`) are **raw integers** in the JSON Lines,
even though the table view prints them as `12.4 MB`.

---

## Gotchas

- **Quote comparison operators.** `toolbox Where size > 1000` is shell
  redirection. Use `toolbox Where size ">" 1000`, or the flag form
  `toolbox Where size --gt 1000` (also `--ge`/`--lt`/`--le`/`--eq`/`--ne`).
- **`search -l` breaks the pattern** — it prints plain filenames (for
  `xargs`), not records. Everything else emits JSON Lines when piped.
- **No computed fields.** `Select` projects existing fields; there's no
  `Select ext=...`. Filter with `Where … --like "*.py"` instead.
- **`remove` asks** before deleting a non-empty directory. `-f` skips the
  prompt; `--without NAME` (needs `-f`) keeps named top-level entries.
- **`--descending` / `-d` / `-r`** on `Sort-By` are all the same flag.

---

## Development

```bash
git clone https://github.com/youssefahmed2017/cozy-utils.git
cd cozy-utils
pip install -e ".[dev]"
python -m pytest -q            # ~300 tests
```

Architecture notes for contributors (and for AI assistants) live in
[`CLAUDE.md`](CLAUDE.md).

---

## License

MIT — Created by [Youssef Ahmed](https://github.com/youssefahmed2017).
Bundled fastfetch ASCII logos are MIT too — see `cozy_utils/logos/LICENSE.fastfetch`.
