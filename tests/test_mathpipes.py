from cozy_utils.mathpipes import Math, run_expression


# ── Pipe.branch() / history tagging (used by run_expression) ────


def test_branch_bare_call_bumps_branch_id_and_keeps_chaining():
    p = Math().pipe(5).add(1).branch().add(1)
    assert p.value == 7
    assert p.branch_id == 1
    ops = [(op, value, branch) for op, value, branch in p.history]
    assert ops == [
        (None, 5, 0),
        ("add", 6, 0),
        ("branch", 6, 1),
        ("add", 7, 1),
    ]


def test_branch_with_func_runs_against_a_clone_without_affecting_self():
    seen = []
    p = Math().pipe(5).branch(lambda clone: seen.append(clone.add(100).value))
    assert p.value == 5  # unaffected by the clone's detour
    assert seen == [105]


def test_undo_pops_last_history_entry():
    p = Math().pipe(5).add(10).undo()
    assert p.value == 5
    assert len(p.history) == 1


def test_trace_prints_one_line_per_history_entry(capsys):
    # regression: trace() unpacked history entries as 2-tuples (op, val)
    # after they became 3-tuples (op, val, branch_id) for branch tracking,
    # raising "too many values to unpack" on any call.
    p = Math().pipe(5).add(1).branch().add(1)
    p.trace()
    out = capsys.readouterr().out
    assert "START" in out
    assert "add" in out
    assert "branch 1" in out
    assert "END" in out


def test_reset_clears_history_and_branch_id():
    p = Math().pipe(5).add(1).branch().add(1)
    p.reset()
    assert p.value == 5
    assert p.branch_id == 0
    assert len(p.history) == 1


# ── run_expression: happy path ────────────────────────────────────


def test_run_expression_matches_hand_traced_example():
    records = run_expression("pipe(5).add(36).undo().mul(36).branch().add(46)")
    assert records == [
        {"branch": 0, "op": "start", "value": 5},
        {"branch": 0, "op": "mul", "value": 180},
        {"branch": 1, "op": "branch", "value": 180},
        {"branch": 1, "op": "add", "value": 226},
    ]


def test_run_expression_with_list_ops_and_trace(capsys):
    records = run_expression(
        "pipe([1,2,3,4,5,5]).add(10).mul(2).mod(7).pow(2).unique().sum()"
        ".sqrt().mul(100).undo().div(2).branch().add(46).trace()"
    )
    assert records[-1] == {"branch": 1, "op": "add", "value": 49.1224989991992}
    assert "END" in capsys.readouterr().out


def test_run_expression_simple_no_calls():
    assert run_expression("pipe(5)") == [{"branch": 0, "op": "start", "value": 5}]


def test_run_expression_string_literal_argument():
    records = run_expression('pipe(20).convert("c", "f")')
    assert records[-1]["value"] == 68.0


# ── run_expression: rejects invalid/unsafe input without raising ──


def test_run_expression_bad_syntax_returns_none(capsys):
    assert run_expression("pipe(5).add(") is None
    assert "Invalid expression" in capsys.readouterr().out


def test_run_expression_unknown_operation_returns_none(capsys):
    assert run_expression("pipe(5).nonexistent(1)") is None
    assert "unknown operation" in capsys.readouterr().out


def test_run_expression_requires_pipe_entry_point(capsys):
    assert run_expression("os.system(5)") is None
    assert "Invalid expression" in capsys.readouterr().out


def test_run_expression_rejects_non_literal_arguments(capsys):
    # a call-expression argument (potential injection) is not a literal
    assert run_expression("pipe(5).add(__import__('os'))") is None
    assert "must be literals" in capsys.readouterr().out


def test_run_expression_rejects_bare_attribute_access(capsys):
    # no trailing call -> not a chain of calls, rejected before any getattr
    assert run_expression("pipe(5).__class__") is None
    assert "Invalid expression" in capsys.readouterr().out


def test_run_expression_rejects_keyword_arguments(capsys):
    assert run_expression("pipe(5).add(x=1)") is None
    assert "keyword arguments" in capsys.readouterr().out


def test_run_expression_wrong_entry_arg_count_returns_none(capsys):
    assert run_expression("pipe(5, 6)") is None
    assert "exactly one starting value" in capsys.readouterr().out


def test_run_expression_runtime_error_is_caught(capsys):
    assert run_expression("pipe(5).div(0)") is None
    assert "Error evaluating" in capsys.readouterr().out


def test_run_expression_disallows_list_only_methods_on_scalar(capsys):
    # map/filter/reduce/apply/tap/repeat require a function argument, which
    # can never parse as a literal -- but they're also just not allow-listed
    assert run_expression("pipe(5).map(1)") is None
    assert "unknown operation" in capsys.readouterr().out
