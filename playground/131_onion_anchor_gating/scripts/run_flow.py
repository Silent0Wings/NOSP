"""
Idea 131 - onion anchor gating: the report's onion solution (192 anchors on six concentric shells store the network's answer,
each with a measured 16-bin anisotropic validity envelope) in front of the networks of ideas 56, 100 and 106. A pose inside its
anchor's envelope is served the stored answer with no inference; a miss runs the network and prefetches the anchor next along
the camera's motion. Judged on the decision time removed (pooled per frame, C++ with a reused ONNX session) and on fidelity to
the network's every-frame answer.
Plan: .ignore/implementation/plan_onion_anchor_gating.md (sections 1 to 4). The gate is PROPOSED [ambigious] [need revision];
the owner confirms it before any run.

Stages (plan section 3). Implemented here: source, paths, score, summary. Declared, not implemented yet (the flow ends
INCOMPLETE there, exit 3, never a number built some other way; rule 9):
    tool         this idea's C++ replay tool (cpp/, not written yet): it links the engine's ValidityRadiusMap,
                 AnisotropicRadiusMap and SpeculativeInferenceQueue headers without editing them
    anchors      the network's answer at each of the 192 anchors per mesh (needs the per-network answer adapters)
    envelopes    the probe poses per anchor (training side) and the 16-bin envelopes (onion_anchor_core.envelope_from_probes)
    reference    the network's every-frame answers along the paths (untimed)
    guard        the degenerate-layer guard on the calibration poses, every mesh first (onion_anchor_core.guard_verdict)
    timing       the replay: arms every, every_b (A/A), onion, bucket, fixed; writes frames.csv
"""
from __future__ import annotations

import csv
import functools
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import onion_anchor_core as Q  # noqa: E402  (this idea's gate, geometry, envelopes, paths and gate rows)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
from stages import not_implemented  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "onion_anchor.json").read_text(encoding="utf-8"))

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC
TOOL = fc.REPO / CFG["tool"]


def _rel(ctx: Context, path: Any) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _repo_rel(path: Any) -> str:
    return Path(path).relative_to(fc.REPO).as_posix()


def _is_pin(value: str) -> bool:
    """A pin is the empty string (not filled yet) or a 64-character lowercase sha256 hex digest."""
    return value == "" or (len(value) == 64 and all(ch in "0123456789abcdef" for ch in value))


def _pinned_paths() -> List[str]:
    """Every file the run reads and pins: this idea's code, the networks' state and ONNX files, and idea 96's state file."""
    out: List[str] = [*CFG["pins"]]
    for net in CFG["networks"].values():
        out += [net["state"]] + ([net["onnx"]] if net["onnx"] else [])
    for run in CFG["source_runs"].values():
        out.append(f"{run['root']}/state.json")
    return out


def _digests() -> Dict[str, str]:
    return {rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "") for rel in _pinned_paths()}


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE: the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/onion_anchor.json): " + ", ".join(sorted(unpinned)))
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


# -- stages -----------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """The pins (this idea's code, the networks' state and ONNX files, idea 96's state), then idea 96's inputs of the same mode
    (rig centres and distances per mesh), read and not re-run."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        pins: Dict[str, str] = {**CFG["pins"], state96: run["state_sha256"]}
        for net in CFG["networks"].values():
            pins[net["state"]] = net["state_sha256"]
            if net["onnx"]:
                pins[net["onnx"]] = net["onnx_sha256"]
        _pin_check(pins)
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        if "inputs" not in st96:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks the inputs stage")
        inputs = st96["inputs"]["outputs"]
        order = list(inputs["order"])
        meshes = {m: {"centre": [float(v) for v in inputs["meshes"][m]["rig_centre"]],
                      "r0": float(np.median(np.asarray(inputs["meshes"][m]["distances"], np.float64)))} for m in order}
        for name, net in CFG["networks"].items():
            if not set(net["meshes"]) & set(order):
                raise Incomplete(f"network {name}: none of its meshes is in idea 96's {ctx.mode} run")
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; networks pinned: {len(CFG['networks'])}")
        return {"meshes": meshes, "order": order, "networks": {k: v["meshes"] for k, v in CFG["networks"].items()}}
    return Stage("source", guarded(fn), "the pins and idea 96's inputs of the same mode (rig centres, R0), read, not re-run")


def tool_stage() -> Stage:
    return not_implemented("tool", "this idea's C++ replay tool (cpp/) is not written yet; it links the engine's "
                                   "ValidityRadiusMap, AnisotropicRadiusMap and SpeculativeInferenceQueue headers and is pinned "
                                   "in configs/onion_anchor.json after its build (build-variants/x131)")


