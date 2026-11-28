"""
Idea 221 - the cautious drift picker: idea 217's trained round-2 models, merged into vote arms, picked on the TIMED models
with half the tolerance on validation, then the same timed run on fresh held meshes (gate C with four legs, owner pick
decision 358). Plan: .ignore/implementation/plan_221_drift_picker_cautious.md.

Stages: source, meshes, motion, merge, count, inference, timing, score, summary.
Nothing is trained here. Idea 217's models are read by path and pinned by sha256 (configs/cautious_picker.json).
The count stops the run (no-go) when no candidate is eligible or the predicted net saving is under 3 %.

    python -B scripts/run_flow.py --quick          wiring only (INCOMPLETE by design)
    python -B scripts/run_flow.py                  full run
    python -B scripts/run_flow.py --describe-gate  the declarations as one JSON line; nothing runs
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, Callable, Dict, List, Optional, Sequence

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_scripts = Path(__file__).resolve().parent
_playground = IDEA.parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import cautious_core as CC  # noqa: E402  (this idea's pure helpers)
import flow_common as fc  # type: ignore # noqa: E402
import power_guard  # type: ignore # noqa: E402  (_shared, standard library only)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "cautious_picker.json").read_text(encoding="utf-8"))
REPO = fc.REPO


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (read only, by path)."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def _json(rel: str) -> Dict[str, Any]:
    return json.loads((REPO / rel).read_text(encoding="utf-8"))


F184 = _load("idea184_flow", "playground/184_refit_or_rebuild_reset/scripts/run_flow.py")  # tool CSV reader, tree writer
F205 = _load("idea205_flow", "playground/205_growth_rule_five_percent/scripts/run_flow.py")  # _draw_meshes, body_prepare
LM = _load("idea214_motion", "playground/214_growth_rule_longer_motion/scripts/long_motion.py")  # drift motion
Q118 = F184.Q118
G205 = F205.G
PC217 = _load("idea217_picker_core", CFG["idea217_picker_core"])  # pure helpers of idea 217 (read only)

TOOL = REPO / CFG["tool"]
TAU = float(CFG["tau"])
SAFETY = float(CFG["safety_area_ratio"])
MAX_DEPTH = int(CFG["max_root_depth"])
SEEDS = [str(s) for s in F184.CFG["seeds"]]
GATE = CFG["gate_text"]
GATE_SPEC = GateSpec(
    quantifier="every", unit="run",
    criteria=tuple(Criterion(metric=k, op="==", threshold=1) for k in CFG["gate_criteria"]),
    quantifier_phrase=CFG["gate_quantifier_phrase"], min_units=1,
    baseline="the growth rule at tau 2.5 (the engine rule for the below-engine leg and the A/A control)",
    notes="four legs of gate C (owner pick, decision 358); each is a 0/1 value from cautious_core.gate_legs",
)
TOL_MED = float(CFG["tree_tolerance_median_pct"])
TOL_MESH = float(CFG["tree_tolerance_mesh_pct"])
DECLARED = ("Gate C with four legs, owner's pick (decision 358, 2026-11-28). Held paths of fresh meshes; the gated arm is picked on "
            "the timed models with half the tolerance on validation.")
DEADLINE: Dict[str, float] = {"t": float("inf")}


# -- helpers -----------------------------------------------------------------------------------------------------------

def _full(ctx: Context) -> bool:
    return ctx.mode != "quick"


def _check_deadline(what: str) -> None:
    if time.time() > DEADLINE["t"]:
        raise fc.StepFailed(f"timeout: {what} passed the stage deadline")


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _cal(ctx: Context) -> List[str]:
    names = list(CFG["calibration_meshes"])
    names = [n for n in names if not n.startswith("_")]
    return names if _full(ctx) else names[: int(ctx.p["meshes"])]


def _path_ids(ctx: Context, split: str) -> List[int]:
    """Path ids of a split. Validation: idea 217's ids 116 to 123 (its file is read by path; a quick run reads the first
    `paths` of them). Held: this idea's ids 146 to 161 (a quick run: its own ids above 161)."""
    if split == "validation":
        lo, hi = CFG["splits"]["validation"]["path_ids"]
        ids = list(range(int(lo), int(hi) + 1))
        return ids if _full(ctx) else ids[: int(ctx.p["paths"])]
    if _full(ctx):
        lo, hi = CFG["splits"][split]["path_ids"]
        return list(range(int(lo), int(hi) + 1))
    return [int(i) for i in CFG["quick"]["path_ids"][split]][: int(ctx.p["paths"])]


def _ids(n: int) -> str:
    return ",".join(str(i) for i in range(int(n)))


def _spec(ctx: Context, family: str, file_path: Path, tau: float) -> str:
    kind = {"rf": "rf", "gbt": "gbt", "mlp": "mlp"}[family]
    return f"{kind}:{Path(file_path).as_posix()}:{float(tau):.9g}"


def _kill(proc: subprocess.Popen) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    try:
        proc.kill()
    except OSError:
        pass


def _run_exe(exe: Path, args: Sequence[Any], log: Path) -> None:
    """Idea 217's tool with the stage deadline (as idea 217's _run_exe): past it the process tree is killed and the step
    fails. Exit 3 is the battery refusal (INCOMPLETE); any other non-zero code fails the step."""
    if not exe.is_file():
        raise Incomplete(f"{exe.relative_to(REPO).as_posix()} is not built")
    fc._record_binary(str(exe))
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "wb") as fh:
        proc = subprocess.Popen([str(exe), *[str(a) for a in args]], cwd=str(REPO), stdout=fh, stderr=subprocess.STDOUT)
        while proc.poll() is None:
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                pass
            if time.time() > DEADLINE["t"]:
                _kill(proc)
                raise fc.StepFailed(f"timeout: {exe.name} passed the stage deadline; its process tree was killed")
    if proc.returncode == 3:
        raise Incomplete("the tool reports the laptop on battery; plug in and re-run")
    if proc.returncode != 0:
        raise fc.StepFailed(f"{exe.name} exit {proc.returncode}; see {log}")


def _tool(folder: Path, tag: str, tree: Path, motion: Path, arms: Sequence[str], mode_args: Sequence[str],
          paths: int) -> Path:
    """One call of idea 217's tool, the same command line as idea 217's count stage (run_flow.py _tool there). The arms
    (NAME=SPEC lines) go through a file. Returns the output prefix."""
    folder.mkdir(parents=True, exist_ok=True)
    arms_file = folder / f"{tag}_arms.txt"
    arms_file.write_text(chr(10).join(arms) + chr(10), encoding="utf-8")
    prefix = folder / tag
    _run_exe(TOOL, ["--tree", tree, "--motion", motion, "--arms-file", arms_file, "--path-ids", _ids(paths),
                    "--max-root-depth", MAX_DEPTH, "--safety-ratio", f"{SAFETY:.9g}", "--growth-tau", f"{TAU:.9g}",
                    "--out", prefix, *mode_args], folder / f"{tag}.log")
    return prefix


def _replay_args() -> List[str]:
    return ["--replay-only", "--no-update-csv", "--warmup", "0", "--repeats", "1",
            "--order-seed", str(int(CFG["timing"]["order_seed"]))]


def _totals(prefix: Path) -> Dict[str, Dict[str, float]]:
    """Per arm, summed over the paths of the call: rebuilt roots, rebuilt nodes, SAH sum, frames with a rebuild, frames."""
    header, rows = F184.read_tool_csv(Path(f"{prefix}_totals.csv"))
    out: Dict[str, Dict[str, float]] = {}
    for r in rows:
        t = out.setdefault(r["arm"], {"roots": 0.0, "nodes": 0.0, "sah": 0.0, "frames_rebuilt": 0.0, "frames": 0.0})
        t["roots"] += float(r["rebuilt_roots"])
        t["nodes"] += float(r["rebuilt_nodes"])
        t["sah"] += float(r["sah_total"])
        t["frames_rebuilt"] += float(r["frames_rebuilt"])
        t["frames"] += float(header["frames"])
    return out


def _bad_models(prefix: Path, arms: Optional[Sequence[str]] = None) -> List[str]:
    """Arms whose model the tool could not use although the top of the tree is full (never timed or counted as a picker).
    A top that is not full is the planned fallback and is reported, not an error."""
    header, rows = F184.read_tool_csv(Path(f"{prefix}_fallback.csv"))
    if header.get("top_full") != "1":
        return []
    return sorted({r["arm"] for r in rows if r["model_ok"] != "1" and (arms is None or r["arm"] in arms)})


