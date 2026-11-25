"""Idea 180: the gate's arithmetic, the pins, the camera paths and the flow's rules. These tests do not run the flow
or the GPU tool; they check the rules the flow applies and the files it reads."""
import hashlib
import importlib.util
import json
import math
import os
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
IDEA = os.path.abspath(os.path.join(HERE, ".."))
REPO = os.path.abspath(os.path.join(IDEA, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "playground", "_shared"))

import gate_math as G  # noqa: E402
import paths as PA  # noqa: E402
import run_flow as F  # noqa: E402
import tool_replay as TR  # noqa: E402
import tuning as TU  # noqa: E402
import two_layer_rule as R  # noqa: E402

CFG = json.load(open(os.path.join(IDEA, "configs", "two_layer.json"), encoding="utf-8"))


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def times(rng, seeds=3, meshes=3, views=40, scale=1.0):
    return rng.uniform(9e3, 3e4, size=(seeds, meshes, views)) * scale


# ---- gate arithmetic ------------------------------------------------------------------------------------

def test_worst_seed_then_median_over_meshes():
    base = np.full((3, 3, 10), 100.0)
    arm = np.full((3, 3, 10), 90.0)
    arm[1, 0] = 120.0   # mesh 0: seed 1 is the worst (1.2)
    arm[2, 1] = 95.0    # mesh 1: seed 2 is the worst (0.95)
    t = G.tier_ratio(arm, base)
    assert t["seed_per_mesh"] == [1, 2, 0]
    assert t["per_mesh"] == pytest.approx([1.2, 0.95, 0.9])
    assert t["median"] == pytest.approx(0.95)


def test_gate_tier_passes_only_with_the_ci_below_one():
    rng = np.random.default_rng(1)
    base = times(rng)
    assert G.gate_tier(base * 0.9, base, n=400)["passed"]
    assert not G.gate_tier(base * 1.05, base, n=400)["passed"]
    noisy = base * rng.uniform(0.7, 1.28, size=base.shape)   # the median is near 1: the upper end is above 1
    assert not G.gate_tier(noisy, base, n=400)["passed"]


def test_bootstrap_is_seeded_and_joint_over_meshes():
    rng = np.random.default_rng(2)
    o, b = times(rng)[0], times(rng)[0]
    assert G.bootstrap_upper(o, b, n=300) == G.bootstrap_upper(o, b, n=300)
    d = G.split_bootstrap_draws(40, 5, G.BOOT_SEED)
    assert d.shape == (5, 40) and d.min() >= 0 and d.max() < 40


def test_aa_control_limits():
    rng = np.random.default_rng(3)
    a = times(rng)
    assert G.aa_check(a, a * 1.0005, n=300)["ok"]
    assert not G.aa_check(a, a * 1.01, n=300)["ok"]


def test_decision_is_gate_a():
    ok = {"passed": True}
    bad = {"passed": False}
    assert G.decide_tier({"own_vs_v2": ok, "own_vs_whole": ok, "fast_vs_v2": ok}, True) == "PASS"
    assert G.decide_tier({"own_vs_v2": ok, "own_vs_whole": ok, "fast_vs_v2": bad}, True) == "FAIL"
    assert G.decide_tier({"own_vs_v2": ok, "own_vs_whole": bad, "fast_vs_v2": ok}, True) == "FAIL"
    assert G.decide_tier({"own_vs_v2": ok, "own_vs_whole": ok, "fast_vs_v2": ok}, False) == "INCOMPLETE"
    with pytest.raises(ValueError):
        G.decide_tier({"own_vs_v2": ok}, True)


def test_gate_row_feeds_the_gate_spec():
    rng = np.random.default_rng(4)
    base = times(rng)
    win = G.gate_tier(base * 0.9, base, n=300)
    lose = G.gate_tier(base * 1.1, base, n=300)
    rows = [G.gate_row(t, {"own_vs_v2": win, "own_vs_whole": win, "fast_vs_v2": win}) for t in ("T100k", "T250k", "T500k")]
    assert F.GATE_SPEC.evaluate(rows, expected=3).verdict == "PASS"
    rows[2] = G.gate_row("T500k", {"own_vs_v2": win, "own_vs_whole": win, "fast_vs_v2": lose})
    assert F.GATE_SPEC.evaluate(rows, expected=3).verdict == "FAIL"
    assert set(rows[0]) == {"unit"} | {c.metric for c in F.GATE_SPEC.criteria}


