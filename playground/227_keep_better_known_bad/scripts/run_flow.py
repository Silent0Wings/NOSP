"""
Idea 227 - keep-better replayed on the draws where the picker broke the tree limit. Plan:
.ignore/implementation/plan_227_keep_better_known_bad.md (owner pick, decision 375).

Idea 226's rule (the arm suffix `:keep`: the old subtree is put back when its rebuild comes out worse) passed its gate on three fresh
draws where the plain picker also held every leg. It has never run on the draws where the plain picker did NOT hold the tree limit:
idea 217's held draw, idea 221's held draw, idea 225's draws A and C. The tree cost (SAH sum over the 400 frames of every held path) is
a deterministic count, so this is an UNTIMED replay with idea 226's pinned tool on the held meshes and held motion files those ideas
wrote (read by path, never written; their mesh files are pinned by sha256). No C++ is written, nothing is trained, nothing is timed.

Arms replayed on every mesh (10): growth (growth:2.5), nonet_s* (idea 217's mlp_ratio_h8_k0 model of each seed at 0.4055, no suffix),
keep_s* (the same with :keep), net_s* (the same with idea 224's retry net :net=0.1,32,3).

Stages: source, replay, consistency, score, summary.
  - consistency: before anything is judged, the replayed tree cost of the plain picker and of the retry net must reproduce the per-mesh
    numbers on record in ideas 221, 224 and 225 (tolerance 0.01 points of percent); a mismatch ends the run INCOMPLETE.
  - gate: on every draw of the 4 gated draws the keep-better arms hold the tree leg (median at most 1.0 % worse, no mesh more than
    3.0 % worse, worst of the three seed models), through GateSpec. The other draws and the other families are reported only.
Idea 226's flow (and through it ideas 225, 224, 221, 217, 205) is loaded by path (importlib, a private module name) and its helpers
are called; nothing of those ideas' files is edited.

    python -B scripts/run_flow.py --quick          wiring only (INCOMPLETE by design)
    python -B scripts/run_flow.py                  full run
"""
from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Dict, List

IDEA = Path(__file__).resolve().parents[1]
_scripts = Path(__file__).resolve().parent
_playground = IDEA.parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # type: ignore # noqa: E402
import known_bad_core as CORE  # noqa: E402  (this idea's pure rules)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "known_bad.json").read_text(encoding="utf-8"))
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


F226 = _load("idea226_flow_for_227", "playground/226_drift_picker_keep_better/scripts/run_flow.py")  # tool call, totals reader, arm specs
F224 = F226.F224
F184 = F226.F184
S = CFG["settings"]
SEEDS = [str(s) for s in F226.SEEDS]
NET = (float(S["fixed"]["margin"]), int(S["fixed"]["gap"]), int(S["fixed"]["retries"]))
GATE = CFG["gate_text"]
TOL_MED = float(S["tree_tolerance_median_pct"])
TOL_MESH = float(S["tree_tolerance_mesh_pct"])
FRAMES = int(S["frames"])
GATED = CORE.gated_draw_names(CFG)
GATE_SPEC = GateSpec(
    quantifier="every", unit="draw",
    criteria=tuple(Criterion(metric=k, op="==", threshold=1) for k in CFG["gate_criteria"]),
    quantifier_phrase=CFG["gate_quantifier_phrase"], min_units=len(GATED),
    baseline="the growth rule at tau 2.5 (growth:2.5), replayed on the same held meshes and paths",
    notes="two tree legs of gate C (decision 358) on each of the 4 gated draws, from known_bad_core.draw_legs; one row per gated draw",
)
DECLARED = ("Tree leg of gate C (decision 358) with idea 226's keep-better picker, replayed untimed on the 4 draws where the plain picker "
            "broke the tree limit; nothing is trained, picked or timed here.")
STAGE: Dict[str, float] = {"end": float("inf")}   # the end of the running stage; the per-command deadline is set from it
DEADLINE = F226.DEADLINE                           # the dict idea 221's tool wrapper reads (shared by ideas 221, 224, 226)
_rel = F224._rel


