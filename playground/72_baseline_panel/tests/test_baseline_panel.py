"""
Idea 72: small tests, no binaries and no data. Every array here is a test fixture and never reaches a flow.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/72_baseline_panel/tests -p no:cacheprovider
"""
from __future__ import annotations

import math
import sys
from collections import namedtuple
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import baseline_panel as BP  # noqa: E402
import run_flow as F  # noqa: E402
from pipeline import Incomplete  # noqa: E402

PLAN_GATE = ("for every mesh measured, at least 8 meshes: every countable panel member has a counted cost on every "
             "view, on the same poses and rays; the default SAH tree counted here reproduces the dataset's sahCost "
             "(pooled ratio within 0.001 of 1, worst view within 0.01 of 1); and the LBVH tool's own flatbvh-sah "
             "column equals nosp_structsel's within 1e-6 of the pooled cost.")

GOOD = {"members_missing_views": 0, "default_sah_pooled_error": 0.0005, "default_sah_worst_view_error": 0.005,
        "flatbvh_tool_pooled_error": 1e-9}
MESH_NAMES = ["m1", "m2", "m3", "m4", "m5", "m6", "m7", "m8"]


def rows(**override):
    return [{"unit": m, **{**GOOD, **override}} for m in MESH_NAMES]


# -- the gate -----------------------------------------------------------------------------------

def test_the_gate_sentence_is_the_plan_text():
    assert F.GATE == PLAN_GATE


def test_the_quantifier_phrase_is_a_verbatim_part_of_the_gate():
    assert F.GATE_SPEC.quantifier_phrase == "for every mesh measured"
    assert F.GATE_SPEC.quantifier_phrase in F.GATE


def test_the_spec_declares_the_plan_fields():
    spec = F.GATE_SPEC
    assert (spec.quantifier, spec.unit, spec.min_units, spec.model_scored) == ("every", "mesh", 8, False)
    assert [(c.metric, c.op, c.threshold) for c in spec.criteria] == [
        ("members_missing_views", "==", 0), ("default_sah_pooled_error", "<=", 0.001),
        ("default_sah_worst_view_error", "<=", 0.01), ("flatbvh_tool_pooled_error", "<=", 1e-6)]


def test_all_good_rows_pass():
    assert F.GATE_SPEC.evaluate(rows()).verdict == "PASS"


@pytest.mark.parametrize("metric,good,bad", [
    ("members_missing_views", 0, 1),
    ("default_sah_pooled_error", 0.001, 0.0010001),
    ("default_sah_worst_view_error", 0.01, 0.0100001),
    ("flatbvh_tool_pooled_error", 1e-6, 1.01e-6),
])
def test_each_criterion_passes_on_its_bound_and_fails_beyond_it(metric, good, bad):
    assert F.GATE_SPEC.evaluate(rows(**{metric: good})).verdict == "PASS"
    one_bad = rows()
    one_bad[3][metric] = bad
    result = F.GATE_SPEC.evaluate(one_bad)
    assert result.verdict == "FAIL" and result.failing_units == ("m4",)


def test_a_nan_error_fails():
    assert F.GATE_SPEC.evaluate(rows(flatbvh_tool_pooled_error=math.nan)).verdict == "FAIL"


def test_fewer_than_eight_meshes_cannot_pass():
    result = F.GATE_SPEC.evaluate(rows()[:7])
    assert result.verdict == "FAIL" and "only 7/8" in result.detail


def test_a_quick_run_passes_its_own_expected_count():
    assert F.GATE_SPEC.evaluate(rows()[:3], expected=3).verdict == "PASS"


# -- config -------------------------------------------------------------------------------------

def test_every_mesh_but_the_bunny_has_a_path_and_a_sha256():
    assert list(F.CFG["meshes"])[:5] == ["high_depth_complexity", "elongated_diagonal", "ellipsoid_cluster",
                                         "curved_torus", "suzane_lvl_1"]
    assert F.CFG["meshes"]["bunny"] is None
    for name, entry in F.CFG["meshes"].items():
        if entry is None:
            continue
        assert entry["path"] and len(entry["sha256"]) == 64 and int(entry["sha256"], 16) >= 0, name
    assert set(F.CFG["triangles"]) == set(F.CFG["meshes"])
    assert F.CFG["triangles"]["crytek_sponza"] == 262000 and F.CFG["triangles"]["rungholt"] == 6704264