def test_frame_rule_is_149s_frame_cost():
    path = os.path.join(REPO, "playground", "149_gpu_resident_visibility", "scripts", "visibility_core.py")
    spec = importlib.util.spec_from_file_location("v149_for_tests_180", path)
    V = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(V)
    rng = np.random.default_rng(5)
    for _ in range(100):
        cold, warm, sub, dec = rng.uniform(9e3, 3e4), rng.uniform(9e3, 3e4), rng.uniform(0.0, 4e4), rng.uniform(0.0, 300.0)
        want = float(V.frame_cost([cold], [warm], [sub], [dec], "x")[0])
        rec = {"cold_ns": str(cold), "warm_ns": str(warm), "host_submit_ns": str(sub), "host_decide_ns": str(dec)}
        assert F._frame(rec) == pytest.approx(want, rel=1e-12)


def test_quick_early_stop_needs_both_paths_slower_and_many_wasted():
    assert G.quick_early_stop(1.05, 1.02, 45.0, 10.0)
    assert not G.quick_early_stop(1.05, 0.98, 45.0, 45.0)
    assert not G.quick_early_stop(1.05, 1.02, 20.0, 10.0)


def test_pct_reads_plainly():
    assert G.pct(0.8) == "20.0 % faster" and G.pct(1.05) == "5.0 % slower"


# ---- config, gate file and pins ---------------------------------------------------------------------------

def test_gate_file_says_confirmed_option_a():
    text = open(os.path.join(IDEA, "configs", "gate.yaml"), encoding="utf-8").read()
    assert "status: CONFIRMED" in text and "confirmed_by: owner" in text and "confirmed_on: 2026-11-24" in text
    assert "option: A" in text
    for c in F.GATE_SPEC.criteria:
        assert f"{c.metric}:" in text
    assert "CONFIRMED by the owner 2026-11-24" in F.GATE
    # owner 2026-11-25: the A/A control on the first seed only, 10 timed rounds; the gate's thresholds are unchanged
    assert "(owner 2026-11-25)" in text and "first seed only" in text and "10 timed rounds" in text
    assert "A/A control (the live baseline twice, adjacent, alternating) must be within 0.25 % of 1" in F.GATE


def test_settings_load_into_the_rule():
    v2 = F.rule_config(CFG["v2_setting"], F.layer2_setting(), "off")
    assert (v2.K, v2.zone_deg, v2.store) == (1, 2.0, "ring")           # winner 160's setting
    on = F.rule_config(CFG["onion_setting"], F.layer2_setting(), "arc")
    assert (on.K, on.zone_deg) == (4, 4.0)                              # winner 165's tuned setting
    for point in F.tuning_grid(False) + F.tuning_grid(True):
        l2 = F.layer2_setting(point)
        assert l2["split"] == 1 and (l2["lead"], l2["share"]) == (point["lead"], point["share"])
    assert len(F.tuning_grid(False)) == 6 and len(F.tuning_grid(True)) == 2
    # the improved rule (the arm two160) and the first rule (two160_v1) read the same lead, share and margin
    new = F.rule_config(CFG["v2_setting"], F.layer2_setting(), "arc2")
    old = F.rule_config(CFG["v2_setting"], F.layer2_setting(), "arc")
    assert (new.mode, old.mode) == ("arc2", "arc") and (new.lead, new.share, new.margin) == (old.lead, old.share, old.margin)
    assert new.miss_ahead and new.wide_steps == 1 and new.chain == 2 and new.same_frame and new.retire_miss
    assert not old.miss_ahead and old.chain == 1 and old.wide_steps == 0
    # winner 165's cache has a 4 degree zone: a widened zone's ceiling is never below it
    assert F.rule_config(CFG["onion_setting"], F.layer2_setting(), "arc2").zone_max_deg >= 4.0


def test_onion_setting_is_winner_165s_frozen_choice():
    frozen = os.path.join(REPO, "playground", "_output", "165_configurable_onion_cache", "full", "04_tune", "frozen_settings.json")
    if not os.path.isfile(frozen):
        pytest.skip("winner 165's frozen settings are not on this machine")
    chosen = json.load(open(frozen, encoding="utf-8"))["settings"]["chosen"]["per_view"]
    for k in ("K", "zone_deg", "shells_per_octave", "search", "store"):
        assert CFG["onion_setting"][k] == chosen[k], k