# -- helpers -----------------------------------------------------------------------------------------------------------

def _full(ctx: Context) -> bool:
    return ctx.mode != "quick"


def _plan(ctx: Context) -> List[Dict[str, Any]]:
    return CORE.plan_draws(CFG, _full(ctx))


def _specs() -> Dict[str, str]:
    """name -> tool spec of the 10 arms, taken from idea 226's own arm builder (the same strings, never re-typed here)."""
    every = F226._arm_specs()
    return {a: every[a] for a in CORE.arm_names(SEEDS)}


def _read(ctx: Context, key: str) -> Dict[str, Any]:
    return json.loads((ctx.root / ctx.out[key]).read_text(encoding="utf-8"))


def _pct(v: float) -> str:
    return f"{v:+.2f} %" if isinstance(v, (int, float)) and v == v and abs(v) != float("inf") else "n/a"


def _state_files(dr: Dict[str, Any], full: bool) -> Dict[str, Any]:
    """What the earlier idea's own state.json says its timing stage fed to the tool for each held mesh: tree file, motion file, the
    first path id, the path count and the frame count. A mismatch with this config is a failed step (nothing is read from the
    wrong place)."""
    try:
        st = json.loads((REPO / dr["state"]).read_text(encoding="utf-8"))["stages"]
        me, mo_all = st["meshes"]["outputs"], st["motion"]["outputs"]["motions"]
        if dr["layout"] == "draws":
            key = dr["draw_key"]
            held, info, entry = me["draws"][key]["held"], me["draws"][key]["held_info"], (lambda m: mo_all[key][m])
        else:
            held, info, entry = me["held"], me["held_info"], (lambda m: mo_all[m]["held"])
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise fc.StepFailed(f"draw {dr['name']}: the state file {dr['state']} is unreadable or has another layout: {exc}")
    problems: List[str] = []
    if full and sorted(held) != sorted(dr["meshes"]):
        problems.append(f"the held meshes of the state differ from this config: {sorted(set(held) ^ set(dr['meshes']))}")
    tree: Dict[str, str] = {}
    motion: Dict[str, str] = {}
    for m in dr["meshes"]:
        if m not in held:
            problems.append(f"{m} is not a held mesh of the state")
            continue
        e = entry(m)
        want_tree, want_motion = dr["tree_template"].format(m=m), dr["motion_template"].format(m=m)
        if info[m]["tree"] != want_tree:
            problems.append(f"{m}: the state's tree file is {info[m]['tree']}, not {want_tree}")
        if e["file"] != want_motion:
            problems.append(f"{m}: the state's motion file is {e['file']}, not {want_motion}")
        if int(e["first_id"]) != dr["ids"][0] or int(e["paths"]) != len(dr["ids"]) or int(e["frames"]) != FRAMES:
            problems.append(f"{m}: the state says first id {e['first_id']}, {e['paths']} paths, {e['frames']} frames; "
                            f"expected {dr['ids'][0]}, {len(dr['ids'])}, {FRAMES}")
        tree[m], motion[m] = f"{dr['root']}/{want_tree}", f"{dr['root']}/{want_motion}"
        if not (REPO / motion[m]).is_file() or (REPO / motion[m]).stat().st_size <= 12:
            problems.append(f"{m}: the motion file {motion[m]} is missing or empty")
    if problems:
        raise fc.StepFailed(f"draw {dr['name']}: " + "; ".join(problems))
    return {"tree": tree, "motion": motion}


