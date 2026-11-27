"""Idea 218: text checks of the folder, the configs, the pins and the flow. Nothing here runs the flow, the GPU, the tool
or a training; every check reads files as text (or loads a config)."""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = IDEA / "scripts"
for p in (SCRIPTS, IDEA.parent / "_shared"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import export_sine as ES  # noqa: E402
import gate_math as GM  # noqa: E402
import match_core as MC  # noqa: E402
import small_core as SM  # noqa: E402
import gate_spec as GS  # noqa: E402  (playground/_shared: pure)

TIMED = json.loads((IDEA / "configs" / "timed.json").read_text(encoding="utf-8"))
GATE = json.loads((IDEA / "configs" / "gate.json").read_text(encoding="utf-8"))
PINS = json.loads((IDEA / "configs" / "source_pins.json").read_text(encoding="utf-8"))
FLOW = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
CPP = (IDEA / "cpp" / "src" / "nosp_x218_sine_field.cpp").read_text(encoding="utf-8")
SHADER = (IDEA / "cpp" / "shaders" / "sine_score.comp").read_text(encoding="utf-8")
BANNED = "a" + "gent"  # built from pieces so this file does not contain the word itself
CARD = re.compile(r"<!-- idea-card:start.*?<!-- idea-card:end -->", flags=re.S)
BINARY = (".bin", ".npz", ".png", ".exe", ".pyc", ".x218")


def _folder_files():
    for path in IDEA.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix not in BINARY:
            yield path


def test_the_gate_is_option_a_with_the_planned_numbers():
    assert GATE["at_least"] == 4 and GATE["of"] == 5 and GATE["quantifier"] == "at_least" and GATE["unit"] == "statue"
    assert GATE["gate_phrase"] == "at least 4 of the 5 statues"
    assert GATE["gate_phrase"] in GATE["gate"]
    thresholds = {c["metric"]: (c["op"], c["threshold"]) for c in GATE["criteria"]}
    assert thresholds == {"ratio_median": ("<=", 1.015), "ratio_upper": ("<=", 1.015), "whole_ratio_median": ("<", 1.0),
                          "whole_ratio_upper": ("<", 1.0), "extra_skip_pp": (">", 0.0)}
    assert set(thresholds) == set(GM.ROW_KEYS)
    assert GM.UPPER_LIMIT == 1.015 == TIMED["statistics"]["upper_limit"]
    assert "OWNER PICK A" in GATE["gate_status"]
    assert set(GATE["parts_in_plain_words"]) >= set(thresholds)          # every criterion is named in plain words


def test_the_gate_spec_and_the_gate_text_agree():
    spec = GS.GateSpec(quantifier=GATE["quantifier"], at_least=GATE["at_least"], unit=GATE["unit"],
                       criteria=tuple(GS.Criterion(c["metric"], c["op"], c["threshold"]) for c in GATE["criteria"]),
                       quantifier_phrase=GATE["gate_phrase"], min_units=GATE["of"])
    assert GS.spec_consistency_errors(spec.to_dict(), GATE["gate"]) == []
    good = {"unit": "s", "ratio_median": 1.0, "ratio_upper": 1.01, "whole_ratio_median": 0.8, "whole_ratio_upper": 0.9,
            "extra_skip_pp": 1.0}
    bad = dict(good, ratio_upper=1.02)
    rows = [dict(good, unit=f"s{i}") for i in range(4)] + [dict(bad, unit="s4")]
    res = spec.evaluate(rows)
    assert res.verdict == "PASS" and res.passed == 4 == sum(GM.passes_option_a(r) for r in rows)
    rows[0] = dict(bad, unit="s0")
    res = spec.evaluate(rows)
    assert res.verdict == "FAIL" and res.passed == 3 == sum(GM.passes_option_a(r) for r in rows)
    assert spec.evaluate(rows[:4]).verdict == "FAIL"                     # four statues measured: an incomplete gate


def test_the_gate_file_is_json_and_the_old_name_is_gone():
    assert (IDEA / "configs" / "gate.json").is_file()
    assert not (IDEA / "configs" / "gate.yaml").exists()
    old = "configs/gate" + ".yaml"
    for path in _folder_files():
        if path.suffix not in (".py", ".bat", ".md", ".json"):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore").replace("\\", "/")
        for m in re.finditer(re.escape(old), text):
            before = text[max(0, m.start() - 60):m.start()]
            # the gate files of ideas 179, 183 and 190 keep their names; only this idea's own file was renamed
            assert re.search(r"(179|183|190)_\w+/$", before), f"{path.name}: this idea's gate file is configs/gate.json"
    assert 'IDEA / "configs" / "gate.json"' in FLOW


def test_the_timed_config_names_the_planned_meshes_seeds_and_counts():
    assert TIMED["meshes"] == ["armadillo", "happy_buddha", "lucy_2m5", "thai_statue_2m5", "dragon_res1"]
    assert TIMED["seeds"] == [1337, 2024, 7]
    assert TIMED["views"]["match_views"] == 512 and TIMED["views"]["quality_views"] == 512
    assert TIMED["views"]["timed_views"] == 108 == GATE["min_views_full"]
    assert TIMED["tool_args"]["frames"] == 64 and TIMED["tool_args"]["warmup"] == 5 and TIMED["tool_args"]["repeats"] == 20
    assert TIMED["tool_args"]["score_pass"] == "vertex" and TIMED["tool_args"]["zone_deg"] == 2.0
    assert TIMED["renderer_required"] == "RTX 3080" and TIMED["power_plan_required"] == "Turbo"
    assert TIMED["no_training"] is True
    assert set(TIMED["quick"]["meshes"]) <= set(TIMED["meshes"]) and TIMED["quick"]["seeds"] == [1337]
    assert set(TIMED["mesh_files"]) == set(TIMED["meshes"])
    assert TIMED["match"]["holds_median_tol_pts"] == 0.05 and TIMED["match"]["holds_p95_tol_pts"] == 0.25


def test_the_config_seeds_are_the_code_seeds_and_no_two_uses_share_one():
    v = TIMED["views"]
    assert v["seed_base"] == MC.SEED_BASE
    assert v["round_order_seed_base"] == MC.ROUND_ORDER_SEED_BASE and v["bootstrap_seed"] == MC.BOOTSTRAP_SEED
    used = MC.used_view_seeds(len(TIMED["meshes"]), len(v["shells_units"]), len(TIMED["seeds"]))
    assert MC.own_seed_overlaps(used) == []


def test_the_seeds_of_earlier_ideas_do_not_hold_ours():
    import pytest

    bases, offsets = [], []
    for src in TIMED["earlier_seed_sources"]:
        path = REPO / src["file"]
        assert path.is_file(), src["file"]
        if path.suffix == ".json":
            cfg = json.loads(path.read_text(encoding="utf-8"))
        else:
            yaml = pytest.importorskip("yaml")
            cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
        bases += MC.collect_seed_values(cfg)
        if isinstance(cfg, dict) and isinstance(cfg.get("view_seed_offset"), int):
            offsets.append(cfg["view_seed_offset"])
    assert 1337 in bases and 20261830 in bases                           # the model seeds and idea 183's bootstrap seed
    old = MC.earlier_seeds(bases, offsets=offsets or (0,), model_seeds=TIMED["seeds"])
    new = [s for vals in MC.used_view_seeds(5, 3, 3).values() for s in vals]
    assert MC.seed_clashes(new, old) == []
    assert {src["idea"] for src in TIMED["earlier_seed_sources"]} == {179, 183, 190, 204}


def test_pins_are_filled_and_are_real_paths():
    values = {k: v for k, v in PINS.items() if not k.startswith("_")}
    assert values, "the pins file lists inputs"
    assert all(len(v) == 64 and all(c in "0123456789abcdef" for c in v) for v in values.values())
    assert not any("TODO" in k for k in values), "every key is a real path"
    assert len(TIMED["tool_sha256"]) == 64


def test_the_pins_cover_every_file_the_flow_reads():
    keys = [k for k in PINS if not k.startswith("_")]
    assert sum(1 for k in keys if k.endswith("sine.npz")) == 15
    assert sum(1 for k in keys if k.endswith("meta.json") and "02_train" in k) == 15
    assert sum(1 for k in keys if k.endswith("atlas.x179f.bin")) == 15
    assert sum(1 for k in keys if "mask_wide_k" in k) == 15
    assert sum(1 for k in keys if "09_equal" in k) == 15
    assert sum(1 for k in keys if "/03_tool/views/" in k) == 10
    assert sum(1 for k in keys if "/04_labels/" in k) == 20
    assert TIMED["summary_204"] in keys
    assert all(k.startswith((TIMED["parent_183"] + "/", TIMED["parent_204"] + "/")) for k in keys)
    assert len(keys) == len(set(keys)) == 106


def test_the_pinned_paths_and_the_meshes_exist_where_the_records_are_present():
    import pytest

    if not (REPO / TIMED["parent_183"]).is_dir() or not (REPO / TIMED["parent_204"]).is_dir():
        pytest.skip("the records of winner 183 and idea 204 are not on this machine (they are outside version control)")
    missing = [k for k in PINS if not k.startswith("_") and not (REPO / k).is_file()]
    assert missing == []
    if (REPO / "external" / "3d").is_dir():
        assert [m for m, f in TIMED["mesh_files"].items() if not (REPO / f).is_file()] == []


def test_idea_204s_table_a_keys_are_in_its_summary_when_the_record_is_present():
    import pytest

    path = REPO / TIMED["summary_204"]
    if not path.is_file():
        pytest.skip("idea 204's summary is not on this machine")
    summary = json.loads(path.read_text(encoding="utf-8"))
    ref = {k: v for k, v in TIMED["reproduction"]["sine_reference"].items() if not k.startswith("_")}
    assert set(ref) == {"tau", "sine_skipped_median", "sine_wrong_px_median", "sine_wrong_px_p95", "atlas_skipped_median",
                        "gain_pp", "gain_held_matched_pp", "views"}
    for mesh in TIMED["meshes"]:
        for seed in TIMED["seeds"]:
            rec = summary["scores"][mesh][str(seed)]
            for keys in ref.values():
                node = rec
                for k in keys:
                    node = node[k]
                assert isinstance(node, (int, float))


def test_the_flow_reads_its_arms_from_the_config():
    assert 'CFG["arms"]' in FLOW and "AC.arm_specs(" in FLOW and 'CFG["aa_pairs"]' in FLOW
    for spec in ('"whole=whole"', "whole_b=whole", "field=field:", "sine=sine:", "sine_nocache=sine_nocache", "=mask:"):
        assert spec not in FLOW, f"an arm is written in the flow: {spec}"


def test_the_flow_has_the_planned_stages_in_order():
    m = re.search(r"^STAGES = \[(.*?)\]", FLOW, flags=re.S | re.M)
    names = re.findall(r"(\w+)_stage\(\)", m.group(1))
    assert names == ["source", "views", "labels", "reproduce", "match", "fresh", "export", "timing", "profile", "shots",
                     "side", "gate"]
    assert set(names) == set(TIMED["stages"])
    assert FLOW.index("def match_stage") < FLOW.index("def fresh_stage") < FLOW.index("def timing_stage")
    assert 'TIMED_STAGES = ["timing", "profile", "side"]' in FLOW
    # the small set: the same stages under their own names, with the training after the labels
    small = SM.stage_names(names, "small")
    assert small == ["source_small", "views_small", "labels_small", "train_small", "reproduce_small", "match_small",
                     "fresh_small", "export_small", "timing_small", "profile_small", "shots_small", "side_small", "gate_small"]
    assert [SM.base_name(n) for n in small if n != "train_small"] == names
    assert not set(small) & set(names)                                   # no stage folder is shared between the sets
    assert "stages=RUN_STAGES" in FLOW and "timed_stages=RUN_TIMED" in FLOW and "SM.stage_names(" in FLOW


def test_quick_runs_end_incomplete_and_only_the_gate_spec_decides():
    tree = ast.parse(FLOW)
    calls = [n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    assert "decide" not in calls, "verdicts go through ctx.decide_gate"
    assert calls.count("decide_gate") == 1 and "GATE_SPEC.evaluate(rows" in FLOW
    gate_fn = FLOW[FLOW.index("def gate_stage"):FLOW.index("# -- the pipeline")]
    quick_part = gate_fn[gate_fn.index("if quick:"):gate_fn.index("res = GATE_SPEC.evaluate")]
    assert quick_part.count("raise Incomplete(") >= 2 and "return" not in quick_part
    assert 'raise Incomplete(_loss_text(proj["losers"])' in quick_part
    loss_fn = FLOW[FLOW.index("def _loss_text"):FLOW.index("def _train_label_files")]
    assert "projects a loss for the sine pass on most statues" in loss_fn and "train a smaller network first" in loss_fn
    assert "projects a loss too" in loss_fn and "further automatic step" in loss_fn   # the small set's ending, said plainly
    assert "_quick_record(ctx)" in FLOW and 'f"quick_projection{SUFFIX}.json"' in FLOW   # one quick record per network set


def test_the_match_stage_opens_the_match_views_only_and_the_fresh_views_are_read_once():
    match_fn = FLOW[FLOW.index("def match_stage"):FLOW.index("# -- fresh")]
    assert '_labels_of(ctx, m, "match")' in match_fn
    assert '"quality"' not in match_fn and '"timed"' not in match_fn
    fresh_fn = FLOW[FLOW.index("def fresh_stage"):FLOW.index("# -- export")]
    assert "file_sha256" in fresh_fn and "_read_once(ctx, shas)" in fresh_fn
    assert fresh_fn.index("_read_once(ctx, shas)") < fresh_fn.index("_labels_of(")


def test_no_random_number_call_outside_a_split_or_train_function():
    for path in sorted(SCRIPTS.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))

        def visit(node, fn):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn = node.name
            if isinstance(node, ast.Call):
                name = ast.unparse(node.func)
                if name.startswith(("np.random.", "numpy.random.", "random.", "torch.rand")):
                    assert fn.startswith(("split", "train")), f"{path.name}:{node.lineno}: {name} in {fn or 'module'}"
            for child in ast.iter_child_nodes(node):
                visit(child, fn)

        visit(tree, "")
        assert "import random" not in path.read_text(encoding="utf-8")


def test_only_the_small_set_trains_and_only_through_idea_204s_function():
    for path in sorted(SCRIPTS.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        # no training code of our own: no optimiser, no backward pass, no copy of idea 204's training
        assert ".backward(" not in text and "optim." not in text and "train_sine(" not in text, path.name
        assert "def forward_torch" not in text and "def train_init_layers" not in text, path.name
    assert "refuse_cpu_training_env()" in FLOW
    assert FLOW.count("._train_mesh(") == 1 and "F204._train_mesh(fake, mesh, dev)" in FLOW
    stage = FLOW[FLOW.index("def train_small_stage"):FLOW.index("def _small_checked")]
    assert "dev = _device()" in stage and "SM.settings_differ(SMALL, F204.CFG)" in stage
    assert "SM.done_ok(record, key, _small_files(m, seeds))" in stage and "CC.flat_at_end(" in stage
    assert "raise Incomplete(" in stage                                  # the convergence guard ends the run
    assert TIMED["network_set"] == "204" and TIMED["no_training"] is True   # off by default
    # train_small is in the stage list of the small set only
    tail = FLOW[FLOW.index("def _for_set"):]
    assert 'if NETWORK_SET == "204":\n        return stages, timed' in tail and "train_small_stage()" in tail


def test_the_small_set_is_a_parameter_and_changes_no_gate():
    assert "NETWORK_SET, ARGV = SM.pick_network_set(sys.argv[1:], CFG.get(\"network_set\", \"204\"))" in FLOW
    assert 'common = {"network_set": NETWORK_SET}' in FLOW and "PIPE.main(ARGV)" in FLOW
    assert FLOW.count("GATE_TEXT: str = GATE[\"gate\"]") == 1 and "gate=GATE_TEXT" in FLOW
    gate_fn = FLOW[FLOW.index("def gate_stage"):FLOW.index("# -- the pipeline")]
    assert "NETWORK_SET" not in gate_fn.replace("_set_words()", "")      # the gate code does not branch on the set
    reproduce = FLOW[FLOW.index("def reproduce_stage"):FLOW.index("# -- match")]
    assert 'if NETWORK_SET == "small":' in reproduce and "have no table A" in reproduce
    summary = FLOW[FLOW.index("def _small_lines"):FLOW.index("def gate_stage")]
    assert "Network set timed" in summary and "skip_compare" in summary and '["quality"]' in summary
    small = TIMED["small_network"]
    assert small["hidden"] == [32, 32] and small["size"] == "2x32" and small["seeds"] == [1337, 2024, 7]
    assert small["max_epochs"] == 400 and small["batch_views"] == 64 and small["chunk_views"] == 32
    assert small["convergence_limit"] == 0.005 and small["patience"] == 20 and small["selection_seed"] == 1337
    assert [c["key"] for c in SM.candidates(small)] == ["2x32_w0_10_lr_0.0003", "2x32_w0_30_lr_0.0003", "2x32_w0_30_lr_0.0001"]
    assert small["hidden"][0] in ES.WIDTHS


def test_the_small_settings_are_idea_204s_when_its_config_is_present():
    import pytest

    path = REPO / "playground" / "204_sine_field_curved_occlusion" / "configs" / "sine.json"
    if not path.is_file():
        pytest.skip("idea 204's config is not on this machine")
    cfg204 = json.loads(path.read_text(encoding="utf-8"))
    assert SM.settings_differ(TIMED["small_network"], cfg204) == []
    assert TIMED["small_network"]["max_epochs"] == cfg204["max_epochs"]
    assert TIMED["small_network"]["convergence_limit"] == cfg204["convergence_limit"]
    for rel in TIMED["small_network"]["code_files"] + [TIMED["small_network"]["flow_204"]]:
        assert (REPO / rel).is_file(), rel


def test_the_small_pins_list_the_training_labels():
    pins = json.loads((IDEA / TIMED["small_network"]["pins"]).read_text(encoding="utf-8"))
    keys = [k for k in pins if not k.startswith("_")]
    assert len(keys) == 15 and all("/04_labels/" in k and "/train_" in k for k in keys)
    assert {k.split("/04_labels/")[1].split("/")[0] for k in keys} == set(TIMED["meshes"])
    assert all(v == "" or (len(v) == 64 and all(c in "0123456789abcdef" for c in v)) for k, v in pins.items()
               if not k.startswith("_"))
    assert not set(keys) & set(PINS)                                     # the main pins file is unchanged by the small set


def test_no_file_in_the_folder_contains_the_banned_word():
    checked = 0
    for path in _folder_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        if path.name == "README.md":
            text = CARD.sub("", text)                                    # the generated card block is not ours to word
        assert BANNED not in text.lower(), str(path)
        checked += 1
    assert checked > 10


def test_the_banned_word_check_skips_only_the_card_block():
    card = "<!-- idea-card:start -->\nwritten by an " + BANNED + "\n<!-- idea-card:end -->"
    assert BANNED not in CARD.sub("", "intro\n" + card + "\nend").lower()
    assert BANNED in CARD.sub("", "intro " + BANNED + "\n" + card).lower()


def test_the_cpp_sine_arm_is_wired():
    assert "Kind::Sine" in CPP and "RunSine(" in CPP and "LoadSine(" in CPP and "SineScoreCpu(" in CPP
    assert "x218_shaders.hpp" in CPP and "kSineShaderSource" in CPP
    assert '"sine_scores"' in CPP and "RunSineScores(" in CPP and "_scores.bin" in CPP and "_drawn.bin" in CPP
    assert "void main" in SHADER and "sin(" in SHADER and "OUT_SCORES" in SHADER
    cmake = (IDEA / "cpp" / "CMakeLists.txt").read_text(encoding="utf-8")
    assert "sine_score.comp" in cmake and "x218_shaders.hpp" in cmake and "nosp_x218_sine_field" in cmake
    # the constants are declared before their first use (the tool is one translation unit, read top to bottom)
    assert CPP.index("constexpr int kSineMaxHidden") < CPP.index("void SineCoefficients")
    assert CPP.index("constexpr SineLayout SineLayoutOf") < CPP.index("void SineScoreCpu")
    assert CPP.index("struct SineProg") < CPP.index("SineProg sine[2], sineOut[2]")


def test_the_shader_the_tool_and_the_export_agree_on_the_layout():
    # one shader build per width; the offsets are the same formulas in the shader, the tool and the export module
    assert "#define HIDDEN 64" in SHADER and "uniform vec4 cv[HIDDEN / 4];" in SHADER and "vec4 h1[HIDDEN / 4];" in SHADER
    for line in ("const uint QUADS = uint(HIDDEN / 4);", "const uint OFF_WX = 0u;", "const uint OFF_W1 = uint(HIDDEN);",
                 "const uint OFF_B1 = OFF_W1 + uint(HIDDEN) * QUADS;", "const uint OFF_W2 = OFF_B1 + QUADS;",
                 "const uint OFF_B2 = OFF_W2 + QUADS;", "uint row = OFF_W1 + 4u * QUADS * q;"):
        assert line in SHADER, line
    for line in ("l.quads = h / 4;", "l.w1 = h;", "l.b1 = l.w1 + h * l.quads;", "l.w2 = l.b1 + l.quads;",
                 "l.b2 = l.w2 + l.quads;", "l.vec4s = l.b2 + 1;"):
        assert line in CPP, line
    big, small = ES.layout(64), ES.layout(32)
    assert big == {"wx": 0, "w1": 64, "b1": 1088, "w2": 1104, "b2": 1120, "vec4s": 1121, "quads": 16}
    assert small == {"wx": 0, "w1": 32, "b1": 288, "w2": 296, "b2": 304, "vec4s": 305, "quads": 8}
    assert "SineLayoutOf(64).b1 == 1088 && SineLayoutOf(64).w2 == 1104 && SineLayoutOf(64).vec4s == 1121" in CPP
    assert "SineLayoutOf(32).b1 == 288 && SineLayoutOf(32).w2 == 296 && SineLayoutOf(32).vec4s == 305" in CPP
    assert "kSineWidths[2] = { 32, 64 }" in CPP and ES.WIDTHS == (32, 64)
    assert '"#define HIDDEN " + std::to_string(kSineWidths[wi])' in CPP
    assert f'"{ES.MAGIC.decode()}"' in CPP and "kHeader = 8 + 5 * 4 + 10 * 4" in CPP and ES.HEADER_BYTES == 68
    assert f"head[0] != {ES.VERSION}u" in CPP and "SineWidthIndex(head[1]) < 0" in CPP
    assert ES.HIDDEN == 64 and ES.INPUTS == 7 and "kSineMaxHidden = 64" in CPP and "kSineInputs = 7" in CPP
    assert abs(ES.RHO_CENTRE - 1.791759469228055) < 1e-15 and "kSineRhoCentre = 1.791759469228055" in CPP
    # idea 204's forward pass in the shader: w0 multiplies the whole pre-activation of both hidden layers, the output is
    # linear, and f = a * eta + b0 - o is compared with tau
    assert SHADER.count("sin(w0 * z)") == 2
    assert "float f = om4.w * dot(om4.xyz, x) + pb - o;" in SHADER and "bool keep = f >= tau;" in SHADER
    assert "feat[4] = { t.omega[0], t.omega[1], t.omega[2], t.rho - kSineRhoCentre }" in CPP


def test_the_parity_check_stops_the_run_and_its_tolerance_is_in_the_config():
    assert TIMED["parity"]["max_abs_score"] == 0.001 and TIMED["parity"]["max_differing_cells_share"] == 0.001
    assert "kScoreTolerance = 1.0e-3f" in CPP                            # the tool's own tolerance is the same number
    export_fn = FLOW[FLOW.index("def export_stage"):FLOW.index("# -- timing")]
    assert '_run_tool("sine_scores"' in export_fn and "ES.parity_ok(par, tol, share)" in export_fn
    assert "setup fault" in export_fn and "raise fc.StepFailed" in export_fn
    assert FLOW.index("def export_stage") < FLOW.index("def timing_stage")


def test_every_tool_command_has_a_timeout_and_a_stall_watch():
    modes = set(re.findall(r'_run_tool\("(\w+)"', FLOW))
    assert modes == {"info", "labels", "sine_scores", "time", "profile", "shots"} == set(TIMED["command_timeouts_minutes"])
    assert "fc.run(" not in FLOW and TIMED["stall_seconds"] == 900
    assert "PG.require_turbo(" in FLOW and FLOW.count("_require_turbo(ctx)") >= 3


def test_the_flow_refuses_to_run_with_empty_pins():
    assert "pin(s) empty" in FLOW
    assert "the tool's sha256 pin is empty" in FLOW
    assert "read but not pinned" in FLOW