def _power_check(ctx: Context) -> Dict[str, Any]:
    """The power plan must read Turbo before anything is timed (as idea 217 does)."""
    g = power_guard.check(ctx.mode)
    if not g["ok"] or g.get("override"):
        raise Incomplete("BLOCKED: power plan: " + str(g.get("message", "")))
    return g


def _reading(g: Dict[str, Any]) -> Dict[str, Any]:
    return {"ok": bool(g["ok"]), "override": bool(g.get("override")), "message": str(g.get("message", "")),
            "plan": str(g.get("plan", ""))}


def _same_power(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    key = lambda g: (bool(g["ok"]), bool(g.get("override")), str(g.get("plan", "")))  # noqa: E731
    return key(a) == key(b)


def _f(v: Any, digits: int = 4) -> str:
    return f"{v:.{digits}f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _check_pins(pins: Dict[str, str]) -> None:
    """Every pin filled (empty = INCOMPLETE) and matching the file's sha256 (a mismatch is a step failure)."""
    empty = [rel for rel, want in pins.items() if not want]
    if empty:
        raise Incomplete(f"INCOMPLETE: {len(empty)} pins are empty (first: {empty[0]}); the main session fills them")
    for rel, want in pins.items():
        path = REPO / rel
        if not path.is_file():
            raise fc.StepFailed(f"pinned file missing: {rel}")
        if _sha(path) != want:
            raise fc.StepFailed(f"sha256 of {rel} differs from its pin")


def _all_ints_over(path: Path, floor: int = 20000000) -> List[int]:
    """Every integer of at least floor in a config file: the seeds an earlier idea used (a crude, safe superset)."""
    found: List[int] = []

    def walk(v: Any) -> None:
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, int) and not isinstance(v, bool) and v >= floor:
            found.append(v)
    walk(json.loads(path.read_text(encoding="utf-8")))
    return found


def _read_forest(path: Path) -> CC.Forest:
    raw = Path(path).read_bytes()
    header = np.frombuffer(raw, "<i4", 4).copy()
    if int(header[0]) != CC.FOREST_MAGIC:
        raise fc.StepFailed(f"{path.name} is not a forest file")
    trees, nodes = int(header[2]), int(header[3])
    pos, arrays = 16, {}
    for key in CC.FOREST_KEYS:
        count = trees if key == "roots" else nodes
        arrays[key] = np.frombuffer(raw, CC.FOREST_TYPES[key], count, pos).copy()
        pos += 4 * count
    if pos != len(raw):
        raise fc.StepFailed(f"{path.name}: {len(raw)} bytes, the header says {pos}")
    return header, arrays


