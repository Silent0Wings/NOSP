"""Idea 187 tests: pure helpers only, no binaries, no torch. Run:
tools/training/.venv/Scripts/python.exe -m pytest playground/187_mip_residency_headroom/tests -q"""
import importlib.util
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

sys.dont_write_bytecode = True  # never write __pycache__ (in particular into idea 113's folder)

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import headroom_core as H  # noqa: E402

CFG = json.loads((IDEA / "configs" / "mip_residency_headroom.json").read_text(encoding="utf-8"))
CORE113 = REPO / CFG["core_113"]
CONFIG113 = REPO / CFG["config_113"]


def load_core113():
    """113's core, loaded by path under a private name (read only)."""
    name = "core113_for_idea187_tests"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, CORE113)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def loop113(core, need, bytes_per_mip, budget):
    """113's inline schedule loop (mip_residency_prefetch/scripts/run_flow.py, schedule stage), same logic."""
    n_views, n_tex, n_mip = need.shape
    base = np.zeros(need.shape, bool)
    resident_prev = np.zeros((n_tex, n_mip), bool)
    for v in range(n_views):
        score = (np.zeros((n_tex, n_mip)) if v < core.FIRST_SCORED_VIEW
                 else core.baseline_score(need[v - 1], resident_prev, n_mip))
        base[v] = core.plan_residency(score, bytes_per_mip, budget)
        resident_prev = base[v]
    return base


def test_feedback_loop_reproduces_113_on_random_path():
    core = load_core113()
    rng = np.random.default_rng(5)
    bytes_ = H.mip_bytes(64, 4)
    for budget in (20000.0, 6000.0, 1500.0):
        need = rng.random((7, 5, 4)) < 0.3
        mine = H.residency_plans(need, bytes_, budget)
        assert np.array_equal(mine, loop113(core, need, bytes_, budget))
        assert not mine[:2].any()  # the empty first two views


def test_mip_bytes_match_113():
    core = load_core113()
    assert np.array_equal(H.mip_bytes(512, 8), core.mip_bytes(512, 8))


def test_budget_bytes_formula():
    bytes_ = H.mip_bytes(512, 8)
    assert H.budget_bytes(123, 0.01, bytes_) == pytest.approx(0.01 * 123 * bytes_.sum())


def test_budget_binding_equals_113_on_random_input():
    core = load_core113()
    rng = np.random.default_rng(11)
    bytes_ = H.mip_bytes(64, 4)
    for _ in range(20):
        need = rng.random((5, 6, 4)) < 0.2
        budget = float(rng.uniform(0.0, bytes_.sum() * 6))
        assert H.budget_binding(need, bytes_, budget) == bool(core.budget_binding(need, bytes_, budget))


def test_oracle_misses_nothing_when_need_fits_budget():
    rng = np.random.default_rng(2)
    need = rng.random((6, 4, 3)) < 0.4
    bytes_ = H.mip_bytes(32, 3)
    budget = float(H.bytes_per_view(need, bytes_).max())  # every view's own need fits
    plans = H.residency_plans(need, bytes_, budget, oracle=True, first=1)
    assert not (need & ~plans)[1:].any()


def test_feedback_equals_oracle_on_path_repeating_one_view():
    rng = np.random.default_rng(3)
    one = rng.random((1, 6, 4)) < 0.5
    need = np.repeat(one, 5, axis=0)
    bytes_ = H.mip_bytes(16, 4)
    budget = 40.0
    fb = H.residency_plans(need, bytes_, budget)
    orc = H.residency_plans(need, bytes_, budget, oracle=True)
    assert np.array_equal(fb, orc)
    sums = H.mesh_sums(need, fb, orc, bytes_, np.zeros(5, np.int64), 2, first=2)
    assert sums["room"] == pytest.approx(0.0)


def test_toy_case_hand_computed_missed_bytes_and_room():
    # 2 textures, 2 mips, bytes [4, 1], budget 5, scored views from 1 on.
    need = np.zeros((3, 2, 2), bool)
    need[0, 0, 0] = True            # view 0: texture 0, mip 0
    need[1, 1, 1] = True            # view 1: texture 1, mip 1
    need[2, 0, 0] = True            # view 2: texture 0 mip 0 and texture 1 mip 1
    need[2, 1, 1] = True
    bytes_ = np.array([4.0, 1.0])
    fb = H.residency_plans(need, bytes_, 5.0, first=1)
    orc = H.residency_plans(need, bytes_, 5.0, oracle=True, first=1)
    # Hand computation: feedback misses 1 byte at view 1 and 4 bytes at view 2 (5 in all); the oracle misses none.
    # Needed bytes over views 1 and 2: 1 + (4 + 1) = 6.
    sums = H.mesh_sums(need, fb, orc, bytes_, np.array([0, 0, 1]), 2, first=1)
    assert sums["miss_feedback"] == pytest.approx(5.0)
    assert sums["miss_oracle"] == pytest.approx(0.0)
    assert sums["need"] == pytest.approx(6.0)
    assert sums["room"] == pytest.approx(100.0 * 5.0 / 6.0)
    assert sum(sums["diff_dir"]) == pytest.approx(5.0)
    assert sum(sums["need_dir"]) == pytest.approx(6.0)


