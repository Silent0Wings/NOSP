"""
Idea 226 - the drift picker that keeps the old subtree when a rebuild comes out worse. Plan:
.ignore/implementation/plan_226_drift_picker_keep_better.md (owner pick, decision 373).

On a rebuild frame the tool reads the subtree's SAH sum, copies the subtree aside, rebuilds it, reads the SAH sum again and, when
it is higher, puts the old subtree back (the arm suffix `:keep`). The rule has no parameter: nothing is trained, nothing is picked,
there is no count stage. Idea 217's models and threshold (mlp_ratio_h8_k0 at 0.4055, three seed models) are fixed and pinned.
Three NEW draws of 12 fresh held meshes each are timed one after another as idea 225 timed its draws. The gate: on EVERY draw the
four legs of gate C hold for the picker with keep-better, worst of the three seed models within the draw. The same picker without
the rule and with idea 224's retry net get the same four legs per draw, reported only.

Stages: source, meshes, motion, inference, timing, score, summary.
Idea 225's flow (and through it ideas 224, 221, 217, 205) is loaded by path (importlib, a private module name) and its helpers are
called; nothing of those ideas' files is edited. Idea 225's per-draw scoring is ADAPTED here (three families, the keep part and
the keep counters), not called: its function is tied to two families and to idea 224's list of parts.

    python -B scripts/run_flow.py --quick          wiring only (INCOMPLETE by design)
    python -B scripts/run_flow.py                  full run
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
import time
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, Callable, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_scripts = Path(__file__).resolve().parent
_playground = IDEA.parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # type: ignore # noqa: E402
import keep_core as CORE  # noqa: E402  (this idea's pure rules; loads idea 225's confirm_core by path)
import power_guard  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "keep_better.json").read_text(encoding="utf-8"))
REPO = fc.REPO


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (read only, by path). A plain import of a flow clashes between ideas."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


F225 = _load("idea225_flow_for_226", "playground/225_drift_picker_confirm/scripts/run_flow.py")  # helpers, read by path
F224 = F225.F224
F221 = F224.F221
assert Path(CORE.GC224.__file__).resolve() == (REPO / "playground/224_drift_picker_guarded/scripts/guard_core.py").resolve(), \
    "idea 225's core loaded another idea's guard_core"
F184, F205, G205, LM, Q118, PC217 = F224.F184, F224.F205, F224.G205, F224.LM, F224.Q118, F224.PC217
GC = F224.GC
TOOL = REPO / CFG["tool"]
TAU = float(CFG["tau"])
MAX_DEPTH = int(CFG["max_root_depth"])
SEEDS = list(F224.SEEDS)
GATE = CFG["gate_text"]
FIXED = CFG["fixed"]
NET = (float(FIXED["margin"]), int(FIXED["gap"]), int(FIXED["retries"]))
TOL_MED = float(CFG["tree_tolerance_median_pct"])
TOL_MESH = float(CFG["tree_tolerance_mesh_pct"])
GATE_SPEC = GateSpec(
    quantifier="every", unit="draw",
    criteria=tuple(Criterion(metric=k, op="==", threshold=1) for k in CFG["gate_criteria"]),
    quantifier_phrase=CFG["gate_quantifier_phrase"], min_units=len(CFG["draws"]),
    baseline="the growth rule at tau 2.5 (the engine rule for the below-engine leg and the A/A control)",
    notes="four legs of gate C (decision 358) on each draw, from guard_core.gate_legs (idea 224's, idea 221's code); one row per draw",
)
DECLARED = ("Gate C with four legs (decision 358), unchanged from ideas 221, 224 and 225, on every one of three new draws of 12 fresh "
            "held meshes; the gated arm is idea 217's picker (mlp_ratio_h8_k0 at 0.4055) with keep-better, a rule with no parameter; "
            "nothing is trained or picked here.")
DEADLINE = F224.DEADLINE           # the same dict: the tool wrapper reads the deadline this flow sets per stage
PHASES = tuple(F224.PHASES) + ("keep",)
PHASE_LABELS = dict(F224.PHASE_LABELS, keep="keep-better (cost reads, copy aside, copy back)")
NET_COLS, KEEP_COLS = CORE.NET_COLS, CORE.KEEP_COLS
_f, _rel, _json = F224._f, F224._rel, F224._json

EARLIER_RANGES = {k: [(int(a), int(b)) for a, b in v] for k, v in CFG["earlier_path_ranges"].items()}
# idea 224's values this config must repeat (the tool and its hash are this idea's own)
MIRRORED = ("r_star", "tau", "tau_drift", "safety_area_ratio", "max_root_depth", "frames", "aa_ratio_max",
            "aa_half_width_max", "tree_tolerance_median_pct", "tree_tolerance_mesh_pct", "motion_seed", "motion", "timing",
            "calibration_meshes", "disk_margin", "idea217_config", "idea217_count", "idea217_inference", "idea217_validation_motion")


# -- helpers -----------------------------------------------------------------------------------------------------------

def _full(ctx: Context) -> bool:
    return ctx.mode != "quick"


def _use_tool() -> None:
    """Idea 221's _tool() (reached through idea 224's helpers) calls its module-level TOOL; point it at this idea's tool before
    every call that runs the tool (set at call time, so loading this flow never changes the other ideas' modules)."""
    F221.TOOL = TOOL


def _tool(*args: Any, **kwargs: Any) -> Path:
    _use_tool()
    return F224._tool(*args, **kwargs)


def _draws(ctx: Context) -> List[Dict[str, Any]]:
    return CORE.draw_plan(CFG, _full(ctx), int(ctx.p["paths"]))


def _ids_of(ctx: Context, name: str) -> List[int]:
    return list(next(d for d in _draws(ctx) if d["name"] == name)["ids"])


def _tree(ctx: Context, name: str, m: str) -> Path:
    return ctx.root / ctx.out["draws"][name]["held_info"][m]["tree"]


def _motion(ctx: Context, name: str, m: str) -> Path:
    return ctx.root / ctx.out["motions"][name][m]["file"]


def _arm_specs() -> Dict[str, str]:
    """name -> spec of the arms of one draw, in the tool's order, without the `perfect` arm (its roots file is per mesh).
    keep_s*: the model with :keep (gated); nonet_s*: the model with no suffix; net_s*: the model with idea 224's net;
    growth_keep: the growth rule with :keep."""
    base = {s: F224._mlp_spec(s) for s in SEEDS}
    out: Dict[str, str] = {"baseline": "baseline", "baseline_twin": "baseline", "growth": f"growth:{TAU:g}"}
    out.update({f"keep_s{s}": f"{v}{CORE.KEEP_SUFFIX}" for s, v in base.items()})
    out.update({f"nonet_s{s}": v for s, v in base.items()})
    out.update({f"net_s{s}": GC.with_net(v, *NET) for s, v in base.items()})
    out["growth_keep"] = f"growth:{TAU:g}{CORE.KEEP_SUFFIX}"
    return out


def _path_totals(prefix: Path) -> Dict[str, Dict[int, Dict[str, float]]]:
    """Per arm and per path of one tool call: rebuilt roots and nodes, SAH sum, frames with a rebuild, the net counters and the
    keep counters (the columns at the end of PREFIX_totals.csv)."""
    _, rows = F184.read_tool_csv(Path(f"{prefix}_totals.csv"))
    out: Dict[str, Dict[int, Dict[str, float]]] = {}
    for r in rows:
        d = {"roots": float(r["rebuilt_roots"]), "nodes": float(r["rebuilt_nodes"]), "sah": float(r["sah_total"]),
             "frames_rebuilt": float(r["frames_rebuilt"])}
        for c in (*NET_COLS, *KEEP_COLS):
            if c not in r:
                raise fc.StepFailed(f"{prefix.name}_totals.csv has no {c} column: the tool is not the x226 tool")
            d[c] = float(r[c])
        out.setdefault(r["arm"], {})[int(r["path"])] = d
    return out


def _sum(by_path: Dict[int, Dict[str, float]], key: str) -> float:
    return float(sum(v[key] for v in by_path.values()))


# -- stages ------------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    """Pins (all filled, all matching), the tool, the Turbo check (full run), idea 224's count record names the retry net, seeds and
    path ids (none used by ideas 217, 221, 224 or 225, none shared between draws), the arm spec rules, the stage limits."""
    if not TOOL.is_file():
        raise Incomplete(f"INCOMPLETE: the tool {CFG['tool']} is not built")
    pins = dict(CFG["pins"])
    pins[CFG["tool"]] = CFG["tool_sha256"]
    for v in CFG["calibration_meshes"].values():
        pins[v["tree"]] = v["tree_sha256"]
        pins[v["groups"]] = v["groups_sha256"]
    F224._check_pins(pins)  # empty pins stop the run INCOMPLETE, quick included (as ideas 217, 221, 224 and 225 do)
    problems = CORE.mirror_problems(CFG, F224.CFG, MIRRORED) + CORE.pin_problems(CFG["pins"], F224.CFG["pins"]) \
        + CORE.pin_problems(CFG["pins"], F225.CFG["pins"])
    if CFG["mesh_sources"]["prepare_tool_sha256"] != F224.CFG["mesh_sources"]["prepare_tool_sha256"] \
            or CFG["mesh_sources"]["prepare_tool_sha256"] != F224.F205.CFG["prepare_tool_sha256"]:
        problems.append("the prepare tool's pin differs from idea 224's or winner 205's")
    if problems:
        raise fc.StepFailed("config differs from idea 224's or 225's: " + "; ".join(problems))
    turbo = None
    if _full(ctx):
        turbo = F224._reading(F224._power_check(ctx))   # BLOCKED unless the power plan reads Turbo (timed run follows)
    count_path = REPO / CFG["idea224_count"]
    if not count_path.is_file():
        raise fc.StepFailed(f"ERROR: idea 224's full-run count record {CFG['idea224_count']} is missing; the retry net is not on record")
    record = json.loads(count_path.read_text(encoding="utf-8"))
    bad = CORE.fixed_setting_problems(record, FIXED, F224.CFG["gated_picker"])
    if bad:
        raise fc.StepFailed("ERROR: idea 224's count record does not name the fixed setting: " + "; ".join(bad))
    rec17 = _json(CFG["idea217_count"])
    if float(rec17["r_star"]) != float(CFG["r_star"]) or float(rec17["tau_drift"]) != TAU:
        raise fc.StepFailed("r_star or tau_drift of idea 217's record differs from this config")
    missing = [m for m in CFG["calibration_meshes"] if not (REPO / CFG["idea217_validation_motion"].format(mesh=m)).is_file()]
    if missing:
        raise fc.StepFailed(f"idea 217's validation motion files are missing for: {missing}")
    mine: Dict[str, List[int]] = {f"draw {n}": list(d["fresh_seeds"]) + list(d["spare_seeds"]) for n, d in CFG["draws"].items()}
    mine["quick"] = [int(CFG["quick"]["draw"]["mesh_seed"])]
    earlier = {rel: F224._all_ints_over(REPO / rel) for rel in CFG["earlier_configs"]}
    earlier["retired seed"] = [int(s) for s in F224.CFG["mesh_sources"]["retired_mesh_seeds"]]
    problems = CORE.seed_problems(mine, earlier)
    problems += CORE.stage_limit_problems(CFG["stage_limits"])
    problems += CORE.path_problems({n: d["path_ids"] for n, d in CFG["draws"].items()}, CFG["quick"]["draw"]["path_ids"], EARLIER_RANGES)
    if problems:
        raise fc.StepFailed("seed, path id or limit problems: " + "; ".join(problems))
    specs = _arm_specs()
    problems = CORE.spec_problems(specs)
    for name, spec in specs.items():
        if name.startswith("net_s") and GC.parse_net_suffix(spec) != NET:
            problems.append(f"{name}: the net suffix is not the fixed net")
    if problems:
        raise fc.StepFailed("arm spec problems: " + "; ".join(problems))
    out = {"pins_checked": len(pins), "seeds_checked": mine, "net": {"margin": NET[0], "gap": NET[1], "retries": NET[2]},
           "idea224_count_read": {"picked": record["picked"], "go": record["go"], "file": CFG["idea224_count"]},
           "turbo_checked": turbo, "arms": CORE.arm_names(SEEDS)}
    path = ctx.stage_dir / "source.json"
    path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    return out


def body_meshes(ctx: Context) -> Dict[str, Any]:
    """The draws, one after another, through idea 205's own draw, fresh-mesh check and preparation (as idea 225's meshes stage).
    Banned as members: ideas 184, 194 and 205's meshes, the held meshes of ideas 217, 221 and 224, ALL THREE draws of idea 225,
    and every mesh already kept in an earlier draw of this idea (such a mesh is dropped and the next spare seed is used; spares
    used up is an ERROR)."""
    want = int(ctx.p["meshes"])
    st205 = _json("playground/_output/205_growth_rule_five_percent/full/state.json")["stages"]
    src_out, mesh_out = st205["source"]["outputs"], st205["meshes"]["outputs"]
    banned: List[List[str]] = [list(v) for v in src_out["members184"].values()] + [list(v) for v in src_out["members194"]]
    banned += [list(mesh_out["merged"][m]["members"]) for m in list(mesh_out["calibration_kept"]) + list(mesh_out["kept"])]
    for label, rel in (("217", "playground/_output/217_drift_node_picker/full/state.json"),
                       ("221", "playground/_output/221_drift_picker_cautious/full/state.json"),
                       ("224", CFG["idea224_state"])):
        try:
            held_old = json.loads((REPO / rel).read_text(encoding="utf-8"))["stages"]["meshes"]["outputs"]["held_info"]
            banned += [list(v["members"]) for v in held_old.values()]
        except (OSError, KeyError, TypeError, ValueError) as exc:
            raise Incomplete(f"INCOMPLETE: idea {label}'s full record of its held meshes is missing or unreadable ({rel}): {exc}")
    try:  # idea 225 holds its meshes per draw
        draws225 = json.loads((REPO / CFG["idea225_state"]).read_text(encoding="utf-8"))["stages"]["meshes"]["outputs"]["draws"]
        for dd in draws225.values():
            banned += [list(v["members"]) for v in dd["held_info"].values()]
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise Incomplete(f"INCOMPLETE: idea 225's full record of its held meshes is missing or unreadable ({CFG['idea225_state']}): {exc}")
    proxy = SimpleNamespace(stage_dir=ctx.stage_dir, root=ctx.root, mode=ctx.mode, out={})
    src = F205.F95.members_of_idea89()
    draws_out: Dict[str, Any] = {}
    batch = 0
    for dr in _draws(ctx):
        held: List[str] = []
        info: Dict[str, Any] = {}
        rounds = [(dr["prefix"], dr["fresh"]), (dr["prefix"] + "S", dr["spare"])] if _full(ctx) else [(dr["prefix"], dr["fresh"])]
        for prefix, seeds in rounds:
            if len(held) >= want or not seeds:
                continue
            kept, _drop, made, members = F205._draw_meshes(proxy, src, seeds, prefix, banned)
            fresh = []
            for name in kept:
                if G205.fresh_mesh_problems(made[name]["triangles"], members[name], banned):
                    continue
                fresh.append(name)
                banned.append(list(members[name]))
            while fresh and len(held) < want:
                take, fresh = fresh[: want - len(held)], fresh[want - len(held):]
                batch += 1
                prep_dir = ctx.stage_dir / "prepare" / f"{dr['name']}_batch{batch}"
                prep_dir.mkdir(parents=True, exist_ok=True)
                prep = F205.body_prepare(SimpleNamespace(stage_dir=prep_dir, root=ctx.root, mode=ctx.mode,
                                                         out={"calibration_kept": [], "kept": take, "merged": made}))
                for m in take:
                    F224._check_deadline("the tree build")
                    groups = ctx.root / prep["prepared"][m]["dir"] / "groups.csv"
                    _, centre, area, triangles = F184.read_group_table(groups)
                    boxes = Q118.group_boxes_from_table(centre, area)
                    tree = Q118.build_tree(centre, triangles)
                    if not PC217.top_all_inner(tree.left, tree.right, MAX_DEPTH):
                        continue
                    bmin, bmax = Q118.refit_boxes(tree, boxes[:, :3], boxes[:, 3:])
                    tree_bin = F184.write_tool_tree(ctx.stage_dir / "tree" / m / "tree.bin", tree, bmin, bmax, triangles)
                    info[m] = {"tree": _rel(ctx, tree_bin), "groups": _rel(ctx, groups), "triangles": int(made[m]["triangles"]),
                               "members": list(made[m]["members"])}
                    held.append(m)
        if len(held) < want:
            msg = f"draw {dr['name']}: {len(held)} fresh held meshes kept, {want} are needed (the spare seeds are used up)"
            raise fc.StepFailed("ERROR: " + msg) if _full(ctx) else Incomplete("INCOMPLETE: " + msg)
        draws_out[dr["name"]] = {"held": held, "held_info": info, "seeds": dr["fresh"] + dr["spare"], "path_ids": [dr["ids"][0], dr["ids"][-1]]}
        print(f"  draw {dr['name']}: {len(held)} meshes")
    names = [m for d in draws_out.values() for m in d["held"]]
    if len(set(names)) != len(names):
        raise fc.StepFailed("a mesh name appears in two draws")
    return {"draws": draws_out}


def body_motion(ctx: Context) -> Dict[str, Any]:
    """Idea 214's drift motion for the fresh meshes of every draw, each draw with its own held path ids."""
    frames = int(ctx.p["frames"])
    base = int(CFG["motion_seed"])
    boxes: Dict[str, np.ndarray] = {}
    need = 0.0
    for dr in _draws(ctx):
        for m in ctx.out["draws"][dr["name"]]["held"]:
            _, centre, area, _ = F184.read_group_table(ctx.root / ctx.out["draws"][dr["name"]]["held_info"][m]["groups"])
            boxes[m] = Q118.group_boxes_from_table(centre, area)
            need += 12 + 4.0 * LM.BOX_FLOATS * boxes[m].shape[0] * frames * len(dr["ids"])
    free = shutil.disk_usage(ctx.root).free
    if free < float(CFG["disk_margin"]) * need:
        raise Incomplete(f"BLOCKED: the motion files need {need / 1e9:.1f} GB, {free / 1e9:.1f} GB is free")
    motions: Dict[str, Any] = {}
    for dr in _draws(ctx):
        ids = dr["ids"]
        motions[dr["name"]] = {}
        for m in ctx.out["draws"][dr["name"]]["held"]:
            F224._check_deadline("the motion files")
            path = ctx.stage_dir / dr["name"] / m / "held.bin"
            info = LM.write_motion(path, boxes[m], "drift", len(ids), frames, base + ids[0], CFG["motion"]["drift"])
            if info["bytes"] != info["expected_bytes"]:
                raise fc.StepFailed(f"{m}: {info['bytes']} bytes written, {info['expected_bytes']} expected")
            motions[dr["name"]][m] = {"file": _rel(ctx, path), "paths": len(ids), "first_id": ids[0], "frames": frames}
        print(f"  draw {dr['name']}: path ids {ids[0]} to {ids[-1]}, {frames} frames")
    return {"motions": motions, "motion_bytes": need}


