"""The summary text of the flow builds from the score fields without a KeyError, and never says "only on" (wording rule).

The numbers here are MADE UP and only exercise the layout of gate_summary.md; no result is read from them.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parents[0] / "_shared"))


def _flow():
    spec = importlib.util.spec_from_file_location("idea173_run_flow_text", IDEA / "scripts" / "run_flow.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


RF = _flow()


class _Ctx:
    def __init__(self, mode):
        self.mode = mode


def _scores(size: str = "S10"):
    per_run, ratios, table, cond = {}, [], [], []
    for name, plist in RF._sets("full").items():
        for path in plist:
            for seed in RF._seeds("full"):
                key = RF._run_key(size, name, path, seed)
                per_run[key] = {arm: {"frame_ns": 1000.0, "p50_ns": 990.0, "p95_ns": 1100.0, "p99_ns": 1200.0,
                                      "gpu_ns": 800.0, "submit_ns": 200.0, "decide_ns": 40.0, "kept": 5.5}
                                for arm in RF.ARMS}
                for arm in RF.ARMS:
                    for base in (RF.BASE_DRAW, RF.BASE_FRUSTUM):
                        ratios.append({"size": size, "set": name, "path": path, "seed": seed, "arm": arm,
                                       "base": base, "ratio": 0.9})
    for name in RF._sets("full"):
        for arm in RF.ARMS:
            table.append({"size": size, "set": name, "arm": arm, "runs": 3, "frustum_kept": 5.5, "objects_drawn": 5.5,
                          "triangles": 945162.0, "parts": 14851.0 if arm in RF.TABLE_ARMS else None,
                          "rows_beyond": 0.0 if arm in RF.TABLE_ARMS else None,
                          "holes_share": 0.02 if arm in RF.TABLE_ARMS else None, "frame_ns": 1000.0,
                          "draw_calls": 5.5, "indirect_commands": 0.0 if arm != "t145" else 1279.5, "index_ranges": 1279.5,
                          "bin_tests": 5.5 if arm == "t147" else None, "bin_cone_tests": 8227.0 if arm == "t147" else None})
    for arm in RF.TABLE_ARMS:
        cond.append({"size": size, "set": "walk_through", "arm": arm, "median_vs_draw_all": 0.8,
                     "median_vs_obj_frustum": 0.9, "beats_both": True, "pairs": 4, "camera_turn_deg_per_frame": 0.2})
        cond.append({"size": size, "set": "slow", "arm": arm, "median_vs_draw_all": 1.1,
                     "median_vs_obj_frustum": 1.05, "beats_both": False, "pairs": 2, "camera_turn_deg_per_frame": 0.5})
    pixel = {arm: {"hidden_groups_pct": 2.5, "hidden_pixels_pct": 5.2, "table_hidden_groups": 3122.0,
                   "arm_pixels": 1757389.0, "arm_only_pixels": 0.0, "offlist_groups": 0.0, "visible_groups": 123312.0,
                   "hidden_groups": 3122.0, "visible_pixels": 1757409.0, "hidden_pixels": 91533.0, "frames": 32.0}
             for arm in RF.TABLE_ARMS}
    aa = {size: {"ratio": 1.0, "aa_abs_error": 0.0, "aa_halfwidth": 0.0, "pairs": 3, "ok": True}}
    rows = [{"unit": arm, "med_draw_all": 0.8, "hi_draw_all": 0.9, "med_obj_frustum": 0.9, "hi_obj_frustum": 0.95}
            for arm in RF.TABLE_ARMS]
    room = {size: {RF.BASE_T145: {"worst_median": 0.95, "worst_hi": 0.99, "per_seed": {}},
                   RF.BASE_FRUSTUM: {"worst_median": 0.9, "worst_hi": 0.95, "per_seed": {}}}}
    scores = {"rows": rows, "room": room, "cells": {}, "aa": aa, "conditional": cond, "ratios": ratios, "table": table,
              "pixels": {size: pixel}, "missing": [], "per_run": per_run}
    room_rows = RF._room_rows(room, [size])
    return scores, rows, aa, room_rows, RF._decision(room_rows, [size])


def test_full_summary_builds_every_section_and_says_no_only():
    scores, rows, aa, room_rows, decision = _scores()
    lines = RF._summary_lines(_Ctx("full"), scores, rows, aa, True, room_rows, decision, [])
    text = "\n".join(lines)
    for heading in ("## Oracle against t145 and obj_frustum", "## Counts per frame", "## Gate-shaped rows", "## A/A control",
                    "## Tables per path set and scene size", "## Drawn-pixel check per scene size", "## Conditional results",
                    "## Time per frame", "## Rows missing", "## Notes"):
        assert heading in text, heading
    assert "DECISION: room for GPU bins: yes" in text
    assert "MEASUREMENT ONLY" in text and "Usable: yes" in text
    assert "ORACLE, not a method" in text
    assert "frustum kept" in text
    assert "only on" not in text.lower()
    assert "beats both baselines on 1 of 2" in text  # the partial wins of one arm, counted, not "only"


def test_quick_summary_is_marked_as_never_a_result():
    scores, rows, aa, room_rows, decision = _scores()
    text = "\n".join(RF._summary_lines(_Ctx("quick"), scores, rows, aa, False, room_rows, decision, ["quick run"]))
    assert "QUICK RUN" in text and "never a result" in text
