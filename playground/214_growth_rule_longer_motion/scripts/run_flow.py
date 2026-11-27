"""
Idea 214 - the growth rule against never rebuilding on longer motion (400 frames, two motion kinds). A MEASUREMENT: the
numbers are reported and never decide; PASS only means the measurement is valid. Follows idea 205 (winner: growth rule,
tau 2.5), on idea 205's 12 test meshes, timed by idea 184's CPU tool (build-variants/x184) at its pin.

Motion kinds: 'drift' (group boxes move away and never return) and 'growing' (idea 205's sine motion repeated in 32-frame cycles,
amplitude 1x to 3x). Arms: baseline (the engine rule), baseline_b (its A/A twin), growth:2.5, always_refit (never
rebuilding), interval:8 (reported only). The ray traversal cost is not measured; the summary gives one model line only.

Stages: source, motion, timing, score, summary.
Quick (--quick): 2 meshes, 64 frames, 2 paths, 3 timed rounds; wiring only, never a verdict.

    python -B scripts/run_flow.py --quick          wiring only (INCOMPLETE by design)
    python -B scripts/run_flow.py                  full run
    python -B scripts/run_flow.py --describe-gate  the declarations as one JSON line; nothing runs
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
from typing import Any, Callable, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import budget_core as BC  # noqa: E402  (this idea's pure helpers)
import long_motion as LM  # noqa: E402  (this idea's motion generators)
import flow_common as fc  # type: ignore # noqa: E402
import power_guard  # type: ignore # noqa: E402  (_shared, standard library only)
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402  (_shared, pure)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "longer_motion.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (read only). A pin mismatch is not an import error; the source
    stage ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


F184 = _load("idea184_flow", CFG["idea184_flow"])  # read_group_table, read_tool_csv, the tool's helpers (idea 118 core)
Q118, R, K = F184.Q118, F184.R, F184.K  # K: idea 118's core (its split_bootstrap_draws), as idea 205 imports it

TOOL = fc.REPO / CFG["tool"]
MAX_DEPTH = int(CFG["max_root_depth"])
INTERVAL = int(CFG["interval_frames"])
TAU = float(CFG["tau"])
QUALITY_LIMIT = float(CFG["quality_limit"])
MOTION_KINDS = tuple(CFG["motion_kinds"])
BINS = [(int(lo), int(hi)) for lo, hi in CFG["frame_bins"]]
ARMS = ("baseline", "baseline_b", "growth", "always_refit", f"interval_{INTERVAL}")
ENGINE_COMPARED = ("growth", "always_refit", f"interval_{INTERVAL}")
PHASES = ("refit", "sah_terms", "features", "inference", "roots", "rebuild", "second_refit")
PHASE_LABELS = {"refit": "the refit", "sah_terms": "the SAH sum", "features": "the feature build",
                "inference": "the network inference", "roots": "the root choice", "rebuild": "the subtree rebuilds",
                "second_refit": "the second refit", "rest": "the rest of the frame"}
KIND_TEXT = {
    "drift": (f"Group boxes move away and never return: the moving slab is translated along its own direction at winner "
              f"205's first-frame speed (shift x scene size x 2 pi / {CFG['motion']['drift']['reference_frames']} frames, "
              "the same for every frame count), so the displacement grows linearly: about 7.9 scene sizes over 400 frames."),
    "growing": (f"Idea 205's sine motion repeated in {CFG['motion']['growing']['cycle_frames']}-frame cycles (as idea 205; "
                "the last cycle may be partial). The amplitude grows linearly per full cycle from 1x (first cycle) to "
                f"{CFG['motion']['growing']['amplitude_last']:g}x (last full cycle; a partial cycle keeps that amplitude). "
                "Every cycle starts and ends at the input boxes."),
}
DEADLINE: Dict[str, float] = {"t": float("inf")}  # the current stage's deadline (set by _stage)

GATE = ("Idea 214 validity gate (measurement only). Validity: on every mesh and motion kind of the run, the pinned tool, "
        "trees and groups tables are unchanged, and each timed file has the header and the row count the design states. "
        "The time, SAH, rebuild and phase numbers are reported and never decide the verdict; a failed A/A control ends the "
        "run INCOMPLETE.")
DECLARED = ("MEASUREMENT ONLY. PASS means the measurement is valid, never that a rule is faster, lighter or better in "
            "quality (decided by a stand-in reader in the owner's absence, 2026-11-27)")
GATE_SPEC = GateSpec(
    quantifier="every", unit="run",
    criteria=(Criterion("pins_match", "==", 1), Criterion("rows_complete", "==", 1)),
    quantifier_phrase="on every mesh and motion kind of the run", min_units=1,
    baseline="none: a validity gate; the engine rule is the reference of the reported numbers only",
    notes="validity only; no time or quality criterion is gated",
)


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _meshes(ctx: Context) -> List[str]:
    return list(CFG["meshes"])[: int(ctx.p["meshes"])]


def split_bootstrap_214(n_paths: int) -> np.ndarray:
    """The bootstrap draws over whole paths (resamples, n_paths): idea 118's split_bootstrap_draws through idea 184's flow, with
    the resamples and seed of the config (idea 205's way). The random draw lives in that core, not in this flow."""
    return K.split_bootstrap_draws(int(n_paths), int(CFG["ci_resamples"]), int(CFG["ci_seed"]))


def _pin_check(pins: Dict[str, str]) -> None:
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/longer_motion.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def run_timed(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Run one stage body in a worker thread with its own timeout (as idea 205 does)."""
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:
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
        out[f"seconds_{name}"] = round(time.time() - t0, 1)  # the elapsed time of this stage, for the summary
        return out
    return Stage(name, fn, doc)


def _kill(proc: subprocess.Popen) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    try:
        proc.kill()
    except OSError:
        pass


def _run_tool(args: List[str], log: Path) -> Any:
    """The tool with the stage deadline: past it the process tree is killed and the step fails. Exit 3 is the battery
    refusal (INCOMPLETE); any other code other than 0 fails the step. The binary goes into the ledger."""
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built; build it with playground/184_refit_or_rebuild_reset/cpp/build_tool.bat")
    fc._record_binary(str(TOOL))
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "wb") as fh:
        proc = subprocess.Popen([str(TOOL), *args], cwd=str(fc.REPO), stdout=fh, stderr=subprocess.STDOUT)
        while proc.poll() is None:
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                pass
            if time.time() > DEADLINE["t"]:
                _kill(proc)
                raise fc.StepFailed(f"timeout: {TOOL.name} passed the stage deadline; its process tree was killed")
    if proc.returncode == 3:
        raise Incomplete("the tool reports the laptop on battery; plug in and re-run")
    if proc.returncode != 0:
        raise fc.StepFailed(f"{TOOL.name} exit {proc.returncode}; see {log.name}")
    return proc


def _power_check(ctx: Context) -> Dict[str, Any]:
    """The power plan must read Turbo before any timed stage (as idea 205 does)."""
    g = power_guard.check(ctx.mode)
    if not g["ok"] or g.get("override"):
        raise Incomplete("BLOCKED: power plan: " + str(g.get("message", "")))
    return g


def _reading(g: Dict[str, Any]) -> Dict[str, Any]:
    return {"ok": bool(g["ok"]), "override": bool(g.get("override")), "message": str(g.get("message", "")),
            "plan": str(g.get("plan", ""))}


def _header_problems(header: Dict[str, str], frames: int, repeats: int) -> List[str]:
    out: List[str] = []
    for key, want in (("order_seed", int(CFG["order_seed"])), ("warmup", int(CFG["warmup"])),
                      ("max_root_depth", MAX_DEPTH), ("interval", INTERVAL), ("block_min_ns", int(CFG["block_min_ns"])),
                      ("frames", frames), ("repeats", repeats)):
        if header.get(key) != str(want):
            out.append(f"{key} {header.get(key)!r}, expected {want}")
    if header.get("ac_power") == "0" and not CFG["allow_battery"]:
        out.append("the laptop was on battery")
    return out


# -- stages ---------------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    """The pins (the tool, idea 184's and idea 118's cores, and every mesh's tree and groups file), the tool's sha256 and its
    --self-check."""
    pins = dict(CFG["pins"])
    for v in CFG["meshes"].values():
        pins[v["tree"]] = v["tree_sha256"]
        pins[v["groups"]] = v["groups_sha256"]
    _pin_check(pins)
    if not TOOL.is_file():
        raise Incomplete(f"{CFG['tool']} is not built; build it with playground/184_refit_or_rebuild_reset/cpp/build_tool.bat")
    digest = fc.sha256_file(TOOL)
    if not CFG["tool_sha256"]:
        raise Incomplete(f"configs/longer_motion.json tool_sha256 is empty; pin {CFG['tool']} ({digest})")
    if digest != CFG["tool_sha256"]:
        raise fc.StepFailed(f"{CFG['tool']} is {digest}, pinned {CFG['tool_sha256']}")
    log = ctx.stage_dir / "self_check.log"
    _run_tool(["--self-check"], log)
    return {"tool": CFG["tool"], "tool_self_check": _rel(ctx, log), "pins_checked": True}


def body_motion(ctx: Context) -> Dict[str, Any]:
    """Per mesh and motion kind: ctx.p paths of ctx.p frames frames, written one path per chunk in the tool's layout. Path p is
    seeded motion_seed + path_id_offset + p (ids 96 and up: idea 205's generator used ids 0 to 95), the same for both kinds.
    Frame 0 is the mesh's input boxes."""
    frames, paths = int(ctx.p["frames"]), int(ctx.p["paths"])
    seed = int(CFG["motion_seed"]) + int(CFG["path_id_offset"])
    motions: Dict[str, Any] = {}
    for m in _meshes(ctx):
        _, centre, area, _ = F184.read_group_table(fc.REPO / CFG["meshes"][m]["groups"])
        boxes0 = Q118.group_boxes_from_table(centre, area)
        for kind in MOTION_KINDS:
            path = ctx.stage_dir / m / f"{kind}.bin"
            info = LM.write_motion(path, boxes0, kind, paths, frames, seed, CFG["motion"][kind])
            if info["bytes"] != info["expected_bytes"]:
                raise fc.StepFailed(f"{m} {kind}: {info['bytes']} bytes written, {info['expected_bytes']} expected")
            motions.setdefault(m, {})[kind] = {"file": _rel(ctx, path), "groups": info["groups"], "bytes": info["bytes"]}
            print(f"  {m} {kind}: {paths} paths of {frames} frames, {info['groups']} groups, {info['bytes'] / 1e6:.1f} MB")
    return {"motions": motions}


def body_timing(ctx: Context) -> Dict[str, Any]:
    """Five arms on the paths, in the same rounds, with the profile pass: per mesh and motion kind. The power plan is read
    before the first run and after the last."""
    before = _power_check(ctx)
    frames, paths, repeats = int(ctx.p["frames"]), int(ctx.p["paths"]), int(ctx.p["repeats"])
    idl = ",".join(str(i) for i in range(paths))
    timed: Dict[str, Any] = {}
    for m in _meshes(ctx):
        for kind in MOTION_KINDS:
            folder = ctx.stage_dir / m / kind
            folder.mkdir(parents=True, exist_ok=True)
            arms = ["--arm", "baseline=baseline", "--arm", "baseline_b=baseline", "--arm", f"growth=growth:{TAU:.9g}",
                    "--arm", "always_refit=always_refit", "--arm", f"interval_{INTERVAL}=interval:{INTERVAL}"]
            prefix = folder / "run"
            _run_tool(["--tree", str(fc.REPO / CFG["meshes"][m]["tree"]),
                       "--motion", str(ctx.root / ctx.out["motions"][m][kind]["file"]), *arms, "--path-ids", idl,
                       "--warmup", str(int(CFG["warmup"])), "--repeats", str(repeats),
                       "--order-seed", str(int(CFG["order_seed"])), "--max-root-depth", str(MAX_DEPTH), "--profile",
                       "--out", str(prefix)], log=folder / "tool.log")
            checks = {"timing": (Path(f"{prefix}_timing.csv"), paths * len(ARMS)),
                      "update": (Path(f"{prefix}_update.csv"), paths * frames * len(ARMS)),
                      "profile": (Path(f"{prefix}_profile.csv"), paths * len(ARMS))}
            for key, (path, want) in checks.items():
                if not path.is_file():
                    raise fc.StepFailed(f"{m} {kind}: the tool wrote no {path.name}")
                header, rows = F184.read_tool_csv(path)
                problems = _header_problems(header, frames, repeats)
                if problems:
                    raise fc.StepFailed(f"{m} {kind}: {path.name} header: " + "; ".join(problems))
                if len(rows) != want:
                    raise fc.StepFailed(f"{m} {kind}: {path.name} has {len(rows)} rows, expected {want}")
            timed.setdefault(m, {})[kind] = {"timing": _rel(ctx, checks["timing"][0]),
                                             "update": _rel(ctx, checks["update"][0]),
                                             "profile": _rel(ctx, checks["profile"][0])}
            print(f"  {m} {kind}: {len(ARMS)} arms on {paths} paths")
    after = power_guard.check(ctx.mode)
    if (bool(after["ok"]), bool(after.get("override")), str(after.get("plan", ""))) != \
            (bool(before["ok"]), bool(before.get("override")), str(before.get("plan", ""))):
        raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + str(after.get("message", "")))
    return {"timed": timed, "power": {"before": _reading(before), "after": _reading(after)}, "rows_complete": True}


def _read_kind(ctx: Context, m: str, kind: str, paths: int, frames: int) -> Dict[str, Any]:
    """Timed blocks (path x arm), per-frame update rows (path x frame x arm) and profile rows of one mesh and kind."""
    t = ctx.out["timed"][m][kind]
    block = {a: np.zeros(paths) for a in ARMS}  # nanoseconds per run of a whole path (block / K)
    sah = {a: np.zeros((paths, frames)) for a in ARMS}
    reb = {a: np.zeros((paths, frames)) for a in ARMS}
    _, trows = F184.read_tool_csv(ctx.root / t["timing"])
    for r in trows:
        p = int(r["path"])
        if r["arm"] in block and p < paths:
            # the timed block holds K runs of the whole path: divide, so each path counts once, not K times
            block[r["arm"]][p] = float(r["block_ns_median"]) / float(r["k_repeats"])
    _, urows = F184.read_tool_csv(ctx.root / t["update"])
    for r in urows:
        p, f = int(r["path"]), int(r["frame"])
        if r["arm"] in sah and p < paths and f < frames:
            sah[r["arm"]][p, f] = float(r["sah_sum"])
            reb[r["arm"]][p, f] = float(r["rebuilt_roots"])
    _, prows = F184.read_tool_csv(ctx.root / t["profile"])
    return {"block": block, "sah": sah, "reb": reb, "prof": prows}


def _phase_table(prows_list: List[Any], arm: str, frames: int) -> Dict[str, Any]:
    """Per-frame time of each phase of one arm (summed over meshes and paths) and the phase shares (idea 205's method)."""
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
        shares = R.phase_shares(sums, total)
    except ValueError as exc:
        raise fc.StepFailed(f"{arm}: the phase timers do not add up: {exc}") from exc
    per_frame = {p: sums[p] / denom / 1e3 for p in PHASES}
    per_frame["rest"] = max(total - sum(sums.values()), 0.0) / denom / 1e3
    return {"per_frame_us": per_frame, "total_per_frame_us": total / denom / 1e3, "share": shares}


def _largest(bd: Dict[str, Any]) -> Dict[str, Any]:
    """The largest part of one arm's frame (idea 205's decider, reduced to one arm): its key, microseconds and share."""
    top = max((*PHASES, "rest"), key=lambda p: bd["per_frame_us"][p])
    return {"part": top, "us": bd["per_frame_us"][top], "share": bd["share"][top]}


def body_score(ctx: Context) -> Dict[str, Any]:
    """Per motion kind, pooled over the meshes: the degenerate guards, the A/A control, the time ratios with their bootstrap
    ranges over whole paths, the SAH ratios per frame bin, the rebuilds per frame, the time per frame, the model line and the
    phase table. Writes scores.json; a failed A/A control or a degenerate reference ends the run INCOMPLETE."""
    frames, paths = int(ctx.p["frames"]), int(ctx.p["paths"])
    meshes = _meshes(ctx)
    draws = split_bootstrap_214(paths)
    level = float(CFG["ci_level"])
    ratio_max, half_max = float(CFG["aa_ratio_max"]), float(CFG["aa_half_width_max"])
    problems: List[str] = []
    degenerate: List[str] = []
    notes: List[str] = []
    kinds: Dict[str, Any] = {}
    bin_labels = [label for label, _ in BC.bin_frames(BINS, frames)]
    for kind in MOTION_KINDS:
        data = {m: _read_kind(ctx, m, kind, paths, frames) for m in meshes}
        blk = {a: np.stack([data[m]["block"][a] for m in meshes]) for a in ARMS}  # (meshes, paths)
        sah = {a: np.stack([data[m]["sah"][a] for m in meshes]) for a in ARMS}  # (meshes, paths, frames)
        reb = {a: np.stack([data[m]["reb"][a] for m in meshes]) for a in ARMS}
        # The INCOMPLETE guard is for the reference only: an engine rule that never rebuilds has no meaning as a reference.
        if not reb["baseline"].any():
            degenerate.append(f"{kind}: the engine rule (the reference) rebuilt no subtree on any path and frame, so its "
                              "time and SAH ratios have no meaning")
        # A growth rule that never rebuilds on a kind is a result, not an error: it is written to the notes.
        if not reb["growth"].any():
            notes.append(f"{kind}: the growth rule rebuilt no subtree on any path and frame (it never rebuilt on this motion "
                         "kind); reported as a result, not an error")
        ctrl = BC.control(blk["baseline_b"], blk["baseline"], draws, level)
        problems += BC.control_problems(f"{kind} A/A (engine rule timed twice)", ctrl, ratio_max, half_max)
        time_arms = {a: BC.time_ratio(blk[a], blk["baseline"], draws, level) for a in ENGINE_COMPARED}
        per_mesh = {m: {"growth": float(blk["growth"][i].sum() / blk["baseline"][i].sum()),
                        "always_refit": float(blk["always_refit"][i].sum() / blk["baseline"][i].sum()),
                        "sah_growth": float(sah["growth"][i].sum() / sah["baseline"][i].sum()),
                        "sah_always_refit": float(sah["always_refit"][i].sum() / sah["baseline"][i].sum())}
                    for i, m in enumerate(meshes)}
        sah_bins = {a: BC.sah_ratio_by_bin(sah[a], sah["baseline"], BINS, frames) for a in ENGINE_COMPARED}
        sah_all = {a: BC.sah_ratio_all(sah[a], sah["baseline"]) for a in ENGINE_COMPARED}
        rebuilds = {a: BC.rebuilds_per_frame(reb[a], BINS, frames) for a in ("baseline", "growth", "always_refit")}
        us = {a: BC.us_per_frame(blk[a], frames) for a in ("baseline", "growth", "always_refit")}
        model = BC.model_line(us["baseline"] - us["growth"], sah_all["growth"])
        breakdown = {arm: _phase_table([data[m]["prof"] for m in meshes], arm, frames) for arm in ("baseline", "growth")}
        largest = {arm: _largest(bd) for arm, bd in breakdown.items()}
        cyc = None
        if kind == "growing":  # the per-cycle table: bins of cycle_frames, with the amplitude of each cycle
            cf = int(CFG["motion"]["growing"]["cycle_frames"])
            cbins = BC.cycle_bins(cf, frames)
            cyc = {"bins": cbins,
                   "amplitude": LM.cycle_amplitudes(frames, cf, float(CFG["motion"]["growing"]["amplitude_last"])),
                   "sah": {a: BC.sah_ratio_by_bin(sah[a], sah["baseline"], cbins, frames) for a in ("growth", "always_refit")},
                   "rebuilds": {a: BC.rebuilds_per_frame(reb[a], cbins, frames) for a in ("baseline", "growth", "always_refit")}}
        kinds[kind] = {"time": time_arms, "aa": ctrl, "per_mesh": per_mesh, "sah_bins": sah_bins, "sah_all": sah_all,
                       "rebuilds": rebuilds, "us": us, "saved_us": us["baseline"] - us["growth"], "model": model,
                       "breakdown": breakdown, "largest": largest, "cycles": cyc}
    path = ctx.stage_dir / "scores.json"
    out = {"meshes": meshes, "frames": frames, "paths": paths, "tau": TAU, "bins": BINS, "bin_labels": bin_labels,
           "kinds": kinds, "problems": problems, "degenerate": degenerate, "notes": notes}
    path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    if degenerate:
        raise Incomplete("INCOMPLETE: degenerate reference: " + "; ".join(degenerate))
    if problems:
        raise Incomplete("INCOMPLETE: " + "; ".join(problems))
    return {"scores": _rel(ctx, path)}


def _kind_section(kind: str, s: Dict[str, Any], labels: List[str], paths: int) -> List[str]:
    sb, rb = s["sah_bins"], s["rebuilds"]
    lines = [f"## Motion kind: {kind}", "", KIND_TEXT[kind], "",
             "### SAH sum against the engine rule, per frame bin (pooled over meshes and paths)", "",
             "| frames (1-based) | growth / engine | never rebuilding / engine | interval 8 / engine | rebuilt subtrees per "
             "frame: engine | growth | never rebuilding |", "|---|---:|---:|---:|---:|---:|---:|"]
    for label in labels:
        g, n, i = sb["growth"][label], sb["always_refit"][label], sb[f"interval_{INTERVAL}"][label]
        lines.append(f"| {label} ({g['frames']} frames) | {_f(g['ratio'])} | {_f(n['ratio'])} | {_f(i['ratio'])} | "
                     f"{_f(rb['baseline'][label])} | {_f(rb['growth'][label])} | {_f(rb['always_refit'][label])} |")
    lines.append(f"| all | {_f(s['sah_all']['growth'])} | {_f(s['sah_all']['always_refit'])} | "
                 f"{_f(s['sah_all'][f'interval_{INTERVAL}'])} | "
                 f"{_f(rb['baseline']['all'])} | {_f(rb['growth']['all'])} | {_f(rb['always_refit']['all'])} |")
    if s.get("cycles"):
        cy = s["cycles"]
        lines += ["### Per cycle (growing kind: cycles of the config's cycle_frames; the last one may be partial)", "",
                  "| cycle | frames (1-based) | amplitude | growth / engine SAH | never rebuilding / engine SAH | rebuilt per frame: "
                  "engine | growth | never rebuilding |", "|---:|---|---:|---:|---:|---:|---:|---:|"]
        for i, (lo, hi) in enumerate(cy["bins"]):
            lb = f"{lo}-{hi}"
            lines.append(f"| {i + 1} | {lb} ({hi - lo + 1} frames) | {cy['amplitude'][i]:.2f}x | "
                         f"{_f(cy['sah']['growth'][lb]['ratio'])} | {_f(cy['sah']['always_refit'][lb]['ratio'])} | "
                         f"{_f(cy['rebuilds']['baseline'][lb])} | {_f(cy['rebuilds']['growth'][lb])} | "
                         f"{_f(cy['rebuilds']['always_refit'][lb])} |")
        lines.append("")
    nonempty = [lb for lb in labels if sb["always_refit"][lb]["frames"] > 0]
    first, last = nonempty[0], nonempty[-1]
    a, z = sb["always_refit"][first]["ratio"], sb["always_refit"][last]["ratio"]
    trend = "keeps rising" if z > a else "does not rise"
    within = [lb for lb in nonempty if sb["growth"][lb]["ratio"] <= QUALITY_LIMIT]
    above = [lb for lb in nonempty if lb not in within]
    lines += ["", f"Never rebuilding: SAH ratio {_f(a)} in bin {first} and {_f(z)} in bin {last}, so it {trend} over the run. "
              f"The growth rule is within {100 * (QUALITY_LIMIT - 1):.0f} % in bins: {', '.join(within) or 'none'}; above it in "
              f"bins: {', '.join(above) or 'none'}.", ""]
    lines += ["### Update time against the engine rule (pooled over meshes and paths; 95 % range by bootstrap over whole paths)",
              "", "| arm | time / engine | 95 % range |", "|---|---:|---:|"]
    for a_name, v in s["time"].items():
        lines.append(f"| {a_name} | {_f(v['ratio'])} | {_f(v['lo'])} to {_f(v['hi'])} (bootstrap over {paths} paths) |")
    aa = s["aa"]
    lines += ["", f"A/A control (engine rule timed twice): ratio {_f(aa['ratio'])}, half-width {_f(aa['half_width'])} "
              f"(limits {100 * float(CFG['aa_ratio_max']):.1f} %; bootstrap over {paths} paths).", "",
              "Per mesh, growth / engine time and never rebuilding / engine time: " +
              "; ".join(f"{m} {_f(v['growth'])} and {_f(v['always_refit'])}" for m, v in s["per_mesh"].items()), "",
              "Time per frame, microseconds (whole-path blocks divided by K times frames): " +
              ", ".join(f"{a_name} {_f(v)}" for a_name, v in s["us"].items()), ""]
    lines += ["### Time by part per frame (profile pass, microseconds and share of the frame)", "",
              "| arm | " + " | ".join(PHASE_LABELS[p] for p in (*PHASES, "rest")) + " | total |",
              "|---|" + "---:|" * (len(PHASES) + 2)]
    for arm, bd in s["breakdown"].items():
        cells = [f"{bd['per_frame_us'][p]:.2f} us ({100.0 * bd['share'][p]:.0f} %)" for p in (*PHASES, "rest")]
        lines.append(f"| {arm} | " + " | ".join(cells) + f" | {bd['total_per_frame_us']:.2f} us |")
    names = {"baseline": "the engine rule", "growth": "the growth rule"}
    lines += ["", " ".join(f"The largest part of {names[a]}'s frame is {PHASE_LABELS[v['part']]} ({v['us']:.2f} us, "
                           f"{100.0 * v['share']:.0f} % of the frame)." for a, v in s["largest"].items()), "",
              s["model"]["text"], ""]
    return lines


def body_summary(ctx: Context) -> Dict[str, Any]:
    scores = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
    row = {"unit": "run", "pins_match": 1.0 if ctx.out.get("pins_checked") else 0.0,
           "rows_complete": 1.0 if ctx.out.get("rows_complete") else 0.0}
    result = GATE_SPEC.evaluate([row], expected=1)
    labels = scores["bin_labels"]
    lines = [f"# {IDEA.name} - summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
             f"Decision: {result.verdict} ({result.detail}).", "",
             "This is a measurement. The numbers below are reported and never decide; PASS means the measurement is valid.",
             "", f"Meshes: {len(scores['meshes'])} of idea 205's test meshes ({', '.join(scores['meshes'])}), read by idea 205's "
             f"gate before; paths: {scores['paths']} seeded paths per mesh and kind; frames: {scores['frames']} (bins use "
             "1-based frame numbers; the tool's frame column is 0-based). Arms: the engine rule (baseline), growth:"
             f"{TAU:g} (idea 205's tau, frozen), never rebuilding (always_refit) and interval:{INTERVAL} (reported only).", ""]
    for kind in MOTION_KINDS:
        lines += _kind_section(kind, scores["kinds"][kind], labels, int(scores["paths"]))
    lines += ["## Notes from the scores", ""] + [f"- {x}" for x in (scores["notes"] or ["none"])] + [""]
    secs = ctx.out.items()
    lines += ["## Elapsed time per stage (seconds)", "", "| stage | seconds |", "|---|---:|"]
    lines += [f"| {k[len('seconds_'):]} | {v} |" for k, v in secs if k.startswith("seconds_")]
    lines += ["", "## Not measured", "",
              "- Ray traversal: no rays are cast, so the traversal time per frame is not known; the model line is the only "
              "statement about it.",
              "- Triangles: the group boxes are cubes of side sqrt(area) around idea 79's centroid (idea 118's stand-in), not "
              "the triangle boxes.",
              "- Time per frame by bin: the timed blocks cover whole paths, so the time is reported per path and run only.",
              "- Network inference: none in this idea (the tool's trees only).", "",
              "## What this does not say", "",
              "- The motion is synthetic (idea 118's construction); the drift kind has translation only, no turn.",
              "- The threshold is idea 205's tau 2.5, not tuned for longer motion.",
              "- At 3x the turn reaches about 1.8 radians (0.6 times 3) at the peak of the last full cycle; box growth from turning "
              "does not scale linearly with the amplitude.",
              "- A quick run uses 2 meshes, 64 frames and 2 paths; never a result.", ""]
    report = ctx.stage_dir / "summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:8]))
    if ctx.mode == "quick":
        raise Incomplete("quick run: wiring only, never a verdict")
    return ctx.decide_gate(result, report=_rel(ctx, report), note=DECLARED + ".")


STAGES = [
    _stage("source", body_source, "the pins, the tool at its pin and its --self-check"),
    _stage("motion", body_motion, "per mesh and motion kind: seeded paths of 400 frames in the tool's layout"),
    _stage("timing", body_timing, "five arms on the paths of each mesh and kind, with the profile pass"),
    _stage("score", body_score, "SAH per frame bin, time ratios with ranges, A/A control, rebuilds, phase table, model line"),
    _stage("summary", body_summary, "summary.md and the validity gate (GateSpec, one row)"),
]

PARAMS = Params(common=dict(config=CFG,
                            pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                                           for rel in CFG["pins"]}),
                full=dict(frames=int(CFG["frames"]), paths=int(CFG["paths"]), meshes=len(CFG["meshes"]),
                          repeats=int(CFG["repeats"])),
                quick=dict(frames=int(CFG["quick"]["frames"]), paths=int(CFG["quick"]["paths"]),
                           meshes=int(CFG["quick"]["meshes"]), repeats=int(CFG["quick"]["repeats"])))

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=["timing"])

if __name__ == "__main__":
    PIPE.main()