def body_inference(ctx: Context) -> Dict[str, Any]:
    """CPU cost per call (inputs; model p50, p95, p99) of the three models, with idea 224's bench run through this idea's tool. The
    keep-better rule has no model; its time is the `keep` part of the profile pass. GPU numbers are quoted from idea 217's record."""
    _use_tool()
    before = F224._power_check(ctx)
    flat = {k: v for k, v in _arm_specs().items() if k.startswith("nonet_s")}
    cpu = F224._bench(ctx, ctx.stage_dir / "bench", flat, 3 * int(F224.CFG["cost"]["bench_reps"]))
    quoted = _json(CFG["idea217_inference"])
    gpu = {fam: quoted["gpu"][fam] for fam in ("rf", "gbt", "mlp") if fam in quoted["gpu"]}
    after = power_guard.check(ctx.mode)
    out = {"cpu": cpu, "gpu_quoted": gpu, "gpu_source": CFG["idea217_inference"], "power_changed": not F224._same_power(before, after)}
    path = ctx.stage_dir / "inference.json"
    path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    for name, c in cpu.items():
        print(f"  {name}: CPU inputs {c['inputs']:.2f} us + model p50 {c['p50']:.2f} us (p95 {c['p95']:.2f}, p99 {c['p99']:.2f})")
    if out["power_changed"]:
        raise Incomplete("INCOMPLETE: the power plan changed during the inference bench")
    return {"inference": _rel(ctx, path)}


