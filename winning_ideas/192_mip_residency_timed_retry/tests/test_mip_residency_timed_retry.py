"""Idea 192 (step 1) tests: pure helpers, the gate spec, the config, the save/load round trip and static rules. No binaries,
no CUDA. Torch tests use CPU forward only (no training) and are skipped without torch. No random draws in this file. Run:
tools/training/.venv/Scripts/python.exe -m pytest playground/192_mip_residency_timed_retry/tests -q"""
import ast
import importlib.util
import json
import re
import sys
from pathlib import Path

import numpy as np
import pytest

sys.dont_write_bytecode = True  # never write __pycache__ into idea 113's or 187's folders

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = IDEA / "scripts"
SHARED = REPO / "playground" / "_shared"
for _p in (SCRIPTS, SHARED):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import timed_retry_core as T  # noqa: E402

CFG = json.loads((IDEA / "configs" / "mip_residency_timed_retry.json").read_text(encoding="utf-8"))


def load_private(name, rel):
    """A sibling idea's module, loaded by path under a private name (read only)."""
    sys.dont_write_bytecode = True
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, REPO / rel)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def banned_seeds():
    out = set()
    for lo, hi in CFG["seed_ranges_banned"]:
        out.update(range(int(lo), int(hi) + 1))
    return out


def test_fine_path_end_points_steps_and_ids():
    rig = np.zeros(3)
    pos = np.array([[2.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 2.0], [-0.5, 0.0, 0.0]])
    ids = np.array([3, 7, 1, 0])
    fine_pos, fine_fwd, fine_dir = T.fine_path(pos, -pos, ids, rig, 8)
    assert fine_pos.shape == (1 + 8 * 3, 3)
    assert np.allclose(fine_pos[8], pos[1])
    assert np.allclose(fine_pos[16], pos[2])
    assert np.allclose(fine_pos[-1], pos[3])
    assert fine_dir[0] == 3 and set(fine_dir[1:9]) == {7} and set(fine_dir[9:17]) == {1} and set(fine_dir[17:]) == {0}
    dirs = fine_pos / np.linalg.norm(fine_pos, axis=1, keepdims=True)
    steps = [np.degrees(np.arccos(np.clip(dirs[k] @ dirs[k + 1], -1, 1))) for k in range(8)]
    assert np.allclose(steps, 90.0 / 8.0, atol=1e-6)
    assert np.allclose(np.linalg.norm(fine_fwd, axis=1), 1.0)
    assert np.allclose(fine_pos + fine_fwd * np.linalg.norm(fine_pos, axis=1, keepdims=True), 0.0, atol=1e-9)


def test_charged_accounting_toy_case():
    # one texture, mips of 1 and 10 bytes; views 0..2; first scored view 1
    bytes_ = np.array([1.0, 10.0])
    need = np.zeros((3, 1, 2), bool)
    need[0, 0, 0] = True
    need[1, 0, 1] = True
    need[2, 0, 0] = True
    plans = np.zeros((3, 1, 2), bool)
    plans[2, 0, 0] = plans[2, 0, 1] = True
    # view 1: mip 1 is a stall (needed, not planned): 10. view 2: mip 0 is prefetched (planned, not present after view 1): 1;
    # mip 1 was present after view 1 (it was a stall there), so it is not charged again
    assert np.allclose(T.charged_bytes_per_view(plans, need, bytes_, first=1), [10.0, 1.0])


def test_mip_needed_at_two_views_and_never_planned_is_charged_at_both():
    bytes_ = np.array([1.0, 10.0])
    need = np.zeros((3, 1, 2), bool)
    need[0, 0, 0] = need[1, 0, 0] = need[2, 0, 0] = True
    plans = np.zeros((3, 1, 2), bool)
    parts = T.charged_parts(plans, need, bytes_, first=1)
    assert np.allclose(parts["stall_bytes"], [1.0, 1.0])
    assert np.allclose(parts["prefetch_bytes"], [0.0, 0.0])
    assert np.allclose(T.charged_bytes_per_view(plans, need, bytes_, first=1), [1.0, 1.0])


def test_share_arithmetic_and_parts_add_up():
    assert T.shares({"prefetch": 1.0, "stall": 3.0}) == {"prefetch": 0.25, "stall": 0.75}
    assert T.shares({"a": 0.0, "b": 0.0}) == {"a": 0.0, "b": 0.0}
    bytes_ = np.array([1.0, 10.0])
    need = np.zeros((3, 1, 2), bool)
    need[0, 0, 0] = need[1, 0, 1] = need[2, 0, 0] = True
    plans = np.zeros((3, 1, 2), bool)
    plans[2, 0, 0] = plans[2, 0, 1] = True
    parts = T.charged_parts(plans, need, bytes_, first=1)
    assert np.allclose(parts["prefetch_bytes"], [0.0, 1.0])
    assert np.allclose(parts["stall_bytes"], [10.0, 0.0])
    assert np.allclose(parts["prefetch_bytes"] + parts["stall_bytes"], T.charged_bytes_per_view(plans, need, bytes_, 1))
    assert np.allclose(parts["stall_calls"], [1.0, 0.0])