def test_tool_arguments_match_the_replay_arguments():
    import argparse
    ap = argparse.ArgumentParser()
    TR.add_setting_args(ap)
    l2 = F.layer2_setting({"lead": 4, "share": 0.5})
    for setting in (CFG["v2_setting"], CFG["onion_setting"]):
        args = F.layer2_args(l2, setting)
        at = args.index("--lean-impl")
        assert args[at + 1] == CFG["lean_impl"] and CFG["lean_impl"] in ("compute", "vertex")
        args = args[:at] + args[at + 2:]                       # the lean run's kind is the tool's alone
        for mode in ("arc2", "arc", "pf158"):
            a = ap.parse_args(["--mode", mode] + [x for x in F.cache_args(setting) if x not in ("--search", "linear", "--protocol", "view")] + args)
            assert TR.config_from_args(a) == F.rule_config(setting, l2, mode)
    with pytest.raises(ValueError):
        F.cache_args({**CFG["v2_setting"], "search": "bucketed"})


def test_arm_specs_and_paths():
    specs = F.arm_specs(F.ARMS_A, "net.x149net")
    assert specs == ["whole=whole", "live=live", "live_b=live", "v2=v2:net.x149net", "two160=two:net.x149net", "v2_opt=v2_opt:net.x149net",
                     "pf158=pf158:net.x149net", "two160_v1=two_v1:net.x149net"]
    assert F.arm_specs(F.ARMS_B, "n") == ["onion=onion:n", "two165=two:n"]
    assert F.path_names(F._ALL_PATHS) == ["own", "s0.125_nNone", "s0.5_nNone", "s2_nNone", "s0.125_n16", "s0.5_n16", "s0.125_n4", "mom", "nomom"]
    assert F.GATE_PATHS == ("own", "s0.5_nNone")
    assert F.seeds_for("own", [1, 2, 3], [1]) == [1, 2, 3] and F.seeds_for("s2_nNone", [1, 2, 3], [1]) == [1]
    with pytest.raises(ValueError):
        F.path_names(["nope"])


def test_probe_model_recovers_startup_view_and_round_costs():
    cost = lambda views, rounds: 3.0 + views * (0.7 + rounds * 0.11)  # noqa: E731
    m = F.probe_model(cost(6, 3), cost(2, 3), 0.11, 6, 2, 3)
    assert m["startup"] == pytest.approx(3.0) and m["per_view"] == pytest.approx(0.7) and m["per_round"] == pytest.approx(0.11)
    noisy = F.probe_model(5.0, 5.2, 0.11, 6, 2, 3)                   # a slower small run: nothing goes below zero
    assert noisy["per_view"] == 0.0 and noisy["startup"] == pytest.approx(5.0 - 6 * 3 * 0.11)


def test_round_seconds_come_from_the_tools_own_timers():
    rec = lambda cold, warm, decide: {"cold_ns": str(cold), "warm_ns": str(warm), "host_decide_ns": str(decide)}  # noqa: E731
    rows = {(1, "whole"): rec(30000, 30000, 50), (1, "v2"): rec(24000, 22000, 150),
            (2, "whole"): rec(32000, 32000, 50), (2, "v2"): rec(26000, 24000, 150)}
    w, f = int(CFG["warm_cycles"]), F.FRAMES
    one = (f * 30000 + f * w * 30000 + 17 * f * (1 + w) * 50 + f * 24000 + f * w * 22000 + 17 * f * (1 + w) * 150) / 1e9
    two = (f * 32000 + f * w * 32000 + 17 * f * (1 + w) * 50 + f * 26000 + f * w * 24000 + 17 * f * (1 + w) * 150) / 1e9
    assert F.round_seconds(rows, [1, 2], ("whole", "v2")) == pytest.approx(0.5 * (one + two))
    assert F.round_seconds(rows, [1], ("whole",)) < F.round_seconds(rows, [1], ("whole", "v2"))
    src = open(os.path.join(IDEA, "cpp", "src", "nosp_x180_two_layer_onion.cpp"), encoding="utf-8").read()
    assert f"constexpr int kDecideReps = {F.HOST_DECIDE_REPS};" in src


