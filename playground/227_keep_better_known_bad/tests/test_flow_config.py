"""Idea 227 - the flow's declarations: the gate over the 4 gated draws, the stages, the draws and their files, the arm specs, the
settings equal to idea 226's, the limits out of the resume key, the folder's wording. The flow is loaded under the name run_flow_227
(a plain `import run_flow` clashes between ideas under pytest)."""
import ast
import importlib.util
import json
import re
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
CFG = json.loads((IDEA / "configs" / "known_bad.json").read_text(encoding="utf-8"))
CFG226 = json.loads((REPO / "playground/226_drift_picker_keep_better/configs/keep_better.json").read_text(encoding="utf-8"))
STAGES = ("source", "replay", "consistency", "score", "summary")
BANNED = re.compile(r"\b" + "a" + "gent", re.IGNORECASE)
sys.path.insert(0, str(IDEA / "scripts"))
import known_bad_core as CORE  # noqa: E402

spec = importlib.util.spec_from_file_location("run_flow_227", IDEA / "scripts" / "run_flow.py")
mod = importlib.util.module_from_spec(spec)
sys.modules["run_flow_227"] = mod
spec.loader.exec_module(mod)

GOOD = {"median": -2.0, "max_mesh": 0.5}


def _verdict(keep_stats_by_draw):
    rows = CORE.gate_rows(keep_stats_by_draw, CORE.gated_draw_names(CFG), 1.0, 3.0)
    return mod.GATE_SPEC.evaluate(rows, expected=4)


def _all(**override):
    return {d: (dict(GOOD, **override.get(d, {}))) for d in CFG["draws"]}


def test_the_flow_loads_with_the_stages_and_the_gate_over_the_four_draws():
    assert [s.name for s in mod.STAGES] == list(STAGES)
    assert mod.GATE_SPEC.unit == "draw" and mod.GATE_SPEC.quantifier == "every" and mod.GATE_SPEC.min_units == 4
    assert mod.GATE_SPEC.quantifier_phrase == "on every draw of the 4 draws" and mod.GATE_SPEC.quantifier_phrase in CFG["gate_text"]
    assert CFG["gate_quantifier_phrase"] == mod.GATE_SPEC.quantifier_phrase
    assert "one of" not in CFG["gate_text"].lower() and "one of" not in mod.GATE_SPEC.quantifier_phrase
    assert [c.metric for c in mod.GATE_SPEC.criteria] == ["tree_median_within", "tree_mesh_within"]
    assert mod.PIPE.timed_declared == []                      # nothing is timed on the hardware here
    assert mod.F226.TOOL.name == "nosp_x226_drift_picker.exe" and mod.F226.TOOL.parent.parent.name == "x226"


def test_which_draws_are_gated():
    gated = [n for n, d in CFG["draws"].items() if d["gated"]]
    assert gated == ["217", "221", "225A", "225C"] == mod.GATED
    assert [n for n, d in CFG["draws"].items() if not d["gated"]] == ["224", "225B"]
    assert list(CFG["draws"]) == ["217", "221", "224", "225A", "225B", "225C"]


def test_gate_4_of_4_passes_and_3_of_4_fails():
    r = _verdict(_all())
    assert r.verdict == "PASS" and r.passed == 4 and r.total == 4
    r = _verdict(_all(**{"225C": {"max_mesh": 10.3}}))
    assert r.verdict == "FAIL" and r.passed == 3 and r.failing_units == ("draw 225C",)


def test_each_leg_failing_in_one_gated_draw_fails_the_gate_and_reported_draws_never_decide():
    for bad in ("217", "221", "225A", "225C"):
        assert _verdict(_all(**{bad: {"median": 1.01}})).verdict == "FAIL", bad          # the median leg
        assert _verdict(_all(**{bad: {"max_mesh": 3.01}})).verdict == "FAIL", bad        # the worst-mesh leg
        assert _verdict(_all(**{bad: {"median": 1.0, "max_mesh": 3.0}})).verdict == "PASS", bad
    assert _verdict(_all(**{"224": {"median": 9.0, "max_mesh": 30.0}, "225B": {"median": 9.0, "max_mesh": 30.0}})).verdict == "PASS"
    assert _verdict({d: v for d, v in _all().items() if d != "225A"}).verdict == "FAIL"   # a missing gated draw never passes