def anchors_stage() -> Stage:
    return not_implemented("anchors", "the network's answer at each of the 192 anchors per mesh; needs the per-network "
                                      "answer adapters (idea 56's split, idea 100's mask, idea 106's light list) and their "
                                      "pinned ONNX files")


def envelopes_stage() -> Stage:
    return not_implemented("envelopes", "the probe poses per anchor (training side) and the 16-bin (r*, beta*) envelopes; "
                                        "the envelope math is in onion_anchor_core.envelope_from_probes")


def paths_stage() -> Stage:
    """Per mesh: the held-out free-view paths (split_camera_paths, orbit 0.03 rad and rotation 0.02 rad per frame, pitch clamped
    to 60 degrees); the seed is the config's path seed plus the mesh's index. Written as paths.csv per mesh."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for idx, m in enumerate(ctx.out["order"]):
            info = ctx.out["meshes"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            rows = Q.split_camera_paths(info["centre"], info["r0"], int(CFG["path_seed"]) + idx, int(ctx.p["paths"]),
                                        int(ctx.p["frames"]), float(CFG["orbit_step_rad"]), float(CFG["rotation_step_rad"]),
                                        float(CFG["pitch_max_deg"]))
            csv_path = folder / "paths.csv"
            with csv_path.open("w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["path", "frame", "x", "y", "z", "dx", "dy", "dz"])
                for p in range(rows["pos"].shape[0]):
                    for t in range(rows["pos"].shape[1]):
                        w.writerow([p, t, *(f"{v:.17g}" for v in rows["pos"][p, t]), *(f"{v:.17g}" for v in rows["view"][p, t])])
            out[m] = {"paths": _rel(ctx, csv_path), "path_count": int(rows["pos"].shape[0]),
                      "frames": int(rows["pos"].shape[1])}
            print(f"  {m}: {out[m]['path_count']} paths of {out[m]['frames']} frames")
        return {"paths": out}
    return Stage("paths", guarded(fn), "per mesh: the held-out free-view camera paths (seeds from the config)")


def reference_stage() -> Stage:
    return not_implemented("reference", "the network's every-frame answers along the paths (untimed), per network, mesh and seed")


def guard_stage() -> Stage:
    return not_implemented("guard", "the degenerate-layer guard on the calibration poses (hit rate within [5 %, 99.5 %]), every "
                                    "mesh and network collected before any timing")


def timing_stage() -> Stage:
    return not_implemented("timing", "the replay per network, mesh, seed and path: arms every, every_b (A/A), onion, bucket "
                                     "(idea 132's rule), fixed; writes frames.csv (network, mesh, seed, path, arm, ns, match)")


FRAME_KEYS = ("network", "mesh", "seed", "path", "arm", "ns", "match")
ONION_ARM = "onion"
EVERY_ARM = "every"
EVERY_B_ARM = "every_b"
CHEAPER_ARMS = (("bucket", "bucket arm"), ("fixed", "fixed-interval arm"))


def _read_frames(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        missing = [k for k in FRAME_KEYS if k not in (reader.fieldnames or [])]
        if missing:
            raise fc.StepFailed(f"{path.name} lacks the columns {missing}")
        for r in reader:
            rows.append({"network": r["network"], "mesh": r["mesh"], "seed": int(r["seed"]), "path": int(r["path"]),
                         "arm": r["arm"], "ns": float(r["ns"]), "match": int(r["match"])})
    return rows


def score_stage() -> Stage:
    """Per network: the worst-seed pooled ratio of the onion arm over every-frame with its path-bootstrap CI, the fidelity share,
    the A/A control, and the unearned marks (the bucket and fixed arms, when they are at least as fast at equal fidelity)."""
    def fn(ctx: Context):
        if "frames" not in ctx.out:
            raise Incomplete("timing has not produced frames.csv (the stage is not implemented yet)")
        rows = _read_frames(ctx.root / ctx.out["frames"])
        seeds = list(ctx.p["seeds"])
        paths = list(range(int(ctx.p["paths"])))
        gate_rows: List[Dict[str, Any]] = []
        aa: Dict[str, Any] = {}
        unearned: Dict[str, str] = {}
        for net, net_meshes in ctx.out["networks"].items():
            meshes = [m for m in net_meshes if m in ctx.out["order"]]
            net_rows = [r for r in rows if r["network"] == net and r["mesh"] in meshes]
            if not net_rows:
                raise Incomplete(f"network {net}: no frames measured")
            row = Q.network_gate(net_rows, net, meshes, seeds, paths, int(CFG["bootstrap_resamples"]),
                                 int(CFG["bootstrap_seed"]), onion=ONION_ARM, every=EVERY_ARM)
            gate_rows.append(row)
            aa[net] = Q.aa_control(net_rows, meshes, seeds, paths, int(CFG["bootstrap_resamples"]),
                                   int(CFG["bootstrap_seed"]), every=EVERY_ARM, every_b=EVERY_B_ARM)
            for arm, label in CHEAPER_ARMS:
                cheap = Q.network_gate(net_rows, net, meshes, seeds, paths, int(CFG["bootstrap_resamples"]),
                                       int(CFG["bootstrap_seed"]), onion=arm, every=EVERY_ARM)
                reason = Q.unearned_reason(row["median_ratio_vs_every"], cheap["median_ratio_vs_every"],
                                           cheap["fidelity_share"], label)
                if reason:
                    unearned.setdefault(net, reason)
        scores = {"units": gate_rows, "aa": aa, "unearned": unearned, "seeds": seeds, "paths": len(paths)}
        out = ctx.stage_dir / "scores.json"
        out.write_text(json.dumps(scores, indent=2), encoding="utf-8")
        return {"scores": _rel(ctx, out), "units": gate_rows, "aa": aa, "unearned": unearned}
    return Stage("score", guarded(fn), "per network: the pooled ratio, its path-bootstrap CI, the fidelity share, A/A and unearned")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        if "units" not in ctx.out:
            raise Incomplete("the score stage has not run")
        units, aa, unearned = ctx.out["units"], ctx.out["aa"], ctx.out["unearned"]
        for net, control in aa.items():
            if not control["ok"]:
                raise Incomplete(f"{net}: the A/A control failed (ratio {control['ratio']:.5f}, half-width "
                                 f"{100.0 * control['half_width']:.3f} %); the gate is INCOMPLETE")
        for u in units:
            if not all(np.isfinite(v) for v in (u["median_ratio_vs_every"], u["ci_upper_vs_every"], u["fidelity_share"])):
                raise fc.StepFailed(f"{u['unit']}: a statistic is not finite; no verdict is read from it")
        result = GATE_SPEC.evaluate(Q.gate_rows_to_decision_input(units), expected=int(ctx.p["expected_units"]))
        note = DECLARED + ("" if not unearned else "; UNEARNED (verdict kept): " + "; ".join(f"{k}: {v}" for k, v in unearned.items()))

        def f(v: Any) -> str:
            return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"

        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} networks pass ({result.detail}).", ""]
        lines += ["| network | onion / every | CI upper | fidelity share | A/A ratio | gate |", "|---|---:|---:|---:|---:|---|"]
        for u in units:
            word = "pass" if GATE_SPEC.unit_passes(Q.gate_rows_to_decision_input([u])[0]) else "fail"
            lines.append(f"| {u['unit']} | {f(u['median_ratio_vs_every'])} | {f(u['ci_upper_vs_every'])} | "
                         f"{f(u['fidelity_share'])} | {f(aa[u['unit']]['ratio'])} | {word} |")
        lines += [""]
        lines += ["What this does not say", "",
                  "- The gate is PROPOSED and [ambigious] [need revision]; the owner confirms it before any run.",
                  "- Fidelity is to the network's own answer; quality against the oracle is reported, not gated.",
                  "- Holes and hit rates are reported only; the report's 82 % skip claim is this idea's test, not an assumption.",
                  f"- Quick runs are a wiring smoke test, never a verdict; {CFG['quick_repeats']} timed rounds.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:6]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per network)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, pinned_sha256=_digests(), gate_spec=GATE_SPEC.to_dict()),
    # Full: idea 96's 9 merged meshes, all three seeds, 8 paths of 240 frames, 20 timed rounds, 256 probes per anchor.
    full=dict(seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"]), paths=int(CFG["paths"]), frames=int(CFG["frames"]),
              probes=int(CFG["probes_per_anchor"]), expected_units=Q.UNITS_EXPECTED),
    # Quick: idea 96's quick run, one seed, 3 timed rounds, 2 short paths. It proves the wiring and is never a verdict.
    quick=dict(seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"]), paths=int(CFG["quick_paths"]),
               frames=int(CFG["quick_frames"]), probes=int(CFG["quick_probes_per_anchor"]), expected_units=Q.UNITS_EXPECTED),
)

STAGES = [source_stage(), tool_stage(), anchors_stage(), envelopes_stage(), paths_stage(), reference_stage(), guard_stage(),
          timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