def test_estimate_counts_every_arm_run():
    # gate_noaa: the gated set without the A/A pair (its own round cost, the seeds after the first under "first")
    models = {t: {"gate": {"startup": 4.0, "per_view": 0.5 * k, "per_round": 0.10 * k},
                  "gate_noaa": {"startup": 4.0, "per_view": 0.5 * k, "per_round": 0.08 * k},
                  "plain": {"startup": 2.0, "per_view": 0.05 * k, "per_round": 0.01 * k}}
              for t, k in (("T100k", 1.0), ("T250k", 2.0), ("T500k", 4.0))}
    per_tier = {"T100k": 3, "T250k": 3, "T500k": 3}
    m = F.estimate_minutes(models, per_tier, 108, 25, F._ALL_PATHS, 3, 1, 36)
    for tier, mod in models.items():
        g, p, n = mod["gate"], mod["plain"], mod["gate_noaa"]
        # per gate path and mesh: the first seed with the A/A pair, then two seeds without it (no hole audit, 109 views)
        gated = 3 * ((4.0 + 109 * (g["per_view"] + 25 * g["per_round"])) + 2 * (4.0 + 109 * 25 * n["per_round"]))
        v2_opt = 3 * 109 * (p["per_view"] + 25 * p["per_round"])
        first_mesh = 2 * 109 * (p["per_view"] + 25 * p["per_round"]) + (2.0 + 109 * 2 * (p["per_view"] + 25 * p["per_round"]))
        reported = (2.0 + 37 * len(F.ARMS_REP) * (p["per_view"] + 25 * p["per_round"])) + (2.0 + 37 * 2 * (p["per_view"] + 25 * p["per_round"]))
        assert m[tier] == pytest.approx((2 * (gated + v2_opt + first_mesh) + 7 * reported) / 60.0)
    only = F.estimate_minutes(models, per_tier, 108, 25, list(F.GATE_PATHS), 3, 1, 36)
    before = F.estimate_minutes(models, per_tier, 108, 25, F._ALL_PATHS, 3, 1, 108, trimmed=False)
    assert sum(before.values()) > sum(m.values()) > sum(only.values())
    # the trim never touches the gated arms' rounds: 3 meshes x 2 paths x (the pair on seed 1 + 2 seeds without it) x 109 views x 25 rounds
    gated_rounds = sum(3 * 2 * 109 * 25 * (models[t]["gate"]["per_round"] + 2 * models[t]["gate_noaa"]["per_round"]) for t in models) / 60.0
    assert sum(only.values()) > gated_rounds and sum(F.estimate_minutes(models, per_tier, 108, 25, list(F.GATE_PATHS), 3, 1, 108, trimmed=False).values()) > gated_rounds


def test_the_control_runs_on_the_first_seed_only_and_the_arm_sets_per_seed():
    assert CFG["aa_control"]["seeds"] == "first" and F.AA_SEEDS == "first"
    assert CFG["repeats"] == {"quick": 20, "full": 10} and CFG["warmup"] == {"quick": 5, "full": 5}   # owner 2026-11-25: 10 timed rounds
    assert F.ARMS_GATE_NO_AA == tuple(a for a in F.ARMS_GATE if a != "live_b")                      # the other arms keep their order
    assert F.aa_on_seed(1337, F.SEEDS, "first") and not F.aa_on_seed(2024, F.SEEDS, "first") and not F.aa_on_seed(7, F.SEEDS, "first")
    assert all(F.aa_on_seed(s, F.SEEDS, "all") for s in F.SEEDS) and F.aa_on_seed(7, [7], "first")   # a quick run: one seed
    with pytest.raises(ValueError):
        F.aa_on_seed(1, [1], "some")
    assert F.arms_for("own", False, True, aa=False) == F.ARMS_GATE_NO_AA
    assert F.arms_for("own", False, True, aa=True) == F.ARMS_GATE and F.arms_for("own", False) == F.ARMS_GATE
    assert F.arms_for("own", True, True, aa=False) == F.ARMS_A                                      # the first seed keeps the pair
    assert F.arms_for("s0.5_nNone", False, tier_first=False, aa=False) == F.ARMS_GATE_NO_AA
    assert F.arms_for("mom", False, aa=False) == F.ARMS_REP