def test_pair_record_takes_the_ratio_after_the_cold_fill():
    feedback = {"missed": 5.0, "need": 10.0, "charged": 4.0, "charged_after": 2.0, "charged_first": 2.0,
                "missed_dir": [5.0], "need_dir": [10.0]}
    arm = {"missed": 2.0, "need": 10.0, "charged": 8.0, "charged_after": 2.0, "charged_first": 6.0, "missed_dir": [2.0]}
    rec = T.pair_record(feedback, arm)
    assert abs(rec["room"] - 30.0) < 1e-9
    assert abs(rec["charge_ratio"] - 1.0) < 1e-9       # views after the first scored one
    assert abs(rec["charge_ratio_cold"] - 2.0) < 1e-9  # with the cold fill
    assert rec["charged_first_arm"] == 6.0 and rec["charged_first_feedback"] == 2.0


def test_worst_of_nan_is_the_worst_and_tier_median():
    def rec(room):
        return {"room": room, "diff_dir": [1.0] * 4, "need_dir": [2.0] * 4}
    assert T.worst_of([rec(3.0), rec(1.5), rec(2.5)])["room"] == 1.5
    assert np.isnan(T.worst_of([rec(float("nan")), rec(2.0)])["room"])
    stat = T.tier_room([rec(3.0), rec(1.0), rec(2.0)], np.ones((3, 4)), 0.95)
    assert stat["median"] == 2.0 and stat["resamples"] == 3


def test_cap_rule():
    assert T.cap_holds([1.0, 1.5], 1.5) is True
    assert T.cap_holds([1.0, 1.6], 1.5) is False
    assert T.cap_holds([], 1.5) is False
    assert T.cap_holds([float("nan")], 1.5) is False


def test_feedback_plan_equals_113_loop():
    H = load_private("idea187_core_for_idea192_tests", "playground/187_mip_residency_headroom/scripts/headroom_core.py")
    core = load_private("idea113_core_for_idea192_tests", CFG["core_113"])
    n_views, n_tex, n_mip = 8, 5, 4
    v, t, m = np.meshgrid(np.arange(n_views), np.arange(n_tex), np.arange(n_mip), indexing="ij")
    need = ((v * 7 + t * 3 + m) % 5 == 0)
    bytes_ = H.mip_bytes(64, n_mip)
    for budget in (2000.0, 600.0):
        plans = H.residency_plans(need, bytes_, budget)
        base = np.zeros(need.shape, bool)
        resident_prev = np.zeros((n_tex, n_mip), bool)
        for view in range(n_views):
            score = (np.zeros((n_tex, n_mip)) if view < core.FIRST_SCORED_VIEW
                     else core.baseline_score(need[view - 1], resident_prev, n_mip))
            base[view] = core.plan_residency(score, bytes_, budget)
            resident_prev = base[view]
        assert np.array_equal(plans, base)


def test_gate_text_matches_the_spec_phrase_and_the_spec_decides_validity_only():
    import run_flow as RF  # noqa: E402  (declarations only; nothing runs at import)
    assert RF.GATE_SPEC.quantifier_phrase in RF.GATE
    assert "for every mesh of idea 113's" in RF.GATE
    good = [{"unit": f"M{i}", "labels_equal_113": 1.0, "budget_binding": 1.0, "learned_not_degenerate": 1.0}
            for i in range(9)]
    assert RF.GATE_SPEC.evaluate(good, expected=9).verdict == "PASS"
    bad = [dict(r) for r in good]
    bad[4]["budget_binding"] = 0.0
    assert RF.GATE_SPEC.evaluate(bad, expected=9).verdict == "FAIL"
    assert RF.GATE_SPEC.evaluate(good[:3], expected=9).verdict == "FAIL"


def test_build_rule_reads_two_percent_exactly_as_room():
    import run_flow as RF  # noqa: E402
    assert RF.build_rule({"a": 2.0, "b": 3.0}) == "room"
    assert RF.build_rule({"a": 1.9, "b": 3.0}) == "owner"
    assert RF.build_rule({"a": 1.0, "b": 1.9}) == "rest"
    assert RF.build_rule({"a": float("nan")}) == "blocked"


