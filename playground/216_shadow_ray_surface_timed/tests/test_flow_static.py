"""Idea 216: text and AST checks of the flow, the config, the gate, the pins, the shaders and the repository rules. Nothing
here runs the flow, the tool, a shader or a script: the checks read files as text or parse them (ast)."""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
CONFIG = IDEA / "configs" / "timed.json"
GATE = IDEA / "configs" / "gate.yaml"
PINS = IDEA / "configs" / "source_pins.json"
FLOW = SCRIPTS / "run_flow.py"
CORE = SCRIPTS / "shadow_core.py"
README = IDEA / "README.md"
CPP = IDEA / "cpp" / "src" / "nosp_x216_shadow_timed.cpp"
HOST_CPP = IDEA / "cpp" / "src" / "x216_field_host.cpp"
HOST_HPP = IDEA / "cpp" / "src" / "x216_field_host.hpp"
SHADER_DIR = IDEA / "cpp" / "shaders"
CMAKE = IDEA / "cpp" / "CMakeLists.txt"
BANNED = "a" + "gent"  # built from pieces so this file does not contain the word itself
CARD_START, CARD_END = "<!-- idea-card:start", "<!-- idea-card:end -->"
TEXT_SUFFIXES = {".py", ".json", ".yaml", ".bat", ".cpp", ".hpp", ".comp", ".vert", ".frag", ".txt", ".md"}

CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
PINS_JSON = {k: v for k, v in json.loads(PINS.read_text(encoding="utf-8")).items() if not k.startswith("_")}
GATE_TEXT = GATE.read_text(encoding="utf-8")
FLOW_TEXT = FLOW.read_text(encoding="utf-8")
CORE_TEXT = CORE.read_text(encoding="utf-8")
CPP_TEXT = CPP.read_text(encoding="utf-8")
CMAKE_TEXT = CMAKE.read_text(encoding="utf-8")
ARMS = ["any_hit", "any_hit_b", "surface", "surface_per_light", "surface_static", "best_possible", "stored_mask",
        "shadow_map_1024", "shadow_map_2048", "shadow_map_4096"]
README_TEXT = README.read_text(encoding="utf-8")


def _folder_files():
    skip = {"__pycache__", ".pytest_cache", "build-variants"}
    for p in IDEA.rglob("*"):
        if p.is_file() and not (set(p.parts) & skip) and p.suffix in TEXT_SUFFIXES:
            yield p


def without_card(text: str) -> str:
    """The README text without its generated card block (the block is written by the docs build, not by this idea)."""
    if CARD_START in text and CARD_END in text:
        return text[:text.index(CARD_START)] + text[text.index(CARD_END) + len(CARD_END):]
    return text


def test_every_top_level_config_key_the_flow_reads_exists():
    keys = set(re.findall(r'CFG\["(\w+)"\]', FLOW_TEXT))
    assert keys, "the flow reads the config"
    missing = sorted(k for k in keys if k not in CFG)
    assert not missing, f"config keys missing: {missing}"


def test_the_stages_are_the_plans_and_each_has_a_timeout():
    names = re.findall(r'Stage\("(\w+)"', FLOW_TEXT)
    assert names == ["source", "tool", "views", "truth", "verify", "timing", "profile", "shots", "quality", "summary"]
    for name in names:
        assert CFG["stages"][name]["timeout_seconds"] > 0, name
    assert re.search(r"TIMED_STAGES = \[\"timing\", \"profile\"\]", FLOW_TEXT)


def test_timeouts_are_about_twice_the_estimate_where_an_estimate_is_given():
    for name, st in CFG["stages"].items():
        if isinstance(st, dict) and "estimate_seconds" in st:
            assert st["timeout_seconds"] == 2 * st["estimate_seconds"], name


def test_the_gate_file_is_yaml_text_and_holds_the_configs_numbers_and_phrase():
    gn = CFG["gate_numbers"]
    assert not GATE_TEXT.lstrip().startswith("{"), "gate.yaml holds YAML, so it keeps its name"
    assert re.search(rf"^at_least:\s*{gn['statues_needed']}\s*$", GATE_TEXT, re.MULTILINE)
    assert re.search(rf"^min_units:\s*{gn['statues_total']}\s*$", GATE_TEXT, re.MULTILINE)
    assert CFG["gate_quantifier_phrase"] in GATE_TEXT
    assert "decision: 345" in GATE_TEXT and "option: A" in GATE_TEXT
    assert "REPORTED ONLY" in GATE_TEXT or "reported only" in GATE_TEXT
    assert gn["median_ratio_max"] == 1.0 and gn["upper_ratio_max"] == 1.0
    assert gn["aa_ratio_max"] == 0.0025 and gn["aa_half_width_max"] == 0.005