def test_hole_audit_runs_with_the_first_seed_only():
    """Holes are reported only and read from the first seed's files: the other seeds' runs skip the audit (the tool's
    audit stride 0). The timed rounds are the same either way."""
    kw = dict(repeats=20, warmup=5, path_file=None)
    with_audit = F._common("time", "T100k_1", [0.0, 0.0, 0.0], 1.0, "poses.csv", "rows.txt", "out", **kw)
    without = F._common("time", "T100k_1", [0.0, 0.0, 0.0], 1.0, "poses.csv", "rows.txt", "out", audit=False, **kw)
    at = with_audit.index("--audit-stride")
    assert with_audit[at + 1] == "4" and without[at + 1] == "0"
    assert with_audit[:at + 1] == without[:at + 1] and with_audit[at + 2:] == without[at + 2:]
    src = open(os.path.join(IDEA, "scripts", "run_flow.py"), encoding="utf-8").read()
    assert "audit=seed == seeds[0]" in src


def test_reported_paths_time_fewer_views_and_gate_paths_every_view():
    held = list(range(1000, 1108))
    assert F.rows_for("own", held, 108) == held and F.rows_for("s0.5_nNone", held, 108) == held
    assert F.rows_for("s2_nNone", held, 108) == held[:F.REPORTED_VIEWS] and F.REPORTED_VIEWS == 36
    assert F.rows_for("mom", held, 12) == held[:12]                                   # a quick run has fewer views than the trim
    assert CFG["full_views"] == 108 and CFG["seeds"] == [1337, 2024, 7] and len(CFG["meshes"]) == 9


def test_gate_paths_run_every_mesh_and_reported_paths_the_first_of_each_tier():
    order = list(CFG["meshes"])
    tier_of = {m: m.rsplit("_", 1)[0] for m in order}
    assert F.meshes_for("own", order, tier_of) == order and F.meshes_for("s0.5_nNone", order, tier_of) == order
    assert F.meshes_for("s2_nNone", order, tier_of) == ["T100k_1", "T250k_1", "T500k_1"]
    assert F.arms_for("own", True) == F.ARMS_A and F.arms_for("own", False) == F.ARMS_GATE
    # reported arms on a gate path: v2_opt on every mesh, pf158 and the first rule on the first mesh of each tier
    assert F.arms_for("own", True, tier_first=False) == F.ARMS_GATE + ("v2_opt",)
    assert F.arms_for("s0.5_nNone", False, tier_first=False) == F.ARMS_GATE
    assert set(F.ARMS_A) - set(F.ARMS_GATE) == {"v2_opt", "pf158", "two160_v1"}
    assert F.first_of_tiers(order, tier_of) == ["T100k_1", "T250k_1", "T500k_1"]
    assert F.arms_for("mom", True) == F.ARMS_REP and "live" not in F.ARMS_REP
    assert {"whole", "live", "live_b", "v2", "two160"} == set(F.ARMS_GATE)


def test_all_pins_match_their_files():
    checked = 0
    for path, want in F.pin_entries():
        if not path.is_file():
            pytest.skip(f"pinned file not on this machine: {path}")
        assert sha(path) == want, str(path)
        checked += 1
    assert checked == 6 + 27 + 9 + 9 + 9
    for rel, want in CFG["step1_pins"].items():
        full = os.path.join(REPO, rel)
        if os.path.isfile(full):
            assert sha(full) == want, rel


def test_winner_folders_hold_the_copied_sources_unchanged():
    """The copied files that this idea did not change are byte-identical to winner 165's (line endings aside)."""
    win = os.path.join(REPO, "winning_ideas", "165_configurable_onion_cache", "cpp")
    mine = os.path.join(IDEA, "cpp")
    for rel in ("src/x149_gl.cpp", "src/x149_gl.hpp", "src/x149_math.hpp", "shaders/misc.glsl"):
        a = open(os.path.join(win, rel), "rb").read().replace(b"\r\n", b"\n")
        b = open(os.path.join(mine, rel), "rb").read().replace(b"\r\n", b"\n")
        assert a == b, rel


IDEA_MACROS = ("PART_RANGE", "NET_MULTI", "VERT_STAGE")