def body_timing(ctx: Context) -> Dict[str, Any]:
    """The timed run, the only stage that reads the held paths: per draw, per mesh, baseline, its twin, the growth rule, the picker
    with keep-better (one per seed model), the same models without it and with idea 224's net, the growth rule with keep-better
    and `perfect`, all in the same rounds, with the inputs, the inference and the keep-better work inside the timed block. Same
    repeats, warm-up, order seed and block rule as idea 225. One draw after another; the power plan is read before the first
    and after the last. INCOMPLETE when a gated keep arm judged no rebuild on a mesh, or an arm without :keep shows a keep count."""
    _use_tool()
    before = F224._power_check(ctx)
    t = CFG["timing"]
    frames, repeats = int(ctx.p["frames"]), int(ctx.p["repeats"])
    battery = ["--allow-battery"] if t["allow_battery"] else []
    specs = _arm_specs()
    keeps = [a for a in specs if a.startswith("keep_s")]
    nonet = [a for a in specs if a.startswith("nonet_s")]
    nets = [a for a in specs if a.startswith("net_s")]
    plain_arms = [a for a in specs if not CORE.has_keep(specs[a])]
    timed: Dict[str, Any] = {}
    arm_names: List[str] = []
    for dr in _draws(ctx):
        paths = len(dr["ids"])
        timed[dr["name"]] = {}
        for m in ctx.out["draws"][dr["name"]]["held"]:
            F224._check_deadline("the timed run")
            folder = ctx.stage_dir / dr["name"] / m
            tree, motion = _tree(ctx, dr["name"], m), _motion(ctx, dr["name"], m)
            oracle = _tool(folder, "oracle", tree, motion, [f"oracle=oracle:{float(CFG['r_star']):g}"],
                           ["--replay-only", "--write-roots", "--no-update-csv", "--warmup", "0", "--repeats", "1",
                            "--order-seed", str(int(t["order_seed"]))], paths)
            roots = Path(f"{oracle}_roots_oracle.bin")
            arms = [f"{n}={s}" for n, s in specs.items()] + [f"perfect=replay:{roots.as_posix()}"]
            arm_names = [a.split("=", 1)[0] for a in arms]
            if sorted(arm_names) != sorted(CORE.arm_names(SEEDS)):
                raise fc.StepFailed(f"the arm list is {arm_names}, expected {CORE.arm_names(SEEDS)}")
            prefix = _tool(folder, "run", tree, motion, arms,
                           ["--profile", "--warmup", str(int(t["warmup"])), "--repeats", str(repeats),
                            "--order-seed", str(int(t["order_seed"])), *battery], paths)
            checks = {"timing": paths * len(arms), "update": paths * frames * len(arms), "profile": paths * len(arms)}
            for key, want in checks.items():
                path = Path(f"{prefix}_{key}.csv")
                if not path.is_file():
                    raise fc.StepFailed(f"{m}: the tool wrote no {path.name}")
                header, rows = F184.read_tool_csv(path)
                problems = F224._header_problems(header, frames, repeats)
                if problems:
                    raise fc.StepFailed(f"{m}: {path.name} header: " + "; ".join(problems))
                if len(rows) != want:
                    raise fc.StepFailed(f"{m}: {path.name} has {len(rows)} rows, expected {want}")
                if key == "profile" and "keep_ns" not in rows[0]:
                    raise fc.StepFailed(f"{m}: {path.name} has no keep_ns column: the tool is not the x226 tool")
            bad = F224._bad_models(prefix)
            if bad:
                raise fc.StepFailed(f"{m}: the tool could not use the model of {bad}; the arm would have timed the growth rule")
            totals = _path_totals(prefix)
            none_judged, wrong = CORE.keep_counter_problems(totals, keeps, plain_arms)
            if wrong:
                raise Incomplete(f"INCOMPLETE: {m}: an arm without :keep shows non-zero keep counters: {wrong}")
            if none_judged:
                raise Incomplete(f"INCOMPLETE: {m}: {none_judged} judged no rebuild; the arm is not measured with keep-better")
            for a in plain_arms:
                if a not in nets and sum(_sum(totals[a], c) for c in NET_COLS) != 0.0:
                    raise fc.StepFailed(f"{m}: the arm {a} has no net but its net counters are not zero")
            for a in (*keeps, "growth_keep"):
                if sum(_sum(totals[a], c) for c in NET_COLS) != 0.0:
                    raise fc.StepFailed(f"{m}: the arm {a} has keep-better, not a net, but its net counters are not zero")
            key = lambda rows, arm: [(r["path"], r["rebuilt_roots"], r["rebuilt_nodes"], r["sah_total"]) for r in rows if r["arm"] == arm]  # noqa: E731
            if key(F184.read_tool_csv(Path(f"{oracle}_totals.csv"))[1], "oracle") != key(F184.read_tool_csv(Path(f"{prefix}_totals.csv"))[1], "perfect"):
                raise fc.StepFailed(f"{m}: the replay arm does not reproduce the oracle's tree")
            timed[dr["name"]][m] = {k: _rel(ctx, Path(f"{prefix}_{k}.csv")) for k in ("timing", "update", "profile", "fallback", "totals")}
            print(f"  draw {dr['name']} {m}: {len(arms)} arms timed on {paths} held paths")
    after = power_guard.check(ctx.mode)
    if not F224._same_power(before, after):
        raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + str(after.get("message", "")))
    return {"timed": timed, "timed_arms": arm_names, "keeps": keeps, "nonet_arms": nonet, "net_arms": nets,
            "power": {"before": F224._reading(before), "after": F224._reading(after)}, "rows_complete": True}