def test_the_quantifier_phrase_is_short_and_verbatim_in_the_declared_gate_line():
    phrase = CFG["gate_quantifier_phrase"]
    assert phrase in CFG["gate_line"], "the phrase must appear verbatim in the declared gate text"
    assert len(phrase.split()) <= 8 and phrase.startswith("at least 4 of")
    assert re.search(r"\bstatues?\b", phrase), "the phrase names the gate's unit"
    assert not re.search(r"\b(every|each|all|both)\b", phrase), "a count rule must not read as an every rule"
    assert "GATE_LINE: str = CFG[\"gate_line\"]" in FLOW_TEXT and "gate=GATE_LINE" in FLOW_TEXT


def test_the_gate_spec_is_the_per_statue_count_rule_read_from_the_config():
    assert 'quantifier="at_least", at_least=int(GN["statues_needed"]), unit="statue"' in FLOW_TEXT
    assert 'Criterion("surface_median_ratio_worst_seed", "<", float(GN["median_ratio_max"]))' in FLOW_TEXT
    assert 'Criterion("surface_upper_ratio_worst_seed", "<", float(GN["upper_ratio_max"]))' in FLOW_TEXT
    assert 'quantifier_phrase=CFG["gate_quantifier_phrase"]' in FLOW_TEXT
    assert 'min_views_full=int(CFG["views_limit"]["full"]["views"])' in FLOW_TEXT
    assert "_gate_text_matches_config()" in FLOW_TEXT


def test_the_decision_goes_through_the_gate_spec_and_decide_gate_only():
    assert "GATE_SPEC.evaluate(" in FLOW_TEXT
    assert "ctx.decide_gate(" in FLOW_TEXT
    assert "ctx.decide(" not in FLOW_TEXT


def test_a_quick_run_writes_its_summary_and_projection_then_ends_incomplete():
    body = FLOW_TEXT[FLOW_TEXT.index("def summary_stage"):FLOW_TEXT.index("PARAMS = Params(")]
    assert body.index("summary.json") < body.index('ctx.mode == "quick"')
    assert "projection.json" in body and 'raise Incomplete(f"quick run' in body
    assert body.index('raise Incomplete(f"quick run') < body.index("ctx.decide_gate("), "a quick run never reaches the gate"


def test_the_tool_pins_are_filled():
    assert len(CFG["tool_sha256"]) == 64 and len(CFG["tool_source_sha256"]) == 64
    assert "tool_sha256" in FLOW_TEXT and "tool_source_sha256" in FLOW_TEXT


def test_source_pins_list_exactly_the_inputs_the_flow_reads_and_are_filled():
    src = "playground/_output/183_curved_occlusion_statues/full"
    expected = [CFG["mesh_paths"][m] for m in CFG["meshes"]]
    expected += [f"{src}/03_tool/views/{m}_held.csv" for m in CFG["meshes"]]
    expected += [f"{src}/03_tool/views/{m}_train.csv" for m in CFG["meshes"]]   # round 2: the angle to the training eyes
    expected += [f"{src}/04_labels/{m}/held_units.bin" for m in CFG["meshes"]]
    expected += [f"{src}/06_train/{m}/seed{s}/atlas.x179f.bin" for m in CFG["meshes"] for s in CFG["seeds"]]
    expected += [f"{src}/06_train/{m}/seed{s}/mask.x179m.bin" for m in CFG["meshes"] for s in CFG["seeds"]]
    expected += ["playground/179_curved_occlusion_large_meshes/scripts/field_core.py",
                 "playground/179_curved_occlusion_large_meshes/cpp/src/x179_field.hpp",
                 "playground/182_gpu_tracer_remeasure/cpp/src/x149_gl.hpp",
                 "playground/182_gpu_tracer_remeasure/cpp/src/x149_gl.cpp",
                 "playground/182_gpu_tracer_remeasure/cpp/src/x182_layout.hpp",
                 "playground/182_gpu_tracer_remeasure/cpp/src/x182_rebuild.hpp",
                 CFG["check_197"]["record"], CFG["check_197"]["core_py"]]
    assert sorted(PINS_JSON) == sorted(expected)
    assert all(len(v) == 64 for v in PINS_JSON.values()), "every source pin is a sha256"


