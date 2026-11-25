"""Static checks of idea 179: the pins, the tool's pin, the confirmed gate and its machine-readable spec, the early
stops, the arms, the device rules (CUDA training, GPU scoring, no network library), the pictures, the quick and full
settings, and that nothing outside this folder is built into the root project."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import pytest
import yaml

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(REPO / "playground" / "_shared"))

GATE = yaml.safe_load((IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8"))
CFG = yaml.safe_load((IDEA / "configs" / "field.yaml").read_text(encoding="utf-8"))
PINS = json.loads((IDEA / "configs" / "pins.json").read_text(encoding="utf-8"))
HEX = re.compile(r"^[0-9a-f]{64}$")
TOOL_SRC = IDEA / "cpp" / "src" / "nosp_x179_curved_field.cpp"


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# -- pins -----------------------------------------------------------------------------------------------------

def test_every_pin_is_a_64_hex_sha256_of_an_existing_file():
    pins = PINS["pins"]
    assert len(pins) >= 120
    for rel, want in pins.items():
        assert HEX.match(want or ""), f"{rel} is not pinned"
        assert (REPO / rel).is_file(), f"{rel} is missing"
        assert _sha(REPO / rel) == want, f"{rel} changed since it was pinned"


def test_the_pins_cover_the_14_meshes_the_27_tables_and_this_tools_sources():
    pins = PINS["pins"]
    assert sum(1 for k in pins if "/04_merge/" in k and k.endswith(".obj")) == 9
    assert sum(1 for k in pins if k.startswith("external/3d/")) == 5
    assert sum(1 for k in pins if k.endswith("bucket_answers.npz")) == 27
    assert sum(1 for k in pins if "/03_masks/" in k) == 27
    assert sum(1 for k in pins if k.endswith("/poses.csv")) == 9
    for name in ("cpp/src/nosp_x179_curved_field.cpp", "cpp/src/x179_field.hpp", "cpp/shaders/score.comp",
                 "cpp/shaders/misc.glsl", "cpp/CMakeLists.txt", "scripts/field_core.py", "scripts/field_train_gpu.py",
                 "configs/gate.yaml", "configs/field.yaml"):
        assert f"playground/{IDEA.name}/{name}" in pins, name
    for mesh, spec in CFG["meshes"].items():
        assert spec["path"] in pins, mesh


def test_the_tool_is_the_pinned_binary():
    tool = REPO / PINS["tool"]
    if not tool.is_file():
        pytest.skip("build the tool first (cpp/build_tool.bat)")
    assert _sha(tool) == PINS["tool_sha256"]
    assert PINS["tool"] == CFG["tool"] == "build-variants/x179/bin/nosp_x179_curved_field.exe"


# -- the gate -------------------------------------------------------------------------------------------------

def test_the_gate_is_option_a_confirmed_by_the_owner_on_2026_11_24():
    assert GATE["status"] == "CONFIRMED" and GATE["confirmed_by"] == "owner" and str(GATE["confirmed_on"]) == "2026-11-24"
    assert GATE["option"] == "A" and GATE["at_least"] == 8
    text = (IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8")
    assert "CONFIRMED by the owner 2026-11-24" in text
    assert "PROPOSED" not in text


def test_the_gate_sentence_says_what_is_gated_what_is_reported_and_what_is_a_limitation():
    g = GATE["gate"]
    assert GATE["quantifier_phrase"] in g and GATE["quantifier_phrase"] == "at least 8 of the 12 large-mesh units"
    for needed in ("field", "whole-mesh draw", "inference counted", "worst of the", "95 % bootstrap upper end",
                   "Winner 145's table is reported", "not gated", "bunny and dragon_res4 are reported only",
                   "stated limitation", "holes) are reported only", "RTX 3080", "0.25 %", "0.5 %"):
        assert needed in g, needed


def test_the_large_small_and_tier_sets_are_the_plans():
    assert GATE["large_meshes"] == ["dragon_res3", "dragon_res2", "dragon_res1", "T100k_1", "T100k_2", "T100k_3",
                                    "T250k_1", "T250k_2", "T250k_3", "T500k_1", "T500k_2", "T500k_3"]
    assert GATE["small_meshes"] == ["bunny", "dragon_res4"]
    assert GATE["tier_meshes"] == GATE["large_meshes"][3:]
    assert set(CFG["meshes"]) == set(GATE["large_meshes"]) | set(GATE["small_meshes"])
    assert GATE["seeds"] == [1337, 2024, 7] and GATE["min_views_full"] == 108
    assert GATE["aa_ratio_max"] == 0.0025 and GATE["aa_half_width_max"] == 0.005
    assert GATE["gated_arm"] == "field" and GATE["baseline_arm"] == "whole" and GATE["aa_arm"] == "whole_b"
    assert GATE["estimate_limit_minutes"] == 180


def test_the_plans_early_stops_are_kept_and_only_the_owner_can_pass_them():
    s = GATE["early_stop"]
    assert s["headroom_delta_points"] == 10 and s["headroom_min_meshes"] == 8
    assert s["probe_min_hit_rate"] == 0.5 and s["quick_slower_limit"] == 0.10
    assert GATE["owner_go_after_early_stop"] is False
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    for name in ("stop_no_headroom", "stop_mask_does_the_job", "stop_cannot_win_on_time", "stop_quick_slower"):
        assert f"F.{name}(" in flow, name
    assert "EARLY STOP" in flow and "OWNER_GO" in flow


def test_the_gate_spec_matches_the_declared_sentence_and_decides_at_least_8_of_12():
    import gate_spec
    import run_flow

    spec = run_flow.GATE_SPEC
    assert spec.quantifier == "at_least" and spec.at_least == 8 and spec.min_units == 12
    assert [c.describe() for c in spec.criteria] == ["med_whole < 1", "hi_whole < 1"]
    assert gate_spec.spec_consistency_errors(spec.to_dict(), run_flow.PIPE.gate) == []
    d = run_flow.PIPE.describe_gate()
    assert d["timed_stages"] == ["probe", "timing"] and d["stages"][0] == "source" and d["stages"][-1] == "summary"
    assert d["stages"] == ["source", "tool", "estimate", "labels", "headroom", "train", "check", "probe", "timing",
                           "score", "summary"]


def test_the_flow_decides_only_through_the_gate_spec():
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "ctx.decide_gate(result" in flow and "GATE_SPEC.evaluate(" in flow
    assert not re.search(r"ctx\.decide\(", flow)


# -- arms, devices --------------------------------------------------------------------------------------------

def test_the_arms_are_the_plans():
    assert list(CFG["arms"]) == ["whole", "whole_b", "whole_orig", "whole_mdi", "field", "field_compute", "field_lru", "field_wide",
                                 "field_nocache", "field_cpu", "one_set", "hyper", "field_d64", "field_d128", "stored_mask",
                                 "table145"]
    arms = CFG["arms"]
    assert arms["field"]["kind"] == "field" and arms["field"]["model"] == "atlas"
    assert arms["table145"]["winner"] == "145_table_vs_live_occlusion" and arms["table145"]["meshes"] == "tier"
    assert (REPO / "winning_ideas" / arms["table145"]["winner"]).is_dir()
    assert arms["whole_b"]["real_method"] is False and arms["field_nocache"]["real_method"] is False
    # The gate's arms and the two lookups are timed on every seed; every other arm is reported only, first seed.
    every_seed = [n for n, a in arms.items() if a.get("seeds") != "first"]
    assert every_seed == ["whole", "whole_b", "field", "stored_mask", "table145"]
    assert {GATE["gated_arm"], GATE["baseline_arm"], GATE["aa_arm"]} <= set(every_seed)
    assert CFG["D"] == 256 and CFG["D_sweep"] == [64, 128] and CFG["cluster"] == 64
    assert CFG["zone_deg"] == 2.0 and CFG["warmup"] == 5 and CFG["repeats"] == 20 and CFG["frames"] == 64


def test_the_field_settings_are_idea_27s_where_the_plan_keeps_them():
    old = (REPO / "playground" / "27_svm_curved_occlusion_split" / "configs" / "field.yaml").read_text(encoding="utf-8")
    for key in ("sigma_x", "sigma_omega", "sigma_rho", "rff_seed"):
        m = re.search(rf"^{key}:\s*([0-9.]+)", old, re.M)
        assert m and float(m.group(1)) == float(CFG[key]), key
    assert CFG["budget_B"] == 0.0025 and CFG["p95_cap"] == 0.02 and CFG["p99_cap"] == 0.05


def test_the_quick_and_full_runs_are_the_plans():
    q = CFG["quick"]
    assert q["meshes"] == ["dragon_res3", "T100k_1"] and q["seeds"] == [1337]
    assert q["train_views"] == 256 and q["held_views"] == 12 and q["D_sweep"] == []
    assert CFG["train_views"] == 2048 and CFG["held_views"] == 108 and CFG["validation_views"] == 256
    assert len(CFG["shells_units"]) == 3 and min(CFG["shells_units"]) >= 2.62  # the whole mesh in view at 45 degrees


def test_training_is_cuda_only_and_the_flow_refuses_the_cpu_switch():
    train = (IDEA / "scripts" / "field_train_gpu.py").read_text(encoding="utf-8")
    assert train.count("require_cuda(device_info)") >= 4  # every trainer and the scorer check the device first
    assert 'torch.device("cuda")' in train and 'torch.device("cpu")' not in train
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert 'os.environ.get("NOSP_ALLOW_CPU_TRAIN")' in flow and "refused" in flow
    assert "TG.resolve_cuda()" in flow


def test_no_network_library_in_the_tool_or_the_flow():
    cpp = IDEA / "cpp"
    files = [(p, "//") for p in (cpp / "src").glob("*.[ch]*")] + [(cpp / "CMakeLists.txt", "#")]
    for path, marker in files:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            code = line.split(marker)[0]  # comments may say "no ONNX": only code counts
            assert not re.search(r"onnx|\bOrt\b", code, re.I), f"{path.name}: {line.strip()}"
    for path in (IDEA / "scripts").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "onnxruntime" not in text and "import onnx" not in text, path.name


def test_the_scoring_of_every_timed_arm_is_a_gpu_pass_and_the_table_is_fp16():
    src = TOOL_SRC.read_text(encoding="utf-8")
    shader = (IDEA / "cpp" / "shaders" / "score.comp").read_text(encoding="utf-8")
    assert "unpackHalf2x16" in shader and "cmds[o] = keep ? u.count : 0u;" in shader
    assert "MultiDrawElementsIndirect" in src
    assert "RunScore(sc, mg, arm.thetaBuf, d.theta.data(), arm.cmdBuf[d.slot], false, VertexPass(arm))" in src
    assert "RunHyper(sc, mg, d.terms, arm.thetaBuf)" in src          # the hyper network runs on the GPU in a timed path
    assert "InsideBall(eye, z.eye[z.current], sc.s.rig, zone)" in src  # the 2-degree zone cache
    # The coefficients of the timed path are a uniform array (no buffer upload); the buffer path is the fallback.
    assert "#ifdef THETA_UNIFORM" in shader and "gl.Uniform4fv(p.th" in src and "UniformTheta(mg.m)" in src
    assert src.count("d.fallback = true") >= 4                        # no model, unusable model, outside the shells, no mask
    assert "score_device=gpu_compute_shader" in src and "table_precision=fp16" in src
    # The gated arm's pass is fixed in the config; both passes are the same shader file.
    assert CFG["score_pass"] == "vertex" and CFG["arms"]["field_compute"]["kind"] == "field_compute"
    assert "#ifdef VERTEX_PASS" in shader and "GL_RASTERIZER_DISCARD" in src


def test_the_flow_saves_pictures_of_every_arm_and_records_them():
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert flow.count('"--mode", "shots"') == 2 and "PIC.write_pictures(" in flow and "PIC.add_pictures(" in flow
    assert "HOW_OWN" in flow
    assert "SavePicture" in TOOL_SRC.read_text(encoding="utf-8")


def test_holes_are_reported_and_never_a_criterion():
    import run_flow

    metrics = {c.metric for c in run_flow.GATE_SPEC.criteria}
    assert metrics == {"med_whole", "hi_whole"}
    assert "wrong_pixel_share" in (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")


# -- isolation ------------------------------------------------------------------------------------------------

def test_the_tool_is_built_in_its_own_folder_and_the_root_project_does_not_know_it():
    root = (REPO / "CMakeLists.txt").read_text(encoding="utf-8", errors="replace")
    assert "x179" not in root and "179_curved_occlusion" not in root
    bat = (IDEA / "cpp" / "build_tool.bat").read_text(encoding="utf-8")
    code = "\n".join(ln for ln in bat.splitlines() if not ln.strip().lower().startswith("rem"))
    assert r"build-variants\x179" in code and "build\\bin" not in code
    cm = (IDEA / "cpp" / "CMakeLists.txt").read_text(encoding="utf-8")
    assert "x79_topology.cpp" in cm and "nosp_core.lib" in cm


def test_the_copied_gl_helpers_are_idea_149s_unchanged():
    src = REPO / "playground" / "174_scene_table_gpu_bins_pass" / "cpp" / "src"
    for name in ("x149_gl.cpp", "x149_gl.hpp", "x149_math.hpp"):
        assert _sha(IDEA / "cpp" / "src" / name) == _sha(src / name), name


def test_the_mesh_sizes_cover_every_mesh_with_units_of_64_triangles():
    sizes = json.loads((IDEA / "configs" / "mesh_sizes.json").read_text(encoding="utf-8-sig"))
    assert set(sizes) == set(CFG["meshes"])
    for m, s in sizes.items():
        assert s["units"] == -(-s["triangles"] // 64), m
    assert sizes["dragon_res1"]["triangles"] == 871414 and sizes["bunny"]["triangles"] == 4968
