"""Idea 179: the flow's stages wired end to end on a SYNTHETIC sphere of a few hundred triangles (seconds).

This is a wiring test, never a measurement: a made-up mesh, 48 training views, 30 optimiser steps, 2 timed rounds of 16
frames at 256 x 256. It checks that every stage reads what the stage before it wrote (view files, labels, models, masks,
the table, the tool's CSV files, the pictures, the summary) and that the early-stop and gate plumbing runs. The quick
and the full flow are NOT run here; no real mesh is loaded. Skipped without the tool or without CUDA (never the CPU)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA / "tests"))

TOOL = REPO / "build-variants" / "x179" / "bin" / "nosp_x179_curved_field.exe"


def _has_cuda() -> bool:
    try:
        import torch
    except ImportError:
        return False
    return bool(torch.cuda.is_available())


pytestmark = pytest.mark.skipif(not TOOL.is_file() or not _has_cuda(), reason="needs the built tool and CUDA")


class MiniContext:
    """The parts of pipeline.Context the stages use, with the run folder in a temporary directory."""

    def __init__(self, root: Path, mode: str, p):
        self.root, self.mode, self.p = root, mode, p
        self.stage_dir = root
        self.out, self.metrics = {}, {}
        self._n = 0

    def enter(self, name: str) -> None:
        self._n += 1
        self.stage_dir = self.root / f"{self._n:02d}_{name}"
        self.stage_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def decide_gate(result, *, report=None, note=""):
        return {"_decision": {"verdict": result.verdict, "passed": result.passed, "total": result.total, "report": report}}


def test_the_stages_run_end_to_end_on_a_synthetic_sphere(tmp_path, monkeypatch):
    import run_flow as RF
    import table_export as TE
    from test_tool import _run, _write_sphere_obj

    obj = tmp_path / "sphere.obj"
    _write_sphere_obj(obj, slices=32, stacks=16)
    info = json.loads(_run(["--mode", "info", "--mesh", obj, "--cluster", 64, "--max-group", 64]).stdout.strip().splitlines()[-1])
    table = TE.write_table(tmp_path / "sphere_seed1337.tbl.bin", np.ones((288, info["groups"]), np.uint8),
                           np.ones(info["groups"], np.uint8))

    for key, value in (("per_view", {"steps": 30, "lr": 0.05}), ("one_set", {"steps": 30, "lr": 0.02}),
                       ("hyper", {"hidden": [8, 8], "steps": 30, "lr": 0.002}), ("warmup", 1), ("repeats", 2),
                       ("frames", 16), ("stats_stride", 8), ("width", 256), ("height", 256), ("check_views", 4),
                       ("probe", {"views": 2, "warmup": 0, "repeats": 1})):
        monkeypatch.setitem(RF.CFG, key, value)
    monkeypatch.setattr(RF, "LARGE", ["sphere"])
    monkeypatch.setattr(RF, "SMALL", [])
    monkeypatch.setattr(RF, "TIER", ["sphere"])
    monkeypatch.setattr(RF, "QUICK_RATES", tmp_path / "quick_rates.json")

    root = tmp_path / "run"
    root.mkdir()
    ctx = MiniContext(root, "quick", dict(meshes=["sphere"], seeds=[1337], train_views=48, validation_views=8,
                                          held_views=6, D_sweep=[]))
    # What the source stage would hand on for this mesh (the real one reads pinned records of real meshes).
    ctx.out["meshes"] = {"sphere": {"path": str(obj), "set": "large", "tier": True, "fovy": 45.0,
                                    "table_rig": info["centre"], "table_unit": info["radius"]}}
    ctx.out["tables"] = {"sphere": {"1337": str(table)}}

    def run(stage):
        ctx.enter(stage.name)
        try:
            out = stage.fn(ctx) or {}
        except RF.fc.StepFailed as exc:
            if "exit 3" in str(exc):
                pytest.skip("the machine is on battery: the tool refuses to time")
            raise
        ctx.out.update(out)
        return out

    run(RF.tool_stage())
    m = ctx.out["meshes"]["sphere"]
    assert m["units"] == info["units"] and len(m["shell_distances"]) == 3 and m["nearest_train_deg_min"] > 0.05
    assert (root / "pictures.json").is_file() and len(list((root / "pictures").glob("sphere_whole_*.png"))) == 12

    assert run(RF.estimate_stage())["estimate_minutes"] is None
    lab = run(RF.labels_stage())
    assert lab["labels"]["sphere"]["train"]["views"] == 48 and lab["label_s_per_view_mtri"] > 0

    head = run(RF.headroom_stage())["headroom_rows"]
    assert head[0]["mesh"] == "sphere" and head[0]["views"] == 6 and 0.0 <= head[0]["curved_S"] <= 1.0
    assert head[0]["device"] == "cuda"

    trained = run(RF.train_stage())
    rec = trained["models"]["sphere"]["1337"]
    assert trained["train_device"] == "cuda" and set(rec["files"]) == {"atlas", "one_set", "hyper", "mask"}
    assert all((root / f).is_file() for f in rec["files"].values())
    assert set(rec["metrics"]) == {"atlas", "one_set", "hyper", "mask"} and "groups" in rec["density"]
    for name in ("atlas", "one_set", "hyper"):
        assert rec["metrics"][name]["val_median_P"] <= RF.CFG["budget_B"] + 1e-12  # the threshold respects the budget

    checked = run(RF.check_stage())
    assert checked["models_checked"] == 3 and checked["pictures"] == 3 * 14  # 14 arms (no D sweep), three views

    probe = run(RF.probe_stage())["probe_rows"]
    assert probe[0]["mesh"] == "sphere" and probe[0]["D"] == 256 and 0.0 <= probe[0]["hit_rate"] <= 1.0

    timed = run(RF.timing_stage())["runs"]["sphere_seed1337"]
    assert timed["arms"] == ["whole", "whole_b", "whole_orig", "whole_mdi", "field", "field_compute", "field_lru", "field_wide",
                             "field_nocache", "field_cpu", "one_set", "hyper", "stored_mask", "table145"]
    run(RF.score_stage())
    scores = json.loads((root / ctx.out["scores"]).read_text(encoding="utf-8"))
    assert [r["unit"] for r in scores["gate_rows"]] == ["sphere"] and len(scores["table"]) == 14
    by_arm = {t["arm"]: t for t in scores["table"]}
    assert by_arm["whole"]["triangles_drawn_share"] == 1.0 and by_arm["whole"]["wrong_pixel_share"] == 0.0
    assert by_arm["table145"]["triangles_drawn_share"] == 1.0   # the synthetic table keeps every group
    assert by_arm["field_nocache"]["rescorings_per_frame"] == 1.0 and 0.0 < by_arm["field"]["rescorings_per_frame"] < 1.0
    assert by_arm["field"]["fallback_frames"] == 0
    assert by_arm["whole_mdi"]["triangles_drawn_share"] == 1.0 and by_arm["whole_mdi"]["wrong_pixel_share"] == 0.0
    # Kept lists and a wider zone can only rescore less often than the one 2-degree zone.
    assert 0.0 < by_arm["field_lru"]["rescorings_per_frame"] <= by_arm["field"]["rescorings_per_frame"]
    assert 0.0 < by_arm["field_wide"]["rescorings_per_frame"] <= by_arm["field"]["rescorings_per_frame"]

    # The quick summary: the report, the rates for the full run's estimate, and INCOMPLETE (never a result).
    ctx.enter("summary")
    with pytest.raises(RF.Incomplete, match="quick run"):
        RF.summary_stage().fn(ctx)
    text = (ctx.stage_dir / "gate_summary.md").read_text(encoding="utf-8")
    assert "QUICK RUN" in text and "| sphere | field |" in text and "## A/A control" in text
    rates = json.loads((tmp_path / "quick_rates.json").read_text(encoding="utf-8"))
    assert set(rates["rates"]) == set(RF.F.RATE_KEYS)
    assert all(v > 0 for k, v in rates["rates"].items() if k not in RF.F.RATE_MAY_BE_ZERO)
    assert rates["projected_full_minutes"] > 0 and set(rates["projected_parts_minutes"]) == {
        "labels", "training", "timing", "stats", "tool_runs"}

    # The full summary's branch on the same numbers: one unit of twelve can never pass (or the noisy A/A makes it unusable).
    ctx.mode = "full"
    try:
        decision = RF.summary_stage().fn(ctx)["_decision"]
        assert decision["verdict"] == "FAIL" and decision["total"] == 1
        assert (root / "reported_arms.json").is_file() and (root / "breakdown.json").is_file()
    except RF.Incomplete as exc:
        assert "A/A control" in str(exc) or "no gate cells" in str(exc)