def without_idea_180(text):
    """The shader's lines as the preprocessor keeps them with none of idea 180's macros defined (only the conditionals
    on those macros are evaluated), less the comment lines that name idea 180."""
    out, stack = [], []   # per open conditional: None (not idea 180's) or [this branch kept, a branch already kept]
    for line in text.splitlines():
        t = line.strip()
        ours = any(m in t for m in IDEA_MACROS)
        if t.startswith(("#ifdef", "#ifndef", "#if ")):
            if ours:
                kept = t.startswith("#ifndef")
                stack.append([kept, kept])
                continue
            stack.append(None)
        elif t.startswith("#elif") and stack and stack[-1] is not None:
            assert ours, line
            stack[-1][0] = False
            continue
        elif t.startswith("#else") and stack and stack[-1] is not None:
            stack[-1][0] = not stack[-1][1]
            stack[-1][1] = True
            continue
        elif t.startswith("#endif"):
            if stack.pop() is not None:
                continue
        if not all(e is None or e[0] for e in stack):
            continue
        if t.startswith("//") and "idea 180" in t.lower():
            continue
        out.append(line)
    assert not stack
    return out


def test_shader_without_idea_180s_variants_is_the_winners_shader():
    """cull.comp differs from winner 165's only inside conditionals on PART_RANGE, NET_MULTI and VERT_STAGE (and in
    comment lines that name idea 180): with none of them defined the source is the winners' source, line for line."""
    win = open(os.path.join(REPO, "winning_ideas", "165_configurable_onion_cache", "cpp", "shaders", "cull.comp"), encoding="utf-8").read()
    mine = open(os.path.join(IDEA, "cpp", "shaders", "cull.comp"), encoding="utf-8").read()
    assert without_idea_180(mine) == win.splitlines()
    assert without_idea_180(win) == win.splitlines()              # the winners' file has none of these conditionals
    for macro in IDEA_MACROS:
        assert macro in mine


def test_copied_arms_still_run_the_copied_pass():
    """The arms whole, live, v1..v4 and onion submit through RunCull (the copied pass); only the two-layer arms and
    v2_opt use the lean pass. Read from the source: V2's and the onion's submit lines are winner 165's."""
    win = open(os.path.join(REPO, "winning_ideas", "165_configurable_onion_cache", "cpp", "src", "nosp_x149_gpu_visibility.cpp"), encoding="utf-8").read()
    mine = open(os.path.join(IDEA, "cpp", "src", "nosp_x180_two_layer_onion.cpp"), encoding="utf-8").read()
    for block in ("""        case Kind::V2:
            if (d.prog != nullptr) {
                BindNet(a, *d.prog);
                sc.RunCull(*d.prog, c, a.cmdBuf, 0, a.counterBuf, 0);
            }
            sc.DrawList(c, a.cmdBuf, 0, a.counterBuf, 0);
            break;""",
                  """        case Kind::V2:
            // The zone test: the network runs only when the camera has left the stored answer's ball.
            if (!a.haveLast || !InsideBall(c.cam.eye, a.lastEye, sc.s.rig, sc.s.zone)) {
                d.prog = &sc.Cull("#define NET_ALL\\n" + NetDefines(NetOf(a)));
                a.haveLast = true;
                a.lastEye = c.cam.eye;
                ++a.count.netRuns;
            }
            break;"""):
        assert block in win and block in mine
    # the copied pass itself: the same GL calls in the same order (the marks compile to nothing in the timed arms)
    body = mine[mine.index("    void RunCullM("):mine.index("    /// Idea 180: the lean network run.")]
    calls = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("gl.")]
    ref = win[win.index("    void RunCull("):win.index("    /// Exact visibility of one pose")]
    assert calls == [ln.strip() for ln in ref.splitlines() if ln.strip().startswith("gl.")] and len(calls) == 17


# ---- camera paths ---------------------------------------------------------------------------------------