def test_the_worst_seed_model_is_taken_per_statistic_before_the_gate():
    per_arm = {"keep_s1337": {"a": 0.9, "b": 0.9, "c": 0.9}, "keep_s2024": {"a": -5.0, "b": -5.0, "c": 3.5},
               "keep_s7": {"a": 1.2, "b": 1.2, "c": 1.2}}        # s7 has the largest median (1.2), s2024 the worst mesh (3.5)
    s = CORE.family_stats(per_arm)
    assert s["median_seed"] == "7" and s["max_mesh_seed"] == "2024"
    legs = CORE.draw_legs(s, 1.0, 3.0)
    assert legs == {"tree_median_within": 0, "tree_mesh_within": 0}       # each leg fails on its own seed model


def test_arms_and_spec_strings():
    specs = mod._specs()
    assert list(specs) == CORE.arm_names(mod.SEEDS) and len(specs) == 10
    assert CORE.spec_problems(specs, mod.NET) == []
    assert specs["growth"] == "growth:2.5"
    assert sorted(n for n, s in specs.items() if s.endswith(":keep")) == ["keep_s1337", "keep_s2024", "keep_s7"]
    assert all(s.endswith(":net=0.1,32,3") and ":keep" not in s for n, s in specs.items() if n.startswith("net_s"))
    assert all(not s.endswith(":keep") and ":net=" not in s for n, s in specs.items() if n.startswith("nonet_s"))
    full226 = mod.F226._arm_specs()
    assert all(specs[n] == full226[n] for n in specs)                     # the very strings idea 226 timed
    for s in mod.SEEDS:
        assert specs[f"keep_s{s}"] == specs[f"nonet_s{s}"] + ":keep" and specs[f"net_s{s}"] == specs[f"nonet_s{s}"] + ":net=0.1,32,3"
        assert specs[f"nonet_s{s}"].startswith("mlp:") and specs[f"nonet_s{s}"].endswith(":0.405465108")
        rel = Path(CORE.spec_model_file(specs[f"nonet_s{s}"])).resolve().relative_to(REPO.resolve()).as_posix()
        assert rel in CFG["pins"] and rel in CFG226["pins"] and CFG["pins"][rel] == CFG226["pins"][rel] != ""


def test_settings_equal_idea_226s():
    s = CFG["settings"]
    for k in ("tool", "tool_sha256", "tau", "tau_drift", "safety_area_ratio", "max_root_depth", "frames", "tree_tolerance_median_pct",
              "tree_tolerance_mesh_pct", "pick_path_max_pct", "fixed"):
        assert s[k] == CFG226[k], k
    assert s["order_seed"] == CFG226["timing"]["order_seed"]
    assert (s["tau"], s["safety_area_ratio"], s["frames"], s["fixed"]["tau"]) == (2.5, 6.0, 400, 0.4054651081081644)
    assert CORE.mirror_problems(s, CFG226, ("tool", "tau", "frames", "fixed")) == []
    assert CORE.mirror_problems(dict(s, tau=2.4), CFG226, ("tau",))
    assert mod.NET == (0.1, 32, 3) == tuple(mod.F226.NET)
    assert mod.F226.TAU == 2.5 and mod.F226.F221.SAFETY == 6.0 and mod.F226.MAX_DEPTH == 4
    assert mod.SEEDS == ["1337", "2024", "7"]
    assert (mod.TOL_MED, mod.TOL_MESH) == (1.0, 3.0)
    for k, v in CFG226["pins"].items():                                    # a pin both configs hold is the same value
        if k in CFG["pins"] and CFG226["pins"][k] and CFG["pins"][k]:
            assert CFG["pins"][k] == v, k


def test_the_replay_is_untimed():
    args = mod.F224._replay_args()
    assert "--replay-only" in args and "--no-update-csv" in args
    assert args[args.index("--warmup") + 1] == "0" and args[args.index("--repeats") + 1] == "1"
    assert "--profile" not in args and "--allow-battery" not in args
    src = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "_replay_args()" in src and "perf_counter" not in src and "power_guard" not in src


