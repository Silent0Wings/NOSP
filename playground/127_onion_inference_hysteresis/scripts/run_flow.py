"""
Idea 127 - onion inference hysteresis: the network's last answer is reused while the camera stays inside a validity envelope
(a 16-bin anisotropic map of radius and angle, fitted on training paths only). Judged on inference removed at kept fidelity,
per network, in front of idea 56's classifier, idea 100's node-pruning network and idea 106's tile light-list network.
Plan: .ignore/implementation/plan_onion_inference_hysteresis.md (sections 1 to 4). The gate is PROPOSED [ambigious] [need
revision]; the owner confirms it by multiple choice before any run.

How the reuse works. The host networks and their finished runs are read by path and pinned (configs/hysteresis.json); nothing of
theirs is run here for the decision, edited or copied. Idea 96's finished full run supplies the meshes and the rig (rig centre,
camera distances) for the camera paths.

    source      the pins (host configs and states, idea 96's state) and idea 96's inputs (mesh order, rig, distances)
    tool        this idea's C++ timing tool at its pin, then --self-check (NOT WRITTEN YET: INCOMPLETE until cpp/ exists)
    paths       per mesh: training paths (calibration) and held-out paths for each seed and speed (split_hysteresis_paths)
    reference   per network, mesh and path: the every-frame answers of the host network (NOT WIRED YET: each host network's
                input builder must be read from the host's own flow before this stage can run; INCOMPLETE until then)
    calibrate   per network and mesh: the envelope (16 bins, r and beta) and the isotropic ablation, on TRAINING pairs only
    guard       the replayed skip rate on the calibration paths must lie in [5 %, 99.5 %] for every network and mesh, else
                INCOMPLETE before timing
    timing      the tool replays each held-out path: arms every_frame, every_frame_b (A/A), hysteresis, hysteresis_iso,
                fixed_interval, drift_budget; frames.csv (NOT WIRED YET: the C++ timing tool)
    score       per network: the worst of 3 seeds per mesh, pooled decision-time ratios, bootstrap CIs, fidelity, unearned mark
    summary     the gate (GateSpec, one row per network) and gate_summary.md with the failure breakdown

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]

Reference file contract (the reference stage writes it, calibrate and score read it): ref npz with `answers` of shape
(paths, frames, K) int, keyed in ctx.out["ref_files"] as "<network>|<mesh>|<kind>|<seed>|<speed>". Path npz: `poses` of shape
(paths, frames, 6), keyed in ctx.out["paths_files"] the same way. Timing frames.csv: Q.FRAME_FIELDS, keyed by ctx.out["frames_csv"].
"""
from __future__ import annotations

import functools
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import onion_hysteresis_core as Q  # noqa: E402  (this idea's gate, paths, envelope, replay, guard, scores)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "hysteresis.json").read_text(encoding="utf-8"))

GATE = Q.GATE
GATE_SPEC = Q.GATE_SPEC
TOOL = fc.REPO / CFG["tool"]


def _rel(ctx: Context, path: Any) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _repo_rel(path: Any) -> str:
    return Path(path).relative_to(fc.REPO).as_posix()


def _key(*parts: Any) -> str:
    return "|".join(str(p) for p in parts)


def _pinned_paths() -> List[str]:
    out: List[str] = [*CFG["pins"], CFG["tool"]]
    for run in CFG["source_runs"].values():
        out.append(f"{run['root']}/state.json")
    return out


def _digests() -> Dict[str, str]:
    """The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files."""
    return {rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "") for rel in _pinned_paths()}


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE: the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/hysteresis.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def guarded(fn: Any) -> Any:
    """A stage body: bad input files and shapes end the run as ERROR (StepFailed) with the reason, not as a crash."""
    @functools.wraps(fn)
    def inner(ctx: Context):
        try:
            return fn(ctx)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            raise fc.StepFailed(f"{type(exc).__name__}: {exc}") from exc
    return inner


def _not_implemented(name: str, doc: str) -> Stage:
    def fn(ctx: Context):
        raise Incomplete(f"stage '{name}' not implemented yet: {doc}")
    return Stage(name, fn, f"NOT IMPLEMENTED: {doc}")