def test_own_path_is_the_tools_path():
    """paths.own_path against idea 165's recorded eyes of winner 160's own path (float32 in the file)."""
    eyes_file = os.path.join(REPO, CFG["step1"]["own_path_eyes"].format(mesh="T100k_1"))
    if not os.path.isfile(eyes_file):
        pytest.skip("idea 165's recorded eyes are not on this machine")
    rig, unit, views = PA.read_eyes(eyes_file)
    assert len(views) == 109 and views[0][0] == views[1][0]            # the priming copy of the first view
    poses = F._poses("T100k_1")
    for v, eyes in views[1:4]:
        mine = PA.own_path(poses[v][1:4], poses[v][4:7], poses[v][7:10], F.FRAMES, float(CFG["path_amp_deg"]))
        assert eyes.shape == (64, 3)
        assert np.abs(mine - eyes).max() < 2e-5 * np.abs(eyes).max()


def test_path_files_reproduce_idea_163s_recorded_paths(tmp_path):
    rec = os.path.join(REPO, CFG["step1"]["paths_163"].format(mesh="T100k_1", setting="s0.5_n16", seed=1337))
    if not os.path.isfile(rec):
        pytest.skip("idea 163's recorded paths are not on this machine")
    info = F._mesh("T100k_1")
    rows = info["held"][:6]
    files = F.write_paths(tmp_path, "T100k_1", info["rig"], F._poses("T100k_1"), rows, ["own", "s0.5_nNone", "s0.5_n16", "mom", "nomom"], "held")
    assert sorted(files) == ["mom", "nomom", "s0.5_n16", "s0.5_nNone"]   # the own path needs no file
    theirs = PA.read_path_file(rec, 64)
    mine = PA.read_path_file(files["s0.5_n16"], 64)
    assert sorted(mine) == sorted(rows)
    for v in rows:
        assert np.array_equal(mine[v], theirs[v])


def test_momentum_walk_has_momentum_and_the_other_walk_has_none():
    rig = np.array([0.2, 0.1, -0.3])
    e0 = rig + np.array([5.0, 2.0, 1.0])
    mom = PA.split_momentum_walk(e0, rig, 0.5, 200, (1, 2, 3))
    nom = PA.split_no_momentum_walk(e0, rig, 0.03, 200, (1, 2))

    def step_cosine(p):
        d = np.diff(p, axis=0)
        return float(np.mean([d[i] @ d[i + 1] / np.linalg.norm(d[i]) / np.linalg.norm(d[i + 1]) for i in range(len(d) - 1)]))

    def step_deg(p):
        u = (p - rig) / np.linalg.norm(p - rig, axis=1, keepdims=True)
        return np.degrees(np.arccos(np.clip(np.sum(u[:-1] * u[1:], axis=1), -1, 1)))

    assert step_cosine(mom) > 0.95 and abs(step_cosine(nom)) < 0.2
    assert np.allclose(step_deg(mom), 0.5, atol=1e-6)
    assert np.allclose(step_deg(nom), math.degrees(0.03), atol=1e-6)
    assert np.array_equal(mom, PA.split_momentum_walk(e0, rig, 0.5, 200, (1, 2, 3)))       # the same key, the same path
    assert not np.array_equal(mom, PA.split_momentum_walk(e0, rig, 0.5, 200, (1, 2, 4)))
    assert np.array_equal(mom[0], e0) and np.array_equal(nom[0], e0)


def test_read_eyes_keeps_a_repeated_view_apart(tmp_path):
    f = tmp_path / "e.csv"
    f.write_text("# rig 0 0 0 unit 1\nview,frame,x,y,z\n7,0,1,0,0\n7,1,1,0,0.1\n7,0,1,0,0\n7,1,1,0,0.1\n8,0,0,1,0\n8,1,0,1,0.1\n", encoding="utf-8")
    _, unit, views = PA.read_eyes(f)
    assert unit == 1.0 and [v for v, _ in views] == [7, 7, 8] and all(e.shape == (2, 3) for _, e in views)


# ---- tuning views and the replay --------------------------------------------------------------------------

def test_tuning_views_never_touch_a_held_out_view():
    info = F._mesh("T100k_1")
    poses = F._poses("T100k_1")
    rig = np.asarray(info["rig"])
    held = np.asarray([(np.asarray(poses[r][1:4]) - rig) / np.linalg.norm(np.asarray(poses[r][1:4]) - rig) for r in info["held"]])
    tune = TU.split_tuning_directions(held, F.TUNE_N, F.TUNE_SEED, F.TUNE_SEP)
    assert tune.shape == (24, 3)
    assert np.degrees(np.arccos(np.clip(tune @ held.T, -1, 1))).min() >= 5.0
    guard = TU.HeldOutGuard(info["held"])
    with pytest.raises(PermissionError):
        guard.tuning_view(info["held"][0])