def _write_forest(path: Path, header: np.ndarray, arrays: Dict[str, np.ndarray]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        np.asarray(header, "<i4").tofile(fh)
        for key in CC.FOREST_KEYS:
            np.asarray(arrays[key]).astype(CC.FOREST_TYPES[key]).tofile(fh)
    return int(path.stat().st_size)


def split_parity_rows(lo: Sequence[float], hi: Sequence[float], n: int, seed: int) -> np.ndarray:
    """Rows for the parity check of a merged vote (drawn in a function whose name starts with split, as the rules allow):
    uniform within each feature's range of the thresholds of the three models, seeded."""
    rng = np.random.default_rng(int(seed))
    lo_a, hi_a = np.asarray(lo, np.float64), np.asarray(hi, np.float64)
    return (lo_a + (hi_a - lo_a) * rng.random((int(n), lo_a.size))).astype(np.float32)


def _feature_ranges(forests: Sequence[CC.Forest]) -> Dict[str, List[float]]:
    lo = np.full(12, np.inf)
    hi = np.full(12, -np.inf)
    for _, a in forests:
        feat = a["feature"]
        thr = a["threshold"].astype(np.float64)
        for f in range(12):
            sel = thr[feat == f]
            if sel.size:
                lo[f] = min(lo[f], float(sel.min()))
                hi[f] = max(hi[f], float(sel.max()))
    lo[~np.isfinite(lo)] = 0.0
    hi[~np.isfinite(hi)] = 1.0
    return {"lo": lo.tolist(), "hi": hi.tolist()}


# -- stages ------------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    """Pins (all filled, all matching), the tool, the seeds (none used by an earlier idea), the model files."""
    if not TOOL.is_file():
        raise Incomplete(f"INCOMPLETE: the tool {CFG['tool']} is not built")
    pins = dict(CFG["pins"])
    pins[CFG["tool"]] = CFG["tool_sha256"]
    for v in CFG["calibration_meshes"].values():
        pins[v["tree"]] = v["tree_sha256"]
        pins[v["groups"]] = v["groups_sha256"]
    # Empty pins stop the run INCOMPLETE in quick mode too (idea 217's source stage does the same: _pin_check has no mode test).
    _check_pins(pins)
    if CFG["mesh_sources"]["prepare_tool_sha256"] != F205.CFG["prepare_tool_sha256"]:
        raise fc.StepFailed("the prepare tool's pin differs from winner 205's")
    rec = _json(CFG["idea217_count"])
    if float(rec["r_star"]) != float(CFG["r_star"]) or float(rec["tau_drift"]) != TAU:
        raise fc.StepFailed("r_star or tau_drift of idea 217's record differs from this config")
    missing = [m for m in CFG["calibration_meshes"] if not (REPO / CFG["idea217_validation_motion"].format(mesh=m)).is_file()]
    if missing:
        raise fc.StepFailed(f"idea 217's validation motion files are missing for: {missing}")
    lo, hi = CFG["splits"]["held"]["path_ids"]
    if set(range(lo, hi + 1)) & set(range(104, 146)):
        raise fc.StepFailed("the held path ids overlap idea 217's (104 to 145)")
    ms = CFG["mesh_sources"]
    mine = {"held": list(ms["held_fresh_merge_seeds"]) + list(ms["held_spare_merge_seeds"]),
            "quick": [int(CFG["quick"]["mesh_seed"])]}
    earlier: Dict[str, List[int]] = {}
    for rel in ["playground/184_refit_or_rebuild_reset/configs/refit_reset.json", CFG["idea217_config"],
                "playground/194_growth_rule_small_meshes/configs/growth_rule.json",
                "playground/205_growth_rule_five_percent/configs/growth_rule.json",
                "playground/214_growth_rule_longer_motion/configs/longer_motion.json"]:
        earlier[rel] = _all_ints_over(REPO / rel)
    earlier["retired seed"] = [int(s) for s in ms["retired_mesh_seeds"]]
    problems = CC.new_seed_problems(mine, earlier)
    problems += CC.stage_limit_problems(CFG["stage_limits"])
    if problems:
        raise fc.StepFailed("seed or limit problems: " + "; ".join(problems))
    return {"pins_checked": len(pins), "seeds_checked": mine}


def body_meshes(ctx: Context) -> Dict[str, Any]:
    """Fresh held meshes through idea 205's own draw, fresh-mesh check and preparation (the same calls idea 217 makes:
    run_flow.py body_meshes there). A mesh whose tree top is not full is dropped; a seed is never reused."""
    ms = CFG["mesh_sources"]
    want = int(ctx.p["meshes"])
    st205 = _json("playground/_output/205_growth_rule_five_percent/full/state.json")["stages"]
    src_out, mesh_out = st205["source"]["outputs"], st205["meshes"]["outputs"]
    banned: List[List[str]] = [list(v) for v in src_out["members184"].values()] + [list(v) for v in src_out["members194"]]
    banned += [list(mesh_out["merged"][m]["members"]) for m in list(mesh_out["calibration_kept"]) + list(mesh_out["kept"])]
    # Idea 217's held meshes (its held_info[*].members) are banned too.
    rec217 = REPO / "playground/_output/217_drift_node_picker/full/state.json"
    try:
        held217 = json.loads(rec217.read_text(encoding="utf-8"))["stages"]["meshes"]["outputs"]["held_info"]
        banned += [list(v["members"]) for v in held217.values()]
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise Incomplete(f"INCOMPLETE: idea 217's full record of its held meshes is missing or unreadable ({rec217}): {exc}")
    proxy = SimpleNamespace(stage_dir=ctx.stage_dir, root=ctx.root, mode=ctx.mode, out={})
    src = F205.F95.members_of_idea89()
    held: List[str] = []
    info: Dict[str, Any] = {}
    rounds = [("H", list(ms["held_fresh_merge_seeds"])), ("HS", list(ms["held_spare_merge_seeds"]))] if _full(ctx) \
        else [("Q", [int(CFG["quick"]["mesh_seed"])])]
    batch = 0
    for prefix, seeds in rounds:
        if len(held) >= want:
            break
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
            prep_dir = ctx.stage_dir / "prepare" / f"batch{batch}"
            prep_dir.mkdir(parents=True, exist_ok=True)
            prep = F205.body_prepare(SimpleNamespace(stage_dir=prep_dir, root=ctx.root, mode=ctx.mode,
                                                     out={"calibration_kept": [], "kept": take, "merged": made}))
            for m in take:
                _check_deadline("the tree build")
                groups = ctx.root / prep["prepared"][m]["dir"] / "groups.csv"
                _, centre, area, triangles = F184.read_group_table(groups)
                boxes = Q118.group_boxes_from_table(centre, area)
                tree = Q118.build_tree(centre, triangles)
                if not PC217.top_all_inner(tree.left, tree.right, MAX_DEPTH):
                    continue
                bmin, bmax = Q118.refit_boxes(tree, boxes[:, :3], boxes[:, 3:])
                tree_bin = F184.write_tool_tree(ctx.stage_dir / "tree" / m / "tree.bin", tree, bmin, bmax, triangles)
                info[m] = {"tree": _rel(ctx, tree_bin), "groups": _rel(ctx, groups),
                           "triangles": int(made[m]["triangles"]), "members": list(made[m]["members"])}
                held.append(m)
    if len(held) < want:
        raise Incomplete(f"INCOMPLETE: {len(held)} held meshes kept, {want} are needed")
    return {"held": held, "held_info": info}


def _mesh_tree(ctx: Context, m: str) -> Path:
    if m in CFG["calibration_meshes"]:
        return REPO / CFG["calibration_meshes"][m]["tree"]
    return ctx.root / ctx.out["held_info"][m]["tree"]


def _mesh_groups(ctx: Context, m: str) -> Path:
    if m in CFG["calibration_meshes"]:
        return REPO / CFG["calibration_meshes"][m]["groups"]
    return ctx.root / ctx.out["held_info"][m]["groups"]




def _val_motion(m: str) -> Path:
    return REPO / CFG["idea217_validation_motion"].format(mesh=m)


def _motion_file(ctx: Context, m: str, split: str) -> Path:
    if split == "validation":
        return _val_motion(m)
    return ctx.root / ctx.out["motions"][m][split]["file"]


def body_motion(ctx: Context) -> Dict[str, Any]:
    """Idea 214's drift motion for the fresh held meshes (held ids). The validation motion of the calibration meshes is
    idea 217's own file, read by path in the count, not redrawn."""
    frames = int(ctx.p["frames"])
    base = int(CFG["motion_seed"])
    boxes: Dict[str, np.ndarray] = {}
    need = 0.0
    for m in ctx.out["held"]:
        _, centre, area, _ = F184.read_group_table(_mesh_groups(ctx, m))
        boxes[m] = Q118.group_boxes_from_table(centre, area)
        need += 12 + 4.0 * LM.BOX_FLOATS * boxes[m].shape[0] * frames * len(_path_ids(ctx, "held"))
    free = shutil.disk_usage(ctx.root).free
    if free < float(CFG["disk_margin"]) * need:
        raise Incomplete(f"BLOCKED: the motion files need {need / 1e9:.1f} GB, {free / 1e9:.1f} GB is free")
    motions: Dict[str, Any] = {}
    for m in ctx.out["held"]:
        _check_deadline("the motion files")
        ids = _path_ids(ctx, "held")
        path = ctx.stage_dir / m / "held.bin"
        info = LM.write_motion(path, boxes[m], "drift", len(ids), frames, base + ids[0], CFG["motion"]["drift"])
        if info["bytes"] != info["expected_bytes"]:
            raise fc.StepFailed(f"{m} held: {info['bytes']} bytes written, {info['expected_bytes']} expected")
        motions[m] = {"held": {"file": _rel(ctx, path), "paths": len(ids), "first_id": ids[0], "frames": frames}}
        print(f"  {m} held: path ids {ids[0]} to {ids[-1]}, {frames} frames, {info['bytes'] / 1e6:.1f} MB")
    return {"motions": motions, "motion_bytes": need}


def _seed_models(cid: str) -> Dict[str, Path]:
    return {s: REPO / p for s, p in CFG["candidates"]["settings"][cid]["seed_files"].items()}


def body_merge(ctx: Context) -> Dict[str, Any]:
    """Vote model per rf and gbt setting: the three seed files merged (cautious_core.merge_forests). Parity check on
    sample rows: the merged score against the mean of the three single scores (must agree within float32 rounding)."""
    cands = CFG["candidates"]["settings"]
    out: Dict[str, Any] = {}
    for cid, e in cands.items():
        if e["family"] not in CFG["candidates"]["vote_families"]:
            continue
        _check_deadline("the merge")
        files = _seed_models(cid)
        forests = [_read_forest(files[s]) for s in SEEDS]
        header, arrays = CC.merge_forests(forests)
        rows = split_parity_rows(**_feature_ranges(forests), n=2000, seed=int(CFG["motion_seed"]))
        merged = CC.forest_scores(header, arrays, rows)
        singles = [CC.forest_scores(h, a, rows) for h, a in forests]
        err = CC.parity_error(merged, singles)
        if not err <= 1e-6:
            raise fc.StepFailed(f"{cid}: the merged vote differs from the mean of its seeds by {err:.3g}")
        vote = ctx.stage_dir / "vote" / cid / "vote.bin"
        size = _write_forest(vote, header, arrays)
        out[cid] = {"vote_file": _rel(ctx, vote), "bytes": size, "trees": int(header[2]), "parity_max_abs": err,
                    "rows": int(rows.shape[0])}
        print(f"  {cid}: vote of {len(SEEDS)} seeds, {int(header[2])} trees, parity {err:.2e}")
    return {"votes": out, "mlp_vote": "not merged (no vote arm for mlp)"}


# -- count -------------------------------------------------------------------------------------------------------------

def _model_file(ctx: Context, cid: str, model: str) -> Path:
    """One model of a setting: a seed ("1337", "2024", "7") or "vote"."""
    if model == "vote":
        return ctx.root / ctx.out["votes"][cid]["vote_file"]
    return _seed_models(cid)[model]


def _setting_models(ctx: Context, cid: str) -> List[str]:
    """The models of one setting: its seeds, and the vote when the family has one."""
    out = list(SEEDS)
    if cid in ctx.out.get("votes", {}):
        out.append("vote")
    return out


def _thresholds(ctx: Context) -> Dict[str, List[float]]:
    """Recorded thresholds plus the extras (lower, cautious direction); a quick run keeps two per setting."""
    ex = CFG["candidates"]["extra_thresholds"]
    out: Dict[str, List[float]] = {}
    for cid, e in CFG["candidates"]["settings"].items():
        vals = CC.candidate_thresholds(e["taus"], float(ex["anchor"]), int(ex["count"]), str(ex["direction"]))
        out[cid] = vals if _full(ctx) else CC.quick_pair(vals)
    return out


def _bench(ctx: Context, folder: Path, arms_by_name: Dict[str, str], reps: int) -> Dict[str, Dict[str, float]]:
    """The tool's --infer-bench on the first bench_paths validation paths of every calibration mesh. Per arm, the median
    over meshes and paths of: the input build per frame and the model alone per frame (p50, p95, p99), microseconds."""
    acc: Dict[str, Dict[str, List[float]]] = {}
    arms = [f"{n}={s}" for n, s in arms_by_name.items()]
    n_paths = min(int(CFG["cost"]["bench_paths"]), len(_path_ids(ctx, "validation")))
    for m in _cal(ctx):
        _check_deadline("the inference bench")
        prefix = _tool(folder / m, "bench", _mesh_tree(ctx, m), _val_motion(m), arms,
                       ["--infer-bench", "--bench-reps", str(int(reps))], n_paths)
        _, rows = F184.read_tool_csv(Path(f"{prefix}_infer.csv"))
        for r in rows:
            if r["model_ok"] != "1":
                raise fc.StepFailed(f"{m}: the tool could not use the model of arm {r['arm']}")
            a = acc.setdefault(r["arm"], {"inputs": [], "p50": [], "p95": [], "p99": []})
            a["inputs"].append(float(r["inputs_ns_per_frame"]) / 1e3)
            for k in ("p50", "p95", "p99"):
                a[k].append(float(r[f"infer_ns_{k}"]) / 1e3)
    return {n: {k: float(np.median(v)) for k, v in a.items()} for n, a in acc.items()}


def _model_entry(per_mesh: Dict[str, Dict[str, Dict[str, float]]], cal: Sequence[str], name: str,
                 cost_us: float) -> Dict[str, Any]:
    """One model at one threshold over the validation meshes (idea 217's own functions for the numbers)."""
    tree = {m: PC217.tree_cost_pct(per_mesh[m][name]["sah"], per_mesh[m]["growth"]["sah"]) for m in cal}
    avoided = {m: PC217.avoided_share(per_mesh[m][name]["nodes"], per_mesh[m]["growth"]["nodes"]) for m in cal}
    usable = PC217.usable_picker([per_mesh[m][name]["roots"] for m in cal], [per_mesh[m][name]["frames_rebuilt"] for m in cal],
                                 [per_mesh[m][name]["frames"] for m in cal])
    return {"tree": tree, "avoided": avoided, "cost_us": float(cost_us), "usable": bool(usable)}


def _arm_spec(ctx: Context, row: Dict[str, Any], model: str) -> str:
    """The tool's spec of one model of a candidate row (its family, file and threshold)."""
    return _spec(ctx, row["family"], _model_file(ctx, row["cid"], model), float(row["tau"]))


def body_count(ctx: Context) -> Dict[str, Any]:
    """The pick, made on the TIMED models (owner pick, decision 358). Every setting's three seed files and its vote file
    are replayed at every candidate threshold (idea 217's 7 plus 4 lower ones) on idea 217's validation paths of the
    calibration meshes, with idea 217's tool and its count command line. A single-seed arm is eligible when every seed
    holds the tree tolerance (0.5 % at the median, 1.5 % on the worst mesh); a vote arm is one model. The predicted net
    saving uses the measured CPU cost of the model(s). The gated arm is the eligible one with the largest saving; none
    eligible, or under 3 %, ends the run INCOMPLETE as a no-go (as idea 217's count does)."""
    before = _power_check(ctx)
    cal = _cal(ctx)
    cands = CFG["candidates"]["settings"]
    thr = _thresholds(ctx)
    rebuild_us, frame_us = float(CFG["cost"]["rebuild_us"]), float(CFG["cost"]["frame_us"])
    med_max, mesh_max = float(CFG["pick_tolerance_median_pct"]), float(CFG["pick_tolerance_mesh_pct"])
    n_paths = len(_path_ids(ctx, "validation"))

    # 1. Cost of every model (inputs + model alone), natively, at the recorded threshold nearest the anchor (log 1.5): at the
    #    lowest threshold almost every frame rebuilds, which would inflate the input cost.
    anchor = float(CFG["candidates"]["extra_thresholds"]["anchor"])
    bench_arms = {f"b__{cid}__{k}": _spec(ctx, e["family"], _model_file(ctx, cid, k), CC.nearest_value(e["taus"], anchor))
                  for cid, e in cands.items() for k in _setting_models(ctx, cid)}
    bench = _bench(ctx, ctx.stage_dir / "bench", bench_arms, int(CFG["cost"]["bench_reps"]))
    cost = {n: b["inputs"] + b["p50"] for n, b in bench.items()}

    # 2. Replays of every model at every threshold, per mesh, one tool call per mesh.
    per_mesh: Dict[str, Dict[str, Dict[str, float]]] = {}
    arms = [f"growth=growth:{TAU:g}"]
    for cid, e in cands.items():
        for i, t in enumerate(thr[cid]):
            for k in _setting_models(ctx, cid):
                arms.append(f"x__{cid}__{k}__{i}={_spec(ctx, e['family'], _model_file(ctx, cid, k), t)}")
    for m in cal:
        prefix = _tool(ctx.stage_dir / "replay" / m, "timed_models", _mesh_tree(ctx, m), _val_motion(m), arms,
                       _replay_args(), n_paths)
        bad = _bad_models(prefix)
        if bad:
            raise fc.StepFailed(f"{m}: the tool could not use the models of {len(bad)} arms (first: {bad[0]})")
        per_mesh[m] = _totals(prefix)
        print(f"  {m}: {len(arms)} arms replayed on {n_paths} validation paths (the timed models)")

    # 3. Rows: single-seed arms (every seed must hold) and vote arms (one model).
    rows: List[Dict[str, Any]] = []
    for cid, e in cands.items():
        for i, t in enumerate(thr[cid]):
            groups = [("single", list(SEEDS))] + ([("vote", ["vote"])] if "vote" in _setting_models(ctx, cid) else [])
            for kind, models in groups:
                per_model = {k: _model_entry(per_mesh, cal, f"x__{cid}__{k}__{i}", cost[f"b__{cid}__{k}"]) for k in models}
                row = CC.arm_row(f"{kind}::{cid}::{i}", per_model, rebuild_us, frame_us, med_max, mesh_max,
                                 saving_fn=PC217.predicted_net_saving)
                row.update(kind=kind, family=e["family"], cid=cid, tau_index=i, tau=float(t),
                           models={k: {"tree_median_pct": PC217.median_of(list(v["tree"].values())),
                                       "tree_max_mesh_pct": float(max(v["tree"].values())),
                                       "avoided": PC217.median_of(list(v["avoided"].values())),
                                       "cost_us": v["cost_us"], "usable": v["usable"], "tree_per_mesh": v["tree"]}
                                   for k, v in per_model.items()})
                rows.append(row)
    after = power_guard.check(ctx.mode)
    if not _same_power(before, after):
        raise Incomplete("INCOMPLETE: power plan changed during the count: " + str(after.get("message", ""))
                         + ". The cost numbers are not valid; nothing was decided. Re-run from the count stage.")

    # 4. The pick and the go rule.
    go_min = float(CFG["go_rule"]["min_predicted_net_saving"])
    pick = CC.pick_gated(rows, go_min)
    notes: List[str] = []
    gated = pick["gated"]
    wiring_only = False
    if gated is None and not _full(ctx):
        usable = [r for r in rows if r["usable"] and math.isfinite(float(r["net_saving"]))]
        if usable:
            gated = max(usable, key=lambda r: (float(r["net_saving"]), r["arm"]))["arm"]
            wiring_only = True
            notes.append("quick run only: wiring arm, NOT eligible, not a result (the largest predicted saving among usable "
                         "arms, taken so the wiring can continue)")
    by_arm = {r["arm"]: r for r in rows}
    gated_row = by_arm.get(gated) if gated else None
    others = CC.best_by_family(rows, skip=gated_row["family"] if gated_row else None)
    ref = CFG["idea217_reported_arm"]
    ref_row = next((r for r in rows if r["kind"] == "single" and r["cid"] == ref["setting"]
                    and abs(r["tau"] - float(ref["tau"])) < 1e-9), None)
    go = bool(pick["go"])
    result = {"gated": gated, "go": go, "reason": pick["reason"], "rows": rows, "thresholds": thr, "cost_us": cost, "bench": bench,
              "others": {f: r["arm"] for f, r in others.items()}, "idea217_row": ref_row["arm"] if ref_row else None,
              "pick_tolerance": {"median_pct": med_max, "mesh_pct": mesh_max}, "notes": notes,
              "validation_meshes": cal, "validation_paths": n_paths}
    path = ctx.stage_dir / "count.json"
    path.write_text(json.dumps(result, indent=1, default=float), encoding="utf-8")
    need = 100.0 * go_min
    net = float(gated_row["net_saving"]) if gated_row else float("nan")
    best_row = by_arm.get(pick["best"]) if pick.get("best") else None
    if wiring_only and gated_row:
        deciding = (f"Deciding number: quick run only: wiring arm ({gated}), NOT eligible, not a result; its predicted net "
                    f"saving is {100 * net:.2f} % of the update.")
    elif gated_row:
        deciding = (f"Deciding number: predicted net saving of the gated arm ({gated}) {100 * net:.2f} % of the update; the go "
                    f"rule needs {need:.0f} %. " + ("GO." if go else "NO GO."))
    elif best_row:
        deciding = (f"Deciding number: best eligible arm ({best_row['arm']}), predicted net saving "
                    f"{100 * float(best_row['net_saving']):.2f} % of the update, under the go rule of {need:.0f} %: NO GO.")
    else:
        deciding = "Deciding number: no arm is eligible (none holds the tree tolerance on every timed model). NO GO."
    lines = [f"# {IDEA.name} - the count ({ctx.mode} run; validation paths of idea 217, the timed models, nothing held)", "",
             deciding, "",
             f"Eligible: tree at most {med_max:g} % worse at the median over {len(cal)} validation meshes and at most {mesh_max:g} % "
             "on the worst mesh; a single-seed arm needs every one of its seeds, a vote arm is one model. Thresholds: idea 217's "
             f"recorded values plus {CFG['candidates']['extra_thresholds']['count']} lower ones per setting (a lower threshold "
             "rebuilds more, so the tree stays closer to the growth rule). Cost = input build + model alone, CPU, natively.", "",
             "## Eligibility table (every arm and threshold)", "",
             "| arm | setting | threshold | eligible | rebuilt nodes avoided | tree median (worst model) | tree worst mesh (worst model) | "
             "inputs + model, us | predicted net saving |", "|---|---|---:|---|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['kind']}{' (gated)' if r['arm'] == gated else ''} | {r['cid']} | {r['tau']:.4g} | "
                     f"{'yes' if r['eligible'] else ('no, unusable' if not r['usable'] else 'no')} | {100 * r['avoided']:.1f} % | "
                     f"{r['tree_median_pct']:+.2f} % | {r['tree_max_mesh_pct']:+.2f} % | {r['cost_us']:.2f} | "
                     f"{100 * r['net_saving']:.2f} % |")
    lines += ["", "## Best eligible arm per family", ""]
    best = CC.best_by_family(rows)
    lines += [f"- {fam}: {r['arm']} (setting {r['cid']}, threshold {r['tau']:.4g}), predicted net saving {100 * r['net_saving']:.2f} %"
              for fam, r in sorted(best.items())] or ["- none"]
    lines += ["", "Notes: " + ("; ".join(notes) or "none"), "",
              "The predicted net saving is a model from measured parts (idea 214's 6.16 and 20.40 microseconds), not a timed result.", ""]
    report = ctx.stage_dir / "count.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:3]))
    out = {"count": _rel(ctx, path), "count_report": _rel(ctx, report), "gated": gated, "gated_row": gated_row, "go": go,
           "others": {f: r for f, r in others.items()}, "idea217_row": ref_row}
    if not go and _full(ctx):
        (ctx.root / "count_no_go.json").write_text(json.dumps(result, indent=1, default=float), encoding="utf-8")
        why = ("no arm is eligible: none holds the tree tolerance on every timed model on the validation paths"
               if pick["reason"] == "none eligible" else
               f"the best eligible arm ({pick['best']}) predicts under {need:.0f} % net saving")
        raise Incomplete(f"INCOMPLETE: count, no go: {why}. Held paths not read; see {_rel(ctx, report)}")
    return out


# -- timed arms --------------------------------------------------------------------------------------------------------

def _picker_arms(ctx: Context) -> Dict[str, Any]:
    """The model arms of the count's result as name -> spec. pickers: the gated arm (one per seed when single-seed, one
    arm when a vote). others: the best eligible arm of each other family (one seed for a single-seed arm, as the
    reported arms of idea 217; the vote for a vote). ref217: idea 217's own setting at its own threshold."""
    g = ctx.out["gated_row"]
    pickers = ({f"picker_s{s}": _arm_spec(ctx, g, s) for s in SEEDS} if g["kind"] == "single"
               else {"picker_vote": _arm_spec(ctx, g, "vote")})
    seed = str(CFG["reported_single_seed"])
    others = {f"other_{fam}": _arm_spec(ctx, r, seed if r["kind"] == "single" else "vote")
              for fam, r in sorted(ctx.out["others"].items())}
    ref = CFG["idea217_reported_arm"]
    ref_cfg = CFG["candidates"]["settings"][ref["setting"]]
    ref_arm = {ref["name"]: _spec(ctx, ref_cfg["family"], _seed_models(ref["setting"])[seed], float(ref["tau"]))}
    return {"pickers": pickers, "others": others, "ref217": ref_arm}


def body_inference(ctx: Context) -> Dict[str, Any]:
    """CPU cost per call (inputs; model p50, p95, p99) of the gated arm and the reported arms, with the tool's bench as idea
    217 does. The GPU numbers are quoted from idea 217's record, not measured here: the picker's answer is used on the CPU."""
    if not ctx.out.get("gated_row"):
        raise Incomplete("INCOMPLETE: the count chose no gated arm")
    before = _power_check(ctx)
    arms = _picker_arms(ctx)
    flat = {**arms["pickers"], **arms["others"], **arms["ref217"]}
    cpu = _bench(ctx, ctx.stage_dir / "bench", flat, 3 * int(CFG["cost"]["bench_reps"]))
    quoted = _json(CFG["idea217_inference"])
    gpu = {fam: quoted["gpu"][fam] for fam in ("rf", "gbt", "mlp") if fam in quoted["gpu"]}
    after = power_guard.check(ctx.mode)
    out = {"cpu": cpu, "gpu_quoted": gpu, "gpu_source": CFG["idea217_inference"], "power_changed": not _same_power(before, after),
           "cpu_note": "inputs: area terms, the 12 inputs and the end-of-frame bookkeeping per frame; model: blocks of 32 frames, "
                       "per frame. A 6-tree vote is three seed models in one forest."}
    path = ctx.stage_dir / "inference.json"
    path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    for name, c in cpu.items():
        print(f"  {name}: CPU inputs {c['inputs']:.2f} us + model p50 {c['p50']:.2f} us (p95 {c['p95']:.2f}, p99 {c['p99']:.2f})")
    if out["power_changed"]:
        raise Incomplete("INCOMPLETE: the power plan changed during the inference bench")
    return {"inference": _rel(ctx, path)}


def _header_problems(header: Dict[str, str], frames: int, repeats: int) -> List[str]:
    t = CFG["timing"]
    out: List[str] = []
    for key, want in (("order_seed", int(t["order_seed"])), ("warmup", int(t["warmup"])), ("max_root_depth", MAX_DEPTH),
                      ("block_min_ns", int(t["block_min_ns"])), ("frames", frames), ("repeats", repeats), ("mode", "timed")):
        if header.get(key) != str(want):
            out.append(f"{key} {header.get(key)!r}, expected {want}")
    if header.get("ac_power") == "0" and not t["allow_battery"]:
        out.append("the laptop was on battery")
    return out


def body_timing(ctx: Context) -> Dict[str, Any]:
    """The timed run, the only stage that reads the held paths. Per held mesh: the oracle at R* replayed untimed (its
    rebuild roots become the `perfect` arm), then every arm timed in the same rounds with inputs and inference inside the
    timed block, and the profile pass. Same repeats, warm-up, order seed and block rule as idea 217; the power plan is
    read before the first mesh and after the last."""
    if not ctx.out.get("gated_row"):
        raise Incomplete("INCOMPLETE: the count chose no gated arm")
    before = _power_check(ctx)
    t = CFG["timing"]
    frames, repeats = int(ctx.p["frames"]), int(ctx.p["repeats"])
    paths = len(_path_ids(ctx, "held"))
    arms_cfg = _picker_arms(ctx)
    battery = ["--allow-battery"] if t["allow_battery"] else []
    timed: Dict[str, Any] = {}
    arm_names: List[str] = []
    for m in ctx.out["held"]:
        _check_deadline("the timed run")
        folder = ctx.stage_dir / m
        tree, motion = _mesh_tree(ctx, m), _motion_file(ctx, m, "held")
        oracle = _tool(folder, "oracle", tree, motion, [f"oracle=oracle:{float(CFG['r_star']):g}"],
                       ["--replay-only", "--write-roots", "--no-update-csv", "--warmup", "0", "--repeats", "1",
                        "--order-seed", str(int(t["order_seed"]))], paths)
        roots = Path(f"{oracle}_roots_oracle.bin")
        arms = ["baseline=baseline", "baseline_twin=baseline", f"growth=growth:{TAU:g}"]
        arms += [f"{n}={s}" for grp in ("pickers", "others", "ref217") for n, s in arms_cfg[grp].items()]
        arms += [f"perfect=replay:{roots.as_posix()}"]
        arm_names = [a.split("=", 1)[0] for a in arms]
        prefix = _tool(folder, "run", tree, motion, arms,
                       ["--profile", "--warmup", str(int(t["warmup"])), "--repeats", str(repeats),
                        "--order-seed", str(int(t["order_seed"])), *battery], paths)
        checks = {"timing": paths * len(arms), "update": paths * frames * len(arms), "profile": paths * len(arms)}
        for key, want in checks.items():
            path = Path(f"{prefix}_{key}.csv")
            if not path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {path.name}")
            header, rows = F184.read_tool_csv(path)
            problems = _header_problems(header, frames, repeats)
            if problems:
                raise fc.StepFailed(f"{m}: {path.name} header: " + "; ".join(problems))
            if len(rows) != want:
                raise fc.StepFailed(f"{m}: {path.name} has {len(rows)} rows, expected {want}")
        bad = _bad_models(prefix)
        if bad:
            raise fc.StepFailed(f"{m}: the tool could not use the model of {bad}; the arm would have timed the growth rule")
        key = lambda rows, arm: [(r["path"], r["rebuilt_roots"], r["rebuilt_nodes"], r["sah_total"]) for r in rows if r["arm"] == arm]  # noqa: E731
        if key(F184.read_tool_csv(Path(f"{oracle}_totals.csv"))[1], "oracle") != key(F184.read_tool_csv(Path(f"{prefix}_totals.csv"))[1], "perfect"):
            raise fc.StepFailed(f"{m}: the replay arm does not reproduce the oracle's tree")
        timed[m] = {k: _rel(ctx, Path(f"{prefix}_{k}.csv")) for k in ("timing", "update", "profile", "fallback", "totals")}
        print(f"  {m}: {len(arms)} arms timed on {paths} held paths")
    after = power_guard.check(ctx.mode)
    if not _same_power(before, after):
        raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + str(after.get("message", "")))
    return {"timed": timed, "timed_arms": arm_names, "pickers": list(arms_cfg["pickers"]), "other_arms": list(arms_cfg["others"]),
            "ref_arm": CFG["idea217_reported_arm"]["name"], "power": {"before": _reading(before), "after": _reading(after)},
            "rows_complete": True}