def _load_npz(path: Path) -> Dict[str, np.ndarray]:
    with np.load(path) as z:
        return {k: z[k] for k in z.files}


def _tolerance(net: str) -> float:
    return float(CFG["networks"][net]["tolerance"])


def _env_kwargs() -> Dict[str, Any]:
    e = CFG["envelope"]
    return {"eps": float(e["eps"]), "min_pairs": int(e["min_pairs"]), "n_r": int(e["n_r"]), "n_beta": int(e["n_beta"])}


def _load_envelope(ctx: Context, net: str, m: str, iso: bool) -> Q.Envelope:
    rel = ctx.out["envelopes"][_key(net, m, "iso" if iso else "hyst")]
    data = json.loads((ctx.root / rel).read_text(encoding="utf-8"))
    return Q.Envelope(r=np.asarray(data["r"], float), beta=np.asarray(data["beta"], float),
                      n_pairs=np.asarray(data["n_pairs"], int), isotropic=bool(data["isotropic"]))


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode (inputs: mesh order, rig centre, camera distances), read and pinned."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        _pin_check({**CFG["pins"], state96: run["state_sha256"]})
        stages96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        if "inputs" not in stages96:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks the inputs stage")
        inputs = stages96["inputs"]["outputs"]
        order = list(inputs["order"])
        if "classifier_56" in ctx.p["networks"]:
            listed = list(CFG["networks"]["classifier_56"]["meshes"])
            if not listed:
                raise Incomplete("idea 56's three meshes are not named (configs/hysteresis.json networks.classifier_56.meshes)")
            missing = [m for m in listed if m not in order]
            if missing:
                raise Incomplete(f"idea 56's meshes {missing} are not among idea 96's meshes; the rig for them is not pinned")
        rigs = {m: {"rig_centre": [float(x) for x in inputs["meshes"][m]["rig_centre"]],
                    "radius": float(np.median(np.asarray(inputs["meshes"][m]["distances"], float)))} for m in order}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes, their rigs pinned")
        return {"order": order, "rigs": rigs}
    return Stage("source", guarded(fn), "the pins, idea 96's inputs (mesh order, rig centre, camera distances), read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        _pin_check({CFG["tool"]: CFG["tool_sha256"]})
        if not TOOL.is_file():
            raise Incomplete(f"tool not built: {CFG['tool']} (the C++ timing tool is not written yet; cpp/ is empty)")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "this idea's C++ timing tool at its pin, then its --self-check")


def paths_stage() -> Stage:
    """Per mesh, seed and speed: the training paths (calibration) and the held-out paths (scored)."""
    def fn(ctx: Context):
        out_dir = ctx.stage_dir
        files: Dict[str, str] = {}
        p = CFG["paths"]
        for m in ctx.out["order"]:
            rig = ctx.out["rigs"][m]
            for kind, seeds in (("train", ctx.p["train_seeds"]), ("held", ctx.p["seeds"])):
                for seed in seeds:
                    for speed, step in p["speeds"].items():
                        poses = Q.split_hysteresis_paths(rig["rig_centre"], rig["radius"], int(seed), int(ctx.p["paths_per_mesh"]),
                                                         int(ctx.p["frames"]), float(step), float(p["rotation_rad"]),
                                                         float(p["height_share"]))
                        path = out_dir / m / f"paths_{kind}_{seed}_{speed}.npz"
                        path.parent.mkdir(parents=True, exist_ok=True)
                        np.savez(path, poses=poses)
                        files[_key(m, kind, seed, speed)] = _rel(ctx, path)
        print(f"  {len(files)} path files (train and held-out, every speed)")
        return {"paths_files": files}
    return Stage("paths", guarded(fn), "per mesh: training paths (calibration) and held-out camera paths, every seed and speed")


def reference_stage() -> Stage:
    return _not_implemented("reference", "every-frame answers of each host network along every path (the reference). Each "
                            "host network's input builder must be read from its own flow and its ONNX run through "
                            "_shared/predict_onnx.py before this stage can write ref npz files")