# -- score and summary -------------------------------------------------------------------------------------------------

def _phase_table(prows_list: List[Any], arm: str, frames: int) -> Dict[str, Any]:
    """Per-frame time of each part of one arm (summed over meshes and paths), with `keep` as its own part, and the shares."""
    sums = {p: 0.0 for p in PHASES}
    total = denom = 0.0
    for prows in prows_list:
        for r in prows:
            if r["arm"] != arm:
                continue
            denom += float(r["k_repeats"]) * frames
            total += float(r["total_ns"])
            for p in PHASES:
                sums[p] += float(r[f"{p}_ns"])
    if denom <= 0:
        raise fc.StepFailed(f"no profile rows for {arm}")
    try:
        shares = CORE.part_shares(sums, total)
    except ValueError as exc:
        raise fc.StepFailed(f"{arm}: the phase timers do not add up: {exc}") from exc
    per_frame = {p: sums[p] / denom / 1e3 for p in PHASES}
    per_frame["rest"] = max(total - sum(sums.values()), 0.0) / denom / 1e3
    return {"per_frame_us": per_frame, "total_per_frame_us": total / denom / 1e3, "share": shares}


def _score_draw(ctx: Context, d: str) -> Dict[str, Any]:
    """One draw, from its timed files (adapted from idea 225's score): per mesh the time of an arm over the growth rule's; the median
    over meshes with its 95 % range; the tree cost per mesh and the worst single path; the A/A control; the keep and net counters;
    the worst of the three seed models for every leg in each of the three families (keep: gated; nonet and net: reported)."""
    held = list(ctx.out["draws"][d]["held"])
    arms = list(ctx.out["timed_arms"])
    fams = {"keep": list(ctx.out["keeps"]), "nonet": list(ctx.out["nonet_arms"]), "net": list(ctx.out["net_arms"])}
    frames, paths = int(ctx.p["frames"]), len(_ids_of(ctx, d))
    t = CFG["timing"]
    proxy = SimpleNamespace(root=ctx.root, out={"timed": ctx.out["timed"][d]})
    data = {m: F224._read_mesh(proxy, m, arms, paths, frames) for m in held}
    blk = {a: np.stack([data[m]["block"][a] for m in held]) for a in arms}
    sah = {a: np.stack([data[m]["sah"][a] for m in held]) for a in arms}        # (meshes, paths, frames)
    roots = {a: np.stack([data[m]["roots"][a] for m in held]) for a in arms}
    nodes = {a: np.stack([data[m]["nodes"][a] for m in held]) for a in arms}
    pd = PC217.split_bootstrap_draws(paths, int(t["ci_resamples"]), int(t["ci_seed"]))
    md = PC217.split_bootstrap_mesh_draws(len(held), int(t["ci_resamples"]), int(t["ci_seed"]))
    level = float(t["ci_level"])
    ratio = lambda a, b: PC217.median_ratio_range(blk[a], blk[b], pd, md, level)  # noqa: E731

    def tree(a: str, b: str) -> Dict[str, Any]:
        per = [PC217.tree_cost_pct(float(sah[a][i].sum()), float(sah[b][i].sum())) for i in range(len(held))]
        return {"median_pct": PC217.median_of(per), "max_mesh_pct": float(np.max(per)), "per_mesh": dict(zip(held, per))}

    def worst_path(a: str) -> Dict[str, Any]:
        pa, pg = sah[a].sum(axis=2), sah["growth"].sum(axis=2)
        pct = 100.0 * (pa / np.where(pg > 0, pg, np.nan) - 1.0)
        i, j = np.unravel_index(int(np.nanargmax(pct)), pct.shape)
        return {"pct": float(pct[i, j]), "mesh": held[int(i)], "path_index": int(j),
                "paths_over_limit": int((pct > float(CFG["pick_path_max_pct"])).sum())}

    def family(names: List[str]) -> Dict[str, Any]:
        return {p: {"vs_growth": ratio(p, "growth"), "vs_engine": ratio(p, "baseline"), "tree_vs_growth": tree(p, "growth"),
                    "worst_path": worst_path(p)} for p in names}

    def worst_of(per_seed: Dict[str, Any]) -> Dict[str, float]:
        return CORE.worst_stats({p: {"time_vs_growth_med": s["vs_growth"]["median"], "time_vs_growth_hi": s["vs_growth"]["hi"],
                                     "time_vs_engine_med": s["vs_engine"]["median"],
                                     "tree_vs_growth_med_pct": s["tree_vs_growth"]["median_pct"],
                                     "tree_vs_growth_max_mesh_pct": s["tree_vs_growth"]["max_mesh_pct"]}
                                 for p, s in per_seed.items()}, aa["median"], aa["half_width"])

    notes: List[str] = []
    degenerate = [m for i, m in enumerate(held) if not roots["growth"][i].any()]
    short = sum(1 for m in held for r in data[m]["blocks_raw"] if float(r["block_ns_median"]) < float(t["block_min_ns"]))
    if short:
        notes.append(f"draw {d}: {short} timed blocks are shorter than {float(t['block_min_ns']) / 1e6:.0f} ms (a precision note, not a gate rule)")
    aa = ratio("baseline_twin", "baseline")
    per_seed = {fam: family(names) for fam, names in fams.items()}
    stats = {fam: worst_of(per_seed[fam]) for fam in fams}
    worst = max(fams["keep"], key=lambda p: per_seed["keep"][p]["vs_growth"]["median"])
    seed_of_worst = worst.split("_s", 1)[1]
    reported = [a for a in arms if a not in ("growth", "baseline_twin")]
    arm_table = {a: {"time_vs_growth": ratio(a, "growth"), "tree_vs_growth": tree(a, "growth"), "worst_path": worst_path(a),
                     "us_per_frame": float(blk[a].sum() / (blk[a].size * frames) / 1e3),
                     "rebuilt_nodes_per_frame": float(nodes[a].mean()), "rebuilt_subtrees_per_frame": float(roots[a].mean())}
                 for a in reported + ["growth"]}
    keep_counters: Dict[str, Dict[str, float]] = {}
    net_counters: Dict[str, Dict[str, float]] = {}
    for m in held:
        for r in F184.read_tool_csv(ctx.root / ctx.out["timed"][d][m]["totals"])[1]:
            if r["arm"] in fams["keep"] or r["arm"] == "growth_keep":
                c = keep_counters.setdefault(r["arm"], {k: 0.0 for k in KEEP_COLS})
                for k in KEEP_COLS:
                    c[k] += float(r[k])
            elif r["arm"] in fams["net"]:
                c = net_counters.setdefault(r["arm"], {k: 0.0 for k in NET_COLS})
                for k in NET_COLS:
                    c[k] += float(r[k])
    meshes_paths_frames = float(len(held) * paths * frames)
    keep_table: Dict[str, Dict[str, float]] = {}
    for a, c in keep_counters.items():
        rebuilt_nodes = float(nodes[a].sum())
        keep_table[a] = {**c, "rejected_share": CORE.rejected_share(c["keep_checks"], c["keep_rejected"]),
                         "rejected_nodes_per_frame": c["keep_rejected_nodes"] / meshes_paths_frames,
                         "rejected_node_share": c["keep_rejected_nodes"] / rebuilt_nodes if rebuilt_nodes > 0 else float("nan")}
    no_model: Dict[str, float] = {}
    for m in held:
        for r in data[m]["fallback"]:
            if r["arm"] in sum(fams.values(), []) and r["model_ok"] != "1":
                no_model[r["arm"]] = no_model.get(r["arm"], 0.0) + 1.0
    if no_model:
        notes.append(f"draw {d}: a model ran the growth rule instead of its model on some held paths ("
                     + ", ".join(f"{p}: {v:.0f} paths" for p, v in no_model.items()) + "); the arm is not measured there")
    us = lambda a: arm_table[a]["us_per_frame"]  # noqa: E731
    span = us("growth") - us("perfect")
    gap_closed = (us("growth") - us(worst)) / span if span > 0 else float("nan")
    shown = list(dict.fromkeys(["baseline", "growth", worst, f"nonet_s{seed_of_worst}", f"net_s{seed_of_worst}", "growth_keep", "perfect"]))
    prof = [data[m]["prof"] for m in held]
    breakdown = {a: _phase_table(prof, a, frames) for a in shown}
    pb = breakdown[worst]["per_frame_us"]
    inside = {"inputs_us": pb["sah_terms"] + pb["features"], "model_us": pb["inference"], "keep_us": pb["keep"],
              "total_us": pb["sah_terms"] + pb["features"] + pb["inference"]}
    # What a rejected rebuild wastes: its build, paid and thrown away. The build time per node of the worst model's rebuild part,
    # times the nodes of its rejected rebuilds per frame (an estimate: the build time is taken proportional to the nodes built).
    kt = keep_table[worst]
    built_nodes_pf = arm_table[worst]["rebuilt_nodes_per_frame"]
    waste = {"rejected_build_us_per_frame": (pb["rebuild"] * kt["rejected_node_share"]) if np.isfinite(kt["rejected_node_share"]) else float("nan"),
             "rebuild_us_per_frame": pb["rebuild"], "built_nodes_per_frame": built_nodes_pf,
             "rejected_nodes_per_frame": kt["rejected_nodes_per_frame"], "keep_us_per_frame": pb["keep"]}
    diffs = {p: pb[p] - breakdown["growth"]["per_frame_us"][p] for p in (*PHASES, "rest")}
    part = max(diffs, key=lambda p: abs(diffs[p]))
    verb = "slower" if breakdown[worst]["total_per_frame_us"] > breakdown["growth"]["total_per_frame_us"] else "faster"
    sentence = (f"Draw {d}: the picker with keep-better (worst model) is {verb} than the growth rule ({breakdown[worst]['total_per_frame_us']:.2f} "
                f"against {breakdown['growth']['total_per_frame_us']:.2f} us per frame in the profile pass). The part that decides is "
                f"{PHASE_LABELS[part]}: {pb[part]:.2f} against {breakdown['growth']['per_frame_us'][part]:.2f} us. Keep-better itself costs "
                f"{pb['keep']:.2f} us per frame ({100 * breakdown[worst]['share']['keep']:.1f} %).")
    aa_ok = bool(abs(aa["median"] - 1.0) <= float(CFG["aa_ratio_max"]) and aa["half_width"] <= float(CFG["aa_half_width_max"]))
    mesh_worst = {fam: {m: float(max(per_seed[fam][p]["tree_vs_growth"]["per_mesh"][m] for p in names)) for m in held}
                  for fam, names in fams.items()}
    return {"held": held, "frames": frames, "paths": paths, "worst_model": worst, "aa": aa, "aa_ok": aa_ok, "stats": stats,
            "per_seed": per_seed, "arms": arm_table, "keep_counters": keep_table, "net_counters": net_counters,
            "gap_closed": gap_closed, "breakdown": breakdown, "sentence": sentence, "waste": waste,
            "inference_inside_frame": inside, "mesh_worst_tree": mesh_worst, "gated_paths_without_model": no_model,
            "notes": notes, "degenerate": degenerate}