# -- stages ------------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    """Pins (all filled, all matching: the tool, the three models, idea 226's scripts and config, the flows loaded by path, the three
    records, the tree file of every replayed mesh), the settings equal to idea 226's, the arm specs, every motion file of the run
    present and named by the earlier idea's own state file, the stage limits. An empty pin stops the run INCOMPLETE, quick included
    (a quick run checks the pins of the meshes it reads, not of all 72)."""
    if not F226.TOOL.is_file():
        raise Incomplete(f"INCOMPLETE: the tool {S['tool']} is not built")
    plan = _plan(ctx)
    pins = CORE.pin_map(CFG, plan)
    F224._check_pins(pins)
    cfg226 = json.loads((REPO / CFG["idea226_config"]).read_text(encoding="utf-8"))
    problems = CORE.mirror_problems(S, cfg226, ("tool", "tool_sha256", "tau", "tau_drift", "safety_area_ratio", "max_root_depth",
                                                  "frames", "tree_tolerance_median_pct", "tree_tolerance_mesh_pct", "pick_path_max_pct",
                                                  "fixed"))
    if int(S["order_seed"]) != int(cfg226["timing"]["order_seed"]):
        problems.append("order_seed differs from idea 226's timing.order_seed")
    for name, mine, theirs in (("tau", float(S["tau"]), float(F226.TAU)), ("safety", float(S["safety_area_ratio"]), float(F226.F221.SAFETY)),
                               ("max depth", int(S["max_root_depth"]), int(F226.MAX_DEPTH))):
        if mine != theirs:
            problems.append(f"{name}: {mine} here, {theirs} in idea 226's flow")
    if NET != tuple(F226.NET):
        problems.append(f"the retry net {NET} differs from idea 226's {tuple(F226.NET)}")
    specs = _specs()
    problems += CORE.spec_problems(specs, NET)
    problems += F226.CORE.spec_problems(F226._arm_specs())   # idea 226's own rules on its own 13 specs
    for a in CORE.arms_of("nonet", SEEDS):
        rel = Path(CORE.spec_model_file(specs[a])).resolve().relative_to(REPO.resolve()).as_posix()
        if rel not in CFG["pins"]:
            problems.append(f"{a}: the model file {rel} is not pinned")
    problems += CORE.record_pin_problems(CFG) + CORE.stage_limit_problems(CFG["stage_limits"])
    if len(GATED) != 4 or CFG["gate_quantifier_phrase"] not in GATE:
        problems.append("the gate does not name 4 gated draws or does not quote its quantifier phrase")
    if problems:
        raise fc.StepFailed("config or setting problems: " + "; ".join(problems))
    draws: Dict[str, Any] = {}
    for dr in plan:
        files = _state_files(dr, _full(ctx))
        draws[dr["name"]] = {"label": dr["label"], "gated": dr["gated"], "meshes": dr["meshes"], "path_ids": [dr["ids"][0], dr["ids"][-1]],
                             "tree": files["tree"], "motion": files["motion"]}
        print(f"  draw {dr['name']}: {len(dr['meshes'])} meshes, path ids {dr['ids'][0]} to {dr['ids'][-1]}")
    out = {"pins_checked": len(pins), "draws": draws, "arms": CORE.arm_names(SEEDS), "net": list(NET)}
    (ctx.stage_dir / "source.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    return out


def body_replay(ctx: Context) -> Dict[str, Any]:
    """One untimed replay call of the pinned tool per draw and mesh, all 10 arms (--replay-only, no warm-up, one repeat, no profile,
    no timing). Per mesh and path the SAH sum, the rebuilt nodes and roots and the keep counters are read from the tool's
    PREFIX_totals.csv (columns sah_total, rebuilt_nodes, rebuilt_roots, keep_*). A replay that produced no row for an arm and path, or
    a model the tool could not use, is a failed step; a keep arm that judged no rebuild on a mesh, or an arm without :keep that shows
    a keep counter, is INCOMPLETE."""
    specs = _specs()
    names = CORE.arm_names(SEEDS)
    arm_lines = [f"{n}={specs[n]}" for n in names]
    keeps, nets = CORE.arms_of("keep", SEEDS), CORE.arms_of("net", SEEDS)
    plain = [a for a in names if a not in keeps]
    cmd_limit = float(CFG["command_limit_s"])
    result: Dict[str, Any] = {}
    for dr in _plan(ctx):
        d, paths = dr["name"], len(dr["ids"])
        result[d] = {}
        for m in dr["meshes"]:
            now = time.time()
            if now > STAGE["end"]:
                raise fc.StepFailed("timeout: the replay passed the stage deadline")
            DEADLINE["t"] = min(STAGE["end"], now + cmd_limit)   # one tool call never runs longer than the per-command limit
            tree, motion = REPO / ctx.out["draws"][d]["tree"][m], REPO / ctx.out["draws"][d]["motion"][m]
            prefix = F226._tool(ctx.stage_dir / d / m, "replay", tree, motion, arm_lines, F224._replay_args(), paths)
            bad = F224._bad_models(prefix)
            if bad:
                raise fc.StepFailed(f"{d}/{m}: the tool could not use the model of {bad}")
            header, _rows = F184.read_tool_csv(Path(f"{prefix}_totals.csv"))
            if int(float(header["frames"])) != int(ctx.p["frames"]):
                raise fc.StepFailed(f"{d}/{m}: the tool replayed {header['frames']} frames, expected {ctx.p['frames']}")
            totals = F226._path_totals(prefix)
            empty = [a for a in names if sorted(totals.get(a, {})) != list(range(paths))]
            if empty:
                raise fc.StepFailed(f"{d}/{m}: the replay produced no row (or too few) for {empty}; {paths} paths expected per arm")
            none_judged, wrong = CORE.keep_counter_problems(totals, keeps, plain)
            if wrong:
                raise Incomplete(f"INCOMPLETE: {d}/{m}: an arm without :keep shows non-zero keep counters: {wrong}")
            if none_judged:
                raise Incomplete(f"INCOMPLETE: {d}/{m}: {none_judged} judged no rebuild; the arm is not measured with keep-better")
            for a in names:
                if a not in nets and sum(F226._sum(totals[a], c) for c in CORE.NET_COLS) != 0.0:
                    raise fc.StepFailed(f"{d}/{m}: the arm {a} has no net but its net counters are not zero")
            result[d][m] = {"tree": ctx.out["draws"][d]["tree"][m], "arms": {
                a: {"sah": [float(totals[a][p]["sah"]) for p in range(paths)], "nodes": F226._sum(totals[a], "nodes"),
                    "roots": F226._sum(totals[a], "roots"),
                    "keep": {c: F226._sum(totals[a], c) for c in CORE.KEEP_COLS}} for a in names}}
            print(f"  draw {d} {m}: {len(names)} arms replayed on {paths} held paths")
    path = ctx.stage_dir / "replay.json"
    path.write_text(json.dumps(result, indent=1, default=float), encoding="utf-8")
    return {"replay": _rel(ctx, path)}


def body_consistency(ctx: Context) -> Dict[str, Any]:
    """Before anything is judged: the replayed tree cost of the plain picker (nonet_s*) and of the retry net (net_s*), per mesh, must
    reproduce what is on record in the earlier idea's score file (idea 221: its gated arm picker_s*, the mlp with no net; ideas 224 and
    225: nonet_s* and picker_s*, the retry net) within 0.01 points of percent. Idea 217 has no record for this picker family and is
    skipped. Any mismatch ends the run INCOMPLETE with the first differing meshes listed."""
    rep = _read(ctx, "replay")
    tol = float(CFG["consistency_tolerance_pct"])
    rows: List[Dict[str, Any]] = []
    for dr in _plan(ctx):
        d = dr["name"]
        rec = dr["record"]
        if not rec:
            rows.append({"draw": d, "arm": "", "skipped": True, "note": dr["record_note"]})
            continue
        try:
            node = json.loads((REPO / rec["file"]).read_text(encoding="utf-8"))
            for k in rec["arms_at"]:
                node = node[k]
        except (OSError, KeyError, TypeError, ValueError) as exc:
            raise fc.StepFailed(f"draw {d}: the record {rec['file']} is unreadable or has another layout: {exc}")
        for fam in ("nonet", "net"):
            for s in SEEDS:
                rname = CORE.record_arm(rec, fam, s)
                if rname is None:
                    continue
                arm = f"{fam}_s{s}"
                try:
                    recorded = {m: float(v) for m, v in node[rname]["tree_vs_growth"]["per_mesh"].items() if m in dr["meshes"]}
                except (KeyError, TypeError, ValueError) as exc:
                    raise fc.StepFailed(f"draw {d}: the record has no tree_vs_growth per_mesh for {rname}: {exc}")
                replayed = {m: CORE.mesh_pct(rep[d][m]["arms"][arm]["sah"], rep[d][m]["arms"]["growth"]["sah"]) for m in dr["meshes"]}
                res = CORE.consistency(replayed, recorded, tol)
                rows.append({"draw": d, "arm": arm, "record_arm": rname, "skipped": False, "meshes": res["meshes"],
                             "largest_diff": res["largest_diff"], "ok": res["ok"], "differing": res["differing"],
                             "median_replayed": CORE.median(list(replayed.values())),
                             "median_recorded": CORE.median([recorded[m] for m in replayed if m in recorded])})
    ok = all(r.get("ok", True) for r in rows)
    path = ctx.stage_dir / "consistency.json"
    path.write_text(json.dumps({"tolerance_pct": tol, "ok": ok, "rows": rows}, indent=1, default=float), encoding="utf-8")
    worst = [(r["draw"], r["arm"], x) for r in rows if not r.get("ok", True) for x in r["differing"]][:8]
    if worst:
        raise Incomplete("INCOMPLETE: the replay does not reproduce the tree cost on record (tolerance "
                         f"{tol:g} points of percent). First differing meshes: "
                         + "; ".join(f"{d}/{x['mesh']} {a}: replayed {x['replayed']:+.4f} %, on record "
                                     f"{'none' if x['recorded'] is None else format(x['recorded'], '+.4f') + ' %'}" for d, a, x in worst)
                         + f". Table kept in {_rel(ctx, path)}.")
    return {"consistency": _rel(ctx, path)}


def body_score(ctx: Context) -> Dict[str, Any]:
    """Per draw and family: per mesh the tree cost against the growth rule (SAH sums of all held paths added up first), the median
    over meshes and the worst mesh of each seed model, the worst of the three seed models (largest median and largest worst mesh,
    each on its own), the worst single path, the keep counters. Writes stats.json (the gate's numbers) and scores.json."""
    rep = _read(ctx, "replay")
    draws: Dict[str, Any] = {}
    for dr in _plan(ctx):
        d, meshes = dr["name"], dr["meshes"]
        growth = {m: rep[d][m]["arms"]["growth"]["sah"] for m in meshes}
        degenerate = [m for m in meshes if not (sum(growth[m]) > 0.0)]
        if degenerate:
            raise fc.StepFailed(f"draw {d}: the growth rule (the reference) has no tree cost on: {degenerate}")
        fams: Dict[str, Any] = {}
        for fam in CORE.FAMILIES:
            arms = CORE.arms_of(fam, SEEDS)
            per_arm_mesh = {a: {m: CORE.mesh_pct(rep[d][m]["arms"][a]["sah"], growth[m]) for m in meshes} for a in arms}
            stats = CORE.family_stats(per_arm_mesh)
            if stats["median_seed"] == "":
                raise fc.StepFailed(f"draw {d}, family {fam}: a tree cost is not a number")
            best = {"pct": float("-inf"), "arm": "", "mesh": "", "path_index": -1, "paths_over_limit": 0}
            for a in arms:
                for m in meshes:
                    pct, idx = CORE.worst_path(rep[d][m]["arms"][a]["sah"], growth[m])
                    if idx >= 0 and pct > best["pct"]:
                        best.update(pct=pct, arm=a, mesh=m, path_index=idx)
                    best["paths_over_limit"] += sum(
                        1 for x, g in zip(rep[d][m]["arms"][a]["sah"], growth[m])
                        if CORE.tree_cost_pct(x, g) > float(S["pick_path_max_pct"]))
            fams[fam] = {"stats": stats, "per_arm_mesh": per_arm_mesh, "worst_mesh": CORE.worst_per_mesh(per_arm_mesh), "worst_path": best}
        counters: Dict[str, Any] = {}
        for a in CORE.arms_of("keep", SEEDS):
            c = {k: float(sum(rep[d][m]["arms"][a]["keep"][k] for m in meshes)) for k in CORE.KEEP_COLS}
            nodes = float(sum(rep[d][m]["arms"][a]["nodes"] for m in meshes))
            c["rejected_share"] = CORE.rejected_share(c["keep_checks"], c["keep_rejected"])
            c["rebuilt_nodes"] = nodes
            c["rejected_node_share"] = c["keep_rejected_nodes"] / nodes if nodes > 0 else float("nan")
            counters[a] = c
        draws[d] = {"label": dr["label"], "gated": dr["gated"], "meshes": meshes, "path_ids": [dr["ids"][0], dr["ids"][-1]],
                    "families": fams, "keep_counters": counters,
                    "legs": CORE.draw_legs(fams[CORE.GATED_FAMILY]["stats"], TOL_MED, TOL_MESH)}
        for k in ("median", "max_mesh"):
            ctx.metrics[f"draw{d}_keep_tree_{k}_pct"] = round(float(fams["keep"]["stats"][k]), 9)
    path = ctx.stage_dir / "scores.json"
    path.write_text(json.dumps({"draws": draws}, indent=1, default=float), encoding="utf-8")
    stats = {d: {fam: {k: v["families"][fam]["stats"][k] for k in ("median", "median_seed", "max_mesh", "max_mesh_seed")}
                 for fam in CORE.FAMILIES} for d, v in draws.items()}
    (ctx.root / "stats.json").write_text(json.dumps(stats, indent=1, default=float), encoding="utf-8")
    return {"scores": _rel(ctx, path), "stats": "stats.json"}


def _worst_seed_cell(stats: Dict[str, Any], key: str) -> str:
    return f"{_pct(stats[key])} (s{stats[key + '_seed']})"


def body_summary(ctx: Context) -> Dict[str, Any]:
    """Reads scores.json and consistency.json, builds one row per GATED draw with the two tree legs and decides through GateSpec. The
    report leads with the deciding number. A quick run is always INCOMPLETE and prints no decision."""
    if "scores" not in ctx.out or "consistency" not in ctx.out:
        raise Incomplete("INCOMPLETE: the score or the consistency stage has not run")
    sc = _read(ctx, "scores")["draws"]
    cons = _read(ctx, "consistency")
    keep_stats = {d: v["families"][CORE.GATED_FAMILY]["stats"] for d, v in sc.items()}
    rows = CORE.gate_rows(keep_stats, GATED, TOL_MED, TOL_MESH)
    result = GATE_SPEC.evaluate(rows, expected=len(rows) if not _full(ctx) else len(GATED))
    ok = sum(1 for r in rows if all(r[k] for k in CFG["gate_criteria"]))
    verdict = "not judged" if not _full(ctx) else result.verdict
    pass_text = "a pass graduates idea 226, confirmed by idea 227"
    fail_text = "a fail leaves idea 226 a recorded pass that is not a winner"
    lines = [f"# {IDEA.name} - summary ({ctx.mode} run)", "",
             f"Deciding number: keep-better holds the tree leg (worst of 3 seed models: median at most {TOL_MED:g} % worse and no mesh "
             f"more than {TOL_MESH:g} % worse) on {ok} of {len(rows)} gated draws (all must). " + "; ".join(
                 f"{r['unit']}: median {_pct(keep_stats[r['unit'].split(' ', 1)[1]]['median'])}, worst mesh "
                 f"{_pct(keep_stats[r['unit'].split(' ', 1)[1]]['max_mesh'])}" for r in rows) + ".", "",
             f"gate: {GATE}", "", DECLARED, ""]
    lines += ["## Tree cost against the growth rule, per draw (worst of the three seed models; the seed model that gives each number in brackets)", "",
              "| draw | gated | plain picker: median | plain picker: worst mesh | retry net: median | retry net: worst mesh | "
              "keep-better: median | keep-better: worst mesh | keep-better |", "|---|---|---:|---:|---:|---:|---:|---:|---|"]
    for d, v in sc.items():
        f = v["families"]
        leg = v["legs"]
        res = ("pass" if all(leg.values()) else "fail") if v["gated"] else "reported only"
        lines.append(f"| {d} ({v['label']}) | {'GATED' if v['gated'] else 'no'} | "
                     + " | ".join(f"{_worst_seed_cell(f[fam]['stats'], 'median')} | {_worst_seed_cell(f[fam]['stats'], 'max_mesh')}"
                                  for fam in CORE.FAMILIES) + f" | {res} |")
    lines.append("")
    if not _full(ctx):
        lines += ["Decision: not judged (quick run: wiring only, the first 2 meshes of idea 225's draw C, never a result).", ""]
    else:
        lines += [f"Decision: {result.verdict} ({result.detail}).", ""]
    lines += [f"Verdict: {verdict}. What it means: {pass_text}; {fail_text}.", "",
              f"The rule: keep-better has no parameter (plain comparison of the subtree's SAH sum before and after the rebuild); the "
              f"picker is mlp_ratio_h8_k0 at {S['fixed']['tau']:.4f}, three seed models; the retry net is idea 224's (M = {NET[0]:g}, "
              f"K = {NET[1]}, R = {NET[2]}). Nothing is trained, picked or timed here: the time of keep-better was gated on fresh draws "
              "in idea 226 (5.4 to 6.5 % faster on three draws) and is not measured or claimed on these.", ""]
    for d, v in sc.items():
        if not v["gated"]:
            continue
        lines += [f"## Draw {d} ({v['label']}; {len(v['meshes'])} meshes; held path ids {v['path_ids'][0]} to {v['path_ids'][1]})", "",
                  "### Tree cost per mesh against the growth rule (worst of the three seed models on that mesh)", "",
                  "| mesh | plain picker | retry net | keep-better |", "|---|---:|---:|---:|"]
        for m in v["meshes"]:
            lines.append(f"| {m} | " + " | ".join(_pct(v["families"][fam]["worst_mesh"][m]) for fam in CORE.FAMILIES) + " |")
        lines += ["", "### Worst single path (percent worse than the growth rule's tree on that path), per family", "",
                  "| family | worst path | seed model | mesh | path index | paths over the guard |", "|---|---:|---|---|---:|---:|"]
        for fam in CORE.FAMILIES:
            w = v["families"][fam]["worst_path"]
            lines.append(f"| {CORE.FAMILY_LABELS[fam]} | {_pct(w['pct'])} | {w['arm']} | {w['mesh']} | {w['path_index']} | {w['paths_over_limit']} |")
        lines.append("")
    lines += ["## The keep counters per draw (summed over the draw's meshes and paths; from the untimed replay)", "",
              "| draw | arm | rebuilds judged | rejected | share rejected | nodes of rejected rebuilds | share of all rebuilt nodes |",
              "|---|---|---:|---:|---:|---:|---:|"]
    for d, v in sc.items():
        for a, c in v["keep_counters"].items():
            lines.append(f"| {d}{' (gated)' if v['gated'] else ''} | {a} | {c['keep_checks']:.0f} | {c['keep_rejected']:.0f} | "
                         f"{100 * c['rejected_share']:.1f} % | {c['keep_rejected_nodes']:.0f} | {100 * c['rejected_node_share']:.1f} % |")
    lines += ["", f"## Consistency: the replay against what is on record (tolerance {cons['tolerance_pct']:g} points of percent per mesh)", "",
              "| draw | arm | on record as | meshes | median replayed | median on record | largest difference | result |",
              "|---|---|---|---:|---:|---:|---:|---|"]
    for r in cons["rows"]:
        if r["skipped"]:
            lines.append(f"| {r['draw']} | - | - | - | - | - | - | skipped: {r['note']} |")
        else:
            lines.append(f"| {r['draw']} | {r['arm']} | {r['record_arm']} | {r['meshes']} | {_pct(r['median_replayed'])} | "
                         f"{_pct(r['median_recorded'])} | {r['largest_diff']:.4f} | {'ok' if r['ok'] else 'MISMATCH'} |")
    lines += ["", "## Time", "",
              "Nothing is timed here: the tree cost is a deterministic count, replayed once per mesh. The time of keep-better was gated on "
              "fresh draws in idea 226 (5.4 to 6.5 % faster than the growth rule on three draws); it is not measured on these draws.", "",
              "## Run time by stage (seconds)", "", "| stage | seconds |", "|---|---:|"]
    lines += [f"| {k[len('seconds_'):]} | {x} |" for k, x in ctx.out.items() if k.startswith("seconds_")]
    lines += ["", "## Not verified", "",
              "- Time: nothing is timed; see above.",
              "- Rays: none are traced. The tree cost (SAH sum) stands in for traversal cost, as in ideas 205, 214, 217, 221, 224, 225 and 226.",
              "- Drift only, synthetic translation; T100k meshes only; larger meshes not run.",
              "- These draws are not fresh: they are the known-bad ones on purpose, so a pass says keep-better bounds the tree where the plain "
              "picker did not, not that it holds on meshes nobody has looked at.",
              "- The held motion files are read by path and checked against each idea's state file; they are not pinned by sha256 (only the "
              "mesh trees are).",
              "- Idea 217 has no record of this picker family's tree cost on its meshes, so its replay is not cross-checked against a record.",
              "- The worst-model rule takes the largest median and the largest worst mesh over the three seed models, each on its own.", ""]
    report = ctx.stage_dir / "summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:3]))
    if not _full(ctx):
        raise Incomplete("quick run: wiring only, never a verdict")
    return ctx.decide_gate(result, report=str(report.relative_to(ctx.root).as_posix()), note=DECLARED)


def _stage(name: str, body: Callable[[Context], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        limit = float(CFG["stage_limits"][name]["timeout_s"])
        STAGE["end"] = time.time() + limit
        DEADLINE["t"] = STAGE["end"]
        t0 = time.time()
        out = dict(F224.run_timed(name, lambda: body(ctx), limit))
        out[f"seconds_{name}"] = round(time.time() - t0, 1)  # the real time of this stage, for the summary
        return out
    return Stage(name, fn, doc)


STAGES = [
    _stage("source", body_source, "pins, settings equal to idea 226's, arm specs, every motion file checked against the earlier idea's state file"),
    _stage("replay", body_replay, "one untimed replay per draw and mesh, 10 arms; SAH sum per mesh and path"),
    _stage("consistency", body_consistency, "the replay must reproduce the tree cost on record in ideas 221, 224 and 225 (0.01 points)"),
    _stage("score", body_score, "per draw and family: tree cost per mesh, worst of the three seed models, worst path, keep counters"),
    _stage("summary", body_summary, "the tree gate on the 4 gated draws (GateSpec), summary.md"),
]

# a raised time limit keeps finished stages: the stage limits, the per-command limit and any "_" key stay out of the resume fingerprint
_FP_CFG = {k: v for k, v in CFG.items() if k not in ("stage_limits", "command_limit_s") and not str(k).startswith("_")}
PARAMS = Params(common=dict(config=_FP_CFG, seeds=[int(s) for s in SEEDS]),
                full=dict(frames=FRAMES, paths=len(CORE.plan_draws(CFG, True)[0]["ids"]), meshes=12),
                quick=dict(meshes=int(CFG["quick"]["meshes"])))

# Nothing is timed on the hardware here.
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=[])

if __name__ == "__main__":
    PIPE.main()