def test_the_recipe_values_are_the_plans():
    assert (F.CFG["min_free_gb"], F.CFG["max_projected_seconds"]) == (5, 7200)
    assert F.CFG["configs"] == {"A": {"bucket": 8, "depth": 12, "bins": 16}, "B": {"bucket": 4, "depth": 48, "bins": 16}}
    assert (F.CFG["directions"], F.CFG["datagen_seed"], F.CFG["rays"], F.CFG["shells"]) == (240, 1337, 64, "0.4,0.6,1,2,4,8")
    assert (F.CFG["ct"], F.CFG["ci"]) == (1.0, 1.2)
    assert BP.CONFIG_A == F.CFG["configs"]["A"] and BP.CONFIG_B == F.CFG["configs"]["B"]


def test_meshes_are_ordered_cheapest_first():
    assert F.ordered_meshes(list(F.MESHES)) == list(F.MESHES)
    assert F.ordered_meshes(["rungholt", "bunny", "curved_torus"]) == ["curved_torus", "bunny", "rungholt"]
    assert F.PIPE.params.quick["mesh_names"] == list(F.MESHES[:3])


# -- projection and skip ------------------------------------------------------------------------

def test_projection_is_the_sum_of_two_linear_scalings():
    previous = {"mesh": "dragon_res3", "triangles": 47794, "panel_seconds": 100.0}
    generated = {"mesh": "bunny", "triangles": 4968, "datagen_seconds": 20.0}
    p = F.project_seconds(previous, generated, 47794 * 3)
    assert p["panel_seconds"] == pytest.approx(300.0)
    assert p["datagen_seconds"] == pytest.approx(20.0 * 47794 * 3 / 4968)
    assert p["total"] == pytest.approx(p["panel_seconds"] + p["datagen_seconds"])
    assert p["datagen_basis_mesh"] == "bunny"
    assert F.project_seconds(None, generated, 1000) is None


def test_with_no_generated_dataset_datagen_projects_as_zero_and_says_so():
    previous = {"mesh": "dragon_res3", "triangles": 47794, "panel_seconds": 100.0}
    p = F.project_seconds(previous, None, 47794 * 2)
    assert p["datagen_seconds"] == 0.0 and p["total"] == pytest.approx(200.0)
    assert p["datagen_basis_mesh"] is None and "all cached" in p["datagen_note"]
    rec = F.skip_record("x", 1, {**p, "total": 99999.0}, 7200)
    assert "no mesh has generated a dataset yet" in rec["reason"]


def test_skip_record_names_all_the_evidence():
    previous = {"mesh": "crytek_sponza", "triangles": 262000, "panel_seconds": 400.0}
    generated = {"mesh": "dragon_res3", "triangles": 47794, "datagen_seconds": 60.0}
    p = F.project_seconds(previous, generated, 6704264)
    assert p["total"] > 7200
    rec = F.skip_record("rungholt", 6704264, p, 7200)
    assert rec["previous_mesh"] == "crytek_sponza" and rec["previous_panel_seconds"] == 400.0
    assert rec["datagen_basis_mesh"] == "dragon_res3" and rec["datagen_basis_seconds"] == 60.0
    assert rec["projected_seconds"] == pytest.approx(p["total"], abs=0.1)
    assert "crytek_sponza" in rec["reason"] and "dragon_res3" in rec["reason"] and "7200" in rec["reason"]


def test_a_missing_file_is_a_skip_record():
    rec = F.missing_file_record("rungholt", "external/downloads/rungholt/unpacked/rungholt.obj")
    assert rec["reason"] == "mesh file not present: external/downloads/rungholt/unpacked/rungholt.obj"
    assert F.mesh_missing_path("bunny") is None


def test_the_dataset_tag_keeps_the_bunnys_and_adds_a_sha_prefix_elsewhere():
    assert F.dataset_tag("bunny", 240, 64, 1337, "0.4,1") == "bunny_v240_r64_seed1337_shells0.4-1"
    sha8 = F.CFG["meshes"]["dragon_res3"]["sha256"][:8]
    assert F.dataset_tag("dragon_res3", 240, 64, 1337, "1") == f"dragon_res3_{sha8}_v240_r64_seed1337_shells1"


# -- the measure stage, with every tool stubbed -------------------------------------------------

