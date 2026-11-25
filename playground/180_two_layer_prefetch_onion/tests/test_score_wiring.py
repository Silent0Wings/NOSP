"""Idea 180: the score and summary stages on made-up tool files (a wiring test: the flow is never run here and the
numbers below are fixtures, not measurements). It checks that the stages read the tool's files the way the tool writes
them, that a clearly faster two160 passes gate A and that a slower one on the 0.5 degree path fails it."""
import os
import sys
import types

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "playground", "_shared"))

import run_flow as F  # noqa: E402
from pipeline import Incomplete  # noqa: E402

TIME_HEAD = ("view,arm,cold_ns,warm_ns,cold_min_ns,warm_min_ns,host_submit_ns,host_decide_ns,net_runs_cold,net_runs_warm,"
             "pyr_builds_cold,pyr_builds_warm,audited_frames,kept_parts,visible_parts,visible_px,holes_cold,holes_warm,"
             "hole_px_cold,hole_px_warm,false_keeps,verify_model_false_culls,verify_checked,verify_stale_exact")
TWO_HEAD = ("view,arm,frames,cold_runs,warm_runs,cold_prefetch,warm_prefetch,cold_prefetch_chunks,warm_prefetch_chunks,"
            "cold_spare_hits,warm_spare_hits,cold_retired_hits,warm_retired_hits,cold_wasted,warm_wasted,cold_sleeps,"
            "warm_sleeps,cold_comparisons,warm_comparisons")
FRAMES_HEAD = ("view,arm,frames,rounds,mean_ns,p50_ns,p95_ns,p99_ns,max_ns,run_frames,run_mean_ns,prefetch_frames,"
               "prefetch_mean_ns,plain_frames,plain_mean_ns")
MESHES = ["T100k_1", "T100k_2", "T250k_1", "T500k_1"]
VIEWS = [11, 12, 13, 14, 15, 16]
SEEDS = [1337, 2024, 7]
PATHS = ["own", "s0.5_nNone", "s2_nNone"]
BASE_NS = {"whole": 30000.0, "live": 26000.0, "live_b": 26000.0, "v2": 22000.0, "pf158": 22500.0, "onion": 20000.0,
           "v2_opt": 21000.0, "two160_v1": 20900.0}
STAGES_HEAD = "view,arm,frames,rounds,misses,prefetches,spare_hits,retired_hits,wasted," + ",".join(
    f"{n}_{k}" for n in F.STAGE_NAMES for k in ("mean", "p50", "p95", "p99", "n", "when"))