def body_score(ctx: Context) -> Dict[str, Any]:
    """Per draw (the adapted score, once per draw), then the pooled reading over all meshes (reported only). Writes stats.json (the
    gate's numbers per draw and family) and scores.json (everything reported)."""
    per_draw = {dr["name"]: _score_draw(ctx, dr["name"]) for dr in _draws(ctx)}
    n_meshes = sum(len(v["held"]) for v in per_draw.values())
    limit = float(CFG["net_tolerance_pct"])
    over = {fam: [f"{d}/{m}" for d, v in per_draw.items() for m in CORE.count_over(v["mesh_worst_tree"][fam], limit)] for fam in CORE.FAMILIES}
    pooled = {"meshes": n_meshes, "limit_pct": limit, "over": over,
              "note": "a mesh counts when ANY of its three seed models is more than the limit worse than the growth rule's tree; reported only"}
    scores = {"draws": per_draw, "net": ctx.out["net"], "pooled": pooled}
    path = ctx.stage_dir / "scores.json"
    path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
    stats = {d: v["stats"] for d, v in per_draw.items()}
    (ctx.root / "stats.json").write_text(json.dumps(stats, indent=1, default=float), encoding="utf-8")
    for d, s in stats.items():
        for k, v in s["keep"].items():
            ctx.metrics[f"draw{d}_{k}"] = round(float(v), 9) if np.isfinite(v) else float("nan")
    if _full(ctx):
        degenerate = [f"{d}/{m}" for d, v in per_draw.items() for m in v["degenerate"]]
        if degenerate:
            raise Incomplete("INCOMPLETE: the growth rule (the reference) rebuilt no subtree on: " + ", ".join(degenerate))
        no_model = {d: v["gated_paths_without_model"] for d, v in per_draw.items() if v["gated_paths_without_model"]}
        if no_model:
            raise Incomplete(f"INCOMPLETE: a model ran the growth rule instead of its model on held paths ({no_model}); not measured")
        failed = [f"draw {d}: ratio {_f(v['aa']['median'])}, half-width {_f(v['aa']['half_width'])}" for d, v in per_draw.items() if not v["aa_ok"]]
        if failed:
            raise Incomplete("INCOMPLETE: the A/A control failed (limits " + f"{100 * float(CFG['aa_ratio_max']):.1f} %): " + "; ".join(failed)
                             + f". Scores kept in {_rel(ctx, path)}.")
    return {"scores": _rel(ctx, path), "stats": "stats.json"}