def test_fresh_seed_ranges_are_disjoint_from_banned_ranges():
    banned = banned_seeds()
    assert 20261313 in banned and 20270100 in banned and 20270508 in banned
    for s in CFG["fresh_seeds"]:
        for i in range(len(CFG["meshes"])):
            assert int(s) + i not in banned
    assert len(set(int(s) for s in CFG["fresh_seeds"])) == 3


def test_config_budget_cap_and_timeouts():
    assert float(CFG["budget_share"]) == 0.01
    assert float(CFG["waste_cap"]) == 1.5
    assert float(CFG["held_fraction"]) == 0.2
    limits = CFG["stage_limits"]
    assert (limits["labels"]["timeout_s"], limits["train"]["timeout_s"], limits["count"]["timeout_s"]) == (600, 1800, 900)
    assert all(v == "" or isinstance(v, str) for v in CFG["pins"].values())


def test_save_load_round_trip(tmp_path):
    import train_gpu as TG  # noqa: E402  (imports numpy only)
    state = {"0.weight": np.arange(12, dtype=np.float32).reshape(3, 4), "0.bias": np.arange(3, dtype=np.float32),
             "2.weight": np.ones((2, 3), np.float32), "2.bias": np.zeros(2, np.float32)}
    path = tmp_path / "model.npz"
    TG.save_model(path, state)
    back = TG.load_model(path)
    assert set(back) == set(state)
    for k in state:
        assert np.array_equal(back[k], state[k]) and back[k].dtype == np.float32


def test_static_scan_no_write_under_113_187_or_shared():
    forbidden = ("playground/113", "playground/187", "playground/_shared", "113_mip", "187_mip", "_shared")
    write_tokens = ("write_text", "savez", "_dump(", "mkdir", "open(")
    for name in ("run_flow.py", "train_gpu.py", "timed_retry_core.py"):
        for line in (SCRIPTS / name).read_text(encoding="utf-8").splitlines():
            if any(tok in line for tok in write_tokens):
                assert not any(f in line for f in forbidden), f"{name}: {line.strip()}"


def test_random_calls_only_in_split_or_train_functions():
    for name in ("timed_retry_core.py", "train_gpu.py", "run_flow.py"):
        tree = ast.parse((SCRIPTS / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                calls = [n for n in ast.walk(node) if isinstance(n, ast.Attribute)
                         and n.attr in ("default_rng", "random", "rand", "normal", "uniform")]
                if calls:
                    assert node.name.startswith(("split", "train")), f"{name}:{node.name} draws random numbers"
        assert "def decide" not in (SCRIPTS / name).read_text(encoding="utf-8")
    assert "ctx.decide(" not in (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")


def test_no_forbidden_word_in_idea_files():
    word = re.compile(r"\bagen" + "t", re.IGNORECASE)
    for path in IDEA.rglob("*"):
        if path.is_file() and path.suffix in (".py", ".md", ".bat", ".json"):
            assert not word.search(path.read_text(encoding="utf-8")), f"forbidden word in {path.name}"


def test_predict_forward_matches_numpy_on_cpu():
    pytest.importorskip("torch")
    import train_gpu as TG  # noqa: E402
    w0 = (np.sin(np.arange(64 * 16, dtype=np.float64)).reshape(64, 16) * 0.1).astype(np.float32)
    b0 = np.linspace(-0.1, 0.1, 64).astype(np.float32)
    w2 = (np.cos(np.arange(8 * 64, dtype=np.float64)).reshape(8, 64) * 0.1).astype(np.float32)
    b2 = np.linspace(-0.2, 0.2, 8).astype(np.float32)
    state = {"0.weight": w0, "0.bias": b0, "2.weight": w2, "2.bias": b2}
    x = np.sin(np.arange(5 * 16, dtype=np.float64)).reshape(5, 16).astype(np.float32)
    got = TG.predict_stacked([state], x, {"device": "cpu"})[0]
    h = np.maximum(x @ w0.T + b0, 0.0)
    want = 1.0 / (1.0 + np.exp(-(h @ w2.T + b2)))
    assert np.allclose(got, want, atol=1e-5)


def test_training_refuses_a_cpu_record():
    import train_gpu as TG  # noqa: E402
    with pytest.raises(RuntimeError):
        TG.train_stacked_fits(np.zeros((10, 16), np.float32), np.zeros((10, 4), np.float32), np.zeros(10, bool),
                              seeds=[1], cfg={"hidden": 4, "learning_rate": 0.1, "max_steps": 1, "patience": 1,
                                              "sync_every": 1, "precision": "fp32"},
                              device={"device": "cpu", "cpu_fallback": True})