def write_run(prefix, arms, speed, rng, slow_two=False):
    """A fixture time.csv and two.csv: two160 and two165 at `speed` x their baseline (v2, onion)."""
    lines = ["# tool=nosp_x180_two_layer_onion", "# renderer=NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2", TIME_HEAD]
    two = [TWO_HEAD]
    for v in [VIEWS[0]] + VIEWS:   # the priming copy of the first view comes first
        for arm in arms:
            base = BASE_NS.get(arm, BASE_NS["v2"] if arm == "two160" else BASE_NS["onion"])
            factor = (1.08 if slow_two else speed) if arm in ("two160", "two165") else 1.0
            ns = base * factor * (1.0 + 0.002 * rng.standard_normal())
            if arm == "live_b":
                ns = BASE_NS["live"] * (1.0 + 0.0002 * rng.standard_normal())
            if arm == "live":
                ns = BASE_NS["live"]
            lines.append(f"{v},{arm},{ns},{ns},{ns},{ns},1500,90,7,6,0,0,32,400,380,50000,1,0,5,0,20,0,0,0")
            if arm in ("two160", "two160_v1", "pf158", "two165"):
                two.append(f"{v},{arm},64,1,0,3,2.5,3,2.5,3,2.5,1,1,0,0.25,0,0,70,66")
    with open(prefix + "_time.csv", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(prefix + "_two.csv", "w", encoding="utf-8") as f:
        f.write("\n".join(two) + "\n")


def make_ctx(tmp_path, slow_fast_path):
    rng = np.random.default_rng(180)
    tier_of = {m: m.rsplit("_", 1)[0] for m in MESHES}
    timing, profile = {}, {}
    for m in MESHES:
        for path in PATHS:
            if m not in F.meshes_for(path, MESHES, tier_of):
                continue
            for seed in F.seeds_for(path, SEEDS, [SEEDS[0]]):
                d = tmp_path / m / path / f"s{seed}"
                d.mkdir(parents=True)
                slow = slow_fast_path and path == "s0.5_nNone" and m == "T500k_1"
                tier_first = m in F.first_of_tiers(MESHES, tier_of)
                # the A/A pair (live_b) only where the run's control applies: the first seed under "first" (owner 2026-11-25)
                write_run(str(d / "a"), F.arms_for(path, seed == SEEDS[0], tier_first, F.aa_on_seed(seed, SEEDS)), 0.9, rng, slow)
                entry = {"rows": VIEWS, "a": str(d / "a")}
                if seed == SEEDS[0] and tier_first:
                    write_run(str(d / "b"), F.ARMS_B, 0.95, rng)
                    entry["b"] = str(d / "b")
                timing[f"{m}|{path}|{seed}"] = entry
        for path in ("own", "s0.5_nNone"):
            f = tmp_path / f"{m}_{path}_frames.csv"
            rows = ["# tool=nosp_x180_two_layer_onion", FRAMES_HEAD]
            for v in VIEWS[:3]:
                for arm in ("whole", "v2", "two160"):
                    rows.append(f"{v},{arm},128,5,21000,20000,45000,47000,52000,13,46000,0,0,115,18000")
            f.write_text("\n".join(rows) + "\n", encoding="utf-8")
            profile[f"{m}|{path}"] = {"rows": VIEWS[:3], "csv": str(f)}
    ctx = types.SimpleNamespace()
    ctx.mode = "full"
    ctx.p = {"seeds": SEEDS}
    ctx.stage_dir = tmp_path
    ctx.out = {"order": MESHES, "meshes": {m: {"tier": tier_of[m]} for m in MESHES}, "timing": timing, "profile": profile,
               "paths": PATHS, "reported_seeds": [SEEDS[0]], "chosen": F.layer2_setting(),
               "step1": {"cut_own_pct": 52.0, "cut_fast_pct": 26.3}, "screenshots": {"count": 0, "index": "none"}}
    return ctx


def stage(name):
    return next(s for s in F.STAGES if s.name == name).fn


def add_breakdown(ctx, tmp_path):
    """Fixture files of the breakdown stage for the first mesh of each tier: a stages.csv and a cost.csv."""
    out = {}
    for m in ("T100k_1", "T250k_1", "T500k_1"):
        rows = [STAGES_HEAD]
        for v in [VIEWS[0]] + VIEWS[:2]:
            for arm in F.ARMS_STAGES:
                cells = []
                for name in F.STAGE_NAMES:
                    when = 70000.0 if name == "g_l1_pass" else (16000.0 if name == "g_draw" else 100.0)
                    n = 8 if name.startswith("g_l1") or name == "s_l1" else 128
                    cells += [when * n / 128, 0 if n < 64 else when, when, when, n, when]
                rows.append(f"{v},{arm},128,5,8,4,5,1,1," + ",".join(str(c) for c in cells))
        sfile = tmp_path / f"{m}_stages.csv"
        sfile.write_text("\n".join(["# tool=nosp_x180_two_layer_onion"] + rows) + "\n", encoding="utf-8")
        cost = ["view,impl,runs,gpu_ns,submit_ns", "11,whole,0,27000,100", "11,draw,0,16000,100"]
        for impl, one in (("copied", 71000), ("lean", 72000), ("lean_one", 72000), ("vertex", 50000), ("vertex_one", 50000)):
            for k in (1, 2, 4):
                extra = one * k if impl in ("copied", "lean", "vertex") else one + 1000 * (k - 1)
                cost.append(f"11,{impl},{k},{16000 + extra},300")
        cfile = tmp_path / f"{m}_cost.csv"
        cfile.write_text("\n".join(cost) + "\n", encoding="utf-8")
        out[m.rsplit("_", 1)[0]] = {"mesh": m, "rows": VIEWS[:2], "stages": {"own": [str(sfile)]}, "cost": str(cfile)}
    ctx.out["breakdown"] = out


def test_breakdown_tables_reach_the_summary(tmp_path):
    ctx = make_ctx(tmp_path, slow_fast_path=False)
    add_breakdown(ctx, tmp_path)
    units = stage("score")(ctx)["units"]
    b = units["T100k"]["breakdown"]
    assert b["mesh"] == "T100k_1" and b["views"] == 2 and set(b["stages"]["own"]) == set(F.ARMS_STAGES)
    two = b["stages"]["own"]["two160"]
    assert two["stages"]["g_l1_pass"]["when_us"] == pytest.approx(70.0)            # one network pass, when a frame has one
    assert two["stages"]["g_l1_pass"]["mean_us"] == pytest.approx(70.0 * 8 / 128)  # ... and spread over every frame
    assert two["stages"]["g_l1_pass"]["frames_share"] == pytest.approx(8 / 128)
    assert two["stages"]["g_draw"]["p50_us"] == pytest.approx(16.0)
    assert two["per_frame"] == {"misses": pytest.approx(8 / 128), "prefetches_issued": pytest.approx(4 / 128),
                                "prefetches_used": pytest.approx(4 / 128), "prefetches_wasted": pytest.approx(1 / 128),
                                "retired_list_hits": pytest.approx(1 / 128)}
    assert b["cost_us"]["draw|0"] == pytest.approx(16.0) and b["cost_us"]["copied|1"] == pytest.approx(87.0)
    ctx.out["units"] = units
    stage("summary")(ctx)
    text = (tmp_path / "gate_summary.md").read_text(encoding="utf-8")
    assert "## Where the time goes" in text and "What one network run costs against one frame's draw" in text
    assert "| T100k | T100k_1 | 27.0 | 16.0 | 71.0 | 72.0 | 50.0 | 51.0 | 53.0 | 75.0 | 4.4 x |" in text
    assert "| GPU: layer-1 run, the network pass | " in text and "(6 %: 70.00)" in text
    assert "| count per frame: prefetches wasted | 0.0078 |" in text
    assert "| stage | whole | live | v2 | v2_opt | two160 | two160_v1 | pf158 |" in text


def test_score_reads_the_tool_files_and_gate_a_passes_a_faster_two160(tmp_path):
    ctx = make_ctx(tmp_path, slow_fast_path=False)
    units = stage("score")(ctx)["units"]
    assert sorted(units) == ["T100k", "T250k", "T500k"]
    u = units["T100k"]
    assert u["meshes"] == ["T100k_1", "T100k_2"] and u["aa_ok"] and u["decision"] == "PASS"
    assert u["paths"]["own"]["meshes"] == ["T100k_1", "T100k_2"] and u["paths"]["own"]["seeds"] == SEEDS
    assert u["paths"]["s2_nNone"]["meshes"] == ["T100k_1"] and u["paths"]["s2_nNone"]["seeds"] == [1337]
    assert u["paths"]["s2_nNone"]["aa"] is None                     # a reported path has no A/A pair
    # the control comes from the first seed only (owner 2026-11-25) and covers both meshes of the tier on the gate path
    assert u["paths"]["own"]["aa"]["seeds"] == [SEEDS[0]] and u["paths"]["own"]["aa"]["meshes"] == 2
    assert u["paths"]["own"]["aa"]["views"] == len(VIEWS)
    assert u["checks"]["own_vs_v2"]["median"] == pytest.approx(0.9, abs=0.01)
    assert u["checks"]["own_vs_whole"]["median"] == pytest.approx(0.9 * 22000 / 30000, abs=0.01)
    assert u["paths"]["own"]["two165_vs_onion"] == pytest.approx(0.95, abs=0.01)
    # reported beside the gate: the improved rule against the best single-layer version and against the first rule
    assert u["paths"]["own"]["two160_vs_v2opt"] == pytest.approx(0.9 * 22000 / 21000, abs=0.01)
    assert u["paths"]["own"]["two160_vs_v1"] == pytest.approx(0.9 * 22000 / 20900, abs=0.01)
    assert u["paths"]["own"]["v2opt_vs_v2"] == pytest.approx(21000 / 22000, abs=0.01)
    assert u["paths"]["own"]["pf158_vs_v2"] == pytest.approx(22500 / 22000, abs=0.01)
    assert u["paths"]["s2_nNone"]["pf158_vs_v2"] is None            # a reported path does not time pf158
    assert u["paths"]["s2_nNone"]["two160_vs_v2opt"] == pytest.approx(0.9 * 22000 / 21000, abs=0.01)
    assert "breakdown" not in u                                     # no breakdown files in this fixture
    # T100k_2 is not its tier's first mesh: it times v2_opt but neither pf158, the first rule nor run B
    assert "two165" in u["paths"]["own"]["runs_per_frame"] and "pf158" in u["paths"]["own"]["runs_per_frame"]
    assert u["paths"]["own"]["runs_per_frame"]["v2_opt"] == pytest.approx(6.5 / 64)
    assert u["paths"]["own"]["onion_vs_v2"] == pytest.approx(20000 / 22000, abs=0.01)
    assert u["paths"]["own"]["runs_per_frame"]["v2"] == pytest.approx(6.5 / 64)
    assert u["paths"]["own"]["wasted_pct_worst_mesh"]["two160"] == pytest.approx(100 * 0.25 / 5.5)
    assert u["paths"]["own"]["holes_share"]["two160"] == pytest.approx(0.5 / 380)
    assert u["spikes_ns_median_over_views"]["own"]["two160"]["p99_ns"] == 47000
    assert set(u["row"]) == {"unit"} | {c.metric for c in F.GATE_SPEC.criteria}
    ctx.out["units"] = units
    out = stage("summary")(ctx)
    assert out["_decision"]["verdict"] == "PASS" and out["_decision"]["passed"] == 3
    text = (tmp_path / "gate_summary.md").read_text(encoding="utf-8")
    assert "| T100k | 0.9" in text and "10.0 % faster" in text and "Holes (wrongly hidden parts) are reported only" in text
    assert "| T100k | s2_nNone | 1 | 1 |" in text
    assert "run on the FIRST seed only (seed 1337; owner 2026-11-25)" in text and "T100k on own: 2 meshes, 6 views" in text


def test_gate_a_fails_when_the_fast_path_is_slower_in_one_tier(tmp_path):
    ctx = make_ctx(tmp_path, slow_fast_path=True)
    units = stage("score")(ctx)["units"]
    assert units["T500k"]["decision"] == "FAIL" and units["T100k"]["decision"] == "PASS"
    assert units["T500k"]["checks"]["fast_vs_v2"]["median"] > 1.0 and units["T500k"]["checks"]["own_vs_v2"]["passed"]
    ctx.out["units"] = units
    out = stage("summary")(ctx)
    assert out["_decision"]["verdict"] == "FAIL" and out["_decision"]["passed"] == 2


def test_quick_summary_never_decides(tmp_path):
    ctx = make_ctx(tmp_path, slow_fast_path=False)
    ctx.out["units"] = stage("score")(ctx)["units"]
    ctx.mode = "quick"
    with pytest.raises(Incomplete):
        stage("summary")(ctx)
    assert "Quick early stop: not triggered." in (tmp_path / "gate_summary.md").read_text(encoding="utf-8")


def test_a_failed_aa_control_is_incomplete(tmp_path):
    ctx = make_ctx(tmp_path, slow_fast_path=False)
    units = stage("score")(ctx)["units"]
    units["T250k"]["aa_ok"] = False
    ctx.out["units"] = units
    with pytest.raises(Incomplete):
        stage("summary")(ctx)


def test_a_missing_control_on_the_first_seed_is_an_error(tmp_path):
    ctx = make_ctx(tmp_path, slow_fast_path=False)
    d = tmp_path / "T100k_1" / "own" / f"s{SEEDS[0]}"
    write_run(str(d / "a"), tuple(a for a in F.arms_for("own", True, True) if a != "live_b"), 0.9, np.random.default_rng(7))
    with pytest.raises(F.fc.StepFailed):
        stage("score")(ctx)


def test_a_seed_without_the_control_is_not_an_error(tmp_path):
    ctx = make_ctx(tmp_path, slow_fast_path=False)
    assert not F.aa_on_seed(SEEDS[1], SEEDS)
    assert "live_b" not in (tmp_path / "T100k_1" / "own" / f"s{SEEDS[1]}" / "a_time.csv").read_text(encoding="utf-8")
    units = stage("score")(ctx)["units"]
    assert units["T100k"]["aa_ok"] and units["T100k"]["decision"] == "PASS"