# -- score and summary -------------------------------------------------------------------------------------------------

PHASES = ("refit", "sah_terms", "features", "inference", "roots", "rebuild", "second_refit")
PHASE_LABELS = {"refit": "the refit", "sah_terms": "the area terms", "features": "the input build", "inference": "the inference",
                "roots": "the root choice", "rebuild": "the subtree rebuilds", "second_refit": "the second refit",
                "rest": "the rest of the frame"}
R184 = F184.R


def _read_mesh(ctx: Context, m: str, arms: Sequence[str], paths: int, frames: int) -> Dict[str, Any]:
    t = ctx.out["timed"][m]
    block = {a: np.zeros(paths) for a in arms}   # nanoseconds of one run of a whole path (block / K)
    sah = {a: np.zeros((paths, frames)) for a in arms}
    roots = {a: np.zeros((paths, frames)) for a in arms}
    nodes = {a: np.zeros((paths, frames)) for a in arms}
    timing_rows = F184.read_tool_csv(ctx.root / t["timing"])[1]
    for r in timing_rows:
        block[r["arm"]][int(r["path"])] = float(r["block_ns_median"]) / float(r["k_repeats"])
    for r in F184.read_tool_csv(ctx.root / t["update"])[1]:
        p, f, a = int(r["path"]), int(r["frame"]), r["arm"]
        sah[a][p, f], roots[a][p, f], nodes[a][p, f] = float(r["sah_sum"]), float(r["rebuilt_roots"]), float(r["rebuilt_nodes"])
    return {"block": block, "sah": sah, "roots": roots, "nodes": nodes, "prof": F184.read_tool_csv(ctx.root / t["profile"])[1],
            "fallback": F184.read_tool_csv(ctx.root / t["fallback"])[1], "blocks_raw": timing_rows}


