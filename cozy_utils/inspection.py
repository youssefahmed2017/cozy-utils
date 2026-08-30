"""inspection.py
Read-only *reporting* tools that emit one record per file/entry into the
object pipeline: `hash` (GNU `sha256sum` / PowerShell `Get-FileHash`),
`count` (GNU `wc` / `Measure-Object -Line`), `disk` (GNU `du`/`df` /
`Get-Volume`).

All three follow the same shape as `list`/`tree`: recurse under a path
(a single file works too), share `_DEFAULT_EXCLUDES` + `.gitignore`
filtering, and hand a `List[dict]` to `pipeline.emit_records` -- so their
human output *is* the auto-rendered table and they compose with
`Where`/`Sort-By`/`Group-By`/`Measure` with no flag. `as_object`
(`Optional[bool]`, default `None`) forces JSON Lines / table when needed.
"""

from __future__ import annotations

import fnmatch
import hashlib
import os
from typing import Dict, Iterator, List, Optional

from .helpers import (
    _DEFAULT_EXCLUDES,
    _is_binary,
    _iter_files,
    _listdir_filtered,
    _load_gitignore,
)
from .pipeline import emit_records

_HASH_ALGOS = ("md5", "sha1", "sha256", "sha512", "blake2b")

# Pseudo-filesystems `df` hides -- kernel bookkeeping, not real storage.
_PSEUDO_FS = {
    "autofs", "binfmt_misc", "bpf", "cgroup", "cgroup2", "configfs", "debugfs",
    "devpts", "devtmpfs", "efivarfs", "fusectl", "hugetlbfs", "mqueue", "nsfs",
    "proc", "pstore", "ramfs", "rpc_pipefs", "securityfs", "sysfs", "tracefs",
}


def env_vars(pattern: Optional[str] = None, as_object: Optional[bool] = None) -> None:
    """`toolbox env [glob]` -- `{name, value}` per environment variable,
    name-sorted; `glob` filters names (`fnmatch`, so platform-cased --
    case-sensitive on POSIX, insensitive on Windows). GNU `printenv` /
    PowerShell `Get-ChildItem Env:`."""
    items = sorted(os.environ.items())
    if pattern:
        items = [(k, v) for k, v in items if fnmatch.fnmatch(k, pattern)]
    emit_records([{"name": k, "value": v} for k, v in items], as_object)


def _walk_targets(path: str, use_gitignore: bool) -> Iterator[str]:
    """Yield the file paths `hash`/`count` should act on: the single file
    itself if `path` is one, otherwise every non-excluded file under it
    (`_iter_files`, same walk `search` uses)."""
    if os.path.isfile(path):
        yield path
        return
    gitignore = _load_gitignore(path) if use_gitignore else ([], [])
    yield from _iter_files(path, _DEFAULT_EXCLUDES, gitignore)


def _rel(fp: str, root: str) -> str:
    base = os.path.basename(fp) if os.path.isfile(root) else os.path.relpath(fp, root)
    return base.replace(os.sep, "/")


# ── hash ────────────────────────────────────────────────────────────────