def calibrate_stage() -> Stage:
    """Per network and mesh: the envelope on TRAINING pairs only, and the isotropic ablation fitted the same way."""
    def fn(ctx: Context):
        out_dir = ctx.stage_dir
        envelopes: Dict[str, str] = {}
        for net in ctx.p["networks"]:
            tol = _tolerance(net)
            for m in ctx.out["order"]:
                parts = []
                for seed in ctx.p["train_seeds"]:
                    for speed in CFG["paths"]["speeds"]:
                        k = _key(m, "train", seed, speed)
                        poses = _load_npz(ctx.root / ctx.out["paths_files"][k])["poses"]
                        answers = _load_npz(ctx.root / ctx.out["ref_files"][_key(net, *k.split("|"))])["answers"]
                        parts.append(Q.pair_table(poses, answers, tol))
                pairs = {c: np.concatenate([q[c] for q in parts]) for c in parts[0]}
                for iso in (False, True):
                    env = Q.calibrate_envelope(pairs, isotropic=iso, **_env_kwargs())
                    path = out_dir / f"envelope_{net}_{m}_{'iso' if iso else 'hyst'}.json"
                    path.write_text(json.dumps({**env.to_dict(), "pairs": int(pairs["dist"].size)}, indent=1), encoding="utf-8")
                    envelopes[_key(net, m, "iso" if iso else "hyst")] = _rel(ctx, path)
        print(f"  {len(envelopes)} envelopes fitted on training pairs")
        return {"envelopes": envelopes}
    return Stage("calibrate", guarded(fn), "per network and mesh: the 16-bin envelope (and the isotropic ablation) on training pairs")


def guard_stage() -> Stage:
    """Every network and mesh is replayed on its calibration paths first; any degenerate envelope ends the run INCOMPLETE."""
    def fn(ctx: Context):
        statuses: Dict[str, str] = {}
        skips: Dict[str, float] = {}
        for net in ctx.p["networks"]:
            for m in ctx.out["order"]:
                env = _load_envelope(ctx, net, m, iso=False)
                per_path = []
                for seed in ctx.p["train_seeds"]:
                    for speed in CFG["paths"]["speeds"]:
                        poses = _load_npz(ctx.root / ctx.out["paths_files"][_key(m, "train", seed, speed)])["poses"]
                        for path_poses in poses:
                            rec, _ = Q.replay(path_poses, env)
                            per_path.append(Q.skip_rate(rec))
                key = _key(net, m)
                statuses[key] = Q.guard_status(per_path, float(CFG["guard"]["skip_min"]), float(CFG["guard"]["skip_max"]))
                skips[key] = float(np.mean(per_path))
        report = ctx.stage_dir / "guard_report.json"
        report.write_text(json.dumps({"status": statuses, "mean_skip_rate": skips}, indent=1), encoding="utf-8")
        bad = {k: v for k, v in statuses.items() if v != "OK"}
        if bad:
            raise Incomplete("degenerate envelopes, timing not run: " + "; ".join(f"{k} {v}" for k, v in bad.items()))
        return {"guard_status": statuses, "guard_report": _rel(ctx, report)}
    return Stage("guard", guarded(fn), "the replayed skip rate on the calibration paths in [5 %, 99.5 %], every network and mesh")


def timing_stage() -> Stage:
    return _not_implemented("timing", "the tool replays each held-out path with the arms every_frame, every_frame_b, "
                            "hysteresis, hysteresis_iso, fixed_interval and drift_budget, timed in C++ with a reused ONNX "
                            "session (cpp/ is not written yet)")