def _phase_table(prows_list: List[Any], arm: str, frames: int) -> Dict[str, Any]:
    """Per-frame time of each part of one arm (summed over meshes and paths) and the shares (idea 205's method)."""
    sums = {p: 0.0 for p in PHASES}
    total = 0.0
    denom = 0.0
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
        shares = R184.phase_shares(sums, total)
    except ValueError as exc:
        raise fc.StepFailed(f"{arm}: the phase timers do not add up: {exc}") from exc
    per_frame = {p: sums[p] / denom / 1e3 for p in PHASES}
    per_frame["rest"] = max(total - sum(sums.values()), 0.0) / denom / 1e3
    return {"per_frame_us": per_frame, "total_per_frame_us": total / denom / 1e3, "share": shares}


def body_score(ctx: Context) -> Dict[str, Any]:
    """From the timed files: per mesh the time of an arm over the growth rule's (sum over the held paths); the median over
    meshes with its 95 % range (bootstrap over whole paths and meshes); the tree cost per mesh; the A/A control; the worst
    of the gated arm's models for every leg. Writes stats.json (the gate's numbers) and scores.json (everything reported)."""
    held = list(ctx.out["held"])
    arms = list(ctx.out["timed_arms"])
    pickers = list(ctx.out["pickers"])
    frames, paths = int(ctx.p["frames"]), len(_path_ids(ctx, "held"))
    t = CFG["timing"]
    data = {m: _read_mesh(ctx, m, arms, paths, frames) for m in held}
    blk = {a: np.stack([data[m]["block"][a] for m in held]) for a in arms}      # (meshes, paths)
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

    notes: List[str] = []
    degenerate = [m for i, m in enumerate(held) if not roots["growth"][i].any()]
    short = sum(1 for m in held for r in data[m]["blocks_raw"] if float(r["block_ns_median"]) < float(t["block_min_ns"]))
    if short:
        notes.append(f"{short} timed blocks are shorter than {float(t['block_min_ns']) / 1e6:.0f} ms (a precision note, not a gate rule)")
    per_seed = {p: {"vs_growth": ratio(p, "growth"), "vs_engine": ratio(p, "baseline"),
                    "tree_vs_growth": tree(p, "growth"), "tree_vs_engine": tree(p, "baseline")} for p in pickers}
    worst = max(pickers, key=lambda p: per_seed[p]["vs_growth"]["median"])
    aa = ratio("baseline_twin", "baseline")
    top = lambda f: float(max(f(per_seed[p]) for p in pickers))  # noqa: E731  (the worst model of the gated arm for a leg)
    stats = {
        "time_vs_growth_med": top(lambda s: s["vs_growth"]["median"]), "time_vs_growth_hi": top(lambda s: s["vs_growth"]["hi"]),
        "time_vs_engine_med": top(lambda s: s["vs_engine"]["median"]),
        "tree_vs_growth_med_pct": top(lambda s: s["tree_vs_growth"]["median_pct"]),
        "tree_vs_growth_max_mesh_pct": top(lambda s: s["tree_vs_growth"]["max_mesh_pct"]),
        "aa_ratio": aa["median"], "aa_half_width": aa["half_width"],
    }
    reported = [a for a in arms if a not in ("growth", "baseline_twin")]
    arm_table = {a: {"time_vs_growth": ratio(a, "growth"), "tree_vs_growth": tree(a, "growth"),
                     "us_per_frame": float(blk[a].sum() / (blk[a].size * frames) / 1e3),
                     "rebuilt_nodes_per_frame": float(nodes[a].mean()), "rebuilt_subtrees_per_frame": float(roots[a].mean())}
                 for a in reported + ["growth"]}
    fallback: Dict[str, Dict[str, float]] = {}
    for m in held:
        for r in data[m]["fallback"]:
            f = fallback.setdefault(r["arm"], {"growth_rule_frames": 0.0, "safety_frames": 0.0, "safety_nodes": 0.0,
                                               "nonfinite_frames": 0.0, "nonfinite_nodes": 0.0, "paths_without_model": 0.0})
            for k in ("growth_rule_frames", "safety_frames", "safety_nodes", "nonfinite_frames", "nonfinite_nodes"):
                f[k] += float(r[k])
            f["paths_without_model"] += 0.0 if r["model_ok"] == "1" else 1.0
    no_model = {p: fallback.get(p, {}).get("paths_without_model", 0.0) for p in pickers}
    no_model = {p: v for p, v in no_model.items() if v > 0}
    if no_model:
        notes.append("a gated model ran the growth rule instead of its model on some held paths ("
                     + ", ".join(f"{p}: {v:.0f} paths" for p, v in no_model.items()) + "); the picker is not measured there")
    us = lambda a: arm_table[a]["us_per_frame"]  # noqa: E731
    span = us("growth") - us("perfect")
    gap_closed = (us("growth") - us(worst)) / span if span > 0 else float("nan")
    prof = [data[m]["prof"] for m in held]
    shown = ["baseline", "growth", worst, *ctx.out["other_arms"], ctx.out["ref_arm"], "perfect"]
    breakdown = {a: _phase_table(prof, a, frames) for a in shown}
    diffs = {p: breakdown[worst]["per_frame_us"][p] - breakdown["growth"]["per_frame_us"][p] for p in (*PHASES, "rest")}
    part = max(diffs, key=lambda p: abs(diffs[p]))
    verb = "slower" if breakdown[worst]["total_per_frame_us"] > breakdown["growth"]["total_per_frame_us"] else "faster"
    sentence = (f"The picker (worst model) is {verb} than the growth rule ({breakdown[worst]['total_per_frame_us']:.2f} against "
                f"{breakdown['growth']['total_per_frame_us']:.2f} us per frame in the profile pass). The part that decides is "
                f"{PHASE_LABELS[part]}: {breakdown[worst]['per_frame_us'][part]:.2f} against "
                f"{breakdown['growth']['per_frame_us'][part]:.2f} us.")
    pb = breakdown[worst]["per_frame_us"]
    inside = {"inputs_us": pb["sah_terms"] + pb["features"], "model_us": pb["inference"],
              "total_us": pb["sah_terms"] + pb["features"] + pb["inference"]}
    aa_ok = bool(abs(aa["median"] - 1.0) <= float(CFG["aa_ratio_max"]) and aa["half_width"] <= float(CFG["aa_half_width_max"]))
    scores = {"held": held, "frames": frames, "paths": paths, "gated": ctx.out["gated"], "worst_model": worst, "aa_ok": aa_ok,
              "gated_paths_without_model": no_model, "per_seed": per_seed, "aa": aa, "arms": arm_table, "fallback": fallback,
              "gap_closed": gap_closed, "breakdown": breakdown, "sentence": sentence, "inference_inside_frame": inside,
              "notes": notes, "degenerate": degenerate, "stats": stats}
    path = ctx.stage_dir / "scores.json"
    path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
    (ctx.root / "stats.json").write_text(json.dumps(stats, indent=1, default=float), encoding="utf-8")
    for k, v in stats.items():
        ctx.metrics[k] = round(float(v), 9) if np.isfinite(v) else float("nan")
    if _full(ctx):
        if degenerate:
            raise Incomplete("INCOMPLETE: the growth rule (the reference) rebuilt no subtree on: " + ", ".join(degenerate))
        if no_model:
            raise Incomplete("INCOMPLETE: a gated model ran the growth rule instead of its model on held paths ("
                             + ", ".join(f"{p}: {v:.0f} paths" for p, v in no_model.items()) + "); the picker is not measured")
        if not aa_ok:
            raise Incomplete(f"INCOMPLETE: the A/A control failed: ratio {_f(aa['median'])}, half-width {_f(aa['half_width'])} "
                             f"(limits {100 * float(CFG['aa_ratio_max']):.1f} %). Scores kept in {_rel(ctx, path)}.")
    return {"scores": _rel(ctx, path), "stats": "stats.json"}