def test_the_source_stage_refuses_empty_pins_checks_the_seeds_and_reads_the_power_plan():
    body = FLOW_TEXT[FLOW_TEXT.index("def source_stage"):FLOW_TEXT.index("def tool_stage")]
    assert "_unpinned()" in body and "raise Incomplete" in body and "pin(s) empty" in body
    assert "_seed_check()" in body and "_power(ctx.mode)" in body
    assert body.index("_unpinned()") < body.index("_seed_check()") < body.index("_power(ctx.mode)")


def test_the_seed_check_reads_the_five_ideas_and_cannot_be_skipped():
    files = CFG["seed_check"]["files"]
    for idea in ("179_", "183_", "190_", "197_", "204_"):
        assert any(f"playground/{idea}" in f for f in files), f"no seed list of idea {idea[:-1]}"
    body = FLOW_TEXT[FLOW_TEXT.index("def _seed_check"):FLOW_TEXT.index("# -- tool arguments")]
    assert "is missing" in body and "raise fc.StepFailed" in body
    assert "S.seeds_in_text(" in body and "S.run_seed_table(" in body and "S.fresh_seed_problems(" in body
    assert 'CFG["retired_seeds"]["values"]' in body, "the first version's seeds count as used"


def test_the_fresh_seeds_of_the_config_do_not_meet_each_other():
    views, lights = CFG["fresh_views"]["seed"], CFG["light_directions_seed"]
    n = len(CFG["meshes"])
    camera = {views + m for m in range(n)}
    light = {lights + 100 * s + m for s in range(3) for m in range(n)}
    assert len(camera) == n and len(light) == 3 * n and not (camera & light)


def test_the_gated_views_are_drawn_anew_and_a_quick_run_has_its_own_seeds():
    """Decision 347 A and audit item 3: new seeds for the gated views and lights; the first version's are retired; a
    quick run draws from the gated seeds moved by an offset, never from the gated ones."""
    views, lights, off = CFG["fresh_views"]["seed"], CFG["light_directions_seed"], CFG["fresh_views"]["quick_seed_offset"]
    n = len(CFG["meshes"])
    gated = {views + m for m in range(n)} | {lights + 100 * s + m for s in range(3) for m in range(n)}
    quick = {x + off for x in gated}
    retired = set(CFG["retired_seeds"]["values"])
    assert off != 0 and not (gated & quick) and not (gated & retired) and not (quick & retired)
    assert {216101 + m for m in range(n)} <= retired and {216200 + 100 * s + m for s in range(3) for m in range(n)} <= retired
    body = FLOW_TEXT[FLOW_TEXT.index("def views_stage"):FLOW_TEXT.index("def truth_stage")]
    assert "off = _seed_offset(ctx)" in body
    assert 'int(fv["seed"]) + off + mi' in body and 'int(CFG["light_directions_seed"]) + off + 100 * si + mi' in body
    offset = FLOW_TEXT[FLOW_TEXT.index("def _seed_offset"):FLOW_TEXT.index("# -- tool arguments")]
    assert 'return 0 if ctx.mode == "full" else int(CFG["fresh_views"]["quick_seed_offset"])' in offset


def test_every_light_has_its_own_direction_and_the_gated_load_fills_the_frame():
    body = FLOW_TEXT[FLOW_TEXT.index("def views_stage"):FLOW_TEXT.index("def truth_stage")]
    assert "S.split_fresh_directions(n_views * len(dists)," in body and "S.light_positions(" in body
    assert "S.fitted_fovy_deg(" in body and "S.shell_angles(" in body and "train_views_csv(mesh)" in body
    loads = CFG["loads"]
    assert loads["fill"]["gated"] is True and loads["far"]["gated"] is False and loads["far"]["fovy_deg"] == 45.0
    fill = loads["fill"]
    assert fill["min_median_rays_per_light"] >= 200000
    # Round 3: the zoom is fitted per statue from an untimed ray count, with a target safely above the floor.
    assert fill["pilot_fill"] == 1.0 and fill["min_fill"] >= 1.0 and fill["max_fill"] <= 2.0 and fill["fit_passes"] >= 2
    assert 5 * fill["target_median_rays_per_light"] >= 6 * fill["min_median_rays_per_light"], "the target is 20 % above the floor"
    assert "fill" not in fill, "no single zoom for every statue"
    assert "S.fitted_fill(" in body and "def count_at(" in body and '"--sets", GATED_SET' in body
    assert body.index("pilot_rays, pilot_hits = count_at(pilot_fill") < body.index("S.fitted_fill(")
    assert "--warmup" not in body and "--repeats" not in body and '"--mode", "time"' not in body, "the fit reads ray counts only"
    truth = FLOW_TEXT[FLOW_TEXT.index("def truth_stage"):FLOW_TEXT.index("def _read_lights")]
    assert "the frame is not filled" in truth and "raise Incomplete" in truth and "nothing was timed" in truth
    assert "S.crop_share_pct(" in truth and "picture_cut_off_pct" in truth, "the crop of each statue is reported"
    timing = FLOW_TEXT[FLOW_TEXT.index("def timing_stage"):FLOW_TEXT.index("def profile_stage")]
    assert '(FAR_LOAD, v["views_far_csv"], seeds[:1])' in timing, "the far camera is a second, reported-only load"


