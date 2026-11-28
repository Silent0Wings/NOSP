"""
Idea 222: the small sine field (idea 218's 2 x 32 networks) as a small-file variant of winner 183, timed in winner 183's
frame. Plan: .ignore/implementation/plan_222_sine_field_small_file.md. Owner's pick, decision 360 (2026-11-28).

The question: is the small sine file faster or equal to winner 183's atlas in a timed frame, faster than drawing the whole
statue, and smaller in bytes, on fresh views? Skipped triangles, the wrong-pixel match and wrongly hidden cells are
reported only.

NOTHING IS TRAINED HERE. Idea 218's networks, its exported model files (threshold inside), its match thresholds and its
tool are read by path and pinned by sha256 (configs/pins.json, configs/small_file.json). Idea 218's flow is loaded by
path under its own module name (read only) so its view, collision, label, scoring and timing readers are reused, not copied.

Stages, in order:
    source   pins (an empty pin is INCOMPLETE), the tool's pin, the arm list, the stage limits, the seed check against
             idea 218 and the earlier ideas; a full run needs the Turbo power plan
    views    fresh quality and timed views per statue (new seeds); each view is checked apart from every view of winner 183
             and every view of idea 218 (match, quality, timed); the tool's exact labels of the new views
    fresh    skipped triangles and wrong pixels of the atlas and the sine file on the fresh views (reported only)
    parity   the tool's sine arm against the numpy forward pass of idea 218's model file, before any timing
    timing   tool --mode time, arms whole, whole_b, field, field_b, sine, shuffled rounds, GPU timer; Turbo before and after
    shots    tool --mode shots (screenshots of whole, field, sine; read before the result is accepted)
    gate     summary.md, the gate through GateSpec and ctx.decide_gate

    python scripts/run_flow.py --quick     two statues, one seed, short runs: wiring only, ends INCOMPLETE
    python scripts/run_flow.py             the full run
    python scripts/run_flow.py --describe-gate
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import ModuleType
from typing import Any, Callable, Dict, List, Optional, Sequence

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
PLAY = IDEA.parent
for _p in (PLAY / "_shared", SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # noqa: E402  (playground/_shared)
import power_guard as PG  # noqa: E402  (playground/_shared, read only)
import small_file_core as SF  # noqa: E402  (this idea's pure rules)
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402

REPO = fc.REPO
CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "small_file.json").read_text(encoding="utf-8"))
PINS: Dict[str, str] = {k: v for k, v in json.loads((IDEA / CFG["pins"]).read_text(encoding="utf-8")).items()
                        if not k.startswith("_")}


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (read only, by path; a plain import would clash between ideas)."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


F218 = _load("idea218_flow", CFG["idea218"]["flow"])    # idea 218's flow: its readers and checks, never edited
FC, MC, GM, ES, AC, SC = F218.FC, F218.MC, F218.GM, F218.ES, F218.AC, F218.SC
F179 = F218.F179

G = CFG["gate"]
GATE_TEXT: str = G["text"]
GATE_SPEC = GateSpec(
    quantifier=G["quantifier"], at_least=int(G["at_least"]), unit=G["unit"],
    criteria=tuple(Criterion(c["metric"], c["op"], float(c["threshold"])) for c in G["criteria"]),
    quantifier_phrase=G["phrase"], min_units=int(G["of"]),
    baseline="winner 183's atlas field, timed in its frame, against idea 218's small sine file (2 x 32), fresh views",
    model_scored=True, min_views_full=int(G["min_views_full"]), min_seeds_full=int(G["min_seeds_full"]),
    notes="owner's pick, decision 360: a statue passes when its sine / field ratio and upper end are at most 1.015, its sine / "
          "whole ratio and upper end are below 1 and the sine model file is smaller than the atlas file (worst seed); "
          "skipped triangles, the wrong-pixel match and wrongly hidden cells are reported only.")
TOOL = REPO / CFG["tool"]
TOOL_ARGS: Dict[str, Any] = CFG["tool_args"]
ARMS: List[Dict[str, Any]] = list(CFG["arms"])
AA_PAIRS: List[Dict[str, Any]] = list(CFG["aa_pairs"])
GATED_ARMS: List[str] = list(CFG["gated_arms"])
RENDERER = CFG["renderer_required"]
STOP = threading.Event()       # set when a stage passes its limit: a running tool command is ended
VIEW_KINDS = SF.VIEW_KINDS     # ("quality", "timed")


def _p(rel: str) -> Path:
    return REPO / rel


def _rel(path: Path) -> str:
    return F218._rel(Path(path))


def _log(msg: str) -> None:
    print(msg, flush=True)


def _quick(ctx: Context) -> bool:
    return ctx.mode == "quick"


def _key(mesh: str, seed: Any) -> str:
    return f"{mesh}_seed{int(seed)}"


def _per_seed_ids(ctx: Context) -> List[Any]:
    return [(m, int(s)) for m in ctx.p["meshes"] for s in ctx.p["seeds"]]


# -- the files read from idea 218 and winner 183 -----------------------------------------------------------------------

def _view218(mesh: str, kind: str) -> Path:
    return _p(CFG["idea218"]["views_dir"]) / f"{mesh}_{kind}.csv"


def _match218(mesh: str, seed: int) -> Path:
    return _p(CFG["idea218"]["match_dir"]) / f"{_key(mesh, seed)}_match.json"


def _model(mesh: str, seed: int) -> Path:
    return _p(CFG["idea218"]["models_dir"]) / f"{_key(mesh, seed)}.sine.x218"


def _net_files(mesh: str, seed: int) -> List[Path]:
    root = _p(CFG["idea218"]["networks_root"]) / mesh / f"seed{int(seed)}"
    return [root / "sine.npz", root / "meta.json"]


def _atlas(mesh: str, seed: int) -> Path:
    return F218._atlas(mesh, seed)


def _read_files(ctx: Context) -> List[Path]:
    """Every file of idea 218 and winner 183 this run reads (each must be pinned)."""
    out: List[Path] = []
    for m in ctx.p["meshes"]:
        out += [F218._ref_views(m, "train"), F218._ref_views(m, "held")] + [_view218(m, k) for k in ("match", "quality", "timed")]
        for s in ctx.p["seeds"]:
            out += [_atlas(m, int(s)), _match218(m, int(s)), _model(m, int(s))] + _net_files(m, int(s))
    return out


# -- the tool: every command has a timeout and a stall watch ----------------------------------------------------------

def _kill(proc: subprocess.Popen) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    try:
        proc.kill()
    except OSError:
        pass


def _run_tool(mode: str, args: Sequence[Any], log: Path) -> str:
    """One call of idea 218's tool: output to `log`, the command's own timeout (configs/small_file.json command_limits), a
    stall watch and the stage's stop flag. Exit 3 (battery) and exit 5 (OpenGL below 4.3) are INCOMPLETE; any other
    non-zero exit is a failed step."""
    cmd = [str(TOOL), "--mode", mode, *[str(a) for a in args]]
    timeout_s = float(CFG["command_limits"][mode]["timeout_seconds"])
    stall_s = float(CFG["stall_seconds"])
    fc._record_binary(cmd[0])
    _log("$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
    log.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open(log, "wb") as fh:
        try:
            proc = subprocess.Popen(cmd, cwd=str(REPO), stdout=fh, stderr=subprocess.STDOUT)
        except OSError as exc:
            raise fc.StepFailed(f"cannot launch {cmd[0]}: {exc}") from exc
        last, moved = -1, time.time()
        while proc.poll() is None:
            time.sleep(1.0)
            now = time.time()
            size = log.stat().st_size
            if size != last:
                last, moved = size, now
            why = None
            if STOP.is_set():
                why = "the stage passed its time limit"
            elif now - t0 > timeout_s:
                why = f"timeout after {timeout_s:.0f} s"
            elif now - moved > stall_s:
                why = f"stall: no new output for {stall_s:.0f} s"
            if why is not None:
                _kill(proc)
                raise fc.StepFailed(f"{why}: tool --mode {mode} ({log.name})")
    text = log.read_bytes().decode("utf-8", errors="replace")
    tail = "\n".join(text.strip().splitlines()[-8:])
    if tail:
        _log(tail)
    _log(f"  -> exit {proc.returncode} ({time.time() - t0:.1f}s)")
    if proc.returncode == 3:
        raise Incomplete("INCOMPLETE: the tool refused to time on battery power (plug in)")
    if proc.returncode == 5:
        raise Incomplete("INCOMPLETE: BLOCKED: the tool needs OpenGL 4.3")
    if proc.returncode != 0:
        raise fc.StepFailed(f"tool --mode {mode} failed with exit {proc.returncode} (log {_rel(log)})")
    return text


def _tool_mesh_args(mesh: str) -> List[str]:
    t = TOOL_ARGS
    return ["--mesh", str(REPO / CFG["mesh_files"][mesh]), "--cluster", str(int(t["cluster"])), "--width", str(int(t["width"])),
            "--height", str(int(t["height"])), "--zone-deg", str(t["zone_deg"]), "--shells-per-octave", str(t["shells_per_octave"]),
            "--score-pass", str(t["score_pass"])]


def _time_args(warmup: int, repeats: int, order_seed: int) -> List[str]:
    t = TOOL_ARGS
    return ["--frames", str(int(t["frames"])), "--path-amp", str(t["path_amp_deg"]), "--warmup", str(int(warmup)),
            "--repeats", str(int(repeats)), "--order-seed", str(int(order_seed)), "--stats-stride", str(int(t["stats_stride"]))]


def _require_turbo(ctx: Context) -> Dict[str, Any]:
    try:
        return PG.require_turbo("quick" if _quick(ctx) else "full")
    except PG.PowerPlanError as exc:
        raise Incomplete(f"INCOMPLETE: the power plan is not Turbo: {exc}") from exc


def _plan_of(g: Dict[str, Any]) -> Dict[str, Any]:
    return {k: g.get(k) for k in ("ok", "plan", "override") if k in g}


# -- stage wrappers: a time limit per stage; a pure-rule ValueError is a failed step ----------------------------------

def with_timeout(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    box: Dict[str, Any] = {}
    STOP.clear()

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:  # noqa: BLE001  re-raised in the caller's thread
            box["exc"] = exc

    th = threading.Thread(target=target, name=f"stage-{name}", daemon=True)
    th.start()
    th.join(timeout_s)
    if th.is_alive():
        STOP.set()                    # a running tool command sees the flag and is ended
        th.join(30.0)
        raise fc.StepFailed(f"timeout: stage {name} passed its {timeout_s:.0f} s limit")
    if "exc" in box:
        raise box["exc"]
    return box["out"]


def _stage(name: str, body: Callable[[Context], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        limit = float(CFG["stage_limits"][name]["timeout_seconds"])
        t0 = time.time()

        def run() -> Dict[str, Any]:
            try:
                return body(ctx)
            except ValueError as exc:
                raise fc.StepFailed(f"a pure rule rejected its input: {exc}") from exc
        out = dict(with_timeout(name, run, limit))
        out[f"seconds_{name}"] = round(time.time() - t0, 1)        # the real time of this stage, for the summary
        return out
    return Stage(name, fn, doc)


# -- source -----------------------------------------------------------------------------------------------------------

def _seed_check() -> Dict[str, Any]:
    """The new seeds against idea 218's (exact) and against the earlier ideas' (idea 218's wide superset)."""
    v = CFG["views"]
    c218 = F218.CFG
    used = SF.used_view_seeds(v["seed_base"], len(CFG["meshes"]), len(v["shells_units"]), v["round_order_seed_base"],
                              len(CFG["seeds"]), v["bootstrap_seed"])
    earlier: Dict[str, List[int]] = {}
    u218 = MC.used_view_seeds(len(c218["meshes"]), len(c218["views"]["shells_units"]), len(c218["seeds"]))
    earlier["idea 218 used seeds"] = [int(s) for vals in u218.values() for s in vals]
    earlier["idea 218 config numbers (+ statue, + shell)"] = MC.earlier_seeds(
        MC.collect_seed_values(c218), statues=len(c218["meshes"]), shells=len(c218["views"]["shells_units"]), statue_step=1)
    bases: List[int] = []
    offsets: List[int] = []
    read = []
    for src in CFG["earlier_seed_sources"]:
        path = _p(src["file"])
        if not path.is_file():
            raise Incomplete(f"INCOMPLETE: a seed source of an earlier idea is missing: {src['file']}")
        cfg = F218._load_config(path)
        vals = MC.collect_seed_values(cfg)
        bases += vals
        if isinstance(cfg, dict) and isinstance(cfg.get("view_seed_offset"), int):
            offsets.append(int(cfg["view_seed_offset"]))
        read.append({"idea": src["idea"], "file": src["file"], "seed_values": len(vals)})
    earlier["ideas 179, 183, 190, 204 (superset)"] = MC.earlier_seeds(bases, offsets=offsets or (0,),
                                                                     model_seeds=[int(s) for s in CFG["seeds"]])
    problems = SF.seed_problems(used, earlier)
    if problems:
        raise fc.StepFailed("a new view seed clashes (the main session scans and replaces the seeds offline): "
                            + "; ".join(problems))
    return {"used": used, "earlier_sources": read, "clashes": 0}


def _same_settings_as_218() -> List[str]:
    c = F218.CFG

    def clean(x: Any) -> Any:                       # keys that start with "_" are notes
        return {k: v for k, v in x.items() if not str(k).startswith("_")} if isinstance(x, dict) else x
    out = [f"{k} differs from idea 218's" for k in ("meshes", "seeds", "tool", "mesh_files", "tool_args", "renderer_required")
           if clean(CFG[k]) != clean(c[k])]
    out += [f"views.{k} differs from idea 218's" for k in ("shells_units", "fovy", "collision_deg", "collision_log_distance")
            if CFG["views"][k] != c["views"][k]]
    out += [f"parity.{k} differs from idea 218's" for k in ("max_abs_score", "max_differing_cells_share")
            if CFG["parity"][k] != c["parity"][k]]
    if int(CFG["views"]["timed_views"]) != int(c["views"]["timed_views"]):
        out.append("timed_views differs from idea 218's")
    if (REPO / CFG["parent_183"]).resolve() != F218.REF183.resolve():
        out.append("parent_183 is not the record idea 218 reads")
    if [int(h) for h in F218.SMALL["hidden"]] != [int(CFG["hidden"])] * 2:
        out.append("hidden width differs from idea 218's small network")
    return out


def body_source(ctx: Context) -> Dict[str, Any]:
    if G["phrase"] not in GATE_TEXT:
        raise fc.StepFailed("configs/small_file.json: the gate phrase is not in the gate text")
    problems = (SF.arm_problems([a["name"] for a in ARMS]) + SF.limit_problems(CFG["stage_limits"])
                + SF.limit_problems(CFG["command_limits"]) + SF.stage_problems([s.name for s in STAGES])
                + _same_settings_as_218())
    if problems:
        raise fc.StepFailed("setup problems: " + "; ".join(problems))
    AC.check_arms(ARMS, AA_PAIRS, GATED_ARMS)
    AC.shot_arms(ARMS, CFG["shot_arms"])
    seeds = _seed_check()
    meshes = list(ctx.p["meshes"])
    pins = {k: v for k, v in PINS.items() if any(m in k for m in meshes)}
    unpinned = sorted({_rel(p) for p in _read_files(ctx)} - set(PINS))
    if unpinned:
        raise fc.StepFailed(f"{len(unpinned)} input(s) are read but not pinned, for example {unpinned[:3]}")
    if not str(CFG["tool_sha256"]).strip():
        raise Incomplete("INCOMPLETE: the tool's sha256 pin is empty (configs/small_file.json, a TODO for the main session)")
    empty = sorted(k for k, v in pins.items() if not str(v).strip())
    if empty:
        raise Incomplete(f"INCOMPLETE: the run is not set up: {len(empty)} pin(s) empty in configs/pins.json, for example "
                         + "; ".join(empty[:3]))
    for rel, want in pins.items():
        if not _p(rel).is_file():
            raise fc.StepFailed(f"pinned input is missing: {rel}")
        if fc.sha256_file(_p(rel)) != want:
            raise fc.StepFailed(f"pinned input changed: {rel}")
    if not TOOL.is_file():
        raise Incomplete(f"INCOMPLETE: the tool is not built: {CFG['tool']} (idea 218's cpp/build_tool.bat)")
    if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
        raise fc.StepFailed("the tool's sha256 differs from its pin")
    for m in meshes:
        if not (REPO / CFG["mesh_files"][m]).is_file():
            raise Incomplete(f"INCOMPLETE: the mesh file is missing: {CFG['mesh_files'][m]}")
    power = None if _quick(ctx) else _plan_of(_require_turbo(ctx))     # a full run is blocked when the plan is not Turbo
    borrowed = {rel: fc.sha256_file(REPO / rel) for rel in sorted(
        _rel(Path(m.__file__)) for m in (F218, FC, MC, GM, ES, AC, SC, F179) if getattr(m, "__file__", None))}
    return {"source": {"borrowed_scripts_sha256": borrowed, "pins_checked": len(pins) + 1, "meshes": meshes, "seeds": list(ctx.p["seeds"]), "tool": CFG["tool"],
                       "tool_sha256": CFG["tool_sha256"], "no_training": True, "arms": [a["name"] for a in ARMS],
                       "seed_check": seeds, "power": power}}


# -- views and their labels --------------------------------------------------------------------------------------------

def _view_counts(ctx: Context) -> Dict[str, int]:
    src = CFG["quick"] if _quick(ctx) else CFG["views"]
    return {k: int(src[f"{k}_views"]) for k in VIEW_KINDS}


def body_views(ctx: Context) -> Dict[str, Any]:
    sizes = _view_counts(ctx)
    v = CFG["views"]
    tool_cluster = str(int(TOOL_ARGS["cluster"]))
    out: Dict[str, Any] = {}
    labels: Dict[str, Any] = {}
    for m in ctx.p["meshes"]:
        info = F218._tool_json(_run_tool("info", ["--mesh", str(REPO / CFG["mesh_files"][m]), "--cluster", tool_cluster],
                                         ctx.stage_dir / "logs" / f"info_{m}.log"))
        rig = np.asarray(info["rig"], np.float64)
        unit = float(info["unit"])
        tol = 1.0e-5 * max(1.0, unit)
        for seed in ctx.p["seeds"]:
            model = FC.read_field(_atlas(m, int(seed)))
            if model.kind != FC.KIND_ATLAS or int(model.units) != int(info["units"]):
                raise fc.StepFailed(f"{m} seed {seed}: the atlas is not an atlas of this mesh's {info['units']} cells")
            if np.abs(np.asarray(model.centre) - rig).max() > tol or abs(float(model.radius) - unit) > tol:
                raise fc.StepFailed(f"{m} seed {seed}: the atlas's frame is not the tool's frame of this mesh")
        # every old view, in two groups so the report can say which group a near miss belongs to
        old183 = np.concatenate([FC.read_views_csv(F218._ref_views(m, "train")), FC.read_views_csv(F218._ref_views(m, "held"))],
                                axis=0) - rig[None, :]
        old218 = np.concatenate([FC.read_views_csv(_view218(m, k)) for k in ("match", "quality", "timed")], axis=0) - rig[None, :]
        k = list(CFG["meshes"]).index(m)
        shells = [float(s) * unit for s in v["shells_units"]]
        out[m] = {"rig": rig.tolist(), "unit": unit, "triangles": int(info["triangles"]), "units": int(info["units"]),
                  "renderer": str(info.get("renderer", "")), "sets": {}}
        labels[m] = {}
        new_rel: List[np.ndarray] = []
        for kind in VIEW_KINDS:
            seed = SF.view_seed(v["seed_base"], kind, k)
            eyes = FC.split_shell_views(sizes[kind], shells, rig, 1.0, seed)       # idea 179's drawing, by path
            if not MC.fresh_view_ok(eyes.shape[0], sizes[kind]):
                raise fc.StepFailed(f"{m} {kind}: {eyes.shape[0]} views made, {sizes[kind]} planned")
            path = FC.write_views_csv(ctx.stage_dir / "views" / f"{m}_{kind}.csv", eyes, rig, float(v["fovy"]))
            rel = FC.read_views_csv(path) - rig[None, :]                           # the eyes the tool reads (9 digits)
            groups = {"winner 183": old183, "idea 218": old218,
                      "the other new set": np.concatenate(new_rel, axis=0) if new_rel else np.zeros((0, 3))}
            rec: Dict[str, Any] = {"csv": _rel(path), "views": int(rel.shape[0]), "seed": seed, "collisions": {}, "nearest_deg": {}}
            for gname, other in groups.items():
                hits = MC.collisions(rel, other, float(v["collision_deg"]), float(v["collision_log_distance"]))
                if not MC.within_collision_limit(hits):
                    raise fc.StepFailed(f"{m} {kind}: {len(hits)} new view(s) lie on a view of {gname} (first pairs {hits[:3]}); "
                                        "the seeds must change before any label is read")
                rec["collisions"][gname] = 0
                rec["nearest_deg"][gname] = MC.nearest_angle_deg(rel, other, float(v["collision_log_distance"]))
            new_rel.append(rel)
            out[m]["sets"][kind] = rec
        for kind in VIEW_KINDS:
            rec = out[m]["sets"][kind]
            prefix = ctx.stage_dir / "labels" / m / kind
            prefix.parent.mkdir(parents=True, exist_ok=True)
            j = F218._tool_json(_run_tool("labels", [*_tool_mesh_args(m), "--poses", str(_p(rec["csv"])), "--out", str(prefix)],
                                          ctx.stage_dir / "logs" / f"labels_{m}_{kind}.log"))
            if int(j["views"]) != int(rec["views"]):
                raise fc.StepFailed(f"{m} {kind}: the labels have {j['views']} views, planned {rec['views']}")
            if int(j["units"]) != int(out[m]["units"]):
                raise fc.StepFailed(f"{m} {kind}: the labels have {j['units']} cells, the mesh {out[m]['units']}")
            if RENDERER not in str(j.get("renderer", "")) and not _quick(ctx):
                raise Incomplete(f"INCOMPLETE: the renderer is not the {RENDERER}: {j.get('renderer')}")
            labels[m][kind] = {"prefix": _rel(prefix), "units": int(j["units"]), "renderer": str(j.get("renderer", ""))}
    return {"views": out, "labels": labels}


# -- fresh (reported only) ----------------------------------------------------------------------------------------------

def body_fresh(ctx: Context) -> Dict[str, Any]:
    dev = F218._device()                       # CUDA or INCOMPLETE: the network is scored on the GPU, where the frame uses it
    mc = CFG["match"]
    out: Dict[str, Any] = {}
    for m, seed in _per_seed_ids(ctx):
        key = _key(m, seed)
        tau = float(json.loads(_match218(m, seed).read_text(encoding="utf-8"))["sine_tau"])    # idea 218's threshold
        model = FC.read_field(_atlas(m, seed))
        layers, planar, w0 = F218._net(m, seed, "small")
        per: Dict[str, Any] = {}
        pooled: Dict[str, Dict[str, List[float]]] = {"atlas": {}, "sine": {}}
        for kind in VIEW_KINDS:
            lab = F218._labels_of(ctx, m, kind)
            F218._check_units(model, lab, key)
            f_atlas, xn = F218._atlas_f(model, lab)
            arms = {"atlas": F218._arm_numbers(f_atlas, float(model.tau), lab),
                    "sine": F218._arm_numbers(F218._sine_f(layers, planar, w0, xn, lab, model, dev), tau, lab)}
            for arm, nums in arms.items():
                for name, vals in nums.items():
                    pooled[arm].setdefault(name, []).extend(vals)
            a, s = F218._fold(arms["atlas"]), F218._fold(arms["sine"])
            per[kind] = {"atlas": a, "sine": s, "holds": MC.holds_on_fresh(s["wrong_px"], a["wrong_px"], mc["holds_median_tol_pts"],
                                                                             mc["holds_p95_tol_pts"]),
                         "extra_skip_pp": 100.0 * (s["skipped_median"] - a["skipped_median"])}
        a, s = F218._fold(pooled["atlas"]), F218._fold(pooled["sine"])
        per["fresh"] = {"atlas": a, "sine": s, "holds": MC.holds_on_fresh(s["wrong_px"], a["wrong_px"], mc["holds_median_tol_pts"],
                                                                            mc["holds_p95_tol_pts"]),
                        "extra_skip_pp": 100.0 * (s["skipped_median"] - a["skipped_median"]),
                        "sine_tau": tau, "atlas_tau": float(model.tau)}
        out[key] = per
        F218._json_dump(ctx.stage_dir / f"{key}_fresh.json", per)
    return {"fresh": out}


# -- parity: the tool's sine arm against numpy, before any timing ------------------------------------------------------

def _close(a: float, b: float, rel: float = 1.0e-5) -> bool:
    return abs(float(a) - float(b)) <= rel * max(1.0, abs(float(b)))


def body_parity(ctx: Context) -> Dict[str, Any]:
    pc = CFG["parity"]
    n_par = int(CFG["quick"]["parity_views"]) if _quick(ctx) else int(pc["views"])
    tol, share = float(pc["max_abs_score"]), float(pc["max_differing_cells_share"])
    models: Dict[str, Any] = {}
    predictions: List[Dict[str, Any]] = []
    for m in ctx.p["meshes"]:
        lab = F218._labels_of(ctx, m, "quality")
        n_views = int(lab.pixels.shape[0])
        pick = sorted(set(np.linspace(0, n_views - 1, min(n_par, n_views)).round().astype(int).tolist()))
        rows = ctx.stage_dir / "parity" / f"{m}_rows.txt"
        rows.parent.mkdir(parents=True, exist_ok=True)
        rows.write_text("".join(f"{int(i)}\n" for i in pick), encoding="utf-8")
        for seed in ctx.p["seeds"]:
            seed = int(seed)
            key = _key(m, seed)
            model = FC.read_field(_atlas(m, seed))
            F218._check_units(model, lab, key)
            path = _model(m, seed)
            mdl = ES.unpack_model(path.read_bytes())          # idea 218's file, already pinned: it is not exported again
            tau218 = float(json.loads(_match218(m, seed).read_text(encoding="utf-8"))["sine_tau"])
            bad: List[str] = []
            if int(mdl["hidden"]) != int(CFG["hidden"]):
                bad.append(f"width {mdl['hidden']}")
            if int(mdl["units"]) != int(model.units) or int(mdl["units_crc"]) != (int(model.units_crc) & 0xFFFFFFFF):
                bad.append("cells")
            if not _close(mdl["tau"], tau218, float(pc["tau_tolerance"])):
                bad.append(f"threshold {mdl['tau']} against idea 218's match file {tau218}")
            if not (_close(mdl["radius"], float(model.radius)) and all(_close(a, b) for a, b in zip(mdl["centre"], model.centre))
                    and _close(mdl["rho_min"], float(model.rho_min)) and _close(mdl["rho_max"], float(model.rho_max))):
                bad.append("frame or distance range")
            if bad:
                raise fc.StepFailed(f"{key}: idea 218's model file does not fit its inputs: {', '.join(bad)}")
            xn = FC.normalized_points(lab.points, mdl["centre"], mdl["radius"])
            om, rh = FC.view_terms(lab.eyes[pick], mdl["centre"], mdl["radius"])
            ref = ES.forward(mdl, xn, om, rh)
            prefix = ctx.stage_dir / "parity" / key
            j = F218._tool_json(_run_tool("sine_scores", [*_tool_mesh_args(m), "--poses", str(_p(ctx.out["views"][m]["sets"]["quality"]["csv"])),
                                                          "--rows", str(rows), "--model", str(path), "--out", str(prefix)],
                                          ctx.stage_dir / "logs" / f"sine_scores_{key}.log"))
            if not j.get("ok") or int(j.get("fallback_views", 1)) != 0 or int(j.get("views", 0)) != len(pick):
                raise fc.StepFailed(f"{key}: the tool's own check of the sine arm did not hold: {json.dumps(j)}")
            got, drawn = ES.read_scores(prefix, len(pick), int(xn.shape[0]))
            par = ES.parity(ref, got, float(mdl["tau"]), tol, drawn)
            if not ES.parity_ok(par, tol, share):
                raise fc.StepFailed(f"{key}: setup fault: the tool's sine scores differ from the numpy forward pass of the "
                                    f"model file (largest difference {par['max_abs']:.3g}, limit {tol}; cells with another answer "
                                    f"{100.0 * par['differing_share']:.4f} %, limit {100.0 * share:.2f} %). Nothing is timed.")
            if int(j.get("hidden", mdl["hidden"])) != int(mdl["hidden"]):
                raise fc.StepFailed(f"{key}: the tool read a network of width {j.get('hidden')}, the file holds {mdl['hidden']}")
            predictions.append({"model": _rel(path), "model_sha256": fc.sha256_file(path), "network_set": "idea 218 small (2 x 32)",
                                "source_network": _rel(_net_files(m, seed)[0]),
                                "source_network_sha256": fc.sha256_file(_net_files(m, seed)[0])})
            models[key] = {"model": _rel(path), "bytes": int(path.stat().st_size), "atlas_bytes": int(_atlas(m, seed).stat().st_size),
                           "tau": float(mdl["tau"]), "hidden": int(mdl["hidden"]), "parity": par, "parity_views": pick,
                           "tool_gpu_against_cpu_max_abs": float(j["max_abs_err_gpu_vs_cpu"])}
    return {"parity": {"models": models}, "prediction_provenance": predictions}


# -- timing -----------------------------------------------------------------------------------------------------------

def _arm_files(m: str, seed: int) -> Dict[str, Optional[str]]:
    return {"atlas": str(_atlas(m, seed)), "sine": str(_model(m, seed)), "exact_mask": None, "wide_mask": None}


def body_timing(ctx: Context) -> Dict[str, Any]:
    before = _require_turbo(ctx)
    warm, reps = ((int(CFG["quick"]["warmup"]), int(CFG["quick"]["repeats"])) if _quick(ctx)
                  else (int(TOOL_ARGS["warmup"]), int(TOOL_ARGS["repeats"])))
    out: Dict[str, Any] = {}
    for m in ctx.p["meshes"]:
        n_views = int(ctx.out["views"][m]["sets"]["timed"]["views"])
        tris = int(ctx.out["views"][m]["triangles"])
        for si, seed in enumerate(ctx.p["seeds"]):
            seed = int(seed)
            key = _key(m, seed)
            specs = AC.arm_specs(ARMS, _arm_files(m, seed), si == 0)
            names = [n for n, _ in specs]
            prefix = ctx.stage_dir / "timing" / key
            prefix.parent.mkdir(parents=True, exist_ok=True)
            order = SF.round_order_seed(CFG["views"]["round_order_seed_base"], si)
            text = _run_tool("time", [*_tool_mesh_args(m), "--poses", str(_p(ctx.out["views"][m]["sets"]["timed"]["csv"])),
                                      *AC.spec_args(specs), *_time_args(warm, reps, order), "--out", str(prefix)],
                             ctx.stage_dir / "logs" / f"time_{key}.log")
            ms = F218._lines(text, "TIME_MS")
            if len(ms) != 1:
                raise fc.StepFailed(f"{key}: expected one TIME_MS line, found {len(ms)}")
            run = F218._read_samples(Path(f"{prefix}_samples.csv"))
            stats = F218._read_stats(Path(f"{prefix}_stats.csv"), tris)
            if RENDERER not in run["meta"].get("renderer", "") and not _quick(ctx):
                raise Incomplete(f"INCOMPLETE: {key}: rendered on {run['meta'].get('renderer', '?')}, not the {RENDERER}")
            if int(float(run["meta"].get("triangles", -1))) != tris:
                raise fc.StepFailed(f"{key}: the timed mesh has {run['meta'].get('triangles')} triangles, the views stage read {tris}")
            short = GM.rounds_complete(run["rows"], names, n_views, reps)
            if short:
                raise fc.StepFailed(f"{key}: the timed rows do not match the views and rounds for {', '.join(short)}")
            unusable = [n for n in names if run["arms"].get(n, {}).get("usable") != "1"]
            if unusable:
                raise Incomplete(f"INCOMPLETE: {key}: a model was not usable and its arm drew the whole statue ({', '.join(unusable)})")
            fallen = [n for n in GATED_ARMS if stats.get(n, {}).get("fallback_frames", 0.0) > 0]
            if fallen:
                raise Incomplete(f"INCOMPLETE: {key}: fallback frames in a gated arm ({', '.join(fallen)})")
            frames = GM.rows_to_frames(run["rows"])
            per_view = {part: GM.per_view_median(frames[part]) for part in frames}
            out[key] = {"arms": names, "per_view_frame_ns": per_view["frame"], "parts": {n: GM.time_parts(per_view, n) for n in names},
                        "stats": {n: stats[n] for n in names if n in stats}, "triangles": tris,
                        "units": int(ctx.out["views"][m]["units"]), "views": n_views, "repeats": reps, "warmup": warm,
                        "rounds_ms": float(F218._kv(ms[0])["rounds"]), "order_seed": order,
                        "renderer": run["meta"].get("renderer", ""), "power": run["meta"].get("power", ""),
                        "score_pass": run["meta"].get("score_pass", ""),
                        "samples": _rel(Path(f"{prefix}_samples.csv")), "stats_file": _rel(Path(f"{prefix}_stats.csv"))}
    after = _require_turbo(ctx)
    if _plan_of(before) != _plan_of(after):
        raise Incomplete(f"INCOMPLETE: the power plan changed during the timing ({_plan_of(before)} then {_plan_of(after)}); "
                         "nothing is claimed")
    return {"timing": out, "power_plan": {"before": _plan_of(before), "after": _plan_of(after)}}


# -- shots ------------------------------------------------------------------------------------------------------------

def body_shots(ctx: Context) -> Dict[str, Any]:
    n = int(CFG["quick"]["shots_views"]) if _quick(ctx) else int(CFG["shots_views"])
    arms = AC.shot_arms(ARMS, CFG["shot_arms"])
    out: Dict[str, Any] = {}
    for m in ctx.p["meshes"]:
        seed = int(ctx.p["seeds"][0])
        key = _key(m, seed)
        n_views = int(ctx.out["views"][m]["sets"]["timed"]["views"])
        pick = sorted(set(np.linspace(0, n_views - 1, min(n, n_views)).round().astype(int).tolist()))
        rows = ctx.stage_dir / "shots" / f"{key}_rows.txt"
        rows.parent.mkdir(parents=True, exist_ok=True)
        rows.write_text("".join(f"{int(i)}\n" for i in pick), encoding="utf-8")
        prefix = ctx.stage_dir / "shots" / key
        specs = AC.arm_specs(arms, _arm_files(m, seed), True)
        text = _run_tool("shots", [*_tool_mesh_args(m), "--poses", str(_p(ctx.out["views"][m]["sets"]["timed"]["csv"])),
                                   "--rows", str(rows), *AC.spec_args(specs), "--out", str(prefix)],
                         ctx.stage_dir / "logs" / f"shots_{key}.log")
        shots = [F218._kv(ln) for ln in F218._lines(text, "SHOT")]
        if not shots:
            raise fc.StepFailed(f"{key}: the tool wrote no picture")
        out[key] = {"shots": [{"arm": s.get("arm"), "view": s.get("view"), "covered_px": int(s.get("covered_px", 0)),
                               "differing_px": int(s.get("differing_px", 0)), "fallback": s.get("fallback"),
                               "file": _rel(Path(s.get("file", "")))} for s in shots],
                    "views": pick, "read_before_accepting": True}
    return {"shots": out}


# -- gate and summary -------------------------------------------------------------------------------------------------

def _us(ns: Optional[float]) -> str:
    return "n/a" if ns is None else f"{float(ns) / 1000.0:.1f}"


def _pct(x: float, nd: int = 2) -> str:
    return f"{100.0 * float(x):.{nd}f} %"


def _statue_cells(ctx: Context, m: str, quick: bool) -> Dict[str, Any]:
    B = int(CFG["statistics"]["bootstrap_resamples"])
    bseed = int(CFG["views"]["bootstrap_seed"])
    per_field: Dict[str, List[float]] = {}
    per_whole: Dict[str, List[float]] = {}
    pooled: Dict[str, List[float]] = {p["twin"]: [] for p in AA_PAIRS}
    skip_s: Dict[str, float] = {}
    skip_a: Dict[str, float] = {}
    sine_bytes: Dict[str, int] = {}
    atlas_bytes: Dict[str, int] = {}
    for seed in ctx.p["seeds"]:
        s = str(int(seed))
        pv = ctx.out["timing"][_key(m, seed)]["per_view_frame_ns"]
        per_field[s] = GM.ratios(pv["sine"], pv["field"])
        per_whole[s] = GM.ratios(pv["sine"], pv["whole"])
        for p in AA_PAIRS:
            pooled[p["twin"]] += GM.ratios(pv[p["twin"]], pv[p["base"]])
        fr = ctx.out["fresh"][_key(m, seed)]["fresh"]
        skip_s[s], skip_a[s] = float(fr["sine"]["skipped_median"]), float(fr["atlas"]["skipped_median"])
        e = ctx.out["parity"]["models"][_key(m, seed)]
        sine_bytes[s], atlas_bytes[s] = int(e["bytes"]), int(e["atlas_bytes"])
    expect = None if quick else int(G["min_seeds_full"])
    cell_f = GM.seed_cell(per_field, B, bseed, f"sine_over_field|{m}", expect)
    cell_w = GM.seed_cell(per_whole, B, bseed, f"sine_over_whole|{m}", expect)
    fcell = SF.file_cell(sine_bytes, atlas_bytes)
    aa: Dict[str, Any] = {}
    for p in AA_PAIRS:
        half = 1.0e9 if p.get("max_halfwidth") is None else float(p["max_halfwidth"])
        aa[p["twin"]] = F179.aa_check({m: pooled[p["twin"]]}, B, bseed, float(p["max_error"]), half)[m]
    return {"row": SF.statue_row(m, cell_f, cell_w, fcell), "sine_over_field": cell_f, "sine_over_whole": cell_w,
            "file": fcell, "aa": aa, "extra_skip_reported": GM.extra_skip_pp(skip_s, skip_a)}


def _summary_lines(ctx: Context, cells: Dict[str, Any], rows: List[Dict[str, Any]], quick: bool) -> List[str]:
    seed0 = int(ctx.p["seeds"][0])
    L: List[str] = ["# Idea 222: the small sine file against winner 183's atlas, timed in winner 183's frame", "",
                    f"Gate: {GATE_TEXT}", "", "The deciding table comes first; every other table is reported only.", "",
                    "## 1. The gate (worst seed per statue, fresh views)", "",
                    "| statue | sine / field (worst seed) | upper end | sine / whole | upper end | sine file (bytes) | atlas file (bytes) | "
                    "times smaller | result |", "|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for r in rows:
        f = cells[r["unit"]]["file"]
        L.append(f"| {r['unit']} | {r['ratio_median']:.4f} | {r['ratio_upper']:.4f} | {r['whole_ratio_median']:.4f} | "
                 f"{r['whole_ratio_upper']:.4f} | {f['sine_bytes']} | {f['atlas_bytes']} | {f['times_smaller']:.0f} | "
                 f"{'pass' if SF.passes_gate(r) else 'fail'} |")
    L += ["", f"A statue passes when sine / field and its upper end are at most {SF.UPPER_LIMIT}, sine / whole and its upper end "
              "are below 1, and the sine file is smaller than the atlas file. The file size is the model file only (both arms "
              "share the mesh and cell data). Passing statues: "
              f"{SF.count_passing(rows)} of {len(rows)}.", "",
          "## 2. Controls and checks (a broken one ends the run INCOMPLETE, never FAIL)", "",
          "| statue | twin | mean ratio | error | half-width | holds |", "|---|---|---:|---:|---:|---|"]
    for m in ctx.p["meshes"]:
        for p in AA_PAIRS:
            a = cells[m]["aa"][p["twin"]]
            L.append(f"| {m} | {p['twin']} / {p['base']} | {a['ratio']:.5f} | {a['aa_abs_error']:.5f} | {a['aa_halfwidth']:.5f} | "
                     f"{'yes' if a['ok'] else 'NO'} |")
    pw = ctx.out.get("power_plan", {})
    L += ["", f"- Power plan before the timing: {pw.get('before')}; after: {pw.get('after')}.",
          f"- Pins checked: {ctx.out['source']['pins_checked']} (idea 218's tool, views, match files, model files, networks; "
          "winner 183's views and atlas files). Nothing is trained or exported again.",
          "- New views apart from every view of winner 183, of idea 218's match, quality and timed sets, and of the other new set "
          "(0 collisions at 0.05 degrees and 0.05 log distance); nearest other view in degrees:", "",
          "| statue | set | views | seed | nearest winner 183 | nearest idea 218 | nearest other new set |", "|---|---|---:|---:|---:|---:|---:|"]
    for m in ctx.p["meshes"]:
        for kind in VIEW_KINDS:
            s = ctx.out["views"][m]["sets"][kind]
            nd = s["nearest_deg"]
            L.append(f"| {m} | {kind} | {s['views']} | {s['seed']} | {nd['winner 183']:.3f} | {nd['idea 218']:.3f} | "
                     f"{nd['the other new set']:.3f} |")
    L += ["", "- The tool's sine arm against numpy (before any timing):", "",
          "| statue | seed | largest score difference (GPU FP32 against numpy) | cells with another answer | tool: GPU against its CPU mirror |",
          "|---|---:|---:|---:|---:|"]
    for m, seed in _per_seed_ids(ctx):
        e = ctx.out["parity"]["models"][_key(m, seed)]
        L.append(f"| {m} | {seed} | {e['parity']['max_abs']:.2e} | {e['parity']['differing_cells']} of {e['parity']['cells']} | "
                 f"{e['tool_gpu_against_cpu_max_abs']:.2e} |")
    L += ["", "## 3. Reported only: skipped triangles, wrong pixels, wrongly hidden cells (fresh quality and timed views together)", "",
          "| statue | seed | atlas skipped | sine skipped | difference (points) | atlas wrong px median / p95 | sine wrong px median / p95 | "
          "match holds | atlas wrongly hidden cells (median) | sine wrongly hidden cells (median) |",
          "|---|---:|---:|---:|---:|---|---|---|---:|---:|"]
    for m, seed in _per_seed_ids(ctx):
        fr = ctx.out["fresh"][_key(m, seed)]["fresh"]
        a, s, h = fr["atlas"], fr["sine"], fr["holds"]
        L.append(f"| {m} | {seed} | {_pct(a['skipped_median'], 1)} | {_pct(s['skipped_median'], 1)} | {fr['extra_skip_pp']:+.2f} | "
                 f"{_pct(a['wrong_px']['median'])} / {_pct(a['wrong_px']['p95'])} | {_pct(s['wrong_px']['median'])} / "
                 f"{_pct(s['wrong_px']['p95'])} | {'yes' if h['holds'] else 'no'} | {a['cells_wrongly_hidden_median']:.0f} | "
                 f"{s['cells_wrongly_hidden_median']:.0f} |")
    L += ["", "The sine threshold of each network is idea 218's, set on its own match views, not on these views.", "",
          f"## 4. Time by part, seed {seed0} (microseconds per frame, median over the timed views)", "",
          "Frame = the larger of (GPU, submit) + host decision. The network is scored on the GPU inside the frame, so its cost is "
          "inside the GPU number of every frame that rescores.", "",
          "| statue | arm | frame | GPU | submit | host decision | bound by | decision share | rescorings per 64 frames | "
          "fallback frames | skipped in the timed frames | wrong px in the timed frames |",
          "|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|"]
    for m in ctx.p["meshes"]:
        t = ctx.out["timing"][_key(m, seed0)]
        for n in t["arms"]:
            p, st = t["parts"][n], t["stats"].get(n, {})
            L.append(f"| {m} | {n} | {_us(p['frame_ns'])} | {_us(p['gpu_ns'])} | {_us(p['submit_ns'])} | {_us(p['decide_ns'])} | "
                     f"{p['bound_by']} | {_pct(p['share_decide'], 1)} | {64.0 * st.get('rescoring_rate', 0.0):.1f} | "
                     f"{st.get('fallback_frames', 0.0):.0f} | {_pct(st.get('skipped_share', 0.0), 1)} | "
                     f"{_pct(st.get('wrong_px_share', 0.0), 3)} |")
    L += ["", f"### Sine against field, seed {seed0}", "",
          "| statue | frame difference (sine - field) | of which host decision | of which GPU or submit |", "|---|---:|---:|---:|"]
    for m in ctx.p["meshes"]:
        t = ctx.out["timing"][_key(m, seed0)]
        ps, pf = t["parts"]["sine"], t["parts"]["field"]
        d_frame, d_dec = ps["frame_ns"] - pf["frame_ns"], ps["decide_ns"] - pf["decide_ns"]
        L.append(f"| {m} | {_us(d_frame)} | {_us(d_dec)} | {_us(d_frame - d_dec)} |")
    L += ["", "## 5. Run time by stage", ""]
    for n in [s.name for s in STAGES]:
        sec = ctx.out.get(f"seconds_{n}")
        L.append(f"- {n}: " + (f"{float(sec):.1f} s" if sec is not None else "this stage (not yet recorded)"))
    L += ["", "## Cautions", "",
          "- The network is scored in the frame on the GPU (the scoring pass in the shader, FP32), inside the timed number. The "
          "CPU and GPU PyTorch side table is not redone: it is in idea 218's record (GPU 383 to 411 microseconds, CPU 810 to 5419 "
          "microseconds per camera, one camera).",
          "- Nothing is trained here. The networks, model files, thresholds and tool are idea 218's, read by path and pinned.",
          "- Skipped triangles, the wrong-pixel match and wrongly hidden cells are reported only; they never decide.",
          "- The screenshots of the shots stage must be read before this result is accepted.",
          "- One resolution (1024 x 1024); five statues; statues with little self-hiding are not run; the 2 x 64 network is not run.",
          "- The file size is the model file only; the mesh and cell data are shared by both arms."]
    if quick:
        L += ["", "QUICK RUN: wiring only, never a result."]
    return L


def body_gate(ctx: Context) -> Dict[str, Any]:
    quick = _quick(ctx)
    cells = {m: _statue_cells(ctx, m, quick) for m in ctx.p["meshes"]}
    rows = [cells[m]["row"] for m in ctx.p["meshes"]]
    md = ctx.stage_dir / "summary.md"
    md.write_text("\n".join(_summary_lines(ctx, cells, rows, quick)) + "\n", encoding="utf-8")
    F218._json_dump(ctx.stage_dir / "summary.json", {
        "rows": rows, "cells": cells, "gate": G, "mode": ctx.mode, "fresh": ctx.out["fresh"], "parity": ctx.out["parity"],
        "timing": {k: {x: v[x] for x in v if x != "per_view_frame_ns"} for k, v in ctx.out["timing"].items()},
        "shots": ctx.out.get("shots")})
    aa_bad = [f"{m} {tw} (error {a['aa_abs_error']:.5f}, half-width {a['aa_halfwidth']:.5f})"
              for m in ctx.p["meshes"] for tw, a in cells[m]["aa"].items() if not a["ok"]]
    if quick:
        raise Incomplete("INCOMPLETE: quick run (wiring only, never a result); sine / field per statue: "
                         + "; ".join(f"{r['unit']} {r['ratio_median']:.3f}" for r in rows)
                         + ("; A/A twins outside their limits in this short run: " + "; ".join(aa_bad) if aa_bad else ""))
    if aa_bad:
        raise Incomplete("INCOMPLETE: an A/A control is outside its limits: " + "; ".join(aa_bad) + "; nothing is claimed")
    res = GATE_SPEC.evaluate(rows, expected=int(G["of"]))
    second = SF.count_passing(rows)
    if second != res.passed:
        raise fc.StepFailed(f"the gate's two readings differ ({res.passed} against {second} statues): a fault in the gate code")
    slipped = [f"{m} seed {int(s)}" for m in ctx.p["meshes"] for s in ctx.p["seeds"]
               if not ctx.out["fresh"][_key(m, s)]["fresh"]["holds"]["holds"]]
    note = ("reported, not deciding: the wrong-pixel match holds on the fresh views for every statue and seed" if not slipped
            else "reported, not deciding: the wrong-pixel match slipped on the fresh views for " + ", ".join(slipped))
    return ctx.decide_gate(res, report=_rel(md), note=note)


# -- the pipeline -----------------------------------------------------------------------------------------------------

STAGES = [
    _stage("source", body_source, "pins, the tool's pin, the arm list, the stage limits, the seed check, Turbo (full run)"),
    _stage("views", body_views, "fresh quality and timed views per statue, apart from winner 183 and idea 218; the tool's labels"),
    _stage("fresh", body_fresh, "skipped triangles and wrong pixels of the atlas and the sine file on the fresh views (reported)"),
    _stage("parity", body_parity, "the tool's sine arm against the numpy forward pass of idea 218's model file"),
    _stage("timing", body_timing, "tool --mode time: whole, whole_b, field, field_b, sine; shuffled rounds, GPU timer, Turbo before and after"),
    _stage("shots", body_shots, "the tool's screenshots of whole, field and sine at a few timed views"),
    _stage("gate", body_gate, "summary.md; quick: INCOMPLETE; full: the gate through GateSpec and ctx.decide_gate"),
]


def _params() -> Params:
    # Stage and command limits (and every "_" key) stay out of the resume key: a raised limit keeps finished stages.
    fp_cfg = {k: v for k, v in CFG.items() if k not in ("stage_limits", "command_limits", "stall_seconds") and not str(k).startswith("_")}
    full = {"meshes": list(CFG["meshes"]), "seeds": [int(s) for s in CFG["seeds"]], "quick": False, "views": int(CFG["views"]["timed_views"])}
    quick = {"meshes": list(CFG["quick"]["meshes"]), "seeds": [int(s) for s in CFG["quick"]["seeds"]], "quick": True,
             "views": int(CFG["quick"]["timed_views"])}
    return Params(full=full, quick=quick, common={"config": fp_cfg})


PIPE = Pipeline(IDEA, gate=GATE_TEXT, params=_params(), stages=STAGES, gate_spec=GATE_SPEC, timed_stages=["timing"])


if __name__ == "__main__":
    PIPE.main()