Usage = namedtuple("Usage", "total used free")


def stub_stage(monkeypatch, tmp_path, free_gb, clock, sources=("cached",) * 4):
    """`clock` holds four ticks per mesh: before datagen, after it, after poses, after the panel.
    `sources` says, per mesh in order, whether its dataset was "generated" or "cached"."""
    want = 4
    ticks = iter(clock)
    ran = []
    src = iter(sources)

    def fake_dataset(out, **kw):
        F.fc.BINARY_LEDGER.append({"kind": "dataset", "path": str(out), "source": next(src)})
        return Path(out)

    def fake_run(cmd, **kw):
        cmd = [str(c) for c in cmd]
        if "--dump-poses" in cmd:
            Path(cmd[cmd.index("--dump-poses") + 1]).write_text("index\n", encoding="utf-8")

    def fake_panel(args, poses, out, rays, **kw):
        ran.append(Path(poses).parent.name)
        col = np.full(want, 100.0)
        costs = {m: col.copy() for m in BP.TABLE_MEMBERS}
        return BP.PanelRun(costs, {"A": col.copy(), "B": col.copy()},
                           {"A": {}, "B": {"octree": {"status": 1, "reason": "stuck"}}})

    monkeypatch.setattr(F.S, "require_binary", lambda name, owner: Path(name))
    monkeypatch.setattr(F, "mesh_args", lambda mesh: [])
    monkeypatch.setattr(F, "shutil", SimpleNamespace(disk_usage=lambda p: Usage(10, 1, int(free_gb * 1024 ** 3))))
    monkeypatch.setattr(F.fc, "BINARY_LEDGER", [])
    monkeypatch.setattr(F, "mesh_missing_path", lambda mesh: None)
    monkeypatch.setattr(F.fc, "ensure_dataset", fake_dataset)
    monkeypatch.setattr(F.fc, "run", fake_run)
    monkeypatch.setattr(F.BP, "read_pose_count", lambda p: want)
    monkeypatch.setattr(F.BP, "dataset_sah_costs", lambda p: np.full(want, 100.0))
    monkeypatch.setattr(F.BP, "panel_run", fake_panel)
    monkeypatch.setattr(F, "time", SimpleNamespace(time=lambda: next(ticks)))
    ctx = SimpleNamespace(p={"views": 2, "rays": 16, "shells": "1,2", "datagen_seed": 1,
                             "mesh_names": ["bunny", "dragon_res3", "crytek_sponza", "rungholt"]},
                          stage_dir=tmp_path / "02_measure", root=tmp_path, metrics={})
    (tmp_path / "02_measure").mkdir()
    return ctx, ran


def test_the_measure_stage_skips_a_mesh_projected_over_the_limit(monkeypatch, tmp_path):
    # bunny generates its dataset (datagen 5 s, panel 10 s); the others are cached; panels take 100 s and 5000 s.
    clock = [0, 5, 5, 15,   0, 0, 0, 100,   0, 0, 0, 5000]
    ctx, ran = stub_stage(monkeypatch, tmp_path, free_gb=50, clock=clock,
                          sources=("generated", "cached", "cached", "cached"))
    out = F.measure_stage().fn(ctx)
    assert list(out["measured"]) == ["bunny", "dragon_res3", "crytek_sponza"]
    bunny = out["measured"]["bunny"]
    assert (bunny["datagen_seconds"], bunny["datagen_cached"], bunny["poses_seconds"], bunny["panel_seconds"]) == (5.0, False, 0.0, 10.0)
    assert out["measured"]["dragon_res3"]["datagen_cached"] is True
    (skip,) = out["skipped"]
    assert skip["mesh"] == "rungholt" and skip["previous_mesh"] == "crytek_sponza"
    assert skip["previous_panel_seconds"] == 5000.0
    assert skip["datagen_basis_mesh"] == "bunny"          # the last mesh that generated, not the cached ones
    assert ran == ["bunny", "dragon_res3", "crytek_sponza"]