def test_draws_meshes_and_path_ids():
    total = 0
    ranges = []
    for n, d in CFG["draws"].items():
        assert len(d["meshes"]) == 12 == len(set(d["meshes"])) and sorted(d["mesh_pins"]) == sorted(d["meshes"]), n
        assert d["path_ids"][1] - d["path_ids"][0] + 1 == 16
        assert d["tree_template"] == "02_meshes/tree/{m}/tree.bin"
        assert d["layout"] in ("held", "draws") and (d["layout"] == "held") == ("draw_key" not in d)
        ranges.append((n, *d["path_ids"]))
        total += len(d["meshes"])
    assert total == 72
    assert [r[1:] for r in ranges] == [(124, 139), (146, 161), (162, 177), (180, 195), (196, 211), (212, 227)]
    for (a, a0, a1), (b, b0, b1) in zip(ranges, ranges[1:]):
        assert a1 < b0, (a, b)
    plan = CORE.plan_draws(CFG, True)
    assert [p["name"] for p in plan] == list(CFG["draws"]) and all(len(p["ids"]) == 16 for p in plan)
    q = CORE.plan_draws(CFG, False)
    assert [p["name"] for p in q] == ["225C"] and q[0]["meshes"] == CFG["draws"]["225C"]["meshes"][:2]
    pins = CORE.pin_map(CFG, plan)
    assert sum(1 for k in pins if k.endswith("/tree.bin")) == 72
    assert pins[CFG["settings"]["tool"]] == CFG226["tool_sha256"]
    assert CORE.record_pin_problems(CFG) == []
    assert mod.CORE.GATED_FAMILY == "keep"


def test_every_empty_pin_is_listed_for_the_main_session():
    empty = sorted(k for k, v in CORE.pin_map(CFG, CORE.plan_draws(CFG, True)).items() if not v)
    assert len(empty) == 0        # all 81 pins were filled by the main session
    for k in empty:
        assert k.endswith("/tree.bin") or "226_drift_picker_keep_better" in k or k.endswith(("state.json", "scores.json")), k


def test_stage_limits_stay_out_of_the_resume_key():
    flow = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert '"stage_limits"' in flow and 'startswith("_")' in flow and '"command_limit_s"' in flow
    assert "stage_limits" not in mod._FP_CFG and "command_limit_s" not in mod._FP_CFG and not any(k.startswith("_") for k in mod._FP_CFG)
    assert list(CFG["stage_limits"]) == list(STAGES)
    for name, v in CFG["stage_limits"].items():
        assert v["timeout_s"] == 2 * 60 * v["estimate_min"], name
    assert CFG["stage_limits"]["replay"]["estimate_min"] == 12 and CFG["command_limit_s"] == 120


def test_quick_mode_is_the_first_two_meshes_of_draw_c():
    assert CFG["quick"] == {"draw": "225C", "meshes": 2, "note": CFG["quick"]["note"]}
    assert mod.PARAMS.resolve(True)["meshes"] == 2 and mod.PARAMS.resolve(False)["frames"] == 400 and mod.PARAMS.resolve(False)["paths"] == 16


def test_the_summary_wording_and_gate_text():
    src = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "a pass graduates idea 226, confirmed by idea 227" in src and "a fail leaves idea 226 a recorded pass that is not a winner" in src
    assert "Nothing is timed here" in src or "Nothing is trained, picked or timed here" in src
    assert "5.4 to 6.5 %" in src
    for needle in ("idea 217's held draw", "idea 221's held draw", "idea 225's draw A", "idea 225's draw C", "0.01 points", "never FAIL"):
        assert needle in CFG["gate_text"], needle


def test_no_forbidden_word_and_no_random_outside_split_or_train_functions():
    for p in IDEA.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".md", ".json", ".bat", ".cpp", ".txt"):
            assert not BANNED.search(p.read_text(encoding="utf-8", errors="ignore")), p
    for p in (IDEA / "scripts").glob("*.py"):
        text = p.read_text(encoding="utf-8")
        for fn in ast.walk(ast.parse(text)):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and not fn.name.startswith(("split", "train")):
                src = (ast.get_source_segment(text, fn) or "").replace("np.random", "")
                assert "np.random" not in (ast.get_source_segment(text, fn) or "") and "random." not in src, (p.name, fn.name)