def test_frozen_settings_detect_a_change(tmp_path):
    f = tmp_path / "frozen.json"
    digest = TU.freeze_settings(f, F.layer2_setting(), {"points": F.tuning_grid(True)})
    assert TU.verify_frozen(f) == digest
    doc = json.load(open(f, encoding="utf-8"))
    doc["settings"]["chosen"]["lead"] = 8
    json.dump(doc, open(f, "w", encoding="utf-8"))
    with pytest.raises(ValueError):
        TU.verify_frozen(f)


def test_replay_counts_match_run_passes_and_compare_finds_a_difference():
    rig = np.array([0.0, 0.0, 0.0])
    views = [(5, np.asarray([[4 * math.cos(math.radians(0.23 * k)), 0.0, 4 * math.sin(math.radians(0.23 * k))] for k in range(64)]))]
    cfg = R.TwoLayerConfig(mode="arc")
    rows = TR.replay(rig, 1.0, [views[0], views[0]], cfg, warm_cycles=1, arithmetic="float64")   # with the priming copy
    assert len(rows) == 1
    ref = R.run_passes(cfg, rig, 1.0, np.asarray(views[0][1], np.float32).astype(np.float64))
    assert (rows[0]["cold_runs"], rows[0]["warm_runs"]) == tuple(ref["runs"])
    assert (rows[0]["cold_prefetch"], rows[0]["warm_prefetch"]) == tuple(ref["prefetch"])
    same, diffs = TR.compare(rows, [dict(rows[0])])
    assert same and not diffs
    other = dict(rows[0], warm_runs=rows[0]["warm_runs"] + 1)
    same, diffs = TR.compare(rows, [other])
    assert not same and diffs[0][1] == "warm_runs"
    four = TR.replay(rig, 1.0, views, cfg, warm_cycles=4, arithmetic="float64")
    assert four[0]["cold_runs"] == rows[0]["cold_runs"]


def test_wasted_share_and_runs_per_frame():
    two = {(1, "two160"): {"cold_prefetch": "4", "warm_prefetch": "4", "cold_wasted": "1", "warm_wasted": "1"},
           (2, "two160"): {"cold_prefetch": "0", "warm_prefetch": "0", "cold_wasted": "0", "warm_wasted": "0"}}
    assert F.wasted_pct(two, [1, 2], "two160") == pytest.approx(25.0)
    assert F.wasted_pct(two, [2], "two160") is None
    assert F._runs_per_frame({"net_runs_cold": "8", "net_runs_warm": "6"}) == pytest.approx(7.0 / 64.0)


def test_step1_record_says_continue():
    if not F.STEP1_RECORD.is_file():
        pytest.skip("step 1 has not been run on this machine")
    rec = json.load(open(F.STEP1_RECORD, encoding="utf-8"))
    stop = rec["early_stop"]
    assert stop["stop"] is False
    assert stop["cut_own_pct"] >= 10.0 or stop["cut_s0.5_pct"] >= 10.0
    assert all(v is None or v >= 80.0 for v in stop["hit_rate_constant_turns_pct"].values())
    d = rec["diagnosis_126"]["recorded_126"]
    assert d["pred126_within_tolerance_pct"] < 1.0                      # idea 126's predictor missed on its own paths
    assert d["pred126_median_position_error_radii"] > d["stay_put_median_position_error_radii"]
    assert abs(d["mean_cosine_between_successive_steps"]) < 0.1         # ... because its paths have no momentum


def test_flow_lists_its_stages_and_never_decides_outside_the_gate_spec():
    names = [s.name for s in F.STAGES]
    assert names == ["source", "rule", "tool", "split", "paths", "tune", "estimate", "timing", "profile", "breakdown", "shots", "score", "summary"]
    assert F.TIMED_STAGES == ["tune", "estimate", "timing", "profile", "breakdown"]
    src = open(os.path.join(IDEA, "scripts", "run_flow.py"), encoding="utf-8").read()
    assert "ctx.decide(" not in src and "Context.decide_gate(" in src
