"""
Idea 62: small tests, on small data. No full run. Costs here are test fixtures and never reach a flow; the
tool test counts 2 views and runs only where rjr_scorer is built and idea 56's full run is on disk.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/62_classifier_rejittered_rays/tests -p no:cacheprovider
"""
from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import gate_spec  # noqa: E402
import integrity  # type: ignore # noqa: E402
import rejitter_core as J  # noqa: E402
import rule9_patterns as r9  # noqa: E402
import run_flow as F  # noqa: E402

SCRIPTS = sorted((IDEA / "scripts").glob("*.py"))
REPO = IDEA.parents[1]
DIRECTIONS = 1080
COLUMNS = ",".join(J.SCORER_COLUMNS)


def _rows(views, costs, jitters):
    """Scorer rows: costs[arm](view, jitter) -> proxy."""
    rows = []
    for v in views:
        for j in jitters:
            for arm in J.ARMS:
                rows.append({"view": v, "arm": arm, "candidate": {"classifier": 5, "sah": -1, "constant": 73}[arm],
                             "jitter": j, "degenerate": 0, "box_tests": 1, "tri_tests": 1, "proxy": costs[arm](v, j),
                             "stored_cost": costs[arm](v, j), "stored_matches": 1 if j == 0 else -1, "scorer_matches": 1})
    return rows


# -- the files ----------------------------------------------------------------------------------

def test_arms_rows_name_each_tree():
    assert J.arms_rows([4, 9], [17, 73], 73) == [(4, "classifier", 17), (4, "sah", -1), (4, "constant", 73),
                                                 (9, "classifier", 73), (9, "sah", -1), (9, "constant", 73)]
    with pytest.raises(ValueError):
        J.arms_rows([4, 9], [17], 73)


def test_the_scorer_csv_round_trips(tmp_path):
    path = tmp_path / "s.csv"
    path.write_text("# rjr_scorer v1\n# rays=64 aspect=1 ct=1 ci=1.2 jitter_seeds=0,1\n" + COLUMNS + "\n"
                    "4,classifier,17,0,0,10,20,34,34,1,1\n4,classifier,17,1,0,11,20,35,0,-1,1\n", encoding="utf-8")
    header, rows = J.read_scorer_csv(path)
    assert header["jitter_seeds"] == "0,1" and [r["jitter"] for r in rows] == [0, 1] and rows[1]["stored_matches"] == -1
    path.write_text("view,arm\n1,sah\n", encoding="utf-8")
    with pytest.raises(ValueError):
        J.read_scorer_csv(path)


def test_scorer_problems_catch_wrong_rows_and_counts():
    expected = J.arms_rows([4], [17], 73)
    ok = _rows([4], {a: (lambda v, j: 10.0) for a in J.ARMS}, [0, 1])
    for r in ok:
        r["candidate"] = {"classifier": 17, "sah": -1, "constant": 73}[r["arm"]]
    assert J.scorer_problems({"jitter_seeds": "0,1"}, ok, expected, [0, 1]) == []
    assert J.scorer_problems({"jitter_seeds": "0"}, ok, expected, [0, 1])
    bad = [dict(r) for r in ok]
    bad[0]["stored_matches"] = 0  # the label grid does not reproduce idea 56
    assert any("stored cost" in p for p in J.scorer_problems({"jitter_seeds": "0,1"}, bad, expected, [0, 1]))
    bad = [dict(r) for r in ok]
    bad[4]["scorer_matches"] = 0
    assert any("labeler scorer" in p for p in J.scorer_problems({"jitter_seeds": "0,1"}, bad, expected, [0, 1]))
    assert J.scorer_problems({"jitter_seeds": "0,1"}, ok[:-1], expected, [0, 1])


def test_label_grid_parity_reads_only_jitter_0():
    reference = {(4, "classifier"): (10.0, 0), (4, "sah"): (10.0, 0), (4, "constant"): (10.0, 0)}
    rows = _rows([4], {a: (lambda v, j: 10.0 if j == 0 else 99.0) for a in J.ARMS}, [0, 1])
    assert J.label_grid_problems(rows, reference, 1e-6) == []
    rows[0]["proxy"] = 10.1
    assert J.label_grid_problems(rows, reference, 1e-6)


# -- the ratios and the gate ---------------------------------------------------------------

def test_pooled_costs_sum_the_gate_grids_only():
    rows = _rows([0, 1], {"classifier": lambda v, j: 1.0 + j, "sah": lambda v, j: 2.0, "constant": lambda v, j: 3.0}, [0, 1, 2])
    cost = J.pooled_costs(rows, [0, 1], [1, 2])
    assert cost["classifier"].tolist() == [5.0, 5.0] and cost["sah"].tolist() == [4.0, 4.0]
    with pytest.raises(ValueError):
        J.pooled_costs(rows + rows[:1], [0, 1], [1])


def _measured(ratio):
    views = list(range(0, 2 * DIRECTIONS, 7))
    rows = _rows(views, {"classifier": lambda v, j: 100.0 * ratio, "sah": lambda v, j: 100.0,
                         "constant": lambda v, j: 100.0}, [0, 1, 2, 3, 4])
    draws = J.bootstrap_draws(views, DIRECTIONS, 200, 1)
    return J.measure_seed(rows, views, DIRECTIONS, [1, 2, 3, 4], draws=draws, level=0.95)


