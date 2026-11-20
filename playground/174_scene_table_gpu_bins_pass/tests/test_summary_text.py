"""The summary text builds every section from the score fields without a KeyError, says the worth-it sentence per size, and
never says "only on" (wording rule). The numbers here are MADE UP and only exercise the layout of gate_summary.md."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parents[0] / "_shared"))


def _flow():
    spec = importlib.util.spec_from_file_location("idea174_run_flow_text", IDEA / "scripts" / "run_flow.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


RF = _flow()
SIZES = ["S10", "S40", "S160"]


class _Ctx:
    def __init__(self, mode):
        self.mode = mode
        self.p = {"sizes": SIZES}


def _cell(med, hi):
    return {"worst_median": med, "worst_hi": hi, "per_seed": {}}


def _scores():
    per_run, ratios, table, cond, pixels = {}, [], [], [], {}
    for size in SIZES:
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
                              "draw_calls": 5.5, "indirect_commands": 0.0, "index_ranges": 1279.5,
                              "commands_touched": 23534.0 if arm == RF.GATED else 0.0,
                              "commands_drawn": 18488.0 if arm == RF.GATED else 0.0,
                              "bin_tests": 5.5 if arm == RF.HOST_ARM else None,
                              "bin_cone_tests": 8227.0 if arm == RF.HOST_ARM else None})
        for arm in RF.TABLE_ARMS:
            cond.append({"size": size, "set": "walk_through", "arm": arm, "median_vs_draw_all": 0.8,
                         "median_vs_obj_frustum": 0.9, "beats_both": True, "pairs": 4, "camera_turn_deg_per_frame": 0.2})
            cond.append({"size": size, "set": "slow", "arm": arm, "median_vs_draw_all": 1.1,
                         "median_vs_obj_frustum": 1.05, "beats_both": False, "pairs": 2, "camera_turn_deg_per_frame": 0.5})
        pixels[size] = {arm: {"hidden_groups_pct": 2.5, "hidden_pixels_pct": 5.2, "table_hidden_groups": 3122.0,
                              "arm_pixels": 1757389.0, "arm_only_pixels": 0.0, "offlist_groups": 0.0}
                        for arm in RF.TABLE_ARMS}
    aa = {s: {"ratio": 1.0, "aa_abs_error": 0.0, "aa_halfwidth": 0.0, "pairs": 3, "ok": True} for s in SIZES}
    gate_rows = [{"unit": s, "med_draw_all": 0.80, "hi_draw_all": 0.85, "med_obj_frustum": 0.90, "hi_obj_frustum": 0.95}
                 for s in SIZES]
    worth = {s: {"vs_reference": _cell(0.965, 0.98), "vs_host": _cell(0.80, 0.82), "vs_oracle": _cell(1.02, 1.03)}
             for s in SIZES}
    worth["S160"]["vs_reference"] = _cell(1.042, 1.05)  # made up: one size slower than the table alone
    scores = {"gate_rows": gate_rows, "worth": worth, "aa": aa, "conditional": cond, "ratios": ratios, "table": table,
              "pixels": pixels, "missing": [], "per_run": per_run}
    return scores, aa


def test_full_summary_builds_every_section_and_says_no_only():
    scores, aa = _scores()
    result = RF.GATE_SPEC.evaluate(scores["gate_rows"])
    lines = RF._summary_lines(_Ctx("full"), scores, aa, True, result, [])
    text = "\n".join(lines)
    for heading in ("## Gate: t147_gpu per scene size", "## Is the GPU bin test worth it?", "## A/A control",
                    "## Per path set and scene size, every arm", "## Drawn-pixel check per scene size",
                    "## Conditional results", "## Time per frame", "## Rows missing", "## Notes"):
        assert heading in text, heading
    assert "GATE: PASS" in text and "Usable: yes" in text
    assert "S10: faster than the table alone by 3.5 %." in text
    assert "S160: slower than the table alone by 4.2 %: the pass costs more than the bins save." in text
    assert "commands touched by the pass" in text and "commands drawn" in text
    assert "ORACLE, not a method" in text
    assert "only on" not in text.lower()
    assert "beats both baselines on 3 of 6" in text  # the partial wins of one arm (3 walk-through, 0 slow), counted, not "only"


def test_a_failing_size_is_printed_as_no_and_the_gate_says_fail():
    scores, aa = _scores()
    scores["gate_rows"][1]["hi_obj_frustum"] = 1.01
    result = RF.GATE_SPEC.evaluate(scores["gate_rows"])
    text = "\n".join(RF._summary_lines(_Ctx("full"), scores, aa, True, result, []))
    assert "GATE: FAIL" in text
    assert "| S40 | 0.8000 | 0.8500 | 0.9000 | 1.0100 | no |" in text


def test_quick_summary_is_marked_as_never_a_result():
    scores, aa = _scores()
    text = "\n".join(RF._summary_lines(_Ctx("quick"), scores, aa, False, None, ["quick run"]))
    assert "QUICK RUN" in text and "never a result" in text
    assert "not evaluated in a quick run" in text