def score_stage() -> Stage:
    """Per network: the speed the gate uses, each mesh's worst of its seeds, then the network row."""
    def fn(ctx: Context):
        rows = Q.read_frames(ctx.root / ctx.out["frames_csv"])
        gate_speed = CFG["paths"]["gate_speed"]
        grouped: Dict[Tuple[str, str, str], List[Dict[str, str]]] = defaultdict(list)
        for r in rows:
            if r["speed"] == gate_speed:
                grouped[(r["network"], r["mesh"], r["seed"])].append(r)
        out_rows: List[Dict[str, Any]] = []
        for net in ctx.p["networks"]:
            meshes: Dict[str, Dict[str, float]] = {}
            for m in ctx.out["order"]:
                seed_results = []
                for seed in sorted({s for (n, mm, s) in grouped if n == net and mm == m}):
                    srows = grouped[(net, m, seed)]
                    n_paths = len({int(r["path"]) for r in srows})
                    idx = Q.split_bootstrap_indices(n_paths, int(CFG["bootstrap"]["resamples"]), int(CFG["bootstrap"]["seed"]))
                    seed_results.append(Q.score_seed(srows, idx))
                if seed_results:
                    meshes[m] = Q.mesh_result(seed_results)
            out_rows.append(Q.network_row(net, meshes, guard={k: v for k, v in ctx.out["guard_status"].items()
                                                                if k.startswith(net + "|")}))
        report = ctx.stage_dir / "scores.json"
        report.write_text(json.dumps(out_rows, indent=1), encoding="utf-8")
        return {"score_rows": out_rows, "scores": _rel(ctx, report)}
    return Stage("score", guarded(fn), "per network: time ratios with bootstrap CIs, fidelity, skip, streak, unearned mark")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        rows = ctx.out["score_rows"]
        not_aa = [r["unit"] for r in rows if not r["aa_ok"]]
        if not_aa:
            raise Incomplete(f"A/A control failed for {not_aa}: the timing is not precise enough to read a ratio")
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        unearned = [r["unit"] for r in rows if r["unearned"]]
        lines = ["# Idea 127 - onion inference hysteresis: gate summary", "",
                 f"Mode: {ctx.mode}. Gate ({Q.QUANTIFIER_PHRASE}): PROPOSED [ambigious] [need revision].", "",
                 "| network | time ratio (median over meshes) | CI upper | fidelity (min) | skip rate | longest stale run | "
                 "fixed-interval ratio | unearned |", "|---|---|---|---|---|---|---|---|"]
        for r in rows:
            lines.append(f"| {r['unit']} | {r['time_ratio_median']:.3f} | {r['time_ci_upper']:.3f} | "
                         f"{r['fidelity_frac']:.4f} | {r['skip_rate_mean']:.3f} | {r['stale_streak_max']} | "
                         f"{r['fixed_time_ratio_median']:.3f} | {'yes' if r['unearned'] else 'no'} |")
        lines += ["", f"Verdict: {result.verdict} ({result.passed}/{result.total}). {result.detail}", "",
                  "## Failure breakdown", ""]
        lines += [f"- {u} fails the gate" for u in result.failing_units] or ["- none"]
        lines += ["", "## What this does not say", "",
                  "- The reference is the network's own every-frame answer, not the true optimum.",
                  "- Synthetic orbit paths; abrupt real camera motion lowers the skip rate.",
                  "- The frame-time effect depends on the downstream work (rebuild, upload) after a recompute: reported only.",
                  "- The gate is PROPOSED and [ambigious] [need revision]; the owner confirms it before any run.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        note = f"unearned (fixed-interval arm at least as fast at equal fidelity): {unearned}" if unearned else ""
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md (with the failure breakdown) and the PASS/FAIL decision (GateSpec)")


PARAMS = Params(
    common=dict(config=CFG, pinned_sha256=_digests()),
    full=dict(networks=list(Q.NETWORKS), seeds=list(CFG["paths"]["seeds"]), train_seeds=list(CFG["paths"]["train_seeds"]),
              paths_per_mesh=int(CFG["paths"]["paths_per_mesh"]), frames=int(CFG["paths"]["frames"]),
              expected_units=int(CFG["full_expected_units"])),
    # Quick: one network, one seed, two short paths. It proves the wiring and is never a verdict.
    quick=dict(networks=list(CFG["quick"]["networks"]), seeds=list(CFG["quick"]["seeds"]),
               train_seeds=list(CFG["quick"]["train_seeds"]), paths_per_mesh=int(CFG["quick"]["paths_per_mesh"]),
               frames=int(CFG["quick"]["frames"]), expected_units=int(CFG["quick"]["expected_units"])),
)

STAGES = [source_stage(), tool_stage(), paths_stage(), reference_stage(), calibrate_stage(), guard_stage(),
          timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
