"""
Idea 87: the pure rules, the gate and the fixed config. No binaries are run.
Run: pytest playground/87_gpu_draw_culled_buckets/tests
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import run_flow as F  # noqa: E402
import gpu_core as G  # noqa: E402
from gate_spec import phrase_quantifier_class, spec_consistency_errors  # type: ignore # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_gpu_draw_culled_buckets.md"
GOOD_HEADER = {"renderer": "NVIDIA GeForce RTX 3080/PCIe/SSE2", "vendor": "NVIDIA", "power_start": "1",
               "power_end": "1", "order_seed": "20261118", "adjacent_same_mesh": "0", "warmup": "20", "repeats": "50"}


def _row(view, arm, median, entry=3, kept=100):
    return {"view": view, "entry": entry, "arm": arm, "kept_triangles": kept, "median_ns": float(median), "min_ns": 1.0}


# -- the gate and the spec ------------------------------------------------------------------------------------------

def test_gate_text_is_the_plans_sentence():
    if not PLAN.is_file():
        pytest.skip("plan file not in this checkout")
    assert F.GATE in PLAN.read_text(encoding="utf-8").splitlines()


def test_spec_is_consistent_and_names_the_unit():
    s = F.GATE_SPEC
    assert s.quantifier == "every" and s.unit == "mesh" and s.min_units == 5 and s.model_scored is True
    assert F.GATE.startswith(s.quantifier_phrase)
    assert phrase_quantifier_class(s.quantifier_phrase) == "every"
    assert spec_consistency_errors(s.to_dict(), F.GATE) == []
    assert [(c.metric, c.op, c.threshold) for c in s.criteria] == [("ratio_vs_backface", "<", 1.0),
                                                                    ("ci_upper_vs_backface", "<", 1.0)]


def test_gate_row_passes_only_below_one_on_both_criteria():
    ok = G.gate_row("bunny", {"ratio_vs_backface": 0.9, "ci_upper_vs_backface": 0.97})
    assert F.GATE_SPEC.unit_passes(ok)
    assert not F.GATE_SPEC.unit_passes({**ok, "ci_upper_vs_backface": 1.0})
    assert not F.GATE_SPEC.unit_passes({**ok, "ratio_vs_backface": float("nan")})


# -- the config -----------------------------------------------------------------------------------------------------

def test_config_values_are_the_plans():
    c = F.CFG
    assert (c["width"], c["height"], c["warmup"], c["repeats"], c["quick_repeats"]) == (1024, 1024, 20, 50, 5)
    assert c["order_seed"] == 20261118
    assert (c["aa_half_width_max"], c["aa_ratio_max"], c["min_free_gb"], c["min_meshes"]) == (0.005, 0.0025, 5, 5)
    assert c["seeds"] == [1337, 2024, 7] and c["quick_seeds"] == [1337]
    assert c["renderer_required"] == "RTX 3080"
    assert c["source_output"] == "playground/_output/89_view_culled_closed_meshes/full"
    assert all(len(c["pins"][k]) == 64 for k in (c["mesh_adapter"], c["mesh_table"]))


def test_params_full_and_quick():
    full = F.PARAMS.resolve(False)
    quick = F.PARAMS.resolve(True)
    assert full["repeats"] == 50 and full["seeds"] == [1337, 2024, 7] and full["first_only"] is False
    assert quick["repeats"] == 5 and quick["seeds"] == [1337] and quick["first_only"] is True and quick["expected_units"] == 1


def test_pins_name_idea_79s_files_and_the_imported_ones():
    pins = F.CFG["pins"]
    for rel in ("playground/79_view_culled_imposter_buckets/cpp/src/x79_contract.hpp",
                "playground/79_view_culled_imposter_buckets/cpp/src/x79_topology.cpp",
                "playground/79_view_culled_imposter_buckets/cpp/src/x79_groups.cpp",
                "playground/79_view_culled_imposter_buckets/cpp/src/x79_bucket.cpp",
                "playground/79_view_culled_imposter_buckets/cpp/src/x79_removal.cpp",
                "playground/79_view_culled_imposter_buckets/scripts/bucket_core.py",
                "playground/79_view_culled_imposter_buckets/configs/buckets.json"):
        assert rel in pins and len(pins[rel]) == 64   # filled by the orchestrator on 2026-11-10
    for rel in ("playground/81_root_bvh_time_wider/scripts/sweep_core.py", "playground/80_root_bvh_retime/scripts/run_flow.py",
                "playground/78_root_bvh_wider_meshes/scripts/wider_core.py", "playground/73_direction_distance_table/scripts/bar_core.py",
                "build-variants/x80/bin/nosp_x80_timer.exe"):
        assert len(pins[rel]) == 64


def test_no_random_draws_outside_split_functions():
    for path in (IDEA / "scripts" / "gpu_core.py", IDEA / "scripts" / "run_flow.py"):
        assert "random" not in path.read_text(encoding="utf-8")


# -- readers ----------------------------------------------------------------------------------------------------------

def test_split_header_reads_hash_key_value_lines_and_keeps_the_body():
    header, body = G.split_header(["# renderer=NVIDIA GeForce RTX 3080", "# order_seed=7", "", "view,entry", "1,-1"])
    assert header == {"renderer": "NVIDIA GeForce RTX 3080", "order_seed": "7"} and body == ["view,entry", "1,-1"]


def test_read_draw_csv_types_the_rows(tmp_path):
    path = tmp_path / "run_draw.csv"
    path.write_text("# renderer=NVIDIA GeForce RTX 3080\n# order_seed=20261118\n"
                    "view,entry,arm,kept_triangles,median_ns,min_ns\n"
                    "5,-1,full,4968,1000.5,990\n5,-1,backface,4968,2000,1900\n", encoding="utf-8")
    header, rows = G.read_draw_csv(path)
    assert header["order_seed"] == "20261118"
    assert rows[0] == {"view": 5, "entry": -1, "arm": "full", "kept_triangles": 4968, "median_ns": 1000.5, "min_ns": 990.0}


def test_readers_refuse_a_wrong_column_list(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("view,arm,median_ns\n1,full,5\n", encoding="utf-8")
    with pytest.raises(ValueError):
        G.read_draw_csv(path)
    upload = tmp_path / "up.csv"
    upload.write_text("entry,arm,kept_triangles\n-1,full,5\n", encoding="utf-8")
    with pytest.raises(ValueError):
        G.read_upload_csv(upload)


def test_read_upload_csv_types_the_rows(tmp_path):
    path = tmp_path / "run_upload.csv"
    path.write_text("entry,arm,kept_triangles,upload_ns\n3,net_seed7,120,55000.0\n", encoding="utf-8")
    _, rows = G.read_upload_csv(path)
    assert rows == [{"entry": 3, "arm": "net_seed7", "kept_triangles": 120, "upload_ns": 55000.0}]


# -- rows per (view, arm) ----------------------------------------------------------------------------------------------

ARMS = G.arm_names([1337, 2024])
VIEWS = [5, 9]


def _complete():
    return [_row(v, a, 100.0 + v + i) for v in VIEWS for i, a in enumerate(ARMS)]


def test_arm_names_are_the_fixed_arms_then_one_net_per_seed():
    assert G.arm_names([1337, 2024, 7]) == ["full", "full_b", "backface", "net_seed1337", "net_seed2024", "net_seed7"]


def test_check_rows_accepts_the_complete_set_and_refuses_the_rest():
    G.check_rows(_complete(), VIEWS, ARMS)
    with pytest.raises(ValueError):
        G.check_rows(_complete()[:-1], VIEWS, ARMS)                    # missing
    with pytest.raises(ValueError):
        G.check_rows(_complete() + [_row(5, "full", 1.0)], VIEWS, ARMS)  # repeated
    with pytest.raises(ValueError):
        G.check_rows(_complete() + [_row(5, "net_seed9", 1.0)], VIEWS, ARMS)  # arm not asked for
    with pytest.raises(ValueError):
        G.check_rows(_complete() + [_row(6, "full", 1.0)], VIEWS, ARMS)  # view not asked for


def test_series_reads_one_arm_in_the_order_of_the_views():
    rows = _complete()
    assert G.series(rows, "full", [9, 5]).tolist() == [109.0, 105.0]
    assert G.series(rows, "net_seed2024", VIEWS).tolist() == [109.0, 113.0]   # arm index 4 of ARMS


def test_series_refuses_missing_extra_repeated_or_non_positive_rows():
    rows = _complete()
    with pytest.raises(ValueError):
        G.series(rows[:-1], "net_seed2024", VIEWS)                     # missing view 9
    with pytest.raises(ValueError):
        G.series(rows, "full", [5])                                    # extra view 9
    with pytest.raises(ValueError):
        G.series(rows + [_row(5, "full", 1.0)], "full", VIEWS)         # repeated
    with pytest.raises(ValueError):
        G.series(rows + [_row(5, "full", 0.0)], "full", [5])           # zero is not a time
    with pytest.raises(ValueError):
        G.series(rows, "full", [5, 5])                                 # asked for twice


def test_view_entries_name_one_entry_per_view_and_minus_one_for_the_full_mesh():
    rows = [_row(5, "full", 1, entry=-1), _row(5, "backface", 1, entry=-1), _row(9, "full", 1, entry=4),
            _row(9, "backface", 1, entry=4)]
    assert G.view_entries(rows, [5, 9]) == {5: -1, 9: 4}
    with pytest.raises(ValueError):
        G.view_entries(rows + [_row(9, "net_seed1", 1, entry=2)], [5, 9])
    with pytest.raises(ValueError):
        G.view_entries(rows, [5, 9, 11])


def test_far_rows_keep_the_far_shells_sorted():
    shell_id = np.array([0, 0, 1, 3, 4, 5, 2, 5])
    assert G.far_rows([7, 3, 0, 5, 1], shell_id, [3, 4, 5]).tolist() == [3, 5, 7]


# -- headers ----------------------------------------------------------------------------------------------------------

def test_renderer_must_name_the_rtx_3080():
    assert G.renderer_problem(GOOD_HEADER, "RTX 3080") is None
    assert G.renderer_problem({"renderer": "AMD Radeon(TM) Graphics"}, "RTX 3080") is not None
    assert G.renderer_problem({"renderer": "NVIDIA GeForce RTX 3070"}, "RTX 3080") is not None


def test_header_problems_name_each_fault():
    assert G.header_problems(GOOD_HEADER, order_seed=20261118, warmup=20, repeats=50) == []
    assert any("adjacent" in p for p in G.header_problems({**GOOD_HEADER, "adjacent_same_mesh": "2"},
                                                         order_seed=20261118, warmup=20, repeats=50))
    assert any("order_seed" in p for p in G.header_problems({**GOOD_HEADER, "order_seed": "1"},
                                                           order_seed=20261118, warmup=20, repeats=50))
    assert any("power_end" in p for p in G.header_problems({**GOOD_HEADER, "power_end": "0"},
                                                          order_seed=20261118, warmup=20, repeats=50))
    assert G.header_problems({**GOOD_HEADER, "power_end": "0"}, order_seed=20261118, warmup=20, repeats=50,
                             allow_battery=True) == []
    assert any("repeats" in p for p in G.header_problems({**GOOD_HEADER, "repeats": "5"},
                                                        order_seed=20261118, warmup=20, repeats=50))
    assert G.header_problems({"renderer": "x"}, order_seed=1, warmup=1, repeats=1)


# -- rules -------------------------------------------------------------------------------------------------------------

def test_worst_of_seeds_takes_the_largest_and_propagates_nan():
    rows = [{"a": 0.8, "b": 0.99}, {"a": 0.92, "b": 0.97}, {"a": 0.85, "b": 0.90}]
    assert G.worst_of_seeds(rows, ["a", "b"]) == {"a": 0.92, "b": 0.99}
    assert np.isnan(G.worst_of_seeds([{"a": 0.5}, {"a": float("nan")}], ["a"])["a"])
    with pytest.raises(ValueError):
        G.worst_of_seeds([], ["a"])


def test_tool_arguments_are_in_the_plans_form():
    args = G.tool_arguments(rig_centre=[1, 2, 3], distances=[2, 4, 8], directions=32, max_group=64, margin=0.01,
                            poses="p.csv", view_rows="rows.txt", out="out/run", width=1024, height=1024, fovy=0.5,
                            warmup=20, repeats=50, order_seed=20261118,
                            arms=["--arm", "backface=backface", "--arm", "net_seed7=net:m.mask"])
    pairs = dict(zip(args[::2], args[1::2]))
    assert pairs["--target"] == "1,2,3" and pairs["--shell-distances"] == "2,4,8"
    assert pairs["--directions"] == "32" and pairs["--order-seed"] == "20261118" and pairs["--width"] == "1024"
    assert args[-4:] == ["--arm", "backface=backface", "--arm", "net_seed7=net:m.mask"]
    assert "--bucket" not in args and "--bins" not in args


def test_config_mismatches_against_idea_79(tmp_path):
    mine = {"directions": 32, "margin": 0.01, "far_shell_indices": [3, 4, 5], "seeds": [1, 2, 3]}
    assert G.config_mismatches(mine, dict(mine), list(mine)) == []
    assert len(G.config_mismatches(mine, {**mine, "margin": 0.02}, list(mine))) == 1
    assert len(G.config_mismatches(mine, {k: v for k, v in mine.items() if k != "seeds"}, list(mine))) == 1


def test_pin_problems_tell_unrecorded_wrong_and_missing(tmp_path):
    f = tmp_path / "a.py"
    f.write_bytes(b"x")
    import hashlib
    digest = hashlib.sha256(b"x").hexdigest()
    unrecorded, wrong, digests = G.pin_problems({"a.py": ""}, tmp_path)
    assert len(unrecorded) == 1 and "a.py" in unrecorded[0] and wrong == [] and digests["a.py"] == digest
    unrecorded, wrong, _ = G.pin_problems({"a.py": "0" * 64}, tmp_path)
    assert unrecorded == [] and len(wrong) == 1
    unrecorded, wrong, _ = G.pin_problems({"a.py": digest}, tmp_path)
    assert unrecorded == [] and wrong == []
    unrecorded, _, _ = G.pin_problems({"nope.py": digest}, tmp_path)
    assert len(unrecorded) == 1 and "missing" in unrecorded[0]


def test_disk_problem_needs_min_free_gb():
    gib = 1024 ** 3
    assert G.disk_problem(4 * gib, 5) is not None
    assert G.disk_problem(6 * gib, 5) is None


def test_score_mesh_on_toy_rows_is_exact_where_the_arms_are_identical():
    directions = np.array([0, 1, 2, 3])
    views = [0, 1, 2, 3]
    rows = []
    for v in views:
        rows += [_row(v, "full", 100.0 + v), _row(v, "full_b", 100.0 + v), _row(v, "backface", 200.0 + v),
                 _row(v, "net_seed1337", 100.0 + v, kept=50)]
    s = F.score_mesh("toy", rows, [], views, directions, [1337], 0.005, 0.0025)
    assert s["control_problems"] == [] and s["control"]["ratio"] == pytest.approx(1.0)
    assert s["control"]["half_width"] == pytest.approx(0.0)
    assert 0.4 < s["gate"]["ratio_vs_backface"] < 0.6 and s["gate"]["ci_upper_vs_backface"] < 1.0
    assert s["full_served_views"] == 0 and s["kept_triangles"]["net_seed1337"] == 50.0


def test_header_reads_the_tools_own_multi_key_lines():
    lines = ["# renderer=NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2", "# vendor=NVIDIA Corporation",
             "# power_start=1 power_end=1 allow_battery=0", "# order_seed=20261118", "# adjacent_same_mesh=0",
             "# warmup=20 repeats=50", "view,entry,arm,kept_triangles,median_ns,min_ns"]
    header, body = G.split_header(lines)
    assert header["renderer"] == "NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2" and header["power_end"] == "1"
    assert header["repeats"] == "50" and header["allow_battery"] == "0" and len(body) == 1


def test_a_view_may_mix_one_entry_and_the_full_mesh():
    rows = [{"view": 3, "entry": 7, "arm": "backface"}, {"view": 3, "entry": -1, "arm": "net_seed7"},
            {"view": 4, "entry": -1, "arm": "full"}]
    assert G.view_entries(rows, [3, 4]) == {3: 7, 4: -1}
    with pytest.raises(ValueError):
        G.view_entries(rows + [{"view": 3, "entry": 8, "arm": "full"}], [3])


def test_an_igpu_run_that_drew_on_the_discrete_gpu_is_refused():
    assert G.igpu_problem({"renderer": "AMD Radeon(TM) Graphics"}, "RTX 3080") is None
    assert G.igpu_problem({"renderer": "NVIDIA GeForce RTX 3080 Laptop GPU"}, "RTX 3080")
    assert G.igpu_problem({}, "RTX 3080")