def body_summary(ctx: Context) -> Dict[str, Any]:
    """Reads stats.json, builds one row of four 0/1 legs (cautious_core.gate_legs) and decides through GateSpec. The report
    leads with the deciding number. A quick run is always INCOMPLETE and prints no decision ("not judged")."""
    stats_path = ctx.root / "stats.json"
    if not stats_path.is_file() or "scores" not in ctx.out:
        raise Incomplete("INCOMPLETE: no stats.json; the score stage has not run")
    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    sc = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
    count = json.loads((ctx.root / ctx.out["count"]).read_text(encoding="utf-8"))
    inf = json.loads((ctx.root / ctx.out["inference"]).read_text(encoding="utf-8"))
    legs = CC.gate_legs(stats, tree_max_pct=TOL_MED, mesh_max_pct=TOL_MESH, aa_ratio_max=float(CFG["aa_ratio_max"]),
                        aa_half_max=float(CFG["aa_half_width_max"]))
    result = GATE_SPEC.evaluate([{"unit": "run", **legs}], expected=1)
    g = ctx.out["gated_row"]
    worst, held = sc["worst_model"], sc["held"]
    pct = lambda r: 100.0 * (1.0 - r)  # noqa: E731
    lines = [f"# {IDEA.name} - summary ({ctx.mode} run)", "",
             f"Deciding number: the picker's update time over the growth rule's, worst of {len(sc['per_seed'])} timed model(s), "
             f"median over {len(held)} fresh meshes: {_f(stats['time_vs_growth_med'])} ({pct(stats['time_vs_growth_med']):+.1f} % faster; "
             f"the 95 % range ends at {_f(stats['time_vs_growth_hi'])}; both must be below 1). Tree cost against the growth rule: "
             f"{stats['tree_vs_growth_med_pct']:+.2f} % at the median, {stats['tree_vs_growth_max_mesh_pct']:+.2f} % on the worst mesh "
             f"(limits {TOL_MED:g} % and {TOL_MESH:g} %).", "", f"gate: {GATE}", "", DECLARED, ""]
    not_judged = ("quick run: wiring only, 2 meshes of the quick seed, never a result" if ctx.mode == "quick"
                  else ("the A/A control is not met, so the timed numbers are not valid" if not legs["aa_control_ok"] else ""))
    if not_judged:
        lines += [f"Decision: not judged ({not_judged}).", ""]
        lines += [f"- {k}: wiring only, not judged (the value reads {'met' if legs[k] else 'not met'})" for k in CFG["gate_criteria"]]
    else:
        lines += [f"Decision: {result.verdict} ({result.detail}).", ""]
        lines += [f"- {k}: {'met' if legs[k] else 'not met'}" for k in CFG["gate_criteria"]]
    lines += ["", f"Gated arm: {ctx.out['gated']} ({g['kind']} arm, setting {g['cid']}, threshold {g['tau']:.4g}); picked on the timed "
              f"models (tree at most {CFG['pick_tolerance_median_pct']:g} % at the median and {CFG['pick_tolerance_mesh_pct']:g} % on the "
              f"worst validation mesh, every seed); the count predicted {100 * g['net_saving']:.2f} % net saving. Oracle ratio R* "
              f"{float(CFG['r_star']):g}. A/A control (engine rule timed twice): ratio {_f(stats['aa_ratio'])}, half-width "
              f"{_f(stats['aa_half_width'])}.", "",
              "## Every arm on the held paths (time over the growth rule: median over meshes, 95 % range; tree against growth)", "",
              "| arm | time / growth | 95 % range | tree median | tree worst mesh | us per frame | rebuilt nodes per frame |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for a, v in sc["arms"].items():
        tv, tr = v["time_vs_growth"], v["tree_vs_growth"]
        lines.append(f"| {a} | {_f(tv['median'])} | {_f(tv['lo'])} to {_f(tv['hi'])} | {tr['median_pct']:+.2f} % | "
                     f"{tr['max_mesh_pct']:+.2f} % | {v['us_per_frame']:.2f} | {v['rebuilt_nodes_per_frame']:.2f} |")
    lines += ["", (f"Gap closed between the growth rule and the perfect picker (the oracle's roots replayed at no decision cost): "
                    f"{100 * sc['gap_closed']:.0f} %." if np.isfinite(sc["gap_closed"]) else "Gap closed: n/a (the perfect picker is not faster)."),
              "", "## Per model of the gated arm and per mesh (time over growth; tree against growth)", "",
              "| model arm | median time | range end | tree median | " + " | ".join(held) + " |",
              "|---|---:|---:|---:|" + "---:|" * len(held)]
    for p, s in sc["per_seed"].items():
        cells = [f"{t:.3f} / {s['tree_vs_growth']['per_mesh'][m]:+.1f} %" for m, t in zip(held, s["vs_growth"]["per_mesh"])]
        lines.append(f"| {p}{' (worst)' if p == worst else ''} | {_f(s['vs_growth']['median'])} | {_f(s['vs_growth']['hi'])} | "
                     f"{s['tree_vs_growth']['median_pct']:+.2f} % | " + " | ".join(cells) + " |")
    lines += ["", "## Time by part per frame (profile pass; microseconds and share of the arm's frame)", "",
              "| arm | " + " | ".join(PHASE_LABELS[p] for p in (*PHASES, "rest")) + " | total |",
              "|---|" + "---:|" * (len(PHASES) + 2)]
    for a, bd in sc["breakdown"].items():
        cells = [f"{bd['per_frame_us'][p]:.2f} ({100.0 * bd['share'][p]:.0f} %)" for p in (*PHASES, "rest")]
        lines.append(f"| {a} | " + " | ".join(cells) + f" | {bd['total_per_frame_us']:.2f} |")
    ins = sc["inference_inside_frame"]
    lines += ["", sc["sentence"], "", "## Inference (reported; the picker's answer is used on the CPU, inside the frame)", "",
              f"- CPU, inside the frame (profile pass, worst model): inputs {ins['inputs_us']:.2f} us + model {ins['model_us']:.2f} us = "
              f"{ins['total_us']:.2f} us per frame. There is no separate cost limit (owner pick, decision 358); the cost is inside the timed number.",
              "", "| arm | CPU inputs, us | CPU model p50 | p95 | p99 |", "|---|---:|---:|---:|---:|"]
    for name, c in inf["cpu"].items():
        lines.append(f"| {name} | {c['inputs']:.2f} | {c['p50']:.2f} | {c['p95']:.2f} | {c['p99']:.2f} |")
    lines += ["", "GPU numbers, QUOTED from idea 217's record (" + inf["gpu_source"] + "), not measured here; they are for idea 217's "
              "own chosen settings, not for the arms above:", "",
              "| family | GPU batch 1 p50, us | p95 | p99 | batched, us per frame |", "|---|---:|---:|---:|---:|"]
    for fam, q in inf["gpu_quoted"].items():
        lines.append(f"| {fam} | {q['batch1_p50_us']:.0f} | {q['batch1_p95_us']:.0f} | {q['batch1_p99_us']:.0f} | {q['batched_us_per_frame']:.3f} |")
    lines += ["", PC217.gpu_round_trip_sentence([q["batch1_p50_us"] for q in inf["gpu_quoted"].values()],
                                                sc["arms"]["growth"]["us_per_frame"]),
              "The picker's answer is used on the CPU (the update is CPU work), so the CPU numbers are the ones inside the timed frame.",
              "", "## Eligibility table of the count (validation paths, the timed models)", "",
              "| arm | setting | threshold | eligible | rebuilt nodes avoided | tree median | tree worst mesh | cost, us | predicted net saving |",
              "|---|---|---:|---|---:|---:|---:|---:|---:|"]
    for r in count["rows"]:
        lines.append(f"| {r['kind']}{' (gated)' if r['arm'] == ctx.out['gated'] else ''} | {r['cid']} | {r['tau']:.4g} | "
                     f"{'yes' if r['eligible'] else 'no'} | {100 * r['avoided']:.1f} % | {r['tree_median_pct']:+.2f} % | "
                     f"{r['tree_max_mesh_pct']:+.2f} % | {r['cost_us']:.2f} | {100 * r['net_saving']:.2f} % |")
    lines += ["", "## Fallbacks on the held paths (frames, summed over meshes and paths)", ""]
    for a, f in sc["fallback"].items():
        lines.append(f"- {a}: safety rule {f['safety_frames']:.0f} frames ({f['safety_nodes']:.0f} nodes); non-finite score "
                     f"{f['nonfinite_frames']:.0f} frames; growth rule for the whole arm {f['growth_rule_frames']:.0f} frames")
    lines += ["", "## Notes", ""] + [f"- {x}" for x in (sc["notes"] + count["notes"] or ["none"])]
    lines += ["", "## Real time per stage (seconds)", "", "| stage | seconds |", "|---|---:|"]
    lines += [f"| {k[len('seconds_'):]} | {v} |" for k, v in ctx.out.items() if k.startswith("seconds_")]
    lines += ["", "## Not verified", "",
              "- Rays: none are traced. The tree cost (SAH sum) stands in for traversal cost, as in ideas 205, 214 and 217.",
              "- Drift only, synthetic translation; T100k meshes only; larger meshes (T250k, T500k) not run.",
              "- The held meshes are new groupings of idea 89's closed meshes (new seeds), not new source models, and share source "
              "models with the calibration meshes.",
              "- The models were trained by idea 217 with its held meshes unseen; nothing is refitted here. The timed models were "
              "fitted on all calibration meshes, so the validation meshes were seen by them; that is why the pick uses half the tolerance.",
              "- The count's predicted net saving is a model from idea 214's part times, not a measurement.",
              "- The profile pass and the inference bench add one clock read per timed part; their numbers run slightly high.",
              "- GPU inference is quoted from idea 217's record, not re-measured.",
              "- No picture is produced (no rendering), so there are no screenshots.",
              "- A quick run reads idea 217's record for the count side (2 meshes, 2 validation paths, 2 thresholds per setting), "
              "uses 2 meshes of its own seed, 64 frames and its own held path ids; never a result.", ""]
    report = ctx.stage_dir / "summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:3]))
    if ctx.mode == "quick":
        raise Incomplete("quick run: wiring only, never a verdict")
    if not_judged:
        raise Incomplete("INCOMPLETE: not judged: " + not_judged)
    return ctx.decide_gate(result, report=str(report.relative_to(ctx.root).as_posix()), note=DECLARED)


def run_timed(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Run one stage body in a worker thread with its own timeout (as ideas 205, 214 and 217 do)."""
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:  # noqa: BLE001
            box["exc"] = exc

    worker = threading.Thread(target=target, name=f"stage-{name}", daemon=True)
    worker.start()
    worker.join(float(timeout_s))
    if worker.is_alive():
        raise fc.StepFailed(f"stage {name} passed its {timeout_s:.0f} s timeout")
    if "exc" in box:
        raise box["exc"]
    return box.get("out", {})


def _stage(name: str, body: Callable[[Context], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        limit = float(CFG["stage_limits"][name]["timeout_s"])
        DEADLINE["t"] = time.time() + limit
        t0 = time.time()
        out = dict(run_timed(name, lambda: body(ctx), limit))
        out[f"seconds_{name}"] = round(time.time() - t0, 1)  # the real time of this stage, for the summary
        return out
    return Stage(name, fn, doc)


STAGES = [
    _stage("source", body_source, "pins, the tool, the seeds (none used earlier), the stage limits"),
    _stage("meshes", body_meshes, "fresh held meshes through idea 205's draw, check and preparation"),
    _stage("motion", body_motion, "idea 214 drift paths for the fresh meshes (held ids); idea 217's validation files are read by path"),
    _stage("merge", body_merge, "vote model per rf and gbt setting; parity against the mean of the seed scores"),
    _stage("count", body_count, "timed-model replays on validation; eligibility; the pick; the go rule"),
    _stage("inference", body_inference, "CPU inference per call; GPU quoted from idea 217"),
    _stage("timing", body_timing, "the timed run on the held paths of the fresh meshes"),
    _stage("score", body_score, "medians, ranges, A/A, tree costs, time by part into stats.json"),
    _stage("summary", body_summary, "gate C with four legs (GateSpec), summary.md"),
]

# a raised time limit keeps finished stages: the stage limits and any "_" key stay out of the resume fingerprint
_FP_CFG = {k: v for k, v in CFG.items() if k != "stage_limits" and not str(k).startswith("_")}
PARAMS = Params(common=dict(config=_FP_CFG, seeds=[int(s) for s in SEEDS]),
                full=dict(frames=int(CFG["frames"]), paths=len(_path_ids(SimpleNamespace(mode="full", p={}), "held")),
                          meshes=int(CFG["mesh_sources"]["held_mesh_count"]), repeats=int(CFG["timing"]["repeats"])),
                quick=dict(frames=int(CFG["quick"]["frames"]), paths=int(CFG["quick"]["paths"]),
                           meshes=int(CFG["quick"]["meshes"]), repeats=int(CFG["quick"]["repeats"])))

# Timed on the hardware: count and inference (native cost of the models), timing (the gate).
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC,
                timed_stages=["count", "inference", "timing"])

if __name__ == "__main__":
    PIPE.main()