def test_the_gate_passes_only_below_sah_and_the_constant_on_every_seed():
    good, flat = _measured(0.99), _measured(1.0)
    assert good["vs_sah"][0] == pytest.approx(0.99) and good["vs_sah"][2] == pytest.approx(0.99)
    seeds = F.CFG["seeds"]
    assert F.GATE_SPEC.evaluate(J.gate_rows({str(s): good for s in seeds}, seeds), expected=3).verdict == "PASS"
    one_flat = {str(s): good for s in seeds}
    one_flat[str(seeds[1])] = flat
    assert F.GATE_SPEC.evaluate(J.gate_rows(one_flat, seeds), expected=3).verdict == "FAIL"
    assert F.GATE_SPEC.evaluate(J.gate_rows({str(seeds[0]): good}, seeds), expected=3).verdict == "FAIL"


def test_the_label_grid_never_enters_the_gate():
    views = list(range(0, 2 * DIRECTIONS, 7))
    # Better than SAH on the label grid only: the gate must not see it.
    rows = _rows(views, {"classifier": lambda v, j: 90.0 if j == 0 else 101.0, "sah": lambda v, j: 100.0,
                         "constant": lambda v, j: 100.0}, [0, 1, 2, 3, 4])
    m = J.measure_seed(rows, views, DIRECTIONS, [1, 2, 3, 4], draws=J.bootstrap_draws(views, DIRECTIONS, 50, 1), level=0.95)
    assert m["label_vs_sah"] == pytest.approx(0.9) and m["vs_sah"][0] == pytest.approx(1.01)


# -- the declared gate -----------------------------------------------------------------------

def test_the_gate_keeps_idea_56s_thresholds_and_quantifier():
    spec = F.GATE_SPEC.to_dict()
    assert gate_spec.spec_consistency_errors(spec, F.GATE) == []
    assert spec["quantifier"] == "every" and spec["unit"] == "seed" and spec["min_units"] == 3 and spec["model_scored"]
    assert [(c["metric"], c["op"], c["threshold"]) for c in spec["criteria"]] == [
        ("ratio_vs_sah", "<", 1.0), ("ratio_vs_sah_ci_upper", "<", 1.0), ("ratio_vs_constant_ci_upper", "<", 1.0)]
    cfg56 = json.loads((REPO / "playground" / "56_classifier_vs_sah" / "configs" / "classifier.json").read_text(encoding="utf-8"))
    assert F.idea56_problems({"verdict": "PASS", "mode": "full"}, cfg56) == []


def test_the_gate_grids_are_not_the_label_grid():
    assert F.CFG["label_jitter"] == 0 and 0 not in F.CFG["gate_jitters"] and len(F.CFG["gate_jitters"]) == 4
    assert F.JITTERS == [0, 1, 2, 3, 4]


def test_the_full_run_scores_every_gate_view():
    assert F.PIPE.params.full["views"] == F.CFG["expected_gate_views"] == 972


def test_the_pins_still_match():
    assert F.pin_problems() == []


def test_no_rule_9_pattern_and_no_direct_decision():
    assert r9.check_files(SCRIPTS) == []
    for path in SCRIPTS:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                assert name != "decide", f"{path.name}:{node.lineno} decides directly"


def test_the_static_integrity_checks_pass():
    for check in (integrity.check_no_fake_data, integrity.check_launcher, integrity.check_verdict_matches_gate):
        result = check(IDEA)
        assert result.status in ("OK", "REVIEW"), result


# -- the tool, where it is built and idea 56's run is on disk ----------------------------------

def test_the_tool_reproduces_idea_56_on_the_label_grid(tmp_path):
    exe = REPO / "build" / "bin" / "rjr_scorer.exe"
    state = F.OUT56 / "state.json"
    if not exe.is_file() or not state.is_file():
        pytest.skip("rjr_scorer is not built or idea 56's full run is not on disk")
    outs = {n: r["outputs"] for n, r in json.loads(state.read_text(encoding="utf-8"))["stages"].items()}
    dataset = Path(outs["dataset"]["dataset"])
    if not dataset.is_file():
        pytest.skip("idea 56's dataset is not on disk")
    split = outs["prepare"]["splits"][F.SPLIT]
    views = [int(v) for v in split["heldout"]][:2]
    picks = json.loads(Path(outs["picks"]["picks"]).read_text(encoding="utf-8"))[F.unit_name(1337)][:2]
    rows = J.arms_rows(views, picks, int(split["constant"]))
    arms = tmp_path / "arms.csv"
    J.write_arms_csv(arms, rows)
    out = tmp_path / "out.csv"
    subprocess.run([str(exe), "--dataset", str(dataset), "--arms", str(arms), "--out", str(out), "--jitter-seeds", "0,1"],
                   cwd=REPO, check=True, capture_output=True)
    header, got = J.read_scorer_csv(out)
    assert J.scorer_problems(header, got, rows, [0, 1]) == []
    arms56 = json.loads(Path(outs["score"]["arms"]).read_text(encoding="utf-8"))
    assert J.label_grid_problems(got, J.reference_costs(arms56, F.SPLIT, 1337, views), 1e-6) == []
    by_grid = {j: [r["proxy"] for r in got if r["jitter"] == j] for j in (0, 1)}
    assert not np.allclose(by_grid[0], by_grid[1])  # a different grid gives different counts
