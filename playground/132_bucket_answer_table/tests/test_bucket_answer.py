"""
Idea 132 tests: pure only (no tool, no GPU, no training, no host run). Synthetic tables are deterministic.
Run: python -m pytest -q playground/132_bucket_answer_table/tests
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
if str(PLAYGROUND / "_shared") not in sys.path:
    sys.path.insert(0, str(PLAYGROUND / "_shared"))

import bucket_answer_core as Q  # noqa: E402

CFG = json.loads((IDEA / "configs" / "bucket_answer.json").read_text(encoding="utf-8"))
PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_bucket_answer_table.md"
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def synthetic(views: int = 240, columns: int = 4):
    """Deterministic table: golden-spiral directions, shells cycling 0..5, every 4th view held out."""
    i = np.arange(views)
    z = 1.0 - 2.0 * (i + 0.5) / views
    r = np.sqrt(1.0 - z * z)
    theta = i * 2.399963229728653
    direction = np.stack([r * np.cos(theta), r * np.sin(theta), z], axis=1)
    shell = (i % 6).astype(np.int64)
    split = np.where(i % 4 == 0, "heldout", "train")
    network_answer = (i % columns).astype(np.int64)
    j = np.arange(columns)
    costs = 1.0 + ((i[:, None] * 7 + j[None, :] * 3) % 5) / 10.0
    return {"view": i.astype(np.int64), "direction": direction, "shell": shell, "split": split,
            "network_answer": network_answer, "costs": costs}


# -- config, plan, pins ----------------------------------------------------------------------------------------------------

def test_pins_are_empty_or_64_char_hex():
    for rel, digest in CFG["pins"].items():
        assert digest == "" or HEX64.match(digest), f"{rel}: {digest!r}"


def test_gate_text_is_the_plan_section_2_verbatim_and_marked_proposed():
    plan = PLAN.read_text(encoding="utf-8")
    assert CFG["gate"] in plan
    assert "PROPOSED [ambigious] [need revision]" in CFG["gate_status"]
    assert CFG["quantifier_phrase"] in CFG["gate"]


def test_no_source_root_is_empty():
    for net, spec in {**CFG["cost_tables"], **CFG["quick_cost_tables"]}.items():
        assert spec["root"].strip(), net
        assert int(spec["meshes"]) >= 1, net


# -- the table contract ----------------------------------------------------------------------------------------------------

def test_check_cost_table_accepts_the_synthetic_table():
    t = Q.check_cost_table(synthetic(), name="synthetic")
    assert t["costs"].shape == (240, 4)


@pytest.mark.parametrize("breakage", ["nan", "negative", "no_heldout", "bad_answer", "bad_shell"])
def test_check_cost_table_rejects_bad_tables(breakage):
    t = synthetic()
    if breakage == "nan":
        t["costs"][3, 1] = np.nan
    elif breakage == "negative":
        t["costs"][3, 1] = -1.0
    elif breakage == "no_heldout":
        t["split"] = np.full(t["split"].shape, "train")
    elif breakage == "bad_answer":
        t["network_answer"][0] = 99
    elif breakage == "bad_shell":
        t["shell"][0] = 6
    with pytest.raises(ValueError):
        Q.check_cost_table(t, name="bad")


# -- keys, fill (training views only), empty buckets, guard ----------------------------------------------------------------

def test_view_keys_are_idea_73_keys_in_range():
    t = Q.check_cost_table(synthetic())
    keys = Q.view_keys(t, "cell_band")
    assert keys.min() >= 0 and keys.max() < Q.n_keys("cell_band")
    assert Q.n_keys("cell_band") == 288


def test_fill_does_not_read_held_out_costs():
    t = synthetic()
    keys = Q.view_keys(Q.check_cost_table(t), "cell_band")
    a = Q.fill_bucket_answers(keys, t["split"], t["network_answer"], t["costs"], Q.n_keys())
    spoiled = t["costs"].copy()
    spoiled[t["split"] == "heldout"] *= 100.0
    b = Q.fill_bucket_answers(keys, t["split"], t["network_answer"], spoiled, Q.n_keys())
    assert np.array_equal(a, b)


def test_fill_picks_the_lowest_mean_among_network_answers_only():
    keys = np.zeros(6, np.int64)
    split = np.array(["train"] * 6)
    network_answer = np.array([0, 1, 0, 1, 0, 1], np.int64)  # column 2 is never the network's answer here
    costs = np.array([[1.0, 2.0, 0.1],
                      [1.0, 2.0, 0.1],
                      [1.0, 2.0, 0.1],
                      [1.0, 2.0, 0.1],
                      [1.0, 2.0, 0.1],
                      [1.0, 2.0, 0.1]])
    answers = Q.fill_bucket_answers(keys, split, network_answer, costs, 1)
    assert answers[0] == 0  # column 2 is cheaper but not a network answer in this bucket


def test_empty_bucket_takes_nearest_same_band_or_constant():
    mod = Q.keys_module()
    cell_of, band_of = mod.key_cell_and_band("cell_band")
    centres = np.asarray(mod.cell_centres(), np.float64)
    kA = 0 * 3 + 0          # cell 0, band 0: filled with 5
    kB = 95 * 3 + 0         # cell 95, band 0: filled with 7
    kE = 1 * 3 + 0          # cell 1, band 0: empty
    kC = 2 * 3 + 2          # cell 2, band 2: empty, no band-2 bucket filled
    answers = np.full(Q.n_keys("cell_band"), -1, np.int64)
    answers[kA], answers[kB] = 5, 7
    filled_same_band = [kA, kB]
    dots = {k: float(centres[cell_of[k]] @ centres[cell_of[kE]]) for k in filled_same_band}
    expected = 5 if dots[kA] > dots[kB] else 7
    out, source = Q.fill_empty(answers, constant=3, mode="cell_band")
    assert out[kE] == expected and source[kE] == 1
    assert out[kC] == 3 and source[kC] == 2
    assert out[kA] == 5 and source[kA] == 0


def test_degenerate_guard():
    assert Q.degenerate(np.array([3, 3, 3]))
    assert not Q.degenerate(np.array([3, 4, 3]))


# -- lookup, scoring, bootstrap ---------------------------------------------------------------------------------------------

def test_bootstrap_identical_costs_give_ratio_one_with_a_tight_ci():
    x = np.linspace(1.0, 2.0, 50)
    point, lo, hi = Q.split_bootstrap_ci(x, x.copy(), resamples=200, seed=20261109)
    assert point == pytest.approx(1.0)
    assert lo == pytest.approx(1.0) and hi == pytest.approx(1.0)


def test_bootstrap_is_seeded_and_brackets_the_point():
    rng_free = np.linspace(1.0, 3.0, 80)
    bucket = rng_free * 1.01
    network = rng_free
    a = Q.split_bootstrap_ci(bucket, network, resamples=500, seed=20261109)
    b = Q.split_bootstrap_ci(bucket, network, resamples=500, seed=20261109)
    assert a == b
    point, lo, hi = a
    assert point == pytest.approx(1.01)
    assert lo <= point + 1e-12 and point <= hi + 1e-12


def test_measure_unit_reports_consistent_arms():
    t = Q.check_cost_table(synthetic())
    keys = Q.view_keys(t, "cell_band")
    raw = Q.fill_bucket_answers(keys, t["split"], t["network_answer"], t["costs"], Q.n_keys())
    const = Q.constant_answer(t["split"], t["costs"])
    answers, _ = Q.fill_empty(raw, const, "cell_band")
    m = Q.measure_unit(t, keys, answers, const, resamples=200, seed=20261109)
    assert m["ratio_vs_oracle"] >= 1.0 - 1e-12  # the oracle is the cheapest column of each view
    assert 0.0 <= m["fidelity"] <= 1.0
    assert m["heldout_views"] == int(np.count_nonzero(t["split"] == "heldout"))
    assert m["buckets"] == Q.n_keys()
    assert m["ci_lower"] <= m["ratio_vs_network"] <= m["ci_upper"] + 1e-12


# -- the flow declaration and the rule-9 random rule -------------------------------------------------------------------------

def test_flow_declares_every_gate_unit_and_the_ordered_stages():
    import run_flow as R  # noqa: E402  (declaration only: nothing runs at import)
    assert R.GATE_SPEC.quantifier == "every"
    assert len(R.GATE_SPEC.criteria) == 3
    assert R.GATE_SPEC.quantifier_phrase in R.GATE
    names = [s.name for s in R.STAGES]
    assert names == ["source", "tables", "keys", "fill", "guard", "measure", "timing", "summary"]
    assert R.PARAMS.resolve(quick=False)["expected_units"] == 21
    assert R.PARAMS.resolve(quick=True)["expected_units"] == 1


def _random_calls_outside_split_or_train(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bad = []

    class V(ast.NodeVisitor):
        def __init__(self):
            self.fn = []

        def visit_FunctionDef(self, node):
            self.fn.append(node.name)
            self.generic_visit(node)
            self.fn.pop()

        def visit_Call(self, node):
            name = ast.unparse(node.func)
            if name.startswith(("np.random.", "numpy.random.", "random.")):
                inside = bool(self.fn) and self.fn[-1].startswith(("split_", "train_"))
                if not inside:
                    bad.append((node.lineno, name))
            self.generic_visit(node)

    V().visit(tree)
    return bad


def test_random_draws_only_inside_split_or_train_functions():
    for path in sorted(SCRIPTS.glob("*.py")):
        assert _random_calls_outside_split_or_train(path) == [], path.name