def test_decision_347_is_written_down_as_changed_after_quick_numbers():
    for text in (CFG["decision_347"], GATE_TEXT, README_TEXT):
        low = text.lower()
        assert "347" in text and "after quick numbers were seen" in low
    assert "amended_by_decision: 347" in GATE_TEXT


def test_the_power_plan_is_read_before_and_after_each_timed_stage():
    assert "import power_guard" in FLOW_TEXT and "power_guard.check(mode)" in FLOW_TEXT
    for stage, nxt in (("def timing_stage", "def profile_stage"), ("def profile_stage", "def _read_ppm")):
        body = FLOW_TEXT[FLOW_TEXT.index(stage):FLOW_TEXT.index(nxt)]
        before, run, after = body.index('_timed_power(ctx, "before")'), body.index("run_tool("), body.index('_timed_power(ctx, "after")')
        assert before < run < after, stage
    guard = FLOW_TEXT[FLOW_TEXT.index("def _timed_power"):FLOW_TEXT.index("def _check_renderer")]
    assert guard.count("raise Incomplete") == 2, "a wrong power plan is INCOMPLETE, before or after"


def test_the_three_checks_run_before_timing_and_check_two_reports_its_difference():
    body = FLOW_TEXT[FLOW_TEXT.index("def verify_stage"):FLOW_TEXT.index("def _timed_power")]
    assert body.index('"--mode", "mask"') < body.index('"--mode", "verify"') < body.index('"--mode", "count"')
    assert "verify: rays=" in body and "count: rays=" in body and "mask\\[{seed}\\]" in body
    assert "S.truth_disagreements(" in body and "check_197.json" in body
    assert "difference_points" in body and "raise fc.StepFailed" in body
    c = CFG["check_197"]
    assert c["tolerance_points"] == 1.0 and c["res"] == 256 and c["point_light_view_offsets"] == [27, 54, 81]
    assert c["record_keys"] == ["shadow", "held", "point_at_eye", "learned_saving_pct"]
    assert "share_check_built" not in CFG, "check 2 is built: no flag turns it off"
    check = FLOW_TEXT[FLOW_TEXT.index("def _check_197"):FLOW_TEXT.index("def verify_stage")]
    assert "cutoff_core()" in check and "C.saving_percent(" in check and "C.mesh_cutoff_saving(" in check


def test_check_three_scores_the_half_float_table_on_both_sides_with_one_band():
    """Round 3: the Python reference reads the table the run time reads (idea 179's own check compares the GPU with
    the mirror on that table), the band of 0.001 is applied to that score, the cells inside it are reported, and a
    difference outside it stays a failure. The exact table is scored beside it and only reported."""
    ref = FLOW_TEXT[FLOW_TEXT.index("def _mask_reference"):FLOW_TEXT.index("def _check_197")]
    assert "S.half_table(cos_a, sin_a)" in ref and "model.scores_for(batch, xn, cos_h, sin_h)" in ref
    assert ref.index("model.scores_for(batch, xn, cos_h, sin_h)") < ref.index("S.mask_reference_check(f, tau, kept, outside, tol)")
    assert 'units["centroid"].astype(np.float32)' in ref and "np.float32(model.radius)" in ref
    assert "half_vs_exact_max" in ref and "S.mask_offenders(" in ref and "light_distance_radii" in ref
    assert "S.mask_reference_check(f_exact" not in ref, "the exact table is never the gated quantity"
    assert CFG["mask_check"]["score_tolerance"] == 0.001, "idea 179's tolerance, not widened"
    body = FLOW_TEXT[FLOW_TEXT.index("def verify_stage"):FLOW_TEXT.index("def _timed_power")]
    assert 'if int(m.group(4)) != 0 or ref["hard"] != 0:' in body, "outside the band: exactly 0 on both sides"
    assert "cells_inside_the_band" in body and "offender: light row" in body and "mask_offenders_seed" in body
    tool = CPP_TEXT[CPP_TEXT.index("int RunMask("):CPP_TEXT.index("// -- mode verify")]
    assert "ScoreCpuScalar(" in tool and "std::fabs(scores[c] - m.info.tau) > tol" in tool, "the tool bands the same score"


