import os

import pytest

from cozy_utils.fsops import copy_path, make_dir, make_file, move_path, remove_paths


# ── copy_path / move_path ──────────────────────────────────────────


def test_copy_path_file_to_exact_new_path(tmp_path):
    src = tmp_path / "a.txt"
    src.write_text("hello")
    dest = tmp_path / "b.txt"

    copy_path(str(src), str(dest))

    assert src.read_text() == "hello"
    assert dest.read_text() == "hello"


def test_copy_path_file_into_existing_directory(tmp_path):
    src = tmp_path / "a.txt"
    src.write_text("hello")
    target_dir = tmp_path / "sub"
    target_dir.mkdir()

    copy_path(str(src), str(target_dir))

    assert (target_dir / "a.txt").read_text() == "hello"


def test_copy_path_directory(tmp_path):
    src = tmp_path / "srcdir"
    src.mkdir()
    (src / "f.txt").write_text("x")
    dest = tmp_path / "destdir"

    copy_path(str(src), str(dest))

    assert (dest / "f.txt").read_text() == "x"
    assert (src / "f.txt").exists()  # copy, not move


def test_move_path_file_to_exact_new_path(tmp_path):
    src = tmp_path / "a.txt"
    src.write_text("hello")
    dest = tmp_path / "b.txt"

    move_path(str(src), str(dest))

    assert not src.exists()
    assert dest.read_text() == "hello"


def test_move_path_into_existing_directory(tmp_path):
    src = tmp_path / "a.txt"
    src.write_text("hello")
    target_dir = tmp_path / "sub"
    target_dir.mkdir()

    move_path(str(src), str(target_dir))

    assert not src.exists()
    assert (target_dir / "a.txt").read_text() == "hello"


def test_move_path_directory(tmp_path):
    src = tmp_path / "srcdir"
    src.mkdir()
    (src / "f.txt").write_text("x")
    dest = tmp_path / "destdir"

    move_path(str(src), str(dest))

    assert not src.exists()
    assert (dest / "f.txt").read_text() == "x"


# ── make_file / make_dir ─────────────────────────────────────────


def test_make_file_creates_empty_file(tmp_path):
    path = tmp_path / "f.txt"
    make_file(str(path))
    assert path.exists()
    assert path.read_text() == ""


def test_make_file_creates_missing_parent_dirs(tmp_path):
    path = tmp_path / "a" / "b" / "f.txt"
    make_file(str(path))
    assert path.exists()


def test_make_file_does_not_truncate_existing_file(tmp_path):
    path = tmp_path / "f.txt"
    path.write_text("keep me")
    make_file(str(path))
    assert path.read_text() == "keep me"


def test_make_dir_creates_including_parents(tmp_path):
    path = tmp_path / "a" / "b" / "c"
    make_dir(str(path))
    assert path.is_dir()


def test_make_dir_is_idempotent(tmp_path):
    path = tmp_path / "a"
    path.mkdir()
    make_dir(str(path))  # should not raise
    assert path.is_dir()


# ── remove_paths ─────────────────────────────────────────────────


def test_remove_paths_plain_file(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x")
    assert remove_paths([str(f)]) is True
    assert not f.exists()


def test_remove_paths_empty_directory_no_prompt(tmp_path, capsys):
    d = tmp_path / "empty"
    d.mkdir()

    def _fail_prompt(_):
        raise AssertionError("should not prompt for an empty directory")

    assert remove_paths([str(d)], prompt=_fail_prompt) is True
    assert not d.exists()


def test_remove_paths_missing_path_reports_error_and_continues(tmp_path, capsys):
    missing = tmp_path / "nope"
    existing = tmp_path / "a.txt"
    existing.write_text("x")

    ok = remove_paths([str(missing), str(existing)])

    assert ok is False
    assert "no such file or directory" in capsys.readouterr().out
    assert not existing.exists()  # the valid path still got removed


def _make_nonempty_dir(tmp_path, name="nonempty"):
    d = tmp_path / name
    d.mkdir()
    (d / "file1.txt").write_text("a")
    (d / "sub").mkdir()
    return d


def test_remove_paths_nonempty_directory_prompts_and_shows_contents(tmp_path, capsys):
    d = _make_nonempty_dir(tmp_path)
    remove_paths([str(d)], prompt=lambda _: "n")
    out = capsys.readouterr().out
    assert "Directory is not empty" in out
    assert "file1.txt" in out
    assert "sub" in out


def test_remove_paths_nonempty_directory_n_declines(tmp_path):
    d = _make_nonempty_dir(tmp_path)
    ok = remove_paths([str(d)], prompt=lambda _: "n")
    assert ok is True  # declining is not an error
    assert d.exists()


def test_remove_paths_nonempty_directory_y_removes(tmp_path):
    d = _make_nonempty_dir(tmp_path)
    remove_paths([str(d)], prompt=lambda _: "y")
    assert not d.exists()


def test_remove_paths_invalid_choice_reprompts(tmp_path):
    d = _make_nonempty_dir(tmp_path)
    answers = iter(["bogus", "", "y"])
    remove_paths([str(d)], prompt=lambda _: next(answers))
    assert not d.exists()


def test_remove_paths_eof_during_prompt_skips_safely(tmp_path):
    d = _make_nonempty_dir(tmp_path)

    def _eof(_):
        raise EOFError

    ok = remove_paths([str(d)], prompt=_eof)
    assert ok is True
    assert d.exists()


def test_remove_paths_d_suppresses_prompt_for_rest_of_call(tmp_path):
    dirs = [_make_nonempty_dir(tmp_path, f"d{i}") for i in range(3)]
    calls = []

    def _prompt(msg):
        calls.append(msg)
        return "d"

    remove_paths([str(d) for d in dirs], prompt=_prompt)

    assert len(calls) == 1  # only prompted once
    assert all(not d.exists() for d in dirs)


def test_remove_paths_d_does_not_affect_a_separate_call(tmp_path):
    # regression: "don't ask again" must be local to one remove_paths()
    # call, never persisted -- a second, independent call still asks.
    d1 = _make_nonempty_dir(tmp_path, "d1")
    d2 = _make_nonempty_dir(tmp_path, "d2")

    remove_paths([str(d1)], prompt=lambda _: "d")

    prompted = []

    def _prompt(msg):
        prompted.append(msg)
        return "n"

    remove_paths([str(d2)], prompt=_prompt)
    assert prompted  # still asked
    assert d2.exists()  # declined


def test_remove_paths_force_removes_recursively_without_prompt(tmp_path):
    d = _make_nonempty_dir(tmp_path)

    def _fail_prompt(_):
        raise AssertionError("should not prompt under --force")

    remove_paths([str(d)], force=True, prompt=_fail_prompt)
    assert not d.exists()


def test_remove_paths_force_without_preserves_named_entries(tmp_path):
    d = tmp_path / "target"
    d.mkdir()
    (d / "file.txt").write_text("keep")
    (d / "another.txt").write_text("gone")
    (d / "script.py").write_text("gone")
    (d / "images").mkdir()

    remove_paths([str(d)], force=True, without=["file.txt"])

    assert d.exists()
    assert (d / "file.txt").exists()
    assert not (d / "another.txt").exists()
    assert not (d / "script.py").exists()
    assert not (d / "images").exists()


def test_remove_paths_without_requires_force_raises():
    with pytest.raises(ValueError):
        remove_paths(["irrelevant"], force=False, without=["file.txt"])
