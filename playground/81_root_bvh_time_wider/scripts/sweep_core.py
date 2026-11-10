"""
Ideas 81 and 82: the timing sweep over idea 80's tool, as stages a flow assembles. Plan:
.ignore/implementation/plan_root_bvh_timing_sweep.md.

A unit is one timed run: a mesh, a ray density and an arm-order seed. Picks are recomputed from the recorded matrices of
idea 75 or idea 78 and checked against the recorded ratio. The tool and the per-unit scoring are idea 80's, called and
never edited; idea 78's flow is imported by path only for its dataset loader.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import statistics
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Mapping, Optional, Sequence

import numpy as np

PLAYGROUND = Path(__file__).resolve().parents[2]
for _p in (PLAYGROUND / "_shared",):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Stage  # type: ignore # noqa: E402

TOOL = fc.REPO / "build-variants" / "x80" / "bin" / "nosp_x80_timer.exe"
FLOW_80_PATH = PLAYGROUND / "80_root_bvh_retime" / "scripts" / "run_flow.py"
FLOW_78_PATH = PLAYGROUND / "78_root_bvh_wider_meshes" / "scripts" / "run_flow.py"
RECORDED_RAYS = 64


def load_by_path(name: str, path: Path) -> ModuleType:
    """Import a file of another idea under a private name (each idea's flow is called run_flow)."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # before exec: dataclasses look their module up by name
    spec.loader.exec_module(module)
    return module


F80 = load_by_path("idea80_flow", FLOW_80_PATH)
F78 = load_by_path("idea78_flow", FLOW_78_PATH)
T, R, K, BAR, KNN = F80.T, F80.R, F80.K, F80.BAR, F80.KNN


# -- pure rules --------------------------------------------------------------------------------------------------

def unit_name(mesh: str, setting: Optional[str]) -> str:
    return mesh if not setting else f"{mesh}__{setting}"


def scale_ray_columns(score: Dict[str, Any], rays: int) -> Dict[str, Any]:
    """Idea 80's score_mesh assumes 64 x 64 rays. At another density its per-ray columns scale by (64 / rays)^2 and the
    break-even rays, which are build time over a per-ray saving, by the inverse."""
    if rays == RECORDED_RAYS:
        return score
    factor = (RECORDED_RAYS / rays) ** 2
    out = dict(score)
    for key in ("sah_ns_per_ray", "plain_ns_per_ray", "pick_ns_per_ray"):
        out[key] = score[key] * factor
    for key in ("break_even_rays_vs_sah", "break_even_rays_vs_plain"):
        out[key] = score[key] / factor
    return out


def aa_problems(scores: Mapping[str, Mapping[str, Any]], half_width_max: float, ratio_max: float) -> List[str]:
    found = [T.aa_problem(u, s["aa_ci_lower"], s["aa_ci_upper"], half_width_max)
             or R.aa_ratio_problem(u, s["aa_ratio"], ratio_max) for u, s in scores.items()]
    return [p for p in found if p is not None]


def check_pins(pins: Mapping[str, str]) -> Dict[str, str]:
    """Every pinned file must exist and match; an empty pin ends the flow INCOMPLETE."""
    digests: Dict[str, str] = {}
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            raise Incomplete(f"pinned file not present: {rel}")
        digests[rel] = fc.sha256_file(path)
        if not want:
            raise Incomplete(f"{rel} is not pinned (sha256 {digests[rel]})")
        if digests[rel] != want:
            raise fc.StepFailed(f"{rel}: sha256 {digests[rel]}, pinned {want}")
    return digests


def mesh_args(entry: Mapping[str, Any]) -> List[Any]:
    """A mesh with no path is the tool's own SHA-checked bunny. Any other is checked here, and passed by path."""
    if not entry.get("path"):
        return []
    path = fc.REPO / entry["path"]
    if not path.is_file():
        raise Incomplete(f"{entry['path']} is missing")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise fc.StepFailed(f"{entry['path']}: sha256 {digest}, expected {entry['sha256']}")
    return ["--mesh", path]


# -- loading what a source recorded ---------------------------------------------------------------------------------

def recorded(mesh: str, source: str) -> Dict[str, Any]:
    """The arrays, the kNN grid and the stored ratio that idea 75 or idea 78 recorded for `mesh`."""
    if source == "75":
        root = fc.OUTPUT / "75_root_split_bvh_index" / "full"
        with np.load(root / "02_measure" / mesh / "joined.npz") as z:
            joined, plain = np.asarray(z["joined"], np.float64), np.asarray(z["plain"], np.float64)
        stored = json.loads((root / "03_score" / "scores.json").read_text(encoding="utf-8"))[mesh]
        return {"data": BAR.load_mesh(mesh), "joined": joined, "plain": plain, "grid": F80.CFG["knn_grid"],
                "ratio": float(stored["bar"]["ratio_vs_sah"]),
                "poses": fc.OUTPUT / "72_baseline_panel" / "full" / "02_measure" / mesh / "poses.csv"}
    if source == "78":
        root = fc.OUTPUT / "78_root_bvh_wider_meshes" / "full"
        state = json.loads((root / "state.json").read_text(encoding="utf-8"))
        info = state["stages"]["measure"]["outputs"]["measured"][mesh]
        folder = root / "03_measure" / mesh
        with np.load(folder / "costs.npz") as z:
            joined, plain = np.asarray(z["joined"], np.float64), np.asarray(z["plain"], np.float64)
        stored = json.loads((root / "04_score" / "scores.json").read_text(encoding="utf-8"))[mesh]
        return {"data": F78.W.load_wider_mesh(Path(info["dataset"]), folder / "poses.csv", mesh), "joined": joined,
                "plain": plain, "grid": F78.CFG["knn_grid"], "ratio": float(stored["gate"]["ratio_vs_sah"]),
                "poses": folder / "poses.csv"}
    raise ValueError(f"unknown source {source!r}")


# -- stages ---------------------------------------------------------------------------------------------------------

def build_stage(cfg: Mapping[str, Any]) -> Stage:
    def fn(ctx: Context):
        digests = check_pins(cfg["pins"])
        if not TOOL.is_file():
            raise Incomplete(f"{TOOL.name} is missing; build idea 80 first (cpp/build_tool.bat)")
        for mesh in sorted({cfg["units"][u]["mesh"] for u in ctx.p["units"]}):
            mesh_args(cfg["meshes"][mesh])  # a missing or changed mesh stops here, not halfway through the timing
        fc.run([TOOL, "--self-check", "--bucket", cfg["bucket"], "--bins", cfg["bins"]], log=ctx.stage_dir / "self_check.log")
        return {"tool": TOOL.relative_to(fc.REPO).as_posix(), "pin_digests": digests}
    return Stage("build", fn, "the pins, including idea 80's tool, then the tool's --self-check")


def picks_stage(cfg: Mapping[str, Any]) -> Stage:
    def fn(ctx: Context):
        meshes = sorted({cfg["units"][u]["mesh"] for u in ctx.p["units"]}, key=lambda m: cfg["meshes"][m]["triangles"])
        picked: Dict[str, Any] = {}
        for mesh in meshes:
            try:
                rec = recorded(mesh, cfg["meshes"][mesh]["source"])
            except (FileNotFoundError, KeyError) as exc:
                raise Incomplete(f"{mesh}: an upstream record is missing: {exc}") from exc
            data = rec["data"]
            cap, train = np.asarray(data.cap_rows, np.int64), np.asarray(data.train_rows, np.int64)
            if len(cap) != int(cfg["cap_views"]):
                raise fc.StepFailed(f"{mesh}: {len(cap)} cap views, the plan says {cfg['cap_views']}")
            priced = F80.priced_matrix(rec["joined"], rec["plain"])
            params = KNN.tune(data, priced, rec["grid"])
            picks = np.asarray(KNN.fit_predict(data, train, cap, priced, params["k"], params["beta"], params["lam"]), np.int64)
            seconds = []
            for _ in range(int(cfg["fit_predict_repeats"])):
                t0 = time.perf_counter()
                KNN.fit_predict(data, train, cap, priced, params["k"], params["beta"], params["lam"])
                seconds.append(time.perf_counter() - t0)
            cost = F80.pick_costs(rec["joined"], rec["plain"], cap, picks)
            sah = np.asarray(data.sah, np.float64)
            ratio = float(K.pooled_ratio(cost, sah[cap]))
            if not T.picks_match(ratio, rec["ratio"], float(cfg["picks_match_tolerance"])):
                raise fc.StepFailed(f"{mesh}: recomputed ratio {ratio!r} differs from the recorded {rec['ratio']!r}")
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            rejected = ~np.isfinite(rec["joined"][cap, picks])
            np.savez(folder / "picks.npz", cap=cap, picks=picks, rejected=rejected, sah_cap=sah[cap],
                     plain_cap=rec["plain"][cap], pick_cost=cost, direction_id=np.asarray(data.direction_id)[cap])
            picked[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "poses": str(rec["poses"]),
                            "knn": {k: params[k] for k in ("k", "beta", "lam")},
                            "fit_predict_ms_per_view": 1000.0 * statistics.median(seconds) / len(cap),
                            "rejected_picks": int(rejected.sum()), "recorded_ratio": rec["ratio"]}
            print(f"  {mesh}: {len(cap)} cap views, {int(rejected.sum())} rejected, recorded counted ratio {rec['ratio']:.4f}")
        return {"picked": picked}
    return Stage("picks", fn, "per mesh: the picks recomputed and checked against the recorded ratio")


def time_stage(cfg: Mapping[str, Any]) -> Stage:
    def fn(ctx: Context):
        repeats = int(ctx.p["repeats"])
        order = sorted(ctx.p["units"], key=lambda u: (cfg["meshes"][cfg["units"][u]["mesh"]]["triangles"], cfg["units"][u]["rays"]))
        measured: Dict[str, Any] = {}
        for name in order:
            unit = cfg["units"][name]
            mesh, rays, seed = unit["mesh"], int(unit["rays"]), int(unit["seed"])
            F80.check_free_space(shutil.disk_usage(ctx.stage_dir).free, float(cfg["min_free_gb"]), name)
            info = ctx.out["picked"][mesh]
            z = np.load(ctx.root / info["dir"] / "picks.npz")
            cap, picks = np.asarray(z["cap"], np.int64), np.asarray(z["picks"], np.int64)
            folder = ctx.stage_dir / name
            folder.mkdir(parents=True, exist_ok=True)
            T.write_arms(folder / "arms.csv", T.arm_rows(cap.tolist(), picks.tolist()))
            out = folder / "timing.csv"
            t0 = time.time()
            proc = fc.run([TOOL, "--poses", info["poses"], "--arms", folder / "arms.csv", "--out", out,
                           *mesh_args(cfg["meshes"][mesh]), "--rays", rays, "--bucket", cfg["bucket"], "--bins", cfg["bins"],
                           "--ct", cfg["ct"], "--ci", cfg["ci"], "--warmup", cfg["warmup"], "--repeats", repeats,
                           "--order-seed", seed], log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{name}: not on AC power; plug in and re-run")
            seconds = time.time() - t0
            problems = R.header_problems(T.read_header(out), seed)
            if problems:
                raise fc.StepFailed(f"{name}: timing.csv header: " + "; ".join(problems))
            rows = T.read_timing(out)
            # A plane's rejection does not depend on the rays, so this holds at every density.
            tool_rejected = T.by_arm(rows, cap.tolist(), "rejected")["pick"] > 0.5
            if not np.array_equal(tool_rejected, np.asarray(z["rejected"], bool)):
                raise fc.StepFailed(f"{name}: the tool rejected {int(tool_rejected.sum())} picked planes, the record "
                                    f"{int(np.asarray(z['rejected']).sum())}, or on different views")
            parity: Dict[str, float] = {}
            if rays == RECORDED_RAYS:
                composite = T.by_arm(rows, cap.tolist(), "composite")
                f32, same = float(cfg["parity_float32_tolerance"]), float(cfg["parity_same_code_tolerance"])
                parity = {"sah": F80.check_parity(name, "sah", composite["sah"], np.asarray(z["sah_cap"]), f32),
                          "sah_b": F80.check_parity(name, "sah_b", composite["sah_b"], np.asarray(z["sah_cap"]), f32),
                          "plain": F80.check_parity(name, "plain", composite["plain"], np.asarray(z["plain_cap"]), f32),
                          "pick": F80.check_parity(name, "pick", composite["pick"], np.asarray(z["pick_cost"]), same)}
            measured[name] = {"dir": folder.relative_to(ctx.root).as_posix(), "seconds": round(seconds, 1), "repeats": repeats,
                              "parity": parity, "views": int(len(cap)), "rays": rays, "seed": seed}
            ctx.metrics[f"seconds_{name}"] = round(seconds, 1)
            print(f"  {name}: {seconds:.1f} s")
        return {"measured": measured}
    return Stage("time", fn, "per unit, cheapest first: disk check, the tool on the cap views, counted parity at recorded rays")


def score_stage(cfg: Mapping[str, Any], criteria: Sequence[Any]) -> Stage:
    def fn(ctx: Context):
        check_pins(cfg["pins"])  # a resumed run skips `build`
        scores: Dict[str, Any] = {}
        for name in ctx.out["measured"]:
            unit, timing = cfg["units"][name], ctx.out["measured"][name]
            s = F80.score_mesh(unit["mesh"], ctx.out["picked"][unit["mesh"]], timing, ctx.root)
            scores[name] = scale_ray_columns(s, int(timing["rays"]))
            scores[name]["category"] = cfg["meshes"][unit["mesh"]].get("category", "")
        for name, s in scores.items():
            for c in criteria:
                ctx.metrics[f"{c.metric}_{name}"] = round(float(s[c.metric]), 9)
            ctx.metrics[f"aa_ratio_{name}"] = round(float(s["aa_ratio"]), 9)
            ctx.metrics[f"aa_half_width_{name}"] = round(float(s["aa_half_width"]), 9)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
        # The figures above are kept either way; a control that fails says nothing about the arms.
        problems = aa_problems(scores, float(cfg["aa_half_width_max"]), float(cfg["aa_ratio_max"]))
        if problems:
            raise Incomplete("; ".join(problems))
        return {"scores": str(path)}
    return Stage("score", fn, "idea 80's per-unit scoring, the A/A check (Incomplete when noisy or biased)")


def summary_stage(idea_name: str, gate: str, spec: Any, declared: str, row_keys: Sequence[str], conclude: Any) -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        rows = [{"unit": u, **{k: s[k] for k in row_keys}} for u, s in scores.items()]
        result = spec.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {idea_name} - gate summary ({ctx.mode} run)", "", f"gate: {gate}", "", declared + ".", "",
                 "| unit | category | pick/SAH | CI upper | pick/plain | CI upper | counted pick/SAH | A/A ratio | A/A half-width | gate |",
                 "|---|---|---:|---:|---:|---:|---:|---:|---:|---|"]
        for u in sorted(scores, key=lambda n: scores[n]["ratio_vs_sah"]):
            s = scores[u]
            ok = "pass" if spec.unit_passes({"unit": u, **{k: s[k] for k in row_keys}}) else "fail"
            lines.append(f"| {u} | {s['category']} | {s['ratio_vs_sah']:.4f} | {s['ci_upper_vs_sah']:.4f} | {s['ratio_vs_plain']:.4f} | "
                         f"{s['ci_upper_vs_plain']:.4f} | {s['counted_ratio_vs_sah']:.4f} | {s['aa_ratio']:.4f} | "
                         f"{100.0 * s['aa_half_width']:.3f} % | {ok} |")
        lines += ["", "## Cost of the pick and counted against time (reported, not gated)", "",
                  "| unit | Pearson r | median joined build ms | usable trees MB | picked trees MB | distinct picked | rejected picks | "
                  "pick ns/ray | break-even rays vs SAH |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        mb = 1024.0 * 1024.0
        for u in sorted(scores, key=lambda n: scores[n]["ratio_vs_sah"]):
            s = scores[u]
            build = s["median_build_ns"] / 1.0e6 if s["median_build_ns"] is not None else None
            lines.append(f"| {u} | {F80._fmt(s['delta_pearson_r'], 3)} | {F80._fmt(F80._num(build), 2)} | "
                         f"{F80._fmt(s['usable_tree_bytes'] / mb, 2)} | {F80._fmt(s['distinct_picked_bytes'] / mb, 2)} | "
                         f"{s['distinct_picked_trees']} | {s['rejected_picks']} | {F80._fmt(s['pick_ns_per_ray'], 2)} | "
                         f"{F80._fmt(s['break_even_rays_vs_sah'], 0)} |")
        lines += ["", "Traversal only, one thread, one laptop. Trees are prebuilt and builds are outside every timed loop.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return conclude(ctx, result, report=report.relative_to(ctx.root).as_posix(), note=declared)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")
