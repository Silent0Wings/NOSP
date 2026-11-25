"""Idea 183: the table's row rule, and the static facts of step 1 (idea 179 is called, not copied or edited; the gate is
only proposed; the meshes are not in the repository)."""
import subprocess
from pathlib import Path

import yaml

import report as R

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]


def spread(m):
    return {"median": m, "min": m / 2, "max": m * 1.5}


def fake_share(field=0.3, answer="YES", tool=False):
    methods = {"field": {"tri_share": spread(field), "hidden_px": spread(0.001)},
               "ceiling": {"tri_share": spread(0.4), "hidden_px": spread(0.0025)},
               "exact": {"tri_share": spread(0.6), "hidden_px": spread(0.0)},
               "stored_mask": {"tri_share": spread(0.6), "hidden_px": spread(0.01)}}
    if tool:
        methods["field_tool"] = {"tri_share": spread(field), "wrong_px": spread(0.002)}
        methods["stored_mask_tool"] = {"tri_share": spread(0.6), "wrong_px": spread(0.02)}
    return {"triangles": 1000000, "units": 15625, "methods": methods, "atlas_metrics": {"auc_median": 0.9},
            "projection": {"break_even_share": 0.0148, "whole_us": 290.0, "answer": answer,
                           "saving_us": {"median": 82.7, "min": 39.2, "max": 126.2, "p25": 60.0, "p75": 100.0}}}


def fake_equal():
    curve = {"1": {"tri_share_median": 0.6, "hidden_px_median": 0.01},
             "2": {"tri_share_median": 0.5, "hidden_px_median": 0.004},
             "4": {"tri_share_median": 0.4, "hidden_px_median": 0.0015}}
    return {"k_equal": 2, "curve_held": curve,
            "field_held": {"tri_share": spread(0.3), "hidden_px": spread(0.002)},
            "mask_equal_held": {"tri_share": spread(0.5), "hidden_px": spread(0.004)},
            "field_at_mask_px_held": {"tri_share": spread(0.5), "hidden_px": spread(0.01)}}


def test_row_and_table():
    run = {"published_triangles": 28055742, "simplified": True, "seconds": 100.0}
    row = R.row_of(fake_share(tool=True), fake_equal(), run, "lucy_1m")
    assert row["field_wrong_px"]["median"] == 0.002 and row["counted_by"] == "tool and labels"
    assert row["k_equal"] == 2 and row["saving_share_of_whole"] == 82.7 / 290.0
    assert row["k_equal_held"] == 4 and row["mask_equal_held_tri"] == 0.4     # the first k at or below 0.002 on held-out
    ref = R.row_of(fake_share(answer="NO"), None, None, "dragon_res1")
    none = R.row_of(fake_share(), dict(fake_equal(), k_equal=None, mask_equal_held=None), run, "x")
    lines = R.table_lines([row, ref, none])
    assert len(lines) == 5 and "28,055,742, simplified" in lines[2]
    assert "k = 2" in lines[2] and "k = 4" in lines[2]
    assert "not run" in lines[3] and "no k reaches it" in lines[4]
    assert R.pattern_line([row, ref, none], "dragon_res1").startswith("The projection says YES on 2 of 2")
    assert R.pct(None) == "n/a" and R.pct(0.305) == "30.5 %"


def test_gate_is_confirmed_as_option_a_by_the_owner():
    gate = yaml.safe_load((IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8"))
    assert gate["status"] == "CONFIRMED"
    assert gate["confirmed_option"] == "A" and gate["confirmed_by"] == "owner"
    assert gate["recommended_option"] in gate["options"] and len(gate["options"]) >= 2
    for opt in gate["options"].values():
        assert opt["sentence"].strip()
    assert "never a criterion" in gate["holes"]


def test_statues_config():
    spec = yaml.safe_load((IDEA / "configs" / "statues.yaml").read_text(encoding="utf-8"))
    assert {m["statue"] for m in spec["meshes"].values()} >= {"Armadillo", "Happy Buddha", "Thai Statue", "Lucy"}
    for name, m in spec["meshes"].items():
        if "path" in m:
            continue
        assert m["source"].startswith(("https://graphics.stanford.edu/data/3Dscanrep/",
                                       "https://graphics.stanford.edu/pub/3Dscanrep/")), name
    assert (REPO / spec["idea179"] / "scripts" / "skip_share.py").is_file()


def test_idea_179_is_called_not_copied_and_never_trained_on_cpu():
    names = {p.name for p in (IDEA / "scripts").glob("*.py")}
    assert not names & {"field_core.py", "field_train_gpu.py", "skip_share.py", "stored_mask.py"}
    text = (IDEA / "scripts" / "statue_skip_share.py").read_text(encoding="utf-8")
    assert "resolve_cuda()" in text and "NOSP_ALLOW_CPU_TRAIN" in text
    assert "write_text" not in text.split("def equal_stage")[0]     # nothing is written before this idea's own stages


def test_meshes_are_not_in_the_repository():
    out = subprocess.run(["git", "check-ignore", "-q", "external/3d/stanford/converted/lucy_1m.obj.txt"], cwd=REPO)
    assert out.returncode == 0
    tracked = subprocess.run(["git", "ls-files", "external/3d/stanford"], cwd=REPO, capture_output=True, text=True).stdout
    assert tracked.strip() == ""


def test_estimate_plan_counts_five_arms_on_every_seed():
    import estimate as E

    run = yaml.safe_load((IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8"))["full_run"]
    plan = E.plan_of({"a": {"triangles": 1000000, "units": 15625}}, run)
    assert plan["seeds"] == 3 and plan["rounds"] == 25 and plan["frames"] == 64 and plan["held_views"] == 108
    assert plan["arms"] == {"core": 5, "core_tier": 0, "extra": 0, "extra_tier": 0}
    assert plan["fits"] == {"sweep": 0, "one_set": 0, "hyper": 0} and plan["meshes"]["a"]["large"] is True