def test_a_missing_optional_mesh_file_is_skipped_not_an_error(monkeypatch, tmp_path):
    ctx, ran = stub_stage(monkeypatch, tmp_path, free_gb=50, clock=[0, 0, 0, 10], sources=("cached",))
    ctx.p["mesh_names"] = ["bunny", "rungholt"]
    monkeypatch.setattr(F, "mesh_missing_path", lambda mesh: None if mesh == "bunny" else "external/downloads/x.obj")
    monkeypatch.setattr(F, "mesh_args", lambda mesh: pytest.fail("mesh_args must not run for a missing file")
                        if mesh == "rungholt" else [])
    out = F.measure_stage().fn(ctx)
    assert list(out["measured"]) == ["bunny"]
    assert out["skipped"][0]["reason"] == "mesh file not present: external/downloads/x.obj"


def test_a_sha256_mismatch_stays_a_hard_failure(monkeypatch, tmp_path):
    mesh = tmp_path / "m.obj"
    mesh.write_text("v 0 0 0\n", encoding="utf-8")
    monkeypatch.setitem(F.CFG["meshes"], "curved_torus", {"path": "m.obj", "sha256": "0" * 64})
    monkeypatch.setattr(F.fc, "REPO", tmp_path)
    assert F.mesh_missing_path("curved_torus") is None
    with pytest.raises(F.fc.StepFailed):
        F.mesh_args("curved_torus")


def test_the_build_stage_turns_exit_2_into_incomplete(monkeypatch, tmp_path):
    seen = {}

    def fake_run(cmd, **kw):
        seen.update(kw)
        return SimpleNamespace(returncode=2, stdout="build_tool: C:\\x\\cmake.exe not found\n", stderr="")

    monkeypatch.setattr(F.S, "require_binary", lambda name, owner: Path(name))
    monkeypatch.setattr(F.fc, "run", fake_run)
    with pytest.raises(Incomplete) as err:
        F.build_stage().fn(SimpleNamespace(stage_dir=tmp_path))
    assert "cmake.exe not found" in str(err.value) and 2 in seen["ok_codes"]


def test_the_measure_stage_stops_incomplete_below_the_free_space_limit(monkeypatch, tmp_path):
    ctx, ran = stub_stage(monkeypatch, tmp_path, free_gb=4.25, clock=[0, 1, 2, 3])
    with pytest.raises(Incomplete) as err:
        F.measure_stage().fn(ctx)
    assert "4.25 GB" in str(err.value) and "5" in str(err.value) and ran == []


def test_check_free_space_accepts_the_limit_itself():
    F.check_free_space(5 * 1024 ** 3, 5, "bunny")
    with pytest.raises(Incomplete):
        F.check_free_space(5 * 1024 ** 3 - 1, 5, "bunny")


# -- scoring and the table ----------------------------------------------------------------------

def panel(n=6, **scale):
    base = np.linspace(100.0, 200.0, n)
    costs = {m: base * scale.get(m, 1.0) for m in BP.TABLE_MEMBERS}
    costs["A/tinybvh"] = base * 0.9
    return costs, {"A": base.copy(), "B": base.copy()}, base.copy()


def test_a_consistent_panel_has_zero_errors_and_ratios_to_the_default_sah():
    costs, tool, sah = panel(tinybvh=0.8, lbvh=1.25)
    s = BP.score_mesh(costs, tool, sah)
    assert s["members_missing_views"] == 0
    assert s["default_sah_pooled_error"] == 0 and s["default_sah_worst_view_error"] == 0
    assert s["flatbvh_tool_pooled_error"] == 0
    assert s["ratios"]["default-sah"] == 1.0
    assert s["ratios"]["tinybvh"] == pytest.approx(0.8) and s["ratios"]["lbvh"] == pytest.approx(1.25)
    assert F.GATE_SPEC.unit_passes(F.gate_row("m", s))


def test_a_missing_view_is_counted_and_fails_the_row():
    costs, tool, sah = panel()
    costs["rtree"][2] = np.nan
    costs["lbvh"][[0, 1]] = np.nan
    s = BP.score_mesh(costs, tool, sah)
    assert s["members_missing_views"] == 3 and math.isnan(s["ratios"]["rtree"])
    assert not F.GATE_SPEC.unit_passes(F.gate_row("m", s))


def test_the_worst_view_and_pooled_errors_are_separate():
    costs, tool, sah = panel()
    sah[0] = costs["default-sah"][0] / 1.02          # one view 2 % off, the pool barely moves
    s = BP.score_mesh(costs, tool, sah)
    assert s["default_sah_worst_view_error"] == pytest.approx(0.02)
    assert s["default_sah_pooled_error"] < 0.01


