import hashlib
import json

from cozy_utils.inspection import count_paths, disk_usage, env_vars, hash_paths


def _jsonl(capsys):
    return [json.loads(l) for l in capsys.readouterr().out.splitlines() if l]


# ── hash ────────────────────────────────────────────────────────────────


def test_hash_emits_record_per_file_with_correct_digest(tmp_path, capsys):
    (tmp_path / "a.txt").write_bytes(b"hello")
    (tmp_path / "b.txt").write_bytes(b"world")
    hash_paths(str(tmp_path), as_object=True)
    by_path = {r["path"]: r for r in _jsonl(capsys)}
    assert by_path["a.txt"]["hash"] == hashlib.sha256(b"hello").hexdigest()
    assert by_path["a.txt"]["algorithm"] == "sha256"
    assert by_path["a.txt"]["size"] == 5


def test_hash_algo_option(tmp_path, capsys):
    (tmp_path / "a.txt").write_bytes(b"hello")
    hash_paths(str(tmp_path), algo="md5", as_object=True)
    [record] = _jsonl(capsys)
    assert record["hash"] == hashlib.md5(b"hello").hexdigest()


def test_hash_unknown_algo_reports_and_returns_false(tmp_path, capsys):
    assert hash_paths(str(tmp_path), algo="crc32", as_object=True) is False
    assert "unknown algorithm" in capsys.readouterr().out


def test_hash_single_file_uses_basename(tmp_path, capsys):
    f = tmp_path / "only.txt"
    f.write_bytes(b"x")
    hash_paths(str(f), as_object=True)
    [record] = _jsonl(capsys)
    assert record["path"] == "only.txt"


def test_hash_check_verifies_against_sha256sum_format(tmp_path, capsys):
    good = tmp_path / "good.txt"
    good.write_bytes(b"hello")
    bad = tmp_path / "bad.txt"
    bad.write_bytes(b"tampered")
    sums = tmp_path / "SHA256SUMS"
    sums.write_text(
        f"{hashlib.sha256(b'hello').hexdigest()}  {good}\n"
        f"{hashlib.sha256(b'original').hexdigest()}  {bad}\n"
    )
    ok = hash_paths(str(tmp_path), check=str(sums), as_object=True)
    assert ok is False
    by_path = {r["path"]: r for r in _jsonl(capsys)}
    assert by_path[str(good)]["ok"] is True
    assert by_path[str(bad)]["ok"] is False


# ── count (wc) ──────────────────────────────────────────────────────────


def test_count_reports_wc_style_fields(tmp_path, capsys):
    (tmp_path / "f.txt").write_text("one two\nthree\n")
    count_paths(str(tmp_path), as_object=True)
    [record] = _jsonl(capsys)
    assert record == {
        "path": "f.txt",
        "lines": 2,          # newline count, like `wc -l`
        "words": 3,
        "chars": 14,
        "bytes": 14,
    }


def test_count_skips_binary_files(tmp_path, capsys):
    (tmp_path / "data.bin").write_bytes(b"a\x00b")
    (tmp_path / "text.txt").write_text("hi\n")
    count_paths(str(tmp_path), as_object=True)
    assert [r["path"] for r in _jsonl(capsys)] == ["text.txt"]


def test_count_composes_with_measure(tmp_path, capsys, monkeypatch):
    import io
    import sys

    from cozy_utils import pipeline

    (tmp_path / "a.py").write_text("x\n" * 10)
    (tmp_path / "b.py").write_text("y\n" * 5)
    count_paths(str(tmp_path), as_object=True)
    piped = capsys.readouterr().out
    monkeypatch.setattr(sys, "stdin", io.StringIO(piped))
    pipeline.measure("lines")
    [summary] = _jsonl(capsys)
    assert summary["sum"] == 15


# ── disk (du / df) ──────────────────────────────────────────────────────


def test_disk_du_recursive_totals_and_grand_total(tmp_path, capsys):
    (tmp_path / "top.txt").write_bytes(b"x" * 100)
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "nested.txt").write_bytes(b"y" * 250)
    disk_usage(str(tmp_path), as_object=True)
    by_path = {r["path"]: r for r in _jsonl(capsys)}
    assert by_path["top.txt"]["size"] == 100
    assert by_path["sub"]["size"] == 250          # recursive
    assert by_path["sub"]["files"] == 1
    assert by_path["."]["size"] == 350            # grand total row, last
    assert by_path["."]["files"] == 2


def test_disk_sorts_entries_largest_first_grand_total_last(tmp_path, capsys):
    (tmp_path / "small.txt").write_bytes(b"x" * 10)
    (tmp_path / "big.txt").write_bytes(b"x" * 5000)
    (tmp_path / "mid.txt").write_bytes(b"x" * 500)
    disk_usage(str(tmp_path), as_object=True)
    rows = _jsonl(capsys)
    assert [r["path"] for r in rows] == ["big.txt", "mid.txt", "small.txt", "."]


def test_disk_summarize_emits_only_the_total(tmp_path, capsys):
    (tmp_path / "a.txt").write_bytes(b"x" * 100)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.txt").write_bytes(b"y" * 50)
    disk_usage(str(tmp_path), summarize=True, as_object=True)
    rows = _jsonl(capsys)
    assert rows == [{"path": ".", "size": 150, "files": 2}]


def test_disk_depth_controls_nesting(tmp_path, capsys):
    a = tmp_path / "a"
    (a / "b").mkdir(parents=True)
    (a / "b" / "deep.txt").write_bytes(b"z" * 10)
    disk_usage(str(tmp_path), depth=2, as_object=True)
    paths = {r["path"] for r in _jsonl(capsys)}
    assert "a" in paths and "a/b" in paths


def test_env_emits_name_value_records_sorted(capsys, monkeypatch):
    monkeypatch.setenv("ZZ_COZY_TEST", "z")
    monkeypatch.setenv("AA_COZY_TEST", "a")
    env_vars(as_object=True)
    recs = _jsonl(capsys)
    names = [r["name"] for r in recs]
    assert names == sorted(names)
    by_name = {r["name"]: r["value"] for r in recs}
    assert by_name["AA_COZY_TEST"] == "a" and by_name["ZZ_COZY_TEST"] == "z"


def test_env_glob_filters_names(capsys, monkeypatch):
    monkeypatch.setenv("COZY_KEEP_1", "1")
    monkeypatch.setenv("COZY_KEEP_2", "2")
    monkeypatch.setenv("COZY_DROP", "x")
    env_vars("COZY_KEEP_*", as_object=True)
    assert {r["name"] for r in _jsonl(capsys)} == {"COZY_KEEP_1", "COZY_KEEP_2"}


def test_disk_filesystems_mode_has_usage_fields(capsys):
    disk_usage(filesystems=True, as_object=True)
    records = _jsonl(capsys)
    assert records, "expected at least one filesystem"
    r = records[0]
    assert {"mount", "filesystem", "size", "used", "available", "use_pct"} <= set(r)
    assert 0 <= r["use_pct"] <= 100