def _digest(fp: str, algo: str) -> Optional[str]:
    h = hashlib.new(algo)
    try:
        with open(fp, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


def _parse_checksum_line(line: str):
    """A GNU `sha256sum`-style line: `<hex><space><space-or-*><path>`."""
    line = line.rstrip("\n")
    if not line or line.startswith("#"):
        return None
    parts = line.split(None, 1)
    if len(parts) != 2:
        return None
    digest, name = parts
    return digest.lower(), name.lstrip("*").strip()


def hash_paths(
    path: str = ".",
    algo: str = "sha256",
    check: Optional[str] = None,
    use_gitignore: bool = True,
    as_object: Optional[bool] = None,
) -> bool:
    """`toolbox hash [path]` -- `{path, algorithm, hash, size}` per file.
    `--check FILE` reads GNU-`sha256sum`-format lines and re-verifies,
    emitting `{path, expected, actual, ok}`; returns False if any line
    fails (so `main` can exit non-zero)."""
    if algo not in _HASH_ALGOS:
        print(f"hash: unknown algorithm {algo!r} -- expected one of {', '.join(_HASH_ALGOS)}")
        return False

    if check is not None:
        try:
            with open(check, "r", encoding="utf-8") as f:
                lines = f.readlines()
        except OSError as e:
            print(f"hash: cannot read {check}: {e}")
            return False
        records, ok = [], True
        for line in lines:
            parsed = _parse_checksum_line(line)
            if parsed is None:
                continue
            expected, name = parsed
            actual = _digest(name, algo)
            passed = actual is not None and actual == expected
            ok = ok and passed
            records.append(
                {"path": name, "expected": expected, "actual": actual, "ok": passed}
            )
        emit_records(records, as_object)
        return ok

    records = [
        {"path": _rel(fp, path), "algorithm": algo, "hash": digest, "size": _size(fp)}
        for fp in _walk_targets(path, use_gitignore)
        if (digest := _digest(fp, algo)) is not None
    ]
    emit_records(records, as_object)
    return True


# ── count (wc) ──────────────────────────────────────────────────────────


def count_paths(
    path: str = ".",
    use_gitignore: bool = True,
    as_object: Optional[bool] = None,
) -> None:
    """`toolbox count [path]` -- `{path, lines, words, chars, bytes}` per
    text file (binary files skipped, like `search`). `lines` is the
    newline count, matching `wc -l`."""
    records = []
    for fp in _walk_targets(path, use_gitignore):
        if _is_binary(fp):
            continue
        try:
            data = open(fp, "rb").read()
        except OSError:
            continue
        text = data.decode("utf-8", errors="replace")
        records.append(
            {
                "path": _rel(fp, path),
                "lines": data.count(b"\n"),
                "words": len(text.split()),
                "chars": len(text),
                "bytes": len(data),
            }
        )
    emit_records(records, as_object)


# ── disk (du / df) ──────────────────────────────────────────────────────


def _size(fp: str) -> int:
    try:
        return 0 if os.path.islink(fp) else os.path.getsize(fp)
    except OSError:
        return 0


def _entry_total(full: str, gitignore) -> tuple:
    """Recursive `(bytes, file_count)` for a file or directory, honouring
    the same excludes/gitignore as the rest of the toolbox."""
    if not os.path.isdir(full):
        return _size(full), 1
    total, nfiles = 0, 0
    stack = [full]
    while stack:
        cur = stack.pop()
        for name, is_dir in _listdir_filtered(cur, _DEFAULT_EXCLUDES, gitignore):
            child = os.path.join(cur, name)
            if is_dir:
                stack.append(child)
            else:
                total += _size(child)
                nfiles += 1
    return total, nfiles


def _mount_points() -> List[tuple]:
    """(mount, device, fstype) for the real filesystems in /proc/mounts;
    `[(os.sep, "", "")]` where there's no /proc (non-Linux)."""
    try:
        with open("/proc/mounts", "r", encoding="utf-8") as f:
            raw = f.readlines()
    except OSError:
        return [(os.path.abspath(os.sep), "", "")]
    seen, out = set(), []
    for line in raw:
        parts = line.split()
        if len(parts) < 3:
            continue
        device, mount, fstype = parts[0], parts[1].replace("\\040", " "), parts[2]
        if fstype in _PSEUDO_FS or mount in seen:
            continue
        seen.add(mount)
        out.append((mount, device, fstype))
    return out


def disk_usage(
    path: str = ".",
    depth: int = 1,
    filesystems: bool = False,
    summarize: bool = False,
    use_gitignore: bool = True,
    as_object: Optional[bool] = None,
) -> None:
    """`toolbox disk [path]` -- `du`: `{path, size, files}` for every entry
    down to `--depth` levels (default 1: immediate children), each a
    recursive total, **sorted largest first** (like `du | sort -rh`), plus
    a `"."` grand-total row last. `--summarize`/`-s` emits only that total
    row (`du -s`). `--filesystems` switches to `df`: `{mount, filesystem,
    fstype, size, used, available, use_pct}` per mounted filesystem, also
    largest first."""
    if filesystems:
        records = []
        for mount, device, fstype in _mount_points():
            try:
                import shutil

                u = shutil.disk_usage(mount)
            except OSError:
                continue
            records.append(
                {
                    "mount": mount,
                    "filesystem": device,
                    "fstype": fstype,
                    "size": u.total,
                    "used": u.used,
                    "available": u.free,
                    "use_pct": round(u.used / u.total * 100) if u.total else 0,
                }
            )
        records.sort(key=lambda r: r["size"], reverse=True)
        emit_records(records, as_object)
        return

    gitignore = _load_gitignore(path) if use_gitignore else ([], [])
    records: List[Dict[str, object]] = []

    if summarize:
        total, nfiles = _entry_total(path, gitignore)
        emit_records([{"path": _rel(path, path), "size": total, "files": nfiles}], as_object)
        return

    def walk(cur_full: str, cur_rel: str, level: int) -> None:
        for name, is_dir in _listdir_filtered(cur_full, _DEFAULT_EXCLUDES, gitignore):
            child_full = os.path.join(cur_full, name)
            child_rel = f"{cur_rel}/{name}" if cur_rel else name
            size, nfiles = _entry_total(child_full, gitignore)
            records.append({"path": child_rel, "size": size, "files": nfiles})
            if is_dir and level < depth:
                walk(child_full, child_rel, level + 1)

    if os.path.isdir(path):
        walk(path, "", 1)
        records.sort(key=lambda r: r["size"], reverse=True)
        total, nfiles = _entry_total(path, gitignore)
        records.append({"path": ".", "size": total, "files": nfiles})
    else:
        records.append({"path": _rel(path, path), "size": _size(path), "files": 1})

    emit_records(records, as_object)