def _legs(stats: Dict[str, float]) -> Dict[str, float]:
    return CORE.draw_legs(stats, TOL_MED, TOL_MESH, float(CFG["aa_ratio_max"]), float(CFG["aa_half_width_max"]))


def _leg_table(title: str, stats_by_draw: Dict[str, Dict[str, float]]) -> List[str]:
    lines = [title, "",
             "| draw | time over growth (median) | 95 % range end | tree median | tree worst mesh | faster than growth | below engine | "
             "tree within limits | A/A control | draw result |", "|---|---:|---:|---:|---:|---|---|---|---|---|"]
    yes = lambda v: "pass" if v else "fail"  # noqa: E731
    for d, s in stats_by_draw.items():
        lg = _legs(s)
        lines.append(f"| {d} | {_f(s['time_vs_growth_med'])} | {_f(s['time_vs_growth_hi'])} | {s['tree_vs_growth_med_pct']:+.2f} % | "
                     f"{s['tree_vs_growth_max_mesh_pct']:+.2f} % | " + " | ".join(yes(lg[k]) for k in CFG["gate_criteria"])
                     + f" | {'pass' if all(lg.values()) else 'fail'} |")
    return lines + [""]


def body_summary(ctx: Context) -> Dict[str, Any]:
    """Reads stats.json, builds one row of four 0/1 legs PER DRAW and decides through GateSpec. The report leads with the deciding
    number. A quick run is always INCOMPLETE and prints no decision."""
    stats_path = ctx.root / "stats.json"
    if not stats_path.is_file() or "scores" not in ctx.out:
        raise Incomplete("INCOMPLETE: no stats.json; the score stage has not run")
    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    sc = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
    inf = json.loads((ctx.root / ctx.out["inference"]).read_text(encoding="utf-8"))
    by_fam = {fam: {d: s[fam] for d, s in stats.items()} for fam in CORE.FAMILIES}
    keep_stats = by_fam["keep"]
    rows = CORE.draw_rows(keep_stats, TOL_MED, TOL_MESH, float(CFG["aa_ratio_max"]), float(CFG["aa_half_width_max"]))
    result = GATE_SPEC.evaluate(rows, expected=len(rows) if ctx.mode == "quick" else len(CFG["draws"]))
    draws = list(sc["draws"])
    first = draws[0]
    net = sc["net"]
    pct = lambda r: 100.0 * (1.0 - r)  # noqa: E731
    per = [f"{d}: {_f(keep_stats[d]['time_vs_growth_med'])} ({abs(pct(keep_stats[d]['time_vs_growth_med'])):.1f} % "
           f"{'faster' if keep_stats[d]['time_vs_growth_med'] < 1 else 'slower'}, range end {_f(keep_stats[d]['time_vs_growth_hi'])}, tree "
           f"{keep_stats[d]['tree_vs_growth_med_pct']:+.2f} % median and {keep_stats[d]['tree_vs_growth_max_mesh_pct']:+.2f} % worst mesh)"
           for d in draws]
    lines = [f"# {IDEA.name} - summary ({ctx.mode} run)", "",
             f"Deciding number: draws where all four legs hold for the picker with keep-better: {sum(1 for r in rows if all(r[k] for k in CFG['gate_criteria']))} "
             f"of {len(rows)} (all must). The picker's update time over the growth rule's, worst of 3 seed models, median over each draw's "
             f"meshes: " + "; ".join(per) + ".", "", f"gate: {GATE}", "", DECLARED, ""]
    not_judged = ("quick run: wiring only, one draw of 2 meshes of the quick seed, never a result" if ctx.mode == "quick"
                  else ("the A/A control is not met on a draw, so its timed numbers are not valid" if not all(r["aa_control_ok"] for r in rows) else ""))
    lines += _leg_table("## The picker WITH keep-better, per draw (the gate; worst of the three seed models within the draw)", keep_stats)
    lines += _leg_table("## The same picker WITHOUT keep-better (no suffix), per draw (the same four legs, reported only, never decides)", by_fam["nonet"])
    lines += _leg_table(f"## The same picker with idea 224's retry net (M = {net['margin']:g}, K = {net['gap']}, R = {net['retries']}), per draw "
                        "(the same four legs, reported only, never decides)", by_fam["net"])
    lines += ["## The growth rule WITH keep-better (`growth_keep`), per draw (reported; shows whether the rule helps the growth rule as much)", "",
              "| draw | time over growth (median) | 95 % range | tree median | tree worst mesh |", "|---|---:|---:|---:|---:|"]
    for d in draws:
        x = sc["draws"][d]["arms"]["growth_keep"]
        tv, tr = x["time_vs_growth"], x["tree_vs_growth"]
        lines.append(f"| {d} | {_f(tv['median'])} | {_f(tv['lo'])} to {_f(tv['hi'])} | {tr['median_pct']:+.2f} % | {tr['max_mesh_pct']:+.2f} % |")
    lines.append("")
    if not_judged:
        lines += [f"Decision: not judged ({not_judged}).", ""]
    else:
        lines += [f"Decision: {result.verdict} ({result.detail}).", ""]
    verdict = ("not judged" if not_judged else result.verdict)
    lines += [f"Verdict: {verdict}. What it means: a pass makes keep-better the first rule on this line that holds on three fresh draws; a fail on "
              "any draw leaves the picker a recorded speed-up whose worst mesh keep-better did not bound.", "",
              f"The rule: keep-better has no parameter (plain comparison of the subtree's SAH sum before and after the rebuild); the picker "
              f"mlp_ratio_h8_k0 at {FIXED['tau']:.4f}; nothing is trained or picked here. The retry net of the reported family is idea 224's "
              f"(read from {ctx.out['idea224_count_read']['file']}). Oracle ratio R* {float(CFG['r_star']):g}.", "",
              "This is the fourth idea on this line; ideas 217 and 221 failed and idea 224 did not confirm.", ""]
    for d in draws:
        v = sc["draws"][d]
        held = v["held"]
        aa = v["aa"]
        lines += [f"## Draw {d} ({len(held)} meshes: {', '.join(held)}; held path ids {ctx.out['draws'][d]['path_ids'][0]} to "
                  f"{ctx.out['draws'][d]['path_ids'][1]})", "",
                  f"A/A control (engine rule twice): ratio {_f(aa['median'])}, half-width {_f(aa['half_width'])}.", "",
                  "### Every arm (time over the growth rule: median over meshes, 95 % range; tree against growth)", "",
                  "| arm | time / growth | 95 % range | tree median | tree worst mesh | worst path | us per frame | rebuilt nodes per frame |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for a, x in v["arms"].items():
            tv, tr = x["time_vs_growth"], x["tree_vs_growth"]
            lines.append(f"| {a} | {_f(tv['median'])} | {_f(tv['lo'])} to {_f(tv['hi'])} | {tr['median_pct']:+.2f} % | {tr['max_mesh_pct']:+.2f} % | "
                         f"{x['worst_path']['pct']:+.1f} % | {x['us_per_frame']:.2f} | {x['rebuilt_nodes_per_frame']:.2f} |")
        lines += ["", "### Worst single path (percent worse than the growth rule's tree on that path), per family", "",
                  "| arm | worst path | mesh | path index | paths over the guard |", "|---|---:|---|---:|---:|"]
        for fam, label in (("keep", "keep-better"), ("nonet", "no suffix"), ("net", "retry net")):
            for p, s in v["per_seed"][fam].items():
                w = s["worst_path"]
                lines.append(f"| {p} ({label}) | {w['pct']:+.2f} % | {w['mesh']} | {w['path_index']} | {w['paths_over_limit']} |")
        lines += ["", "### The keep counters (summed over the draw's meshes and paths; from the untimed replay)", "",
                  "| arm | rebuilds judged | rejected | share rejected | nodes of rejected rebuilds | per frame | share of all rebuilt nodes |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        for a, c in v["keep_counters"].items():
            lines.append(f"| {a} | {c['keep_checks']:.0f} | {c['keep_rejected']:.0f} | {100 * c['rejected_share']:.1f} % | "
                         f"{c['keep_rejected_nodes']:.0f} | {c['rejected_nodes_per_frame']:.3f} | {100 * c['rejected_node_share']:.1f} % |")
        if v["net_counters"]:
            lines += ["", "### The retry net's counters (reported family; summed over the draw's meshes and paths)", "",
                      "| arm | rebuilds checked | marked poor | retries | repaired | gave up |", "|---|---:|---:|---:|---:|---:|"]
            for a, c in v["net_counters"].items():
                lines.append(f"| {a} | {c['net_checks']:.0f} | {c['net_poor']:.0f} | {c['net_retries']:.0f} | {c['net_repaired']:.0f} | {c['net_gave_up']:.0f} |")
        lines += ["", (f"Gap closed between the growth rule and the perfect picker: {100 * v['gap_closed']:.0f} %."
                       if np.isfinite(v["gap_closed"]) else "Gap closed: n/a (the perfect picker is not faster)."), ""]
    bd = sc["draws"][first]
    lines += [f"## Time by part per frame (profile pass of draw {first} only; microseconds and share of the arm's frame; `keep` is its own part)", "",
              "| arm | " + " | ".join(PHASE_LABELS[p] for p in (*PHASES, "rest")) + " | total |", "|---|" + "---:|" * (len(PHASES) + 2)]
    for a, b in bd["breakdown"].items():
        cells = [f"{b['per_frame_us'][p]:.2f} ({100.0 * b['share'][p]:.0f} %)" for p in (*PHASES, "rest")]
        lines.append(f"| {a} | " + " | ".join(cells) + f" | {b['total_per_frame_us']:.2f} |")
    w = bd["waste"]
    lines += ["", bd["sentence"], "",
              f"What a rejected rebuild wastes (draw {first}, worst model; the build time per node is taken as the same for every rebuild, so this is an "
              f"estimate): {w['rejected_nodes_per_frame']:.3f} of {w['built_nodes_per_frame']:.2f} built nodes per frame are thrown away, about "
              f"{w['rejected_build_us_per_frame']:.3f} of the {w['rebuild_us_per_frame']:.2f} us per frame spent building. Keep-better's own reads and "
              f"copies cost {w['keep_us_per_frame']:.2f} us per frame on top.", ""]
    ins = bd["inference_inside_frame"]
    lines += ["## Inference (reported; the picker's answer is used on the CPU, inside the frame)", "",
              f"- CPU, inside the frame (profile pass of draw {first}, worst model): inputs {ins['inputs_us']:.2f} us + model {ins['model_us']:.2f} us = "
              f"{ins['total_us']:.2f} us per frame; keep-better's reads and copies {ins['keep_us']:.2f} us per frame on top. No separate cost limit; "
              "everything is inside the timed number.", "", "| arm | CPU inputs, us | CPU model p50 | p95 | p99 |", "|---|---:|---:|---:|---:|"]
    for name, c in inf["cpu"].items():
        lines.append(f"| {name} | {c['inputs']:.2f} | {c['p50']:.2f} | {c['p95']:.2f} | {c['p99']:.2f} |")
    lines += ["", "GPU numbers, QUOTED from idea 217's record (" + inf["gpu_source"] + "), not measured here:", "",
              "| family | GPU batch 1 p50, us | p95 | p99 | batched, us per frame |", "|---|---:|---:|---:|---:|"]
    for fam, q in inf["gpu_quoted"].items():
        lines.append(f"| {fam} | {q['batch1_p50_us']:.0f} | {q['batch1_p95_us']:.0f} | {q['batch1_p99_us']:.0f} | {q['batched_us_per_frame']:.3f} |")
    lines += ["", PC217.gpu_round_trip_sentence([q["batch1_p50_us"] for q in inf["gpu_quoted"].values()], bd["arms"]["growth"]["us_per_frame"]), ""]
    pooled = sc["pooled"]
    lines += [f"## Pooled reading over all {pooled['meshes']} meshes (reported only, never decides)", ""]
    for fam, label in (("keep", "WITH keep-better"), ("nonet", "WITHOUT it (no suffix)"), ("net", "with the retry net")):
        o = pooled["over"][fam]
        lines.append(f"- Meshes more than {pooled['limit_pct']:g} % worse than the growth rule's tree (any of the three seed models), {label}: "
                     f"{len(o)} of {pooled['meshes']}" + (f" ({', '.join(o)})" if o else "") + ".")
    lines.append("")
    notes = [x for d in draws for x in sc["draws"][d]["notes"]]
    lines += ["## Notes", ""] + [f"- {x}" for x in (notes or ["none"])]
    lines += ["", "## Real time per stage (seconds)", "", "| stage | seconds |", "|---|---:|"]
    lines += [f"| {k[len('seconds_'):]} | {v} |" for k, v in ctx.out.items() if k.startswith("seconds_")]
    lines += ["", "## Not verified", "",
              "- Rays: none are traced. The tree cost (SAH sum) stands in for traversal cost, as in ideas 205, 214, 217, 221, 224 and 225.",
              "- Drift only, synthetic translation; T100k meshes only; larger meshes not run.",
              "- The draws are new groupings of idea 89's closed meshes (new seeds), not new source models.",
              "- The picker's models are idea 217's, fitted on all calibration meshes; nothing is refitted or picked here.",
              "- Keep-better never makes a subtree worse on the frame it rebuilds; it does not promise the worst-mesh limit, because the old subtree keeps degrading until a later rebuild is accepted.",
              "- The keep counters come from the untimed replay of the held paths, not from the timed blocks.",
              "- The profile pass adds one clock read per timed part; its numbers run slightly high; one draw's profile is shown. The wasted build is an estimate from the rebuild part and the node counts.",
              "- GPU inference is quoted from idea 217's record, not re-measured.", "- No picture is produced, so there are no screenshots.", ""]
    report = ctx.stage_dir / "summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:3]))
    if ctx.mode == "quick":
        raise Incomplete("quick run: wiring only, never a verdict")
    if not_judged:
        raise Incomplete("INCOMPLETE: not judged: " + not_judged)
    return ctx.decide_gate(result, report=str(report.relative_to(ctx.root).as_posix()), note=DECLARED)


def _stage(name: str, body: Callable[[Context], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        limit = float(CFG["stage_limits"][name]["timeout_s"])
        DEADLINE["t"] = time.time() + limit
        t0 = time.time()
        out = dict(F224.run_timed(name, lambda: body(ctx), limit))
        out[f"seconds_{name}"] = round(time.time() - t0, 1)  # the real time of this stage, for the summary
        return out
    return Stage(name, fn, doc)


STAGES = [
    _stage("source", body_source, "pins, the tool, Turbo, idea 224's count record names the retry net, seeds and path ids, arm specs, limits"),
    _stage("meshes", body_meshes, "three draws of fresh held meshes through idea 205's draw, check and preparation"),
    _stage("motion", body_motion, "idea 214 drift paths for the meshes of every draw (held ids 230 to 277)"),
    _stage("inference", body_inference, "CPU inference per call; GPU quoted from idea 217"),
    _stage("timing", body_timing, "the timed run per draw: 14 arms, one draw after another"),
    _stage("score", body_score, "per draw: medians, ranges, A/A, tree costs, worst paths, keep counters, time by part; pooled reading"),
    _stage("summary", body_summary, "gate C with four legs on every draw (GateSpec), summary.md"),
]

# a raised time limit keeps finished stages: the stage limits and any "_" key stay out of the resume fingerprint
_FP_CFG = {k: v for k, v in CFG.items() if k != "stage_limits" and not str(k).startswith("_")}
_lo, _hi = next(iter(CFG["draws"].values()))["path_ids"]
PARAMS = Params(common=dict(config=_FP_CFG, seeds=[int(s) for s in SEEDS]),
                full=dict(frames=int(CFG["frames"]), paths=int(_hi) - int(_lo) + 1,
                          meshes=int(CFG["mesh_sources"]["held_mesh_count"]), repeats=int(CFG["timing"]["repeats"])),
                quick=dict(frames=int(CFG["quick"]["frames"]), paths=int(CFG["quick"]["paths"]),
                           meshes=int(CFG["quick"]["meshes"]), repeats=int(CFG["quick"]["repeats"])))

# Timed on the hardware: inference (native cost of the models), timing (the gate).
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=["inference", "timing"])

if __name__ == "__main__":
    PIPE.main()