def test_room_denominator_is_needed_bytes_and_scored_views_start_at_two():
    assert H.room_percent(3.0, 1.0, 8.0) == pytest.approx(25.0)
    assert np.isnan(H.room_percent(1.0, 0.0, 0.0))
    assert CFG["first_scored_view"] == H.FIRST_SCORED_VIEW == 2
    need = np.zeros((4, 1, 2), bool)
    need[0, 0, 0] = need[1, 0, 1] = True  # views 0 and 1 are cold and must not count
    bytes_ = np.array([4.0, 1.0])
    fb = H.residency_plans(need, bytes_, 10.0)
    orc = H.residency_plans(need, bytes_, 10.0, oracle=True)
    sums = H.mesh_sums(need, fb, orc, bytes_, np.zeros(4, np.int64), 1)
    assert sums["need"] == pytest.approx(0.0)
    assert np.isnan(sums["room"])


def test_binding_guard_blocks_loose_budget():
    need = np.zeros((3, 2, 2), bool)
    need[:, 0, 0] = True
    bytes_ = np.array([4.0, 1.0])
    assert H.budget_binding(need, bytes_, 3.0) is True    # union 4 bytes does not fit 3
    assert H.budget_binding(need, bytes_, 4.0) is False   # holds every needed mip: nothing to decide


def test_bootstrap_is_deterministic_for_its_seed():
    a = H.split_direction_draws(36, 200, 20261109)
    b = H.split_direction_draws(36, 200, 20261109)
    assert a.shape == (200, 36)
    assert np.array_equal(a, b)
    assert np.allclose(a.sum(axis=1), 36.0)
    stat1 = H.tier_statistic([[1.0] * 36, [2.0] * 36], [[3.0] * 36, [3.0] * 36], a)
    stat2 = H.tier_statistic([[1.0] * 36, [2.0] * 36], [[3.0] * 36, [3.0] * 36], b)
    assert stat1 == stat2


def test_tier_median_over_three_meshes():
    counts = H.split_direction_draws(4, 50, 1)
    diffs = [[1.0, 0.0, 0.0, 0.0], [3.0, 0.0, 0.0, 0.0], [2.0, 0.0, 0.0, 0.0]]
    needs = [[10.0, 0.0, 0.0, 0.0]] * 3
    stat = H.tier_statistic(diffs, needs, counts)
    assert stat["per_mesh"] == pytest.approx([10.0, 30.0, 20.0])
    assert stat["median"] == pytest.approx(20.0)


def test_every_tier_rule():
    assert H.every_tier_rule({"T100k": 3.0, "T250k": 4.0, "T500k": 2.5}, 2.0) == "room"
    assert H.every_tier_rule({"T100k": 1.0, "T250k": 0.5, "T500k": 1.9}, 2.0) == "rest"
    assert H.every_tier_rule({"T100k": 3.0, "T250k": 1.0, "T500k": 2.5}, 2.0) == "owner"
    assert H.every_tier_rule({"T100k": 2.0, "T250k": 3.0, "T500k": 3.0}, 2.0) == "owner"
    assert H.every_tier_rule({"T100k": float("nan"), "T250k": 3.0}, 2.0) == "blocked"
    assert H.every_tier_rule({}, 2.0) == "blocked"


def test_config_values():
    assert CFG["budget_share"] == 0.01
    assert CFG["room_threshold_pct"] == 2.0
    assert CFG["bootstrap"]["seed"] == 20261109 and CFG["bootstrap"]["resamples"] == 10000
    assert "stall_probe" not in CFG
    assert len(CFG["fresh_seeds"]) == 5
    spacing = np.diff(CFG["fresh_seeds"])
    assert (spacing >= 9).all(), "fresh seeds must leave room for the per-mesh offsets without overlap"
    model_pins = [k for k in CFG["pins"] if "/04_train/" in k]
    assert len(model_pins) == 27


def test_flow_declarations():
    import run_flow as RF  # declarations only at import; no stage runs
    assert RF.STAGE_NAMES == ["source", "recheck", "count", "fresh", "score", "summary"]
    assert "for every mesh" in RF.GATE
    assert RF.DECLARED.startswith("COUNT ONLY. PASS means the count is VALID")
    assert RF.GATE_SPEC.quantifier == "every" and RF.GATE_SPEC.unit == "mesh"
    assert RF.GATE_SPEC.model_scored is False


def test_no_write_to_113_in_scripts():
    pattern = re.compile(r"write_text|savez|np\.save|open\(|mkdir|write\(")
    for path in (IDEA / "scripts" / "run_flow.py", IDEA / "scripts" / "headroom_core.py"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if pattern.search(line):
                assert "113" not in line, f"{path.name}: write near a 113 path: {line.strip()}"
    assert "write" not in (IDEA / "scripts" / "headroom_core.py").read_text(encoding="utf-8")


def test_real_data_recheck_when_present():
    paths = [REPO / CFG["data_template"].format(mesh=m) for m in CFG["meshes"]]
    if not all(p.is_file() for p in paths) or not CORE113.is_file():
        pytest.skip("idea 113's stored output is absent")
    core = load_core113()
    c113 = json.loads(CONFIG113.read_text(encoding="utf-8"))
    assert c113["base_side"] == CFG["base_side"] and c113["mips"] == CFG["mips"]
    assert c113["width"] == CFG["width"] and c113["height"] == CFG["height"]
    assert c113["budget_share"] == CFG["budget_share_113"]
    with np.load(paths[0]) as z:
        d = {k: np.array(z[k]) for k in ("need", "pos", "fwd", "centres", "sizes", "fovy")}
    wanted = core.wanted_mips(d["pos"], d["fwd"], d["centres"], d["sizes"], float(d["fovy"]), CFG["height"],
                              CFG["base_side"], CFG["mips"])
    assert np.array_equal(core.need_masks(wanted, CFG["mips"]), d["need"].astype(bool))
