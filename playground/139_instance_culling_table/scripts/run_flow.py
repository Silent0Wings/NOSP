"""
Idea 139 - idea 111's per-instance culling, made to earn its saving: the flow. Idea 111 PASSED on its cull pass (0.388-0.392)
but its saving is unearned: one Python ONNX call per view (about 40 us, a 5 -> 256 x 3 -> 1024 MLP) against about 2.9 us
saved per view. Idea 139 keeps idea 111's gate and replaces the per-view inference by a build-time camera-cell table
(octahedral direction x distance shell) of keep / drop / test classes per instance, filled from idea 111's own networks, so
the per-view path is O(1): features + lookup + cull, all inside the timed pass. A per-instance logistic arm (I x 5 float32
multiply-adds in C++) and idea 111's network as a native float32 MLP are reported beside it, with idea 111's own arm (keep_prob
precomputed) and two references: the table filled from the training views only, and the table filled by the exact sphere test
at the same samples (the ablation that asks whether the network adds anything).
Plan: .ignore/implementation/plan_instance_culling_table.md (2026-11-16, owner request). The gate is idea 111's, copied; its
reading here (the table arm is the gated learned arm, lookup inside the timed pass) is the owner's to confirm.

How the reuse works. Idea 111's flow is loaded by path under a private name (it loads idea 96's, which loads idea 95's and the
rest), so idea 111's mesh source binding, pose and instance readers, idea 100's camera features and ONNX inference and idea
93's pooled core are the same objects idea 111 ran with. Idea 111's recorded full run (state.json, its instance scenes, timed
cap views, ONNX networks, bands and per-view keep_prob files) is read, never written.

    source      the pins (idea 111's flow, core and config, idea 111's pin chain, idea 111's state.json), idea 111's recorded
                stages (source, data, train, timing), the machine (RTX 3080, nvidia-smi)
    tool        idea 139's tool at its pin, then --self-check
    build       per mesh and seed (batched, build time, not timed): idea 111's network on the cell samples and the training
                views, the tables (network, training views only, geometry), the drop risks and the calibrated unsure
                threshold, the logistic fit and its band, the MLP export; the Python reference of every arm on the timed views
    timing      per mesh and seed: the tool (every arm in the same rounds), the CSV checks, the reference cross-check, the
                guards, phases.csv (features, lookup, infer, traverse; phase_timing contract)
    score       per tier: the gated table arm (pooled, worst seed, joint CI, A/A), the counted lines of every arm, the fallback
                shares, the wrong-drop shares on the held-out views, the phase split
    summary     the gate (GateSpec, one row per tier), the marks, gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import instance_table_core as T  # noqa: E402  (this idea's gate, cell, table, logistic, MLP export, CSV contract)
import flow_common as fc  # type: ignore # noqa: E402
import phase_timing as PT  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "instance_table.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import another idea's file under a private name; a pin mismatch is the source stage's job, not an import error."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


F111 = _load("idea111_flow", CFG["idea111_flow"])
Q111 = T.Q111  # idea 111's core (frustum, sphere test, band, guards), loaded by path by this idea's core
MS = F111.MS  # idea 95's mesh source, as idea 111 bound it
NODE = F111.NODE  # idea 100's camera features
TN = F111.TN  # idea 100's split and batched ONNX inference
P93 = F111.P93  # idea 93's per-direction sums, joint CI, A/A control
CFG111 = F111.CFG
CFG95 = F111.CFG95

GATE = T.GATE
DECLARED = T.DECLARED
GATE_SPEC = T.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F111.guarded
TIERS = ("T100k", "T250k", "T500k")
I_COUNT = int(CFG111["instances"])
GATED = "table"  # the gated arm family (plan section 2: the owner confirms)
REPORTED = ("table_train", "ablation_geometry", "logistic", "mlp", "net")


def _f(v: Any, nd: int = 4) -> str:
    return f"{v:.{nd}f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _pct(v: Any) -> str:
    return f"{100.0 * v:.2f} %" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _rel(ctx: Context, path: Path) -> str:
    return path.relative_to(ctx.root).as_posix()


def _root111(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea111_root"]


def _pin_problems(pins: Dict[str, str]) -> List[str]:
    out: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not want:
            out.append(f"{rel} is not pinned")
        elif not path.is_file():
            out.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            out.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    return out


def _bind(ctx: Context) -> None:
    """Idea 95's mesh source at the root idea 111 ran with (its config's source run of this mode)."""
    MS.bind(fc.REPO / CFG111["source_runs"][ctx.mode]["idea95_root"], ctx.out.get("recorded", {}))


# -- stages -----------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state111 = f"{run['idea111_root']}/state.json"
        pins = {**CFG["pins"], state111: run["idea111_state_sha256"]}
        problems = _pin_problems(pins)
        # Idea 111's own pin chain (idea 96, 95, 100, 93 code) is a REPORTED reading (owner, 2026-11-17): the pinned
        # 111 state.json above proves the outputs are the ones idea 111 made; code that changed after 111 ran (the
        # GPU-training fix of idea 100's trainer) must not block reading those finished outputs.
        chain_changed = _pin_problems(dict(CFG111["pins"]))
        if chain_changed:
            print("  reported: idea 111's code pins differ from the files now (outputs still read via the pinned "
                  "state.json): " + "; ".join(chain_changed[:3]))
        if problems:
            raise Incomplete("; ".join(problems))
        st = json.loads((fc.REPO / state111).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("source", "data", "train", "timing") if s not in st]
        if missing:
            raise Incomplete(f"idea 111's {ctx.mode} run lacks the stages {missing}")
        src = st["source"]["outputs"]
        order = [m for m in src["order"] if m in ctx.p["mesh_names"]]
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 111 ran {sorted(src['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        trained = st["train"]["outputs"]["trained"]
        lacking = [f"{m} seed {s}" for m in order for s in ctx.p["seeds"] if str(s) not in trained.get(m, {})]
        if lacking:
            raise Incomplete(f"idea 111's {ctx.mode} run has no network for {lacking[:4]}")
        try:
            machine = subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], capture_output=True,
                                     text=True)
            named, code = machine.stdout.strip(), machine.returncode
        except OSError:
            named, code = "", 1
        if code != 0 or CFG["renderer_required"] not in named:
            raise Incomplete(f"BLOCKED: the machine is not the {CFG['renderer_required']} laptop "
                             f"(nvidia-smi says {named or 'nothing'})")
        check111 = st["timing"]["outputs"]["timing_check"]
        print(f"  idea 111's {ctx.mode} run: {len(order)} meshes, {len(src['direction_ids'])} shared cap directions; "
              f"machine {named}")
        return {"meshes": {m: src["meshes"][m] for m in order}, "order": order, "direction_ids": src["direction_ids"],
                "recorded": src["recorded"], "data111": {m: st["data"]["outputs"]["data"][m] for m in order},
                "trained111": {m: trained[m] for m in order},
                "inference111": {k: float(v["inference_ns"]) for k, v in check111.items()},
                "wrong111": {k: float(v["wrong_drop_share"]) for k, v in check111.items()}, "machine": named}
    return Stage("source", guarded(fn), "the pins, idea 111's recorded run (scenes, views, networks, bands), the machine")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/139_instance_culling_table/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/instance_table.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 139's tool at its pin, then its --self-check")


def _grid_visibility(cams: np.ndarray, rig: np.ndarray, fovy: float, centres: np.ndarray, radii: np.ndarray) -> np.ndarray:
    """(M, I) float32 sphere-test visibility from build-time sample cameras (the geometry ablation's fill)."""
    vis = Q111.frustum_labels(cams, np.broadcast_to(rig, cams.shape), np.full(cams.shape[0], float(fovy)), centres, radii)
    return vis.astype(np.float32)


def build_stage() -> Stage:
    def fn(ctx: Context):
        _bind(ctx)
        root111 = _root111(ctx)
        n = int(CFG["octa_n"])
        min_samples = int(CFG["min_samples"])
        cell_ids = T.cell_sample_ids(n)
        pts = T.grid_points(n)
        budget_lo = float(CFG111["budget_visible_lo"])
        built: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, d111 = ctx.out["meshes"][m], ctx.out["data111"][m]
            rig = np.asarray(info["rig_centre"], np.float64)
            ur, fovy = float(info["unit_radius"]), float(info["fovy"])
            centres, radii = F111._read_instances(root111 / d111["instances"])
            eyes, targets, _fv = F111._read_timed(root111 / d111["timed_poses"])
            V = eyes.shape[0]
            planes_all = [Q111.pose_planes(eyes[v], targets[v], fovy) for v in range(V)]
            lab = np.load(root111 / d111["train_labels"])
            rows, labels = lab["rows"], lab["labels"].astype(bool)
            poses = F111._read_poses(MS.measured_dir(m) / "poses.csv")
            feats = NODE.camera_features(poses[rows], rig, ur)
            r_units = np.linalg.norm(poses[rows] - rig, axis=1) / ur
            radii_units = T.distinct_radii(r_units)
            edges = T.shell_edges(radii_units)
            S = edges.size - 1
            shell = np.asarray(MS.load_mesh(m).shell_id)[rows]
            train_keys, _sh = T.camera_key(poses[rows], np.broadcast_to(rig, (rows.size, 3)), ur, n, edges)
            # Build-time sample cameras: the grid directions at every shell radius (no pose of any dataset).
            cams = np.concatenate([rig[None, :] + pts * (float(rs) * ur) for rs in radii_units])
            grid_feats = NODE.camera_features(cams, rig, ur)
            geo_grid = _grid_visibility(cams, rig, fovy, centres, radii).reshape(S, pts.shape[0], I_COUNT)
            cap_feats = NODE.camera_features(eyes, rig, ur)
            timed_keys, _tsh = T.camera_key(eyes, targets, ur, n, edges)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            per_seed: Dict[str, Any] = {}
            for seed in ctx.p["seeds"]:
                s = str(seed)
                rec = ctx.out["trained111"][m][s]
                onnx = root111 / rec["onnx"]
                tlo, thi = float(rec["tau_lo"]), float(rec["tau_hi"])
                fit, held = TN.split_holdout(rows.size, int(seed), float(CFG111["val_fraction"]))
                far = np.isin(shell[held], np.asarray(CFG95["far_shell_indices"]))
                if far.any():
                    held = held[far]
                t0 = time.perf_counter()
                # One batched call per input set (never a loop of single rows).
                grid_probs = TN.predict_keep(onnx, grid_feats).reshape(S, pts.shape[0], I_COUNT)
                fit_probs = TN.predict_keep(onnx, feats[fit])
                held_probs = TN.predict_keep(onnx, feats[held])
                infer_s = time.perf_counter() - t0
                vis_held = labels[held]
                net_share = float(np.count_nonzero(vis_held & (held_probs < tlo))) / max(int(vis_held.sum()), 1)
                target = max(net_share, budget_lo)
                tables: Dict[str, Any] = {}
                fills = {
                    "table": (grid_probs, fit_probs, tlo, thi),
                    "table_train": (None, fit_probs, tlo, thi),
                    "ablation_geometry": (geo_grid, labels[fit].astype(np.float32), 0.5, 0.5),
                }
                for family, (grid, extra, lo, hi) in fills.items():
                    t1 = time.perf_counter()
                    samples = T.key_samples(grid, cell_ids, S, train_keys[fit], extra)
                    tab = T.build_table(samples, lo, hi)
                    thr, cal_share = T.calibrate_unsure(tab["classes"], tab["counts"], tab["risk"], train_keys[held],
                                                        vis_held, target, min_samples)
                    paths = T.paths_for(tab["counts"], tab["risk"], thr, min_samples)
                    path_bin = T.write_table_bin(folder / f"{family}_s{s}.bin", n, edges, tab["classes"], paths)
                    ref = T.table_reference({"classes": tab["classes"], "paths": paths}, timed_keys, planes_all, centres,
                                            radii)
                    shares = T.class_shares(tab["classes"], paths)
                    tables[family] = {"file": _rel(ctx, path_bin), "unsure_threshold": thr, "calibration_wrong_share": cal_share,
                                      "build_s": time.perf_counter() - t1, "class_shares": shares,
                                      "key_paths": T.path_shares(paths),
                                      "ref": {k: v.tolist() for k, v in ref.items()}}
                # Logistic arm: fit on the same fit rows as idea 111's network, band on the same held far tenth.
                t2 = time.perf_counter()
                fitted = T.fit_logistic(feats[fit], labels[fit], float(CFG["logistic_ridge"]), int(CFG["logistic_iters"]))
                logistic: Dict[str, Any] = {"usable": False, "fit_s": time.perf_counter() - t2, "iters": fitted["iters"],
                                            "max_step": fitted["max_step"]}
                try:
                    llo, lhi = Q111.choose_band(T.logistic_probs(feats[held], fitted["W"]), vis_held, budget_lo,
                                                float(CFG111["budget_hidden_hi"]))
                    zlo, zhi = T.logit(llo), T.logit(lhi)
                    lpath = T.write_logistic_bin(folder / f"logistic_s{s}.bin", fitted["W"], zlo, zhi)
                    z = T.logistic_logits_f32(cap_feats, fitted["W"])
                    keep, drop, test = T.logit_split(z, np.float32(zlo), np.float32(zhi))
                    drawn, wrong, vis_n, tests = [], [], [], []
                    for v in range(V):
                        visible = Q111.sphere_visible(planes_all[v], centres, radii)
                        dv = keep[v] | (test[v] & visible)
                        drawn.append(int(dv.sum()))
                        tests.append(int(test[v].sum()))
                        vis_n.append(int(visible.sum()))
                        wrong.append(int(np.count_nonzero(visible & ~dv)))
                    logistic.update(usable=True, file=_rel(ctx, lpath), tau_lo=llo, tau_hi=lhi, zlo=zlo, zhi=zhi,
                                    ref={"drawn": drawn, "tests": tests, "visible": vis_n, "wrong": wrong})
                except ValueError as exc:
                    logistic["reason"] = f"band unusable: {exc}"
                # Native network arm: idea 111's ONNX graph as dense layers, its band as logit thresholds.
                layers = T.export_mlp_layers(onnx)
                mpath = T.write_mlp_bin(folder / f"mlp_s{s}.bin", layers, T.logit(tlo), T.logit(thi))
                # Idea 111's own arm on the timed views (its recorded keep_prob), for the cross-check and the wrong drops.
                probs111 = np.fromfile(root111 / rec["probs"], np.float32).reshape(V, I_COUNT)
                net_ref = {"drawn": [], "tests": [], "wrong": [], "visible": []}
                for v in range(V):
                    dv, tv = Q111.learned_draw(probs111[v], planes_all[v], centres, radii, tlo, thi)
                    visible = Q111.sphere_visible(planes_all[v], centres, radii)
                    net_ref["drawn"].append(int(dv.sum()))
                    net_ref["tests"].append(int(tv))
                    net_ref["visible"].append(int(visible.sum()))
                    net_ref["wrong"].append(int(np.count_nonzero(visible & ~dv)))
                per_seed[s] = {"tau_lo": tlo, "tau_hi": thi, "probs111": rec["probs"], "onnx111": rec["onnx"],
                               "onnx_sha256": fc.sha256_file(onnx), "build_infer_s": infer_s,
                               "build_infer_rows": int(grid_feats.shape[0] + fit.size + held.size),
                               "calibration_views": int(held.size), "net_calibration_wrong_share": net_share,
                               "unsure_target": target, "tables": tables, "logistic": logistic,
                               "mlp": {"file": _rel(ctx, mpath), "macs": T.mlp_macs(layers)}, "net_ref": net_ref}
                t = tables["table"]
                print(f"  {m} seed {s}: table keys hit {t['class_shares']['hit_keys']:.3f}, keep/test/drop "
                      f"{t['class_shares']['keep']:.3f}/{t['class_shares']['test']:.3f}/{t['class_shares']['drop']:.3f}, "
                      f"unsure threshold {t['unsure_threshold']:.4f}; timed fallback share "
                      f"{T.path_shares(t['ref']['path'])['fallback']:.3f}; logistic usable {logistic['usable']}")
            built[m] = {"edges": edges.tolist(), "shells": int(S), "radii_units": radii_units.tolist(), "views": int(V),
                        "timed_keys": timed_keys.tolist(), "seeds": per_seed, "octa_n": n}
        return {"built": built}
    return Stage("build", guarded(fn), "per mesh and seed: the tables, the logistic fit, the MLP export, the references "
                                       "(build time, batched, not timed)")


def _tool_args(ctx: Context, m: str, s: str, b: Dict[str, Any], prefix: Path) -> List[str]:
    info, d111 = ctx.out["meshes"][m], ctx.out["data111"][m]
    root111 = _root111(ctx)
    rec = b["seeds"][s]
    args: List[Any] = [TOOL, "--instances", root111 / d111["instances"], "--poses", root111 / d111["timed_poses"],
                       "--out", prefix, "--near", f"{CFG['near']:.9g}", "--far", f"{CFG['far']:.9g}",
                       "--aspect", f"{CFG['aspect']:.9g}", "--unit-radius", repr(float(info["unit_radius"])),
                       "--warmup", str(CFG["warmup"]), "--repeats", str(ctx.p["repeats"]), "--batch", str(CFG["batch"]),
                       "--profile-batch", str(CFG["profile_batch"]), "--profile-repeats", str(CFG["profile_repeats"]),
                       "--order-seed", str(CFG["order_seed"]),
                       "--probs", f"net{s}={root111 / rec['probs111']}",
                       "--arm", "baseline=baseline", "--arm", "baseline_b=baseline", "--arm", "allsend=allsend",
                       "--arm", f"net_{s}=probs:net{s}:{rec['tau_lo']:.9g}:{rec['tau_hi']:.9g}",
                       "--mlp", f"mlp{s}={ctx.root / rec['mlp']['file']}", "--arm", f"mlp_{s}=mlp:mlp{s}"]
    for family, tab in rec["tables"].items():
        args += ["--table", f"{family}{s}={ctx.root / tab['file']}", "--arm", f"{family}_{s}=table:{family}{s}"]
    if rec["logistic"]["usable"]:
        args += ["--logistic", f"logistic{s}={ctx.root / rec['logistic']['file']}", "--arm", f"logistic_{s}=logistic:logistic{s}"]
    if CFG["allow_battery"]:
        args.append("--allow-battery")
    return [str(a) for a in args]


def timing_stage() -> Stage:
    def fn(ctx: Context):
        if not ctx.out.get("built"):
            raise Incomplete("timing needs the build stage's tables (build stage)")
        timing_csv: Dict[str, Dict[str, str]] = {}
        checks: Dict[str, Any] = {}
        phase_rows: List[Dict[str, object]] = []
        consistency: Dict[str, Any] = {}
        tol = max(2, int(0.005 * I_COUNT))
        for m in ctx.p["mesh_names"]:
            b = ctx.out["built"][m]
            V = int(b["views"])
            timing_csv[m] = {}
            for seed in ctx.p["seeds"]:
                s = str(seed)
                rec = b["seeds"][s]
                prefix = ctx.stage_dir / f"{m}_s{s}"
                fc.run(_tool_args(ctx, m, s, b, prefix), log=ctx.stage_dir / f"{m}_s{s}.log")
                csv_path = Path(f"{prefix}_table.csv")
                try:
                    header, arms, n = T.read_tool_rows(csv_path.read_text(encoding="utf-8"), I_COUNT)
                except ValueError as exc:
                    raise fc.StepFailed(f"{csv_path.name}: {exc}") from exc
                if header["ac_power"] != "1" or int(header["instances"]) != I_COUNT or int(header["views"]) != V:
                    raise fc.StepFailed(f"{csv_path.name}: header does not match the run (power, instances, views)")
                # Tables: key and path must equal the reference; counts exactly on the agreeing views.
                mism: Dict[str, int] = {}
                for family, tab in rec["tables"].items():
                    arm, ref = arms[f"{family}_{s}"], tab["ref"]
                    bad = (arm["key"] != np.asarray(b["timed_keys"])) | (arm["path"] != np.asarray(ref["path"]))
                    agree = ~bad
                    if np.any((arm["drawn"] != np.asarray(ref["drawn"])) & agree) or \
                            np.any((arm["tests"] != np.asarray(ref["tests"])) & agree):
                        raise fc.StepFailed(f"{m} seed {s}: the tool's {family} counts differ from the reference")
                    mism[family] = int(bad.sum())
                    if bad.sum() > max(1, int(float(CFG["key_mismatch_max_share"]) * V)):
                        raise fc.StepFailed(f"{m} seed {s}: {int(bad.sum())} views of {family} fall in another camera cell "
                                            f"than the reference")
                # Band arms: counts within idea 111's tolerance.
                worst: Dict[str, int] = {}
                band_refs = {"net": rec["net_ref"], "mlp": rec["net_ref"]}
                if rec["logistic"]["usable"]:
                    band_refs["logistic"] = rec["logistic"]["ref"]
                for family, ref in band_refs.items():
                    gap = int(np.abs(arms[f"{family}_{s}"]["drawn"] - np.asarray(ref["drawn"])).max())
                    worst[family] = gap
                    if gap > tol:
                        raise fc.StepFailed(f"{m} seed {s}: the tool's {family} counts differ from the reference by {gap}")
                g = arms[f"{GATED}_{s}"]
                reasons = T.table_guard(g["path"], g["drawn"], g["tests"], I_COUNT, rec["tau_lo"], rec["tau_hi"])
                if reasons:
                    raise Incomplete(f"BLOCKED: degenerate table on {m} seed {s}: " + "; ".join(reasons))
                b_reasons = Q111.baseline_guard(arms["baseline"]["drawn"], I_COUNT)
                if b_reasons:
                    raise Incomplete(f"BLOCKED: {m} seed {s}: " + "; ".join(b_reasons))
                # Phase rows (phase_timing contract): features, lookup, infer, traverse; hit / miss / all for the tables.
                for name, a in arms.items():
                    events = {"all": np.ones(V, bool)}
                    if a["path"].max() >= 0:
                        events = {"all": np.ones(V, bool), "hit": a["path"] == T.HIT, "miss": a["path"] != T.HIT}
                    for ev, mask in events.items():
                        ph = {"features": int(a["features_ns"][mask].sum()), "lookup": int(a["lookup_ns"][mask].sum()),
                              "infer": int(a["infer_ns"][mask].sum()), "traverse": int(a["traverse_ns"][mask].sum())}
                        total = int(a["median"][mask].sum())
                        infer_calls = int(mask.sum()) if name.startswith(("logistic", "mlp")) else 0
                        row = PT.make_row(mesh=m, seed=int(seed), arm=name, event=ev, n_events=int(mask.sum()),
                                          phase_ns=ph, cpu_total_ns=total, n_infer_calls=infer_calls)
                        phase_rows.append(row)
                        if ev == "all":
                            consistency[f"{m}_s{s}_{name}"] = PT.consistency(row, total, float(CFG["phase_tolerance"]))
                timing_csv[m][s] = _rel(ctx, csv_path)
                checks[f"{m}_s{s}"] = {"key_mismatch_views": mism, "band_count_gap": worst, "views": n}
        phases = PT.write_csv(ctx.stage_dir / "phases.csv", phase_rows, phases_na=("upload", "sync", "decide", "gpu_draw",
                                                                                   "gpu_compute"))
        off = sorted(k for k, v in consistency.items() if not v["ok"])
        return {"timing_csv": timing_csv, "timing_check": checks, "phases_csv": _rel(ctx, phases),
                "phase_consistency_off": off}
    return Stage("timing", guarded(fn), "per mesh and seed: every arm in the same rounds, the checks, the reference "
                                        "cross-check, the guards, phases.csv")


def _wrong_share(ref: Dict[str, List[int]]) -> float:
    vis = float(np.sum(ref["visible"]))
    return float(np.sum(ref["wrong"])) / vis if vis > 0 else 0.0


def score_stage() -> Stage:
    def fn(ctx: Context):
        timing = ctx.out.get("timing_csv")
        if not timing:
            raise Incomplete("score needs the timing stage's CSVs (timing stage)")
        ids = np.unique(np.asarray(ctx.out["direction_ids"], np.int64))
        draws = Q111.bootstrap_draws(ids.size, int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"]))
        level = float(CFG["ci_level"])
        fams = (GATED,) + REPORTED
        num: Dict[str, Dict[str, List[np.ndarray]]] = {f: {} for f in fams}
        den: Dict[str, np.ndarray] = {}
        bb: Dict[str, np.ndarray] = {}
        per_mesh: Dict[str, Any] = {}
        for m, per_seed in timing.items():
            dirs = np.asarray(ctx.out["data111"][m]["directions"], np.int64)
            b = ctx.out["built"][m]
            worst_seed, worst_ratio = None, -1.0
            seeds_info: Dict[str, Any] = {}
            for s, rel in per_seed.items():
                _h, arms, _n = T.read_tool_rows((ctx.root / rel).read_text(encoding="utf-8"), I_COUNT)
                base_v = arms["baseline"]["median"]
                den[m] = P93.direction_sums(base_v, dirs, ids)
                bb[m] = P93.direction_sums(arms["baseline_b"]["median"], dirs, ids)
                info: Dict[str, Any] = {}
                for f in fams:
                    name = f"{f}_{s}"
                    if name not in arms:
                        continue
                    num[f].setdefault(m, []).append(P93.direction_sums(arms[name]["median"], dirs, ids))
                    a = arms[name]
                    info[f] = {"counted_ratio": T.counted_ratio(a["median"], base_v), **T.phase_sums(a),
                               "paths": T.path_shares(a["path"]) if a["path"].max() >= 0 else None,
                               "tests_share": float(a["tests"].mean()) / I_COUNT,
                               "drawn_share": float(a["drawn"].mean()) / I_COUNT}
                rec = b["seeds"][s]
                inf111 = float(ctx.out["inference111"].get(f"{m}_s{s}", float("nan")))
                info["net"]["counted_ratio_python_inference"] = T.counted_ratio(arms[f"net_{s}"]["median"], base_v, inf111)
                info["net"]["python_inference_ns"] = inf111
                for f in ("table", "table_train", "ablation_geometry"):
                    info[f]["wrong_share"] = _wrong_share(rec["tables"][f]["ref"])
                info["net"]["wrong_share"] = _wrong_share(rec["net_ref"])
                info["mlp"]["wrong_share"] = info["net"]["wrong_share"]
                if "logistic" in info:
                    info["logistic"]["wrong_share"] = _wrong_share(rec["logistic"]["ref"])
                info["baseline_ns"] = float(base_v.sum())
                seeds_info[s] = info
                if info[GATED]["counted_ratio"] > worst_ratio:
                    worst_seed, worst_ratio = s, info[GATED]["counted_ratio"]
            per_mesh[m] = {"worst_seed": worst_seed, "seeds": seeds_info}
        rows: List[Dict[str, Any]] = []
        for tier in TIERS:
            meshes = [m for m in timing if F111._tier_of(m) == tier]
            if len(meshes) < 3:
                raise Incomplete(f"BLOCKED: tier {tier} has {len(meshes)} meshes measured; the gate needs 3")
            tden = {m: den[m] for m in meshes}
            out = P93.pooled_median_ci({m: num[GATED][m] for m in meshes}, tden, draws, level)
            aa = P93.pooled_control({m: bb[m] for m in meshes}, tden, draws, level, float(CFG["aa_ratio_max"]),
                                    float(CFG["aa_half_width_max"]))
            row: Dict[str, Any] = {"unit": tier, "median_ratio_vs_baseline": out["median"], "ci_upper_vs_baseline": out["ci_upper"],
                                   "ci_lower_vs_baseline": out["ci_lower"], "aa_ratio": aa["median"],
                                   "aa_half_width": aa["half_width"], "aa_ok": not aa["fails"], "meshes": len(meshes)}
            for f in REPORTED:
                have = [m for m in meshes if m in num[f]]
                if len(have) == len(meshes):
                    r = P93.pooled_median_ci({m: num[f][m] for m in meshes}, tden, draws, level)
                    row[f"{f}_ratio"], row[f"{f}_ci_upper"] = r["median"], r["ci_upper"]
                else:
                    row[f"{f}_ratio"], row[f"{f}_ci_upper"] = float("nan"), float("nan")
            w = [per_mesh[m]["seeds"][per_mesh[m]["worst_seed"]] for m in meshes]
            g = [x[GATED] for x in w]
            views = float(sum(ctx.out["built"][m]["views"] for m in meshes))
            row.update({
                "fallback_share": float(np.median([x["paths"]["fallback"] for x in g])),
                "fallback_empty": float(np.median([x["paths"]["empty"] for x in g])),
                "fallback_unsure": float(np.median([x["paths"]["unsure"] for x in g])),
                "fallback_out": float(np.median([x["paths"]["out"] for x in g])),
                "table_train_fallback_share": float(np.median([x["table_train"]["paths"]["fallback"] for x in w])),
                "wrong_share_table": float(np.median([x["table"]["wrong_share"] for x in w])),
                "wrong_share_net": float(np.median([x["net"]["wrong_share"] for x in w])),
                "wrong_share_logistic": float(np.median([x["logistic"]["wrong_share"] for x in w if "logistic" in x]))
                if any("logistic" in x for x in w) else float("nan"),
                "wrong_share_geometry": float(np.median([x["ablation_geometry"]["wrong_share"] for x in w])),
                "net_python_counted": float(np.median([x["net"]["counted_ratio_python_inference"] for x in w])),
                "table_features_ns_per_view": float(sum(x["features_ns"] for x in g)) / views,
                "table_lookup_ns_per_view": float(sum(x["lookup_ns"] for x in g)) / views,
                "table_traverse_ns_per_view": float(sum(x["traverse_ns"] for x in g)) / views,
                "table_timed_ns_per_view": float(sum(x["timed_total_ns"] for x in g)) / views,
                "baseline_ns_per_view": float(sum(x["baseline_ns"] for x in w)) / views,
                "logistic_infer_ns_per_view": float(sum(x["logistic"]["infer_ns"] for x in w if "logistic" in x)) / views
                if all("logistic" in x for x in w) else float("nan"),
                "mlp_infer_ns_per_view": float(sum(x["mlp"]["infer_ns"] for x in w)) / views,
                "net_python_inference_ns_per_view": float(sum(x["net"]["python_inference_ns"] for x in w)) / views,
            })
            # Marks (reported; the verdict is the GateSpec's): the gated number already counts the lookup, so the saving
            # is earned when the gated ratio is below 1; the geometry ablation at least as fast as the table (and with no
            # more wrong drops) says the network adds nothing over the exact test at the build samples.
            row["unearned_saving"] = bool(not (row["median_ratio_vs_baseline"] < 1.0))
            row["ablation_geometry_unearned"] = bool(row["ablation_geometry_ratio"] <= row["median_ratio_vs_baseline"]
                                                     and row["wrong_share_geometry"] <= row["wrong_share_table"])
            rows.append(row)
        return {"score_rows": rows, "per_mesh": per_mesh}
    return Stage("score", guarded(fn), "per tier: the gated table arm (idea 93's pooled statistic, A/A), the counted lines, "
                                       "the fallback shares, the wrong drops, the phase split")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        rows = ctx.out.get("score_rows")
        if not rows:
            raise Incomplete("summary needs the score stage (score stage)")
        bad_aa = [r["unit"] for r in rows if not r["aa_ok"]]
        if bad_aa:
            raise Incomplete(f"BLOCKED: the A/A control failed in {', '.join(bad_aa)} (recorded BLOCKED, never a verdict)")
        for r in rows:
            if not (np.isfinite(r["median_ratio_vs_baseline"]) and np.isfinite(r["ci_upper_vs_baseline"])):
                raise fc.StepFailed(f"{r['unit']}: the pooled statistic is not finite; no verdict is read from it")
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        note = DECLARED
        unearned = [r["unit"] for r in rows if r["unearned_saving"]]
        if unearned:
            note += f"; no saving in {', '.join(unearned)} (lookup + cull is not below the baseline cull)"
        geo = [r["unit"] for r in rows if r["ablation_geometry_unearned"]]
        if geo:
            note += f"; the geometry-filled table is at least as fast with no more wrong drops in {', '.join(geo)} (the network is unearned)"
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate (idea 111's, copied): {GATE}", "",
                 f"Reading (owner to confirm): {T.READING}.", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | table: features + lookup + cull / baseline cull (pooled, worst seed) | CI lower | CI upper | "
                 "A/A | A/A half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for r in rows:
            lines.append(f"| {r['unit']} | {r['meshes']} | {_f(r['median_ratio_vs_baseline'])} | {_f(r['ci_lower_vs_baseline'])} | "
                         f"{_f(r['ci_upper_vs_baseline'])} | {_f(r['aa_ratio'])} | {100.0 * r['aa_half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(r) else 'fail'} |")
        lines += ["", "## Counted lines (reported, never gated): every arm's whole pass from the camera position / the baseline cull",
                  "", "| tier | table (gated) | table, training views only | geometry-filled table (ablation) | logistic in C++ | "
                  "idea 111's MLP in C++ | idea 111's arm, cull only | idea 111's arm + its Python inference |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for r in rows:
            lines.append(f"| {r['unit']} | {_f(r['median_ratio_vs_baseline'])} | {_f(r['table_train_ratio'])} | "
                         f"{_f(r['ablation_geometry_ratio'])} | {_f(r['logistic_ratio'])} | {_f(r['mlp_ratio'])} | "
                         f"{_f(r['net_ratio'])} | {_f(r['net_python_counted'])} |")
        lines += ["", "## Phase split per view (worst seed, ns) and fallback shares", "",
                  "| tier | baseline cull | table features | table lookup | table cull | table timed | logistic infer | "
                  "MLP infer (C++) | idea 111 Python infer | fallback (empty / unsure / out) | training-only table fallback |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|"]
        for r in rows:
            lines.append(f"| {r['unit']} | {_f(r['baseline_ns_per_view'], 0)} | {_f(r['table_features_ns_per_view'], 1)} | "
                         f"{_f(r['table_lookup_ns_per_view'], 1)} | {_f(r['table_traverse_ns_per_view'], 0)} | "
                         f"{_f(r['table_timed_ns_per_view'], 0)} | {_f(r['logistic_infer_ns_per_view'], 0)} | "
                         f"{_f(r['mlp_infer_ns_per_view'], 0)} | {_f(r['net_python_inference_ns_per_view'], 0)} | "
                         f"{_pct(r['fallback_share'])} ({_pct(r['fallback_empty'])} / {_pct(r['fallback_unsure'])} / "
                         f"{_pct(r['fallback_out'])}) | {_pct(r['table_train_fallback_share'])} |")
        lines += ["", "## Wrong-drop share on the held-out cap views (visible instances dropped; idea 111 recorded 1.4 %)", "",
                  "| tier | table | idea 111's network | logistic | geometry-filled table | saving | geometry ablation |",
                  "|---|---:|---:|---:|---:|---|---|"]
        for r in rows:
            lines.append(f"| {r['unit']} | {_pct(r['wrong_share_table'])} | {_pct(r['wrong_share_net'])} | "
                         f"{_pct(r['wrong_share_logistic'])} | {_pct(r['wrong_share_geometry'])} | "
                         f"{'none (ratio >= 1)' if r['unearned_saving'] else 'earned (lookup inside the timed pass)'} | "
                         f"{'unearned network' if r['ablation_geometry_unearned'] else 'network earns its place'} |")
        off = ctx.out.get("phase_consistency_off", [])
        lines += ["", f"Phase sums against the timed totals (phase_timing, 5 % tolerance, reported only): "
                  f"{len(off)} arm runs off{(': ' + ', '.join(off[:6])) if off else ''}.", "",
                  f"CI: 95 % percentile bootstrap, the shared cap directions resampled jointly across the tier's meshes "
                  f"({CFG['bootstrap_resamples']} resamples, seed {CFG['bootstrap_seed']}); per direction the three far shells "
                  "are pooled first (idea 93's direction_sums). CPU cull pass only; the instanced draw is outside the timed "
                  "region. The table, the logistic fit and the MLP export are built once (build stage, batched), never timed.", ""]
        report = ctx.root / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    common=dict(config=CFG, pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                                          for rel in [*CFG["pins"], CFG["tool"]]}),
    # Full: idea 111's 9 meshes and 3 network seeds, 20 timed rounds.
    full=dict(mesh_names=F111.Z.group_names(), units=F111.Z.group_names(), expected_units=T.UNITS_EXPECTED,
              seeds=list(CFG111["network_seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 111's quick pair and seed, 3 timed rounds; proves the wiring, never a verdict.
    quick=dict(mesh_names=F111.Z.group_names(quick=True), units=F111.Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG95["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), build_stage(), timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