def test_the_tool_cross_check_uses_the_worse_of_both_configs():
    costs, tool, sah = panel()
    tool["B"] = tool["B"] * (1 + 2e-6)
    assert BP.score_mesh(costs, tool, sah)["flatbvh_tool_pooled_error"] == pytest.approx(2e-6)


def test_best_member_skips_missing_and_keeps_the_first_on_a_tie():
    assert BP.best_member({"default-sah": 1.0, "tinybvh": 0.9, "lbvh": 0.9, "rtree": math.nan}) == "tinybvh"
    assert BP.best_member({"default-sah": math.nan}) is None


def test_the_table_names_the_best_member_and_lists_what_is_not_measured_and_skipped():
    costs, tool, sah = panel(tinybvh=0.8, lbvh=1.25)
    s = BP.score_mesh(costs, tool, sah)
    skipped = [{"mesh": "rungholt", "reason": "projected 9000 s from crytek_sponza exceeds 7200 s"}]
    md = F.panel_table_md({"bunny": s}, {"octree": "stuck boxes", "kdtree": "unsound regions"}, skipped)
    row = [l for l in md.splitlines() if l.startswith("| bunny")][0]
    assert row.endswith("| tinybvh |") and "**0.800000**" in row
    assert row.count("not measured") == 2
    assert "`octree`: not measured. nosp_structsel's reason: stuck boxes" in md
    assert "rungholt: projected 9000 s" in md


def test_the_csv_keeps_every_config_a_column_and_marks_the_unmeasured():
    costs, tool, sah = panel()
    rows_ = F.panel_csv_rows("bunny", BP.score_mesh(costs, tool, sah))
    by_member = {r[1]: r for r in rows_}
    assert by_member["A/tinybvh"][2] == "A" and by_member["default-sah"][2] == "B" and by_member["flatbvh-sah"][2] == "A"
    assert by_member["octree"][3] == "not measured" and by_member["kdtree"][4] == "not measured"
    assert all(len(r) == 6 for r in rows_)


def test_the_note_column_carries_the_entrants_own_config_string():
    costs, tool, sah = panel()
    entrants = {"A": {"tinybvh": {"config": "A: PartitionConfig ignored"}, "flatbvh-sah": {"config": "A: bucket=8"}},
                "B": {"tinybvh": {"config": "B: PartitionConfig ignored"}, "flatbvh-sah": {"config": "B: bucket=4"},
                      "octree": {"config": "B: octree"}}}
    by_member = {r[1]: r for r in F.panel_csv_rows("bunny", BP.score_mesh(costs, tool, sah), entrants)}
    assert by_member["tinybvh"][5] == "B: PartitionConfig ignored"
    assert by_member["A/tinybvh"][5] == "A: PartitionConfig ignored"
    assert by_member["default-sah"][5] == "B: bucket=4" and by_member["flatbvh-sah"][5] == "A: bucket=8"
    assert by_member["octree"][5] == "B: octree" and "nosp_x72_lbvh" in by_member["lbvh"][5]


def test_the_table_header_and_readme_say_the_grid_counts_cell_steps():
    sentence = "`uniform-grid` is counted by a DDA, so its node tests are cell steps and not box tests."
    costs, tool, sah = panel()
    assert sentence in F.panel_table_md({"bunny": BP.score_mesh(costs, tool, sah)}, {}, [])
    assert sentence in (IDEA / "README.md").read_text(encoding="utf-8")


def test_the_panel_module_reads_the_tools_csv_and_marks_non_ok_views_nan(tmp_path):
    path = tmp_path / "lbvh.csv"
    path.write_text("view,flatbvh_sah_composite,flatbvh_sah_status,lbvh_composite,lbvh_status\n"
                    "0,10.5,0,12.25,0\n1,11,0,nan,1\n", encoding="utf-8")
    got = BP.read_lbvh_csv(path, 2)
    assert got["flatbvh"].tolist() == [10.5, 11.0] and got["lbvh"][0] == 12.25 and math.isnan(got["lbvh"][1])
    with pytest.raises(ValueError):
        BP.read_lbvh_csv(path, 3)


def test_a_missing_tool_is_reported_not_replaced(tmp_path):
    with pytest.raises(BP.ToolMissing):
        BP.require_tool(tmp_path / "absent.exe", "somebody")
