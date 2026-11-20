"""Wiring of the score and summary stages of idea 169, on MADE-UP timing rows.

The numbers below are invented on purpose and exist only to exercise the code path (rows in, gate cells and the reported
arms out). They are never a result: the test writes into a temporary folder and decides nothing real.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def _flow():
    spec = importlib.util.spec_from_file_location("idea169_run_flow_wiring", SCRIPTS / "run_flow.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


RF = _flow()
ARMS = ["shadow_all", "grp_frustum_tuned", "grp_frustum_tuned_b", "t_sun"]
# Made-up frame times (ns) per arm: the table arm is 20 % below both baselines; the twin is 0.1 % above its base.
BASE_NS = {"shadow_all": 100000.0, "grp_frustum_tuned": 95000.0, "grp_frustum_tuned_b": 95095.0, "t_sun": 76000.0}
SIZES = ["S10", "S40", "S160"]
SEEDS = [1337, 2024, 7]
SETS = {"fixed": 0.0, "moving_0p1": 0.1, "moving_1p0": 1.0}
ROUNDS, WARM, FRAMES = 20, 5, 8


def _jitter(i: int) -> float:
    return 1.0 + 0.002 * (((i * 37) % 11) - 5) / 5.0


def _write_run(root: Path, key: str, size: str, seed: int, motion: float) -> tuple:
    csv_lines = ["# tool=made_up_test", "# renderer=NVIDIA GeForce RTX 3080 Laptop GPU", f"# objects={10 if size == 'S10' else 40}",
                 "round,phase,arm,frames,gpu_ns_per_frame,submit_ns_per_frame,decide_ns_per_frame,frame_ns,lookups_per_frame,runs_per_frame"]
    for r in range(ROUNDS):
        for a_i, arm in enumerate(ARMS):
            f = BASE_NS[arm] * _jitter(r * 4 + a_i + seed)
            phase = "warm" if r < WARM else "timed"
            csv_lines.append(f"{r},{phase},{arm},{FRAMES},{f * 0.9:.1f},{f * 0.05:.1f},{f * 0.05:.1f},{f:.1f},3,2")
    csv = root / f"{key}.csv"
    csv.write_text("\n".join(csv_lines) + "\n", encoding="utf-8")
    stats_lines = ["# tool=made_up_test mode=scene stats (untimed)", f"# sun_motion_deg_per_frame={motion}",
                   "arm,objects_drawn_per_frame,groups_drawn_per_frame,triangles_drawn_per_frame,groups_total_per_frame,"
                   "owned_groups_per_frame,wrongly_dropped_groups_per_frame,hidden_by_other_groups_per_frame"]
    for arm in ARMS:
        stats_lines.append(f"{arm},10,500,40000,700,400,0,0")
    stats_lines.append("kernel_avx2_vs_scalar_differing_groups=0 of 700")
    stats = root / f"{key}.stats.csv"
    stats.write_text("\n".join(stats_lines) + "\n", encoding="utf-8")
    return csv, stats


@pytest.fixture()
def ctx(tmp_path: Path):
    root = tmp_path / "full"
    root.mkdir()
    runs, plan_runs = {}, []
    for size in SIZES:
        for set_name, motion in SETS.items():
            for seed in SEEDS:
                key = f"{size}_{set_name}_mix_1_seed{seed}"
                csv, stats = _write_run(root, key, size, seed, motion)
                runs[key] = {"csv": csv.relative_to(root).as_posix(), "stats": stats.relative_to(root).as_posix(),
                             "size": size, "set": set_name, "path": "mix_1", "seed": seed, "motion": motion,
                             "frames": FRAMES, "rounds_s": 0.1, "wall_s": 1.0}
                plan_runs.append([size, set_name, "mix_1", seed])
    plan = {"sizes": {s: {"frames": FRAMES, "triangles": 1} for s in SIZES}, "runs": plan_runs, "arms": ARMS,
            "rounds": ROUNDS, "warmup": WARM, "fixed_s": 1.0}
    out = {"plan": plan, "runs": runs, "sizes": {s: {"objects": 10, "triangles": 1} for s in SIZES},
           "shadow_check": {s: [] for s in SIZES}, "mixed_check": "[x169] MIXED_CHECK differing=0 objects=10 meshes=9 inject=0 count_mismatch=0",
           "shadow_order": {s: "[x169] SHADOW_ORDER_CHECK objects=10 differing_texels=0" for s in SIZES},
           "fill_check": {"T100k_1": "[x149] FILL_CHECK mesh=0 directions=200 wrongly_dropped_groups=9 of_visible_groups=72165 kept_share_pct=52.57"}}
    decided = {}

    def decide_gate(result, report=None, note=""):
        decided["result"] = result
        return {"verdict": result.verdict, "passed": result.passed, "total": result.total, "report": report}

    context = SimpleNamespace(root=root, stage_dir=root, mode="full", p={"sizes": SIZES}, out=out, metrics={},
                              decide_gate=decide_gate, decided=decided)
    return context


def test_score_gate_cells_and_aa_from_made_up_rows(ctx):
    ctx.out.update(RF.score_stage().fn(ctx))
    scores = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
    assert scores["missing"] == []
    rows = {r["unit"]: r for r in scores["rows"]}
    assert set(rows) == set(SIZES)
    for r in rows.values():
        assert r["med_shadow_all"] == pytest.approx(0.76, abs=1e-3)
        assert r["med_grp_frustum_tuned"] == pytest.approx(0.8, abs=1e-3)
    assert set(scores["aa"]) == set(SIZES)
    assert all(a["ok"] for a in scores["aa"].values())


def test_conditional_moving_sun_rows_are_present_and_decide_nothing(ctx):
    ctx.out.update(RF.score_stage().fn(ctx))
    scores = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
    cond = scores["conditional"]
    assert {c["set"] for c in cond} == {"moving_0p1", "moving_1p0"}
    assert all(c["beats_both"] for c in cond)


def test_summary_decides_pass_only_with_all_three_sizes_and_writes_reported_arms(ctx):
    ctx.out.update(RF.score_stage().fn(ctx))
    result = RF.summary_stage().fn(ctx)
    assert ctx.decided["result"].verdict == "PASS" and ctx.decided["result"].total == 3
    arms = json.loads((ctx.root / "reported_arms.json").read_text(encoding="utf-8"))
    assert arms["gated"] == "t_sun"
    twin = [a for a in arms["arms"] if a["name"] == "grp_frustum_tuned_b"]
    assert twin and twin[0]["real_method"] is False
    summary = (ctx.root / "gate_summary.md").read_text(encoding="utf-8")
    section = summary.split("## Conditional results")[1].split("\n## ")[0].lower()
    assert "moving" in section and " only " not in section
    assert result["verdict"] == "PASS"


def test_a_summary_with_a_slow_table_arm_fails(ctx):
    for key, info in ctx.out["runs"].items():
        if info["size"] == "S40" and info["set"] == "fixed":
            p = ctx.root / info["csv"]
            p.write_text(p.read_text(encoding="utf-8").replace(",t_sun,", ",t_sun_slow_test,"), encoding="utf-8")
    # The renamed arm is not t_sun, so the table arm has no rows at S40: the flow must refuse, not pass.
    ctx.out.update(RF.score_stage().fn(ctx))
    with pytest.raises(RF.Incomplete):
        RF.summary_stage().fn(ctx)