def test_other_ideas_are_loaded_by_path_and_never_written():
    assert "spec_from_file_location" in FLOW_TEXT
    assert 'CFG["field_py"]' in FLOW_TEXT and 'CHECK197["core_py"]' in FLOW_TEXT
    text = FLOW_TEXT + CORE_TEXT
    assert "winning_ideas" not in text
    assert "playground/212" not in text and "playground/75" not in text
    assert "add_subdirectory(\"${NOSP_RAYLIB_SRC}\"" in CMAKE_TEXT, "raylib is the only sub-project (the engine's fetched source)"
    assert CMAKE_TEXT.count("add_subdirectory(") == 1, "the tool is a standalone CMake project"


def test_no_random_number_is_drawn_outside_a_split_or_train_function():
    """The repository rule: random or np.random only inside a function named split* or train*. Checked on the syntax
    tree: every name or attribute that mentions random must sit inside such a function."""
    for path in (FLOW, CORE):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        funcs = [f for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] + ([node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
                assert not any(n == "random" or n.startswith("random.") for n in names), f"{path.name} imports random"
                continue
            if not isinstance(node, (ast.Attribute, ast.Name)) or "random" not in ast.unparse(node):
                continue
            owners = [f for f in funcs if f.lineno <= node.lineno <= (f.end_lineno or f.lineno)]
            inner = max(owners, key=lambda f: f.lineno) if owners else None
            name = inner.name if inner is not None else "<module>"
            assert name.startswith(("split", "train")), f"{path.name}:{node.lineno} draws random numbers in {name}"


def test_shadow_map_settings_are_the_owners_picks():
    sm = CFG["shadow"]["shadow_map"]
    assert sm["main_res"] == 2048 and sm["fitted_frustum"] is True and sm["filtering"] == "none"
    assert sorted(sm["reported_res"]) == [1024, 4096]
    assert CFG["light_sets"]["on_range"]["distances_radii"] == [3.0, 6.0, 12.0]
    assert "kMapRes[3] = { 1024, 2048, 4096 }" in CPP_TEXT


def test_the_timed_arms_are_the_plans_arms_in_the_config_the_flow_and_the_tool():
    assert set(CFG["arms"]) == set(ARMS)
    assert CFG["timed"]["warmup"] == 5 and CFG["timed"]["repeats"] == 20 and CFG["timed"]["quick_repeats"] == 5
    assert CFG["timed"]["size"] == [1920, 1080] and CFG["timed"]["lights_per_frame"] == 3
    assert CFG["renderer_must_contain"] == "RTX 3080"
    flow_arms = re.search(r"ARMS_TIMED = \[(.*?)\]", FLOW_TEXT, re.DOTALL)
    assert flow_arms and re.findall(r'"(\w+)"', flow_arms.group(1)) == ARMS
    tool_arms = re.search(r"kArmNames\[kArmCount\] = \{(.*?)\};", CPP_TEXT, re.DOTALL)
    assert tool_arms and re.findall(r'"(\w+)"', tool_arms.group(1)) == ARMS


def test_the_cooldown_and_estimate_are_the_repositorys_rules():
    assert CFG["cooldown"] == {"heavy_s": 7200, "idle_s": 3000, "skip_below_c": 47, "poll_s": 60}


def test_the_shaders_have_no_atomics_and_the_walk_stops_at_the_first_hit():
    shadow = (SHADER_DIR / "shadow.comp").read_text(encoding="utf-8")
    for banned in ("atomicAdd", "atomicOr", "imageAtomic"):
        assert banned not in shadow, banned
    assert "X216_MASKED" in shadow and "X216_COUNT" in shadow and "uint stack[64]" in shadow
    assert "if (HitAny(prims[first + k], o, d, tMax)) return true;" in shadow
    assert "uRayBase" in shadow and "answer[ri] = 1u;" in shadow
    assert "uMaskBit" in shadow and "keepVals[uMaskBase + c]" in shadow
    mask = (SHADER_DIR / "score_mask.comp").read_text(encoding="utf-8")
    assert "atomic" not in mask and "tab4" in mask and "unpackHalf2x16" in mask
    # Decision 347 B: one value per cell, one pass for the frame's lights, no shared-array packing with a barrier.
    assert "keepVals[outBase + i] = bits;" in mask and "barrier()" not in mask and "shared uint" not in mask
    assert "X216_TH_VECS" in mask and "#ifdef VERTEX_PASS" in mask and "gl_VertexID" in mask and "lightCount" in mask
    assert mask.count("tab4[base + q]") == 1, "one table load serves every light of the frame"
    compare = (SHADER_DIR / "shadow_map_compare.comp").read_text(encoding="utf-8")
    assert "texelFetch(uDepth" in compare and "uBias" in compare and "uRayBase" in compare


def test_the_shader_buffer_bindings_do_not_meet():
    """The scoring pass keeps its own binding numbers, so no buffer is bound again inside a timed step."""
    shadow = (SHADER_DIR / "shadow.comp").read_text(encoding="utf-8")
    mask = (SHADER_DIR / "score_mask.comp").read_text(encoding="utf-8")
    walk = {int(b) for b in re.findall(r"binding = (\d+)", shadow)}
    score = {int(b) for b in re.findall(r"binding = (\d+)", mask)}
    assert walk == {0, 1, 2, 3, 4, 5, 6, 7} and score == {8, 9, 10}
    step = CPP_TEXT[CPP_TEXT.index("inline void RunFrame("):CPP_TEXT.index("/// The exact answers of the view from the plain GPU walk")]
    assert "BindBufferBase" not in step and "BufferData" not in step and "BufferSubData" not in step
    for word in ("std::vector<", "push_back", "resize(", "std::string", "new "):
        assert word not in step, f"the timed step must not allocate: {word}"


def test_the_surface_arm_scores_the_frame_in_one_pass_and_the_per_light_arm_is_kept():
    step = CPP_TEXT[CPP_TEXT.index("inline void RunFrame("):CPP_TEXT.index("/// The exact answers of the view from the plain GPU walk")]
    surface = step[step.index("case kSurface: {"):step.index("case kSurfacePerLight: {")]
    assert surface.count("ScorePass(") == 1, "one scoring pass for the frame's lights"
    assert surface.index("HostCoefficients(") < surface.index("ScorePass(") < surface.index("ShadowDispatch(")
    assert "g.frameVertex ? g.scoreVertex : g.scoreCompute, f.count" in surface
    per_light = step[step.index("case kSurfacePerLight: {"):step.index("case kSurfaceStatic:")]
    loop = per_light[per_light.index("for (std::uint32_t l = 0; l < f.count; ++l)"):]
    assert "ScorePass(g, g.scoreCompute, 1u, 1u" in loop and "ShadowDispatch(" in loop, "score and walk per light"
    assert CFG["timed"]["score_pass"] == "vertex" and '"--score-pass", t["score_pass"]' in FLOW_TEXT
    assert "kRasterizerDiscard" in CPP_TEXT and "kMaxVertexStorageBlocks" in CPP_TEXT


def test_the_timed_loop_reads_no_answer_back_and_reads_queries_after_the_rounds():
    body = CPP_TEXT[CPP_TEXT.index("int RunTimed("):CPP_TEXT.index("// -- mode shots")]
    rounds = body[body.index("for (int r = -warmup; r < repeats; ++r)"):body.index("// The results, read once")]
    for word in ("ReadAnswers", "GetBufferSubData", "GetQueryObjectui64v", "push_back", "snprintf", "MemoryBarrier(kAllBarriers)",
                 "std::vector<", "BaseOrder", "IdentityOrder"):
        assert word not in rounds, f"inside the rounds: {word}"
    assert "RunFrame(" in rounds and "ShuffleArms(orderRng, order);" in rounds, "a fresh arm order every round"
    # The wall time: finish, clock, the step, finish, clock.
    run = rounds.index("RunFrame(")
    assert rounds.index("gl.Finish();") < rounds.index("w0 = Clock::now()") < run < rounds.index("gl.Finish();", run) < rounds.index("w1 = Clock::now()")
    assert body.index("for (int r = -warmup; r < repeats; ++r)") < body.index("GetQueryObjectui64v")
    assert "AcLineStatus()" in body and "return 3;" in body
    shuffle = CPP_TEXT[CPP_TEXT.index("inline void ShuffleArms("):CPP_TEXT.index("// -- views and lights")]
    assert "std::swap(" in shuffle and "std::vector" not in shuffle


def test_the_text_files_are_ascii_and_the_banned_word_is_absent_outside_the_card_block():
    for path in _folder_files():
        text = path.read_text(encoding="utf-8", errors="strict")
        if path == README:
            text = without_card(text)
        assert all(ord(ch) < 128 for ch in text), f"non-ASCII text in {path.name}"
        assert BANNED not in text.lower(), f"banned word in {path.relative_to(IDEA)}"


def test_the_card_block_is_skipped_by_the_banned_word_check():
    sample = f"intro\n{CARD_START} (generated) -->\nan {BANNED} wrote this card\n{CARD_END}\noutro\n"
    kept = without_card(sample)
    assert BANNED not in kept and "intro" in kept and "outro" in kept
    assert BANNED in without_card(f"no card here, an {BANNED}")


def test_the_readme_card_block_is_the_only_generated_part():
    text = README.read_text(encoding="utf-8")
    assert text.count(CARD_START) == 1 and text.count(CARD_END) == 1


def test_the_tool_builds_its_tree_with_idea_182s_code_called_by_path():
    assert '#include "182_gpu_tracer_remeasure/cpp/src/x182_rebuild.hpp"' in CPP_TEXT
    assert '#include "182_gpu_tracer_remeasure/cpp/src/x182_layout.hpp"' in CPP_TEXT
    assert 'spec.kind = "plain";' in CPP_TEXT and 'spec.args = { "4", "48", "16" };' in CPP_TEXT
    for call in ("x182::Rebuild(", "x182::CheckTree(", "x182::PackN32(", "x182::WriteTreeFile(", "x182::ReadTreeFile("):
        assert call in CPP_TEXT, call
    assert "X216TREE" not in CPP_TEXT and "--tree-cache" in CPP_TEXT, "no separate tree export step"
    assert "TriangleClusterSet::Build(" in CPP_TEXT and "ClusterOfTriangle()" in CPP_TEXT
    assert '"${X182_SRC}/x149_gl.cpp"' in CMAKE_TEXT and "NOSP_PLAYGROUND" in CMAKE_TEXT


def test_idea_179s_field_is_included_in_one_file_only():
    host = HOST_CPP.read_text(encoding="utf-8")
    assert '#include "179_curved_occlusion_large_meshes/cpp/src/x179_field.hpp"' in host
    assert "x179_field.hpp\"" not in CPP_TEXT.replace("(x179_field.hpp", ""), "the main file must not include idea 179's header"
    assert "#include" in HOST_HPP.read_text(encoding="utf-8") and "x179" not in "".join(
        ln for ln in HOST_HPP.read_text(encoding="utf-8").splitlines() if ln.startswith("#include"))
    assert 'set_source_files_properties(src/x216_field_host.cpp PROPERTIES COMPILE_OPTIONS "/arch:AVX2")' in CMAKE_TEXT
    options = re.search(r"target_compile_options\(nosp_x216_shadow_timed PRIVATE ([^)]*)\)", CMAKE_TEXT)
    assert options and "/arch" not in options.group(1), "the ray maths keeps the plain float code of ideas 182 and 197"


def test_no_file_still_says_not_compiled_or_pins_empty_on_purpose():
    """Stale text (audit item 8): the tool was built, a quick run went through, the first pins were filled."""
    for name, text in (("the tool header", CPP_TEXT), ("README.md", without_card(README_TEXT)), ("gate.yaml", GATE_TEXT),
                       ("timed.json", CONFIG.read_text(encoding="utf-8"))):
        assert "NOT COMPILED" not in text, name
        assert "empty on purpose" not in text.lower(), name
        assert "no quick run" not in text.lower(), name
    assert "return 6;" not in CPP_TEXT, "no mode is left unbuilt"
    assert "No full run" in README_TEXT or "NO FULL RUN" in README_TEXT


def test_a_quick_summary_states_no_gate_reading():
    body = FLOW_TEXT[FLOW_TEXT.index("def summary_stage"):FLOW_TEXT.index("PARAMS = Params(")]
    assert 'NOT_JUDGED = "not judged (quick)"' in FLOW_TEXT
    assert body.index('elif ctx.mode != "full":') < body.index("gate_reading = NOT_JUDGED") < body.index("GATE_SPEC.evaluate(")
    assert body.count("GATE_SPEC.evaluate(") == 1, "the gate is read on a full run only"
    assert '"gate_reading": gate_reading' in body and "res.detail" in body


def test_a_statue_is_judged_only_with_every_seed_and_every_frame():
    body = FLOW_TEXT[FLOW_TEXT.index("def summary_stage"):FLOW_TEXT.index("PARAMS = Params(")]
    assert "S.completeness_problems(" in body and "S.worst_seed(s, require_all=True)" in body
    assert body.index("S.completeness_problems(") < body.index("GATE_SPEC.evaluate(") < body.index("ctx.decide_gate(")
    assert 'raise Incomplete("INCOMPLETE: a statue cannot be judged' in body
    assert body.index('raise Incomplete("INCOMPLETE: a statue cannot be judged') < body.index("ctx.decide_gate(")
    table = FLOW_TEXT[FLOW_TEXT.index("def _arm_table"):FLOW_TEXT.index("def _summary_md")]
    assert "S.split_bootstrap_range_by_view(" in table and "S.frame_ratios(" in table and 'column="wall"' in table
    assert "S.split_bootstrap_range(" not in FLOW_TEXT, "the 95 % range resamples whole views"
    assert "S.time_against_rays(" in body and "gated_light_angles" in body


def test_the_cpp_tool_has_every_mode_the_flow_calls():
    called = set(re.findall(r'"--mode", "([\w-]+)"', FLOW_TEXT))
    assert called == {"self-check", "truth", "mask", "verify", "count", "time", "profile", "shots"}
    for mode in called:
        assert f'mode == "{mode}"' in CPP_TEXT, mode
    assert "self-check OK (failures=0)" in CPP_TEXT
    for line in ("truth: points=", "verify: rays=%llu mismatches=%llu", "count: rays=%llu count_diff_rays=%llu",
                 "count: answer_diff_rays=%llu", "mask[%s]: lights=%zu cells=%u differ=%llu hard=%llu outside=%llu",
                 "renderer: %s"):
        assert line in CPP_TEXT, line


def test_every_option_the_flow_passes_is_one_the_tool_reads():
    passed = set(re.findall(r'"(--[a-z0-9-]+)"', FLOW_TEXT)) - {"--mode"}
    read = set(re.findall(r'(?:Need|Str|Num|Has)\("(--[a-z0-9-]+)"', CPP_TEXT)) | set(re.findall(r'kv\["(--[a-z0-9-]+)"\]', CPP_TEXT))
    assert passed and passed <= read, f"options the tool does not read: {sorted(passed - read)}"


def test_the_output_contracts_match_the_flow_columns():
    assert 'kTimeHeader[] = "view,set,arm,round,lights,rays,cpu_us,gpu_score_us,gpu_shadow_us,wall_us"' in CPP_TEXT
    for col in ("wall_us", "rays"):
        assert f'r["{col}"]' in CORE_TEXT, f"the core reads column {col}"
    assert 'kProfileHeader[] = "arm,part,median_us"' in CPP_TEXT
    assert ('kVerifyHeader[] = "view,light,set,arm,rays,exact_shadow,declared,wrong_shadow,wrong_lit,mismatch,backfacing"'
            in CPP_TEXT)
    count = re.search(r'kCountHeader\[\] =\s*"([^"]+)"', CPP_TEXT)
    assert count and count.group(1) == ("view,light,arm,rays,in_shadow,box_tests,tri_tests,declared_shadow,false_shadow,"
                                        "missed_shadow,light_kind,light_view,backfacing"), "idea 197's shadow CSV columns"
    for col in ("cpu_us", "gpu_score_us", "gpu_shadow_us", "set", "view", "light", "arm"):
        assert f'r["{col}"]' in CORE_TEXT, f"the core reads column {col}"
    for col in ("rays", "exact_shadow", "declared", "wrong_shadow", "wrong_lit", "mismatch"):
        assert f'r["{col}"]' in CORE_TEXT, f"the core reads column {col}"
    assert 'r["part"]' in FLOW_TEXT and 'r["median_us"]' in FLOW_TEXT
    for name in ("time.csv", "verify.csv", "count.csv", "masks.u32", "truth.csv", "profile.csv", "shots.csv"):
        assert name in CPP_TEXT and name in FLOW_TEXT, name


def test_the_launcher_calls_the_integrity_check_first_and_returns_the_flows_code():
    bat = (IDEA / "run_all.bat").read_text(encoding="utf-8")
    assert bat.index("call \"%~dp0..\check_integrity.bat\"") < bat.index("\"%NOSP_PY%\"")
    assert "exit /b %errorlevel%" in bat and "--static --write-verdict" in bat
