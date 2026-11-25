"""The score and summary stages on MADE-UP tool files in the tool's formats (no tool run, no GPU, no timing): the
A/A control, the ratios with their ranges, the verdict words, the cost breakdown and the report's tables."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import run_flow as F
import timing_rule as T

VIEWS = list(range(100, 112))
ARMS = {"sah": 1000.0, "sah_b": 1001.0, "plain": 1100.0, "pick": 900.0}      # made-up microsecond-scale frame times (ns below)
LAYOUT_SCALE = {"n32": 1.0, "n64": 0.7, "wide4": 0.6}


def _header(seed: int) -> str:
    return ("# tool=nosp_x182_gpu_trace mode=time\n# renderer=NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2\n# gl_version=4.3\n"
            f"# order={T.ORDER_RULE}\n# warmup=5 repeats=5 order_seed={seed} stream=8 stack=32 pool_mb=2048\n"
            "# power_start=1 power_end=1 allow_battery=0\n# adjacent_same_tree=0\n# timed_frames=480\n# seconds=2.000\n")


def _write_time(d: Path, prefix: str, views, layouts, sizes, seed: int) -> None:
    rows, samples = [], []
    for v in views:
        for arm, base in ARMS.items():
            for layout in layouts:
                for (w, h) in sizes:
                    ns = base * 1000.0 * LAYOUT_SCALE[layout] * (1.0 + 0.01 * (v % 3)) * (1.0 if w > 64 else 0.01)
                    tree = f"j{v % 2}" if arm == "pick" else arm
                    vals = [ns, ns * 0.98, ns * 1.05, ns * 1.2, 4000.0, 5000.0, 9000.0, 60000.0, 70000.0, 90000.0, ns * 0.97, 300.0, 250000.0]
                    rows.append(f"{v},{arm},{tree},{tree},0,{layout},{w},{h}," + ",".join(f"{x:.1f}" for x in vals))
                    for r in range(5):
                        samples.append(f"{v},{arm},{layout},{w},{h},{r},{ns * (1 + 0.001 * r):.0f},4000,60000")
    (d / f"{prefix}_time.csv").write_text(_header(seed) + ",".join(T.TIME_COLUMNS) + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    (d / f"{prefix}_samples.csv").write_text(",".join(T.SAMPLE_COLUMNS) + "\n" + "\n".join(samples) + "\n", encoding="utf-8")
    cols = "tree,kind,status,nodes,prims,max_depth,build_ns" + "".join(f",{n}_nodes,{n}_bytes,{n}_stack,{n}_pack_ns,{n}_upload_ns" for n in layouts) + ",why"
    trees = [f"{t},sah,ok,3265,4968,15,2900000" + "".join(",3265,124352,17,70000,100000" for _ in layouts) + "," for t in ("sah", "sah_b", "plain", "j0", "j1")]
    (d / f"{prefix}_trees.csv").write_text(cols + "\n" + "\n".join(trees) + "\n", encoding="utf-8")


def _write_count(path: Path, views, layouts) -> None:
    head = ("view,arm,tree,traced,rejected,layout,jitter,rays,cpu_box,cpu_tri,cpu_composite,mirror_box,mirror_tri,gpu_box,gpu_tri,"
            "gpu_composite,hit_px,id_diff_px,tie_px,t_diff_px,count_diff_px")
    rows = [f"{v},{arm},{arm},{arm},0,{layout},0,4096,80000,9000,90800,80000,9000,80000,9000,90800,2000,0,0,0,0"
            for v in views for arm in ARMS for layout in layouts]
    path.write_text("# tool=nosp_x182_gpu_trace mode=count\n" + head + "\n" + "\n".join(rows) + "\n", encoding="utf-8")


@pytest.fixture()
def ctx(tmp_path):
    name = "root/bunny"
    rec, par, tim = tmp_path / "recipes", tmp_path / "parity", tmp_path / "timing"
    for d in (rec, par, tim):
        d.mkdir()
    arms_timed = par / "arms_timed.csv"
    arms_timed.write_text("view,arm,tree,fallback\n" + "".join(f"{v},{a},{a},\n" for v in VIEWS for a in ARMS), encoding="utf-8")
    (rec / "groups.json").write_text(json.dumps({str(v): v // 2 for v in VIEWS}), encoding="utf-8")       # two views per direction
    cost = {"sah": 100000.0, "sah_b": 100000.0, "plain": 104000.0, "pick": 95000.0}
    (rec / "targets.json").write_text(json.dumps([[v, a, 0, "cost", c] for v in VIEWS for a, c in cost.items()]), encoding="utf-8")
    _write_time(tim, "main", VIEWS, ["n32"], [F.TIMED, F.SMALL], F.ORDER_SEED)
    lviews = VIEWS[::3]
    _write_time(tim, "layouts", lviews, ["n32", "n64", "wide4"], [F.TIMED], F.ORDER_SEED + 1)
    _write_count(par / "parity_count.csv", VIEWS, ["n32"])
    _write_count(tim / "layouts_count.csv", lviews, ["n32", "n64", "wide4"])
    unit = {"family": "root", "mesh": "bunny", "name": name, "category": "quick"}
    out = {"units": [unit], "renderer": "NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2",
           "recipes": {name: {"dir": str(rec), "views": len(VIEWS), "tree_count": 5, "arm_names": sorted(ARMS)}},
           "parity": {name: {"arms_timed": str(arms_timed), "timed_arm_names": sorted(ARMS), "count_csv": str(par / "parity_count.csv"),
                             "gpu_bad_rows": 0, "baseline_ok": True, "failed_arms": [], "unjudged_arms": []}},
           "timing": {name: {"timed": True, "dir": str(tim), "layout_views": lviews, "seconds": 2.0}},
           "picture": {"bad_rows": 0, "tie_px": 6}, "screenshots": {"count": 24, "index": "screenshots.json", "differ": 0}}
    return SimpleNamespace(mode="quick", out=out, p={"warmup": 5, "repeats": 5})


def test_score_unit_reads_the_tools_files_and_labels_the_ratio(ctx):
    s = F._score_unit(ctx, ctx.out["units"][0])
    assert s["timed"] and s["views"] == 12
    assert s["aa"]["ok"] and s["aa"]["ratio"] == pytest.approx(1.001)
    pick = next(r for r in s["ratios"] if r["arm"] == "pick")
    assert pick["base"] == "sah" and pick["ratio"] == pytest.approx(0.9) and pick["upper"] < 1.0
    assert pick["recorded_cost_ratio"] == pytest.approx(0.95) and pick["label"] == "holds"
    assert pick["ratio_small"] == pytest.approx(0.9) and pick["groups"] == 6
    plain = next(r for r in s["ratios"] if r["arm"] == "plain")
    assert plain["label"] == "reverses" and plain["ratio"] == pytest.approx(1.1)
    assert s["gate_row"] == {"unit": "root/bunny", "aa_abs_error": pytest.approx(0.001), "aa_half_width": pytest.approx(0.0, abs=1e-9),
                             "picture_bad_rows": 0, "baseline_parity_bad": 0}
    assert F.GATE_SPEC.evaluate([s["gate_row"]], expected=1).verdict == "PASS"


def test_the_cost_breakdown_has_every_stage_in_microseconds(ctx):
    s = F._score_unit(ctx, ctx.out["units"][0])
    b = next(x for x in s["breakdown"] if x["arm"] == "pick" and x["layout"] == "n32")
    assert set(b["stages_us"]) == {"upload", "dispatch", "submit", "barrier", "readback", "stream", "else"}
    assert b["stages_us"]["dispatch"]["n"] == 12 * 5 and 890.0 < b["stages_us"]["dispatch"]["p50"] < 915.0
    assert b["stages_us"]["submit"]["p50"] == pytest.approx(4.0) and b["stages_us"]["else"]["p50"] == pytest.approx(60.0)
    assert b["stages_us"]["barrier"]["p50"] == pytest.approx(0.3) and b["stages_us"]["readback"]["p50"] == pytest.approx(250.0)
    assert b["stages_us"]["upload"]["p50"] == pytest.approx(100.0) and b["trees"] == 2
    assert b["box_tests_per_ray"]["p50"] == pytest.approx(80000 / 4096) and b["tri_tests_per_ray"]["p50"] == pytest.approx(9000 / 4096)
    assert b["per_megaray_us"] == pytest.approx(b["stages_us"]["dispatch"]["p50"] / (1920 * 1080) * 1e6)
    assert {(x["arm"], x["layout"]) for x in s["breakdown"]} == {(a, l) for a in ARMS for l in ("n32", "n64", "wide4")}
    wide = next(r for r in s["layouts"] if r["arm"] == "sah" and r["layout"] == "wide4")
    assert wide["vs_n32"] == pytest.approx(0.6) and wide["vs_base_same_layout"] == pytest.approx(1.0)


def test_a_dirty_control_or_a_dropped_arm_shows_in_the_score(ctx):
    name = "root/bunny"
    ctx.out["parity"][name]["timed_arm_names"] = ["plain", "sah", "sah_b"]          # pick did not reproduce its record
    ctx.out["parity"][name]["failed_arms"] = ["pick"]
    s = F._score_unit(ctx, ctx.out["units"][0])
    pick = next(r for r in s["ratios"] if r["arm"] == "pick")
    assert pick["label"] == "not feasible" and "did not reproduce" in pick["why"]
    ctx.out["timing"][name] = {"timed": False, "why": "the default SAH tree did not reproduce its recorded cost"}
    assert F._score_unit(ctx, ctx.out["units"][0]) == {"timed": False, "why": "the default SAH tree did not reproduce its recorded cost"}


def test_the_summary_has_the_verdict_table_the_breakdown_and_the_pictures_line(ctx):
    scores = {"root/bunny": F._score_unit(ctx, ctx.out["units"][0])}
    winners = F._winner_rows(ctx, scores)
    row = winners[0]
    assert row["winner"].startswith("75") and row["label"] == "holds" and row["ratio"] == pytest.approx(0.9)
    assert [w["label"] for w in winners[1:]] == ["not feasible"] * (len(winners) - 1)       # families a quick run does not time
    text = "\n".join(F.summary_lines(ctx, {"units": scores, "winners": winners}))
    for needed in ("measurement summary (quick run)", "## Verdict table", "**holds**", "| 09 |", "not a traversal",
                   "### Cost breakdown: root/bunny", "traversal dispatch", "box tests per ray", "## Reported layouts",
                   "24 images", "6 tie pixels", "MEASUREMENT ONLY"):
        assert needed in text, needed
