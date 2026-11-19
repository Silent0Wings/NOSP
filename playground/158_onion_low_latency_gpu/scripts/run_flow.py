"""Idea 158 (onion low-latency inference on the GPU): the flow on the shared pipeline.

Winner 125's live cache rule and recorded camera paths, idea 136's network (idea 100's layout, the usable retrain) as the host,
idea 131's anchors, envelopes and host loader, and this idea's tool (cpp/src/nosp_x158_onion_low_latency.cpp): one build with
the arms whole, whole again (A/A), fixed, every, live (125's ball rule, 512 slots), onion with prefetch off and on.

Stages, in order (plan: .ignore/implementation/plan_onion_low_latency_gpu.md, sections 2 and 4):
    source     the pinned state files of ideas 136 and 95, the jobs (mesh x seed), the training poses and labels
    estimate   network rows and seconds of the timed stage, scaled from idea 125's recorded frame times (never gated)
    tool       the tool at its pin, then --self-check
    paths      winner 125's recorded camera path (speed 0.03, path 0 of each mesh): position, and the view toward the rig
    reference  the host's every-frame answers on the path (torch on CUDA, untimed); a sample on the CPU, reported only
    anchors    the host's answer at each anchor (GPU), the pre-measured share (filled from the training poses), the store file
    envelopes  idea 131's probe rays and conformal envelopes per anchor (GPU, untimed); env.bin for the tool
    timing     the tool per job: all arms, the same paths and warm-up; timed frames read nothing back; then the untimed check
               (decisions against the flow's every-frame answers). Needs a per-triangle group map: see tri_group_maps
    score      per tier: worst of the seeds per mesh, median over meshes, path-bootstrap CI; A/A; p50 / p95 / p99; hit shares;
               holes (reported only)
    summary    the gate (GateSpec) and gate_summary.md; the decision only once the owner declares the gate

Run: run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import functools
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts, _playground / "131_onion_anchor_gating" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import onion_lowlat_core as C  # noqa: E402  (this idea's gate, arms, packers and statistics)
import onion_anchor_core as Q  # noqa: E402  (idea 131's geometry and envelopes, read only)
import onion_host_answers as OH  # noqa: E402  (idea 131's host loader; idea 136's network via open_host, read only)
import flow_common as fc  # type: ignore # noqa: E402
from cpu_network_rule import network_device, refuse_cpu_training_env  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "onion_low_latency.json").read_text(encoding="utf-8"))
GATE = C.GATE
GATE_SPEC = C.GATE_SPEC
TOOL = fc.REPO / CFG["tool"]
BUILD_THREADS = int(CFG["build_threads"])
CPU_SAMPLE = int(CFG["cpu_sample_poses"])
ENV = CFG["envelope"]
SHELLS = [float(x) for x in CFG["shells"]]
ARM_SPECS: Dict[str, str] = dict(CFG["arm_specs"])
COMPUTE_ARMS = [a for a in ARM_SPECS if a not in CFG["baseline_arms"]]


def _rel(ctx: Context, path: Any) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return str(path)


def _sha(path: Path) -> str:
    return fc.sha256_file(path)


def guarded(fn: Any) -> Any:
    """A stage body: bad input files and shapes end the run as ERROR (StepFailed) with the reason, not as a crash."""
    @functools.wraps(fn)
    def inner(ctx: Context):
        try:
            return fn(ctx)
        except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
            raise fc.StepFailed(f"{type(exc).__name__}: {exc}") from exc
    return inner


def _job_dir(ctx: Context, job: Dict[str, Any]) -> Path:
    folder = ctx.stage_dir / job["mesh"] / f"s{job['seed']}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _load_npz(ctx: Context, rel: str) -> Dict[str, np.ndarray]:
    with np.load(ctx.root / rel) as z:
        return {k: np.asarray(z[k]) for k in z.files}


def _open(job: Dict[str, Any]) -> OH.Host:
    """The host of one job: idea 136's network (ONNX, tree, tau) through idea 131's loader (the device path on CUDA)."""
    return OH.open_host("occlusion_100", job["mesh"], int(job["seed"]), fc.REPO / job["onnx"], job["info"], threads=BUILD_THREADS)


def _host_note(host: OH.Host, seconds: float) -> Dict[str, Any]:
    st = host.stats
    return {"seconds": round(float(seconds), 3), "poses": int(st.get("poses", 0)),
            "feature_rows": int(st.get("feature_rows", 0)), "cut": st.get("cut"),
            "network_s": round(float(st.get("network_s", 0.0)), 3), "decode_s": round(float(st.get("decode_s", 0.0)), 3)}


def _read_csv(path: Path) -> List[Dict[str, str]]:
    """CSV rows; lines starting with '#' are comments (idea 95's poses.csv has one)."""
    with open(path, encoding="utf-8", newline="") as f:
        return C.csv_rows(f.readlines())


def _camera_path(path: Path, path_id: int, frames: int) -> np.ndarray:
    """(frames, 3) positions of one recorded path (winner 125's camera_paths.csv: frame, path, x, y, z)."""
    rows = [r for r in _read_csv(path) if int(r["path"]) == path_id]
    rows.sort(key=lambda r: int(r["frame"]))
    if [int(r["frame"]) for r in rows] != list(range(frames)):
        raise ValueError(f"{path}: path {path_id} does not hold frames 0..{frames - 1}")
    return np.asarray([[float(r["x"]), float(r["y"]), float(r["z"])] for r in rows], np.float64)


def _train_positions(job: Dict[str, Any]) -> np.ndarray:
    """(n, 3) positions of the training poses of one mesh: the rows of idea 136's train_rows.txt in idea 95's poses.csv."""
    m = job["mesh_info"]
    rows = {int(r["index"]): (float(r["px"]), float(r["py"]), float(r["pz"])) for r in _read_csv(fc.REPO / m["train_poses"])}
    want = [int(v) for v in Path(fc.REPO / m["rows_train"]).read_text(encoding="utf-8").split()]
    missing = [i for i in want if i not in rows]
    if missing:
        raise ValueError(f"training rows {missing[:5]} are not in {m['train_poses']}")
    return np.asarray([rows[i] for i in want], np.float64)


def _view_toward(rig: np.ndarray, pos: np.ndarray) -> np.ndarray:
    """The camera looks at the rig centre (winner 125's MakeCamera target): unit (rig - pos)."""
    v = np.asarray(rig, np.float64)[None, :] - pos
    n = np.linalg.norm(v, axis=1, keepdims=True)
    return v / np.maximum(n, 1e-12)


def read_obj(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """Vertices (V, 3) float32 and triangles (T, 3) uint32 of an OBJ (faces fan-triangulated; 1-based or negative indices)."""
    verts: List[Tuple[float, float, float]] = []
    tris: List[Tuple[int, int, int]] = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("v "):
                p = line.split()
                verts.append((float(p[1]), float(p[2]), float(p[3])))
            elif line.startswith("f "):
                ids = [int(tok.split("/")[0]) for tok in line.split()[1:]]
                ids = [i - 1 if i > 0 else len(verts) + i for i in ids]
                for k in range(1, len(ids) - 1):
                    tris.append((ids[0], ids[k], ids[k + 1]))
    return np.asarray(verts, np.float32), np.asarray(tris, np.uint32)


# -- stages -----------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """The pinned state files of idea 136 (network, labels, tree) and idea 95 (groups' radius), the jobs (mesh x seed)."""
    def fn(ctx: Context):
        needed = [CFG["winner_125_config"], CFG["winner_125_verdict"], CFG["winner_125_summary"], CFG["winner_125_paths"],
                  CFG["idea_131_root"], CFG["idea_136_state"], CFG["idea_95_state"], CFG["idea_96_flow"]]
        missing = [r for r in needed if not (fc.REPO / r).exists()]
        if missing:
            raise Incomplete(f"recorded inputs missing: {missing}")
        for rel, pin in ((CFG["idea_136_state"], CFG["idea_136_state_sha256"]), (CFG["idea_95_state"], CFG["idea_95_state_sha256"])):
            got = _sha(fc.REPO / rel)
            if got != pin:
                raise Incomplete(f"{rel} changed: sha256 {got} != pinned {pin}")
        st136 = json.loads((fc.REPO / CFG["idea_136_state"]).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / CFG["idea_95_state"]).read_text(encoding="utf-8"))["stages"]
        src = st136["source"]["outputs"]
        train = st136["train"]["outputs"]["trained"]
        labels = st136["labels"]["outputs"]["labels"]
        root95 = Path(CFG["idea_95_state"]).parent
        seeds = [int(s) for s in ctx.p["seeds"]]
        meshes = C.select_meshes(src["order"], ctx.p["tiers"], ctx.p.get("meshes", []))
        prep95 = st95["prepare"]["outputs"]["meshes"]
        for m in meshes:
            if m not in CFG["tri_group_maps"]:
                raise Incomplete(f"configs: tri_group_maps needs an entry for {m} (idea 109's groups_group_of.bin)")
            rel = CFG["tri_group_maps"][m]
            pin = CFG["pins"].get(rel, "")
            if not pin:
                raise Incomplete(f"configs: pins has no sha256 for {rel}")
            got = _sha(fc.REPO / rel)
            if got != pin:
                raise Incomplete(f"{rel} changed: sha256 {got} != pinned {pin}")
        jobs: List[Dict[str, Any]] = []
        info_by_mesh: Dict[str, Dict[str, Any]] = {}
        for m in meshes:
            geo = src["meshes"][m]
            rec = labels[m]
            rig = [float(v) for v in geo["rig_centre"]]
            r0 = float(geo["unit_radius"])
            minfo = {"tier": geo["tier"], "fovy": float(geo["fovy"]), "rig": rig, "r0": r0,
                     "covering": float(st95["prepare"]["outputs"]["meshes"][m]["topology"]["covering_radius_rad"]),
                     "obj": fc.REPO / geo["mesh_args"][1], "removable_source": CFG["idea_136_tree_pattern"].format(mesh=m),
                     "visible_train": f"{CFG['idea_136_run_root']}/{rec['visible_train']}",
                     "rows_train": f"{CFG['idea_136_run_root']}/{rec['rows_train']}",
                     "train_poses": f"{root95.as_posix()}/{CFG['idea_95_training_poses'].format(mesh=m)}",
                     "groups_csv": f"{root95.as_posix()}/{prep95[m]['dir']}/groups.csv",
                     "tri_group_map": CFG["tri_group_maps"][m], "triangles": int(prep95[m]["triangles"])}
            info_by_mesh[m] = minfo
            for s in seeds:
                t = train[m][str(s)]
                jobs.append({"key": f"{m}_s{s}", "mesh": m, "tier": geo["tier"], "seed": s,
                             "onnx": f"{CFG['idea_136_run_root']}/{t['onnx']}", "tau": float(t["tau"]),
                             "train_seed": int(t.get("train_seed", s)),
                             "info": {"rig_centre": rig, "unit_radius": r0,
                                      "tree": CFG["idea_136_tree_pattern"].format(mesh=m), "tau": float(t["tau"])},
                             "mesh_info": minfo})
        for job in jobs:
            job["mesh_info"] = {k: (v.as_posix() if isinstance(v, Path) else v) for k, v in job["mesh_info"].items()}
        print(f"  {len(meshes)} meshes x {len(seeds)} seeds = {len(jobs)} jobs")
        return {"jobs": jobs, "meshes": info_by_mesh, "order": meshes, "seeds": seeds}
    return Stage("source", guarded(fn), "the pinned state of idea 136 (network, labels, tree) and idea 95 (radii), the jobs")


def _quick_record() -> Dict[str, Any]:
    """The completed quick run's state (stages and their outputs). Incomplete when there is none."""
    path = fc.output_root(IDEA, "quick") / "state.json"
    if not path.is_file():
        raise Incomplete("no quick run on record: the full-run estimate comes only from a completed quick run "
                         "(run_all.bat --quick first); the full run does not start")
    stages = json.loads(path.read_text(encoding="utf-8")).get("stages", {})
    need = [n for n in ("source", "paths", "reference", "anchors", "envelopes", "timing", "score") if n not in stages]
    if need:
        raise Incomplete(f"the quick run is not complete (stages {need} missing): the full-run estimate is not available")
    return {"root": path.parent, "stages": stages}


def estimate_stage() -> Stage:
    """Quick mode: a PRELIMINARY line from idea 125's record (not used for anything). Full mode: the seconds and network rows
    scaled from the measured frame times of a completed quick run (C.estimate_from_quick); no quick run, no full run.
    Over 3 hours is printed and written loudly; over 6 hours stops the run."""
    def fn(ctx: Context) -> Dict[str, Any]:
        seeds = ctx.p["seeds"]
        frames = int(CFG["camera_path_frames"])
        warmup = int(ctx.p["warmup"])
        repeats = int(ctx.p["repeats"])
        lines = ["# estimate: idea 158, network rows and seconds of the timed stage", ""]
        if ctx.p.get("quick_mode"):
            lines += ["PRELIMINARY (quick run): scaled from idea 125's recorded frame times; NOT used for any full run.", ""]
            total_seconds = 0.0
            total_rows = 0.0
            for tier in ctx.p["tiers"]:
                est = C.estimate_stage(meshes=1, seeds=len(seeds), frames=frames, warmup=warmup, repeats=repeats,
                                       arms=len(ARM_SPECS), worst_frame_ns=float(CFG["estimate_worst_frame_ns"][tier]),
                                       baseline_arms=len(CFG["baseline_arms"]))
                total_seconds += est["timed_seconds_upper"]
                total_rows += est["network_rows_upper"]
            (ctx.stage_dir / "estimate.md").write_text("\n".join(lines + [f"Quick run upper bound: {total_rows:.0f} rows, "
                                                                          f"{total_seconds:.0f} s."]) + "\n", encoding="utf-8")
            return {"estimate_seconds_upper": total_seconds, "estimate_rows_upper": total_rows, "quick_mode": True,
                    "source": "idea 125 record (preliminary)"}
        q = _quick_record()
        qt = q["stages"]["timing"]["outputs"]["timing"]
        qjob = [k for k in qt][0]
        means: Dict[str, float] = {}
        rows_by_arm: Dict[str, List[float]] = {}
        for r in _read_csv(q["root"] / qt[qjob]["frames"]):
            rows_by_arm.setdefault(r["arm"], []).append(float(r["wall_ns"]))
        means = {a: float(np.mean(v)) for a, v in rows_by_arm.items()}
        qmesh = q["stages"]["source"]["outputs"]["jobs"][0]["mesh"]
        qtri = int(q["stages"]["source"]["outputs"]["meshes"][qmesh]["triangles"])
        st95 = json.loads((fc.REPO / CFG["idea_95_state"]).read_text(encoding="utf-8"))["stages"]["prepare"]["outputs"]["meshes"]
        tier_tri: Dict[str, int] = {}
        for t in ctx.p["tiers"]:
            tier_tri[t] = max(int(st95[m]["triangles"]) for m in st95 if m.split("_")[0] == t)
        est = C.estimate_from_quick(means, qtri, tier_tri, {t: CFG["meshes_per_tier"] * len(seeds) for t in ctx.p["tiers"]},
                                    frames=frames, warmup=warmup, repeats=repeats, arms=len(ARM_SPECS),
                                    baseline_arms=len(CFG["baseline_arms"]))
        lines += [f"From the completed quick run ({qmesh}, {len(means)} arms, worst arm mean {est['worst_arm_mean_ns'] / 1e6:.3f} ms "
                  f"per frame), scaled by each tier's largest mesh.", "",
                  "| tier | jobs | triangle scale | network rows (upper) | timed seconds (upper) |", "|---|---:|---:|---:|---:|"]
        for t, v in est["per_tier"].items():
            lines.append(f"| {t} | {v['jobs']:.0f} | {v['triangle_scale']:.2f} | {v['network_rows_upper']:.0f} | "
                         f"{v['timed_seconds_upper']:.0f} |")
        hours = est["timed_seconds_upper"] / 3600.0
        lines += ["", f"Total: {est['network_rows_upper']:.0f} network rows, {hours:.2f} h (upper bound)."]
        if hours > 3.0:
            lines += ["", f"!!! LONG RUN: the full run is estimated at {hours:.2f} h (over 3 hours). !!!"]
            print(f"!!! LONG RUN: the full run of idea 158 is estimated at {hours:.2f} h (over 3 hours) !!!", flush=True)
        (ctx.stage_dir / "estimate.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        if hours > 6.0:
            raise Incomplete(f"estimate {hours:.1f} h is over the 6 h limit: fix before the run")
        return {"estimate_seconds_upper": est["timed_seconds_upper"], "estimate_rows_upper": est["network_rows_upper"],
                "quick_mode": False, "over_3_hours": hours > 3.0, "source": "completed quick run"}
    return Stage("estimate", fn, "network rows and seconds of the timed stage, scaled from a completed quick run (full mode)")


def tool_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        if not TOOL.exists():
            raise Incomplete(f"the tool is not built: run {CFG['tool_build']} (it is built by the main session)")
        got = _sha(TOOL)
        if got != CFG["tool_sha256"]:
            raise Incomplete(f"tool sha256 {got} differs from the pin {CFG['tool_sha256']}")
        proc = subprocess.run([str(TOOL), "--self-check"], cwd=str(fc.REPO), capture_output=True, text=True, timeout=600)
        log = proc.stdout + proc.stderr
        (ctx.stage_dir / "self_check.log").write_text(log, encoding="utf-8")
        if proc.returncode != 0 or "self-check -> OK" not in log:
            raise Incomplete(f"tool self-check did not pass (exit {proc.returncode}); see {ctx.stage_dir / 'self_check.log'}")
        return {"tool_sha256": got, "self_check": "OK"}
    return Stage("tool", guarded(fn), "the tool at its pin, then its --self-check (GPU network against the CPU rule, onion and live rules)")


def paths_stage() -> Stage:
    """Winner 125's recorded camera path (gate speed, path gate_path_id) of each mesh: the position of each frame; the view
    points at the rig centre, as winner 125's camera. Reused, not re-generated: the path files are read only."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        frames = int(CFG["camera_path_frames"])
        pid = int(CFG["gate_path_id"])
        cache: Dict[str, np.ndarray] = {}
        for job in ctx.out["jobs"]:
            m = job["mesh"]
            if m not in cache:
                cache[m] = _camera_path(fc.REPO / CFG["winner_125_paths"] / m / "camera_paths.csv", pid, frames)
            pos = cache[m]
            view = _view_toward(job["info"]["rig_centre"], pos)
            folder = _job_dir(ctx, job)
            npz = folder / "path.npz"
            np.savez(npz, pos=pos, view=view)
            out[job["key"]] = {"npz": _rel(ctx, npz), "frames": frames, "path_id": pid,
                               "source": f"{CFG['winner_125_paths']}/{m}/camera_paths.csv"}
        return {"paths": out}
    return Stage("paths", guarded(fn), "winner 125's recorded camera path per mesh (gate speed, path 0), read only")


def reference_stage() -> Stage:
    """The host's every-frame answers on each path (torch on CUDA, untimed). A small sample is also answered on the CPU
    (ONNX Runtime) and compared: reported only, declared in the config as cpu_network_work."""
    def fn(ctx: Context):
        rec = network_device("reference")
        out: Dict[str, Any] = {}
        for job in ctx.out["jobs"]:
            k = job["key"]
            t0 = time.perf_counter()
            host = _open(job)
            z = _load_npz(ctx, ctx.out["paths"][k]["npz"])
            pos, view = z["pos"], z["view"]
            answers = host.answers(pos, view)
            pick = np.unique(np.linspace(0, pos.shape[0] - 1, min(CPU_SAMPLE, pos.shape[0])).round().astype(np.int64))
            cpu_sample = host.cpu_sample_check(pos[pick], view[pick], answers[pick])
            folder = _job_dir(ctx, job)
            (folder / "poses.bin").write_bytes(C.pack_poses158(pos, view))
            (folder / "ref.bin").write_bytes(C.pack_ref158(answers))
            npz = folder / "ref.npz"
            np.savez(npz, answers=answers)
            out[k] = {"poses": _rel(ctx, folder / "poses.bin"), "ref": _rel(ctx, folder / "ref.bin"), "ref_npz": _rel(ctx, npz),
                      "groups": int(answers.shape[1]), "frames": int(pos.shape[0]),
                      "build": _host_note(host, time.perf_counter() - t0), "cpu_sample": cpu_sample}
            print(f"  {k}: {pos.shape[0]} frames, answers {answers.shape[1]} groups on {rec['device']}", flush=True)
        return {"reference": out, "build_device": rec, "cpu_sample_poses": CPU_SAMPLE}
    return Stage("reference", guarded(fn), "the host's every-frame answers on the path (torch on the GPU, untimed; a CPU sample)")


def anchors_stage() -> Stage:
    """Per job: the 6 x 32 anchors and the host's answer at each (GPU, untimed). The pre-measured share of the anchors starts
    filled (the ones the training poses visit most); the store file holds those answers, the others are zero and fill on the
    GPU at run time."""
    def fn(ctx: Context):
        rec = network_device("anchors")
        out: Dict[str, Any] = {}
        for job in ctx.out["jobs"]:
            k = job["key"]
            t0 = time.perf_counter()
            host = _open(job)
            rig, r0 = job["info"]["rig_centre"], float(job["info"]["unit_radius"])
            lat = Q.anchor_lattice(rig, r0, SHELLS)
            answers = host.answers(lat["pos"], lat["view"])
            train = _train_positions(job)
            ids = [Q.locate_anchor(p, rig, r0, SHELLS, dirs=lat["dirs"]) for p in train]
            filled = C.premeasured_filled(ids, answers.shape[0], float(CFG["premeasured_share"]))
            rows = answers * filled[:, None].astype(np.uint8)
            folder = _job_dir(ctx, job)
            (folder / "store.bin").write_bytes(C.pack_store158(filled, rows))
            npz = folder / "anchors.npz"
            np.savez(npz, answers=answers, pos=lat["pos"], view=lat["view"], dirs=lat["dirs"], shells=np.asarray(SHELLS),
                     centre=np.asarray(lat["centre"], np.float64), r0=np.float64(r0), filled=filled,
                     train_poses=np.int64(train.shape[0]))
            out[k] = {"npz": _rel(ctx, npz), "store": _rel(ctx, folder / "store.bin"), "anchors": int(answers.shape[0]),
                      "premeasured": int(filled.sum()), "training_poses": int(train.shape[0]),
                      "build": _host_note(host, time.perf_counter() - t0)}
            print(f"  {k}: {answers.shape[0]} anchors, {int(filled.sum())} pre-measured", flush=True)
        return {"anchors": out, "build_device": rec}
    return Stage("anchors", guarded(fn), "the host's answer at each anchor (GPU, untimed); the pre-measured share from training poses")


def envelopes_stage() -> Stage:
    """Idea 131's envelope rule per anchor, on the GPU: probe rays per azimuth bin, a radius march and an angle march along each,
    a probe is ok when its answer differs from the anchor's answer in at most mismatch_max of the cells; the first-failure
    radii go into the bins' conformal lower bounds. Writes env.bin for the tool (idea 131's X131ENV2 layout)."""
    def fn(ctx: Context):
        rec = network_device("envelopes")
        out: Dict[str, Any] = {}
        alpha, tol, steps = float(ENV["alpha"]), float(ENV["mismatch_max"]), int(ENV["probe_steps"])
        rays_n = int(ENV["rays_per_bin"])
        rays = Q.split_probe_rays(rays_n, int(ENV["probe_seed"]))
        bins = rays["bins"]
        if np.bincount(bins, minlength=Q.BINS).min() < Q.MIN_RAYS_PER_BIN:
            raise fc.StepFailed(f"rays_per_bin {rays_n} gives fewer than {Q.MIN_RAYS_PER_BIN} rays in a bin")
        n_rays = rays["dirs"].shape[0]
        for job in ctx.out["jobs"]:
            k = job["key"]
            host = _open(job)
            z = _load_npz(ctx, ctx.out["anchors"][k]["npz"])
            ans = z["answers"]
            n_anchor = ans.shape[0]
            r0 = float(z["r0"])
            env_r = np.zeros((n_anchor, Q.BINS))
            env_b = np.zeros((n_anchor, Q.BINS))
            env_c = np.zeros((n_anchor, Q.BINS), bool)
            hashes = [Q.fnv1a64(ans[a]) for a in range(n_anchor)]
            per_anchor = 2 * n_rays * steps
            block = max(1, int(ENV["probe_batch_poses"]) // per_anchor)
            for lo in range(0, n_anchor, block):
                group = list(range(lo, min(n_anchor, lo + block)))
                pps = [Q.probe_poses(z["pos"][a], z["view"][a], r0, rays, steps,
                                     float(ENV["probe_max_dist_r0"]), float(ENV["probe_max_angle_deg"])) for a in group]
                pos = np.concatenate([np.concatenate([pp["radius_pos"].reshape(-1, 3), pp["angle_pos"].reshape(-1, 3)])
                                      for pp in pps])
                view = np.concatenate([np.concatenate([pp["radius_view"].reshape(-1, 3), pp["angle_view"].reshape(-1, 3)])
                                       for pp in pps])
                share = host.mismatch_vs(pos, view, ans, np.repeat(np.asarray(group), per_anchor))
                share = share.reshape(len(group), 2, n_rays * steps)
                for j, a in enumerate(group):
                    pp = pps[j]
                    ok_r = (share[j, 0] <= tol).reshape(n_rays, steps)
                    ok_a = (share[j, 1] <= tol).reshape(n_rays, steps)
                    r_samp = Q.ray_first_fail(ok_r, pp["step_dist_r0"])
                    a_samp = Q.ray_first_fail(ok_a, pp["step_angle_deg"])
                    e = Q.envelope_from_ray_samples(bins, r_samp, a_samp, alpha)
                    env_r[a], env_b[a], env_c[a] = e["r"], e["beta"], e["calibrated"]
            env = {"r": env_r, "beta": env_b, "calibrated": env_c}
            folder = _job_dir(ctx, job)
            (folder / "env.bin").write_bytes(Q.pack_envelope(z["centre"], r0, z["shells"], z["dirs"], z["pos"], z["view"],
                                                             env, hashes))
            npz = folder / "envelopes.npz"
            np.savez(npz, r=env_r, beta=env_b, calibrated=env_c, hashes=np.asarray(hashes, np.uint64))
            out[k] = {"npz": _rel(ctx, npz), "env": _rel(ctx, folder / "env.bin"),
                      "calibrated_share": float(env_c.mean())}
            print(f"  {k}: calibrated bins {100.0 * env_c.mean():.1f} %", flush=True)
        return {"envelopes": out, "build_device": rec}
    return Stage("envelopes", guarded(fn), "per anchor: probe rays, first-failure radii, conformal bounds per bin (env.bin)")


def _mesh_bytes(job: Dict[str, Any], tri_group: np.ndarray, groups: int) -> bytes:
    """The tool's mesh: the triangles ordered by group, one contiguous range per group (idea 79's group of each triangle)."""
    verts, tris = read_obj(job["mesh_info"]["obj"])
    if tri_group.size != tris.shape[0]:
        raise fc.StepFailed(f"{job['mesh']}: the group map has {tri_group.size} entries, the mesh {tris.shape[0]} triangles")
    if tri_group.min() < 0 or tri_group.max() >= groups:
        raise fc.StepFailed(f"{job['mesh']}: group ids outside 0..{groups - 1}")
    order, gfirst = C.order_by_group(tri_group, groups)
    return C.pack_mesh158(verts, tris[order], gfirst)


def timing_stage() -> Stage:
    """Per job: the tool's time mode on the GPU. Arms per round in a seeded order, the same path and warm-up for every arm;
    nothing is read back in a timed frame. Then the tool's untimed check: each arm's served answer against the flow's
    every-frame answers (counted, reported), and the store and the decisions per frame."""
    def fn(ctx: Context):
        device = network_device("timing")   # the tool's network runs in its GPU compute shaders; CUDA or BLOCKED
        missing = sorted({j["mesh"] for j in ctx.out["jobs"] if j["mesh"] not in CFG["tri_group_maps"]})
        if missing:
            raise Incomplete("no per-triangle group map for " + ", ".join(missing) + " (configs: tri_group_maps). Idea 79's "
                             "prepare writes groups.csv but not the triangle-to-group map; the map must be exported first "
                             "(plan section 5). The timed stage is not run.")
        out: Dict[str, Any] = {}
        repeats = int(ctx.p["repeats"])
        warmup = int(ctx.p["warmup"])
        for job in ctx.out["jobs"]:
            k = job["key"]
            folder = _job_dir(ctx, job)
            zt = np.load(fc.REPO / job["info"]["tree"])
            removable = np.asarray(zt["removable"], bool)
            groups = int(removable.size)
            layers, sigmoid = OH.read_mlp(fc.REPO / job["onnx"])
            tri_group = np.fromfile(fc.REPO / job["mesh_info"]["tri_group_map"], "<u4").astype(np.int64)
            C.check_group_map(tri_group, groups, [int(r["triangles"]) for r in _read_csv(fc.REPO / job["mesh_info"]["groups_csv"])],
                              int(job["mesh_info"]["triangles"]))
            (folder / "mesh.bin").write_bytes(_mesh_bytes(job, tri_group, groups))
            (folder / "net.bin").write_bytes(C.pack_net158(layers, sigmoid))
            (folder / "tree.bin").write_bytes(C.pack_tree158(zt["left"], zt["right"], zt["group"], removable))
            (folder / "mask.bin").write_bytes(C.pack_mask158(C.constant_mask(
                np.fromfile(fc.REPO / job["mesh_info"]["visible_train"], np.uint8).reshape(-1, groups).astype(bool),
                removable, float(CFG["constant_keep_share"]))))
            tau = float(job["info"]["tau"])
            prefix = folder / "timing"
            cmd = [str(TOOL), "--mesh", str(folder / "mesh.bin"), "--poses", str(ctx.root / ctx.out["reference"][k]["poses"]),
                   "--net", str(folder / "net.bin"), "--tree", str(folder / "tree.bin"), "--decode", f"tree:{tau:.9g}",
                   "--env", str(ctx.root / ctx.out["envelopes"][k]["env"]), "--store", str(ctx.root / ctx.out["anchors"][k]["store"]),
                   "--fallback", str(folder / "mask.bin"), "--ref", str(ctx.root / ctx.out["reference"][k]["ref"]),
                   "--unit-radius", f"{job['info']['unit_radius']:.17g}", "--live-scale", f"{CFG['live_radius_scale']:.17g}",
                   "--cover-rad", f"{job['mesh_info']['covering']:.17g}", "--margin", f"{CFG['live_margin']:.17g}",
                   "--prefetch-ahead", str(int(CFG["prefetch_ahead_frames"])),
                   "--fovy", f"{job['mesh_info']['fovy']:.17g}", "--width", str(int(CFG["width"])), "--height", str(int(CFG["height"])),
                   "--near", f"{CFG['near']:.17g}", "--far", f"{CFG['far']:.17g}", "--warmup", str(warmup),
                   "--repeats", str(repeats), "--order-seed", str(int(CFG["order_seed"])), "--out", str(prefix)]
            for name, spec in ARM_SPECS.items():
                cmd += ["--arm", f"{name}={spec}"]
            t0 = time.perf_counter()
            with open(folder / "tool.log", "w", encoding="utf-8") as log:
                proc = subprocess.run(cmd, cwd=str(fc.REPO), stdout=log, stderr=subprocess.STDOUT)
            if proc.returncode != 0:
                raise fc.StepFailed(f"{k}: the tool exited {proc.returncode}; see {folder / 'tool.log'}")
            out[k] = {"frames": _rel(ctx, prefix.with_name("timing_frames.csv")),
                      "decisions": _rel(ctx, prefix.with_name("timing_decisions.csv")),
                      "summary": _rel(ctx, prefix.with_name("timing_summary.txt")), "seconds": round(time.perf_counter() - t0, 2),
                      "groups": groups}
            print(f"  {k}: timed in {out[k]['seconds']} s", flush=True)
        return {"timing": out, "device": device}
    return Stage("timing", guarded(fn), "the tool per job, all arms, GPU timers and wall clock; then the untimed check")


def score_stage() -> Stage:
    """Per tier: the frame time of each arm per mesh and seed (mean over the timed rounds), the gate statistic against the whole
    mesh and the fixed mask (worst seed per mesh, median over meshes, path bootstrap), the A/A control, p50 / p95 / p99 per arm,
    the hit shares with and without prefetch, and the holes (reported only)."""
    def fn(ctx: Context):
        tiers: Dict[str, Any] = {}
        arms = list(ARM_SPECS)
        for tier in ctx.p["tiers"]:
            jobs = [j for j in ctx.out["jobs"] if j["tier"] == tier]
            meshes = sorted({j["mesh"] for j in jobs})
            seeds = sorted({int(j["seed"]) for j in jobs})
            arr = {a: np.zeros((len(meshes), len(seeds), int(CFG["camera_path_frames"]))) for a in arms}
            walls: Dict[str, List[float]] = {a: [] for a in arms}
            kinds: Dict[str, List[int]] = {a: [] for a in arms}
            hole_rows: Dict[str, List[Dict[str, float]]] = {a: [] for a in COMPUTE_ARMS}
            kept: Dict[str, List[float]] = {a: [] for a in arms}
            for job in jobs:
                t = ctx.out["timing"][job["key"]]
                frames_rows = _read_csv(ctx.root / t["frames"])
                dec_rows = _read_csv(ctx.root / t["decisions"])
                mi, si = meshes.index(job["mesh"]), seeds.index(int(job["seed"]))
                for a in arms:
                    arr[a][mi, si] = C.per_frame_mean(frames_rows, a)
                    walls[a] += [float(r["wall_ns"]) for r in frames_rows if r["arm"] == a]
                for a in COMPUTE_ARMS:
                    sel = [r for r in dec_rows if r["arm"] == a]
                    kinds[a] += [int(r["kind"]) for r in sel]
                    diffs = [int(r["diff_vs_ref"]) for r in sel]
                    hole_rows[a].append(C.hole_report(diffs, int(t["groups"])))
                    kept[a] += [float(r["kept_triangles"]) for r in sel]
            whole, fixed = arr["whole"], arr["fixed"]
            entry: Dict[str, Any] = {"meshes": meshes, "seeds": seeds, "vs_whole": {}, "vs_fixed": {},
                                     "aa": C.tier_ratio(arr["whole_b"], whole, int(CFG["bootstrap_resamples"]),
                                                        int(CFG["bootstrap_seed"])),
                                     "vs_every": {}, "vs_live": {},
                                     "percentiles_ns": {}, "hit_share": {}, "holes": {}, "mean_kept_triangles": {}}
            for a in arms:
                if a not in ("whole",):
                    entry["vs_whole"][a] = C.tier_ratio(arr[a], whole, int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"]))
                if a not in ("fixed",):
                    entry["vs_fixed"][a] = C.tier_ratio(arr[a], fixed, int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"]))
                if a != "every":
                    entry["vs_every"][a] = C.tier_ratio(arr[a], arr["every"], int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"]))
                if a != "live":
                    entry["vs_live"][a] = C.tier_ratio(arr[a], arr["live"], int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"]))
                entry["percentiles_ns"][a] = C.percentiles(walls[a])
                entry["mean_kept_triangles"][a] = float(np.mean(kept[a])) if kept[a] else None
            for a in COMPUTE_ARMS:
                entry["hit_share"][a] = C.hit_share(kinds[a])
                entry["holes"][a] = {key: float(np.nanmean([h[key] for h in hole_rows[a]])) for key in ("frames_with_holes", "cell_share")}
            tiers[tier] = entry
            print(f"  {tier}: {len(jobs)} jobs scored", flush=True)
        (ctx.stage_dir / "tier_scores.json").write_text(json.dumps({"tiers": tiers}, indent=1), encoding="utf-8")
        return {"tier_scores": _rel(ctx, ctx.stage_dir / "tier_scores.json")}
    return Stage("score", guarded(fn), "per tier: the gate statistic vs the whole mesh and the fixed mask, A/A, percentiles, hits, holes")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))["tiers"]
        arm = CFG["gate"]["gate_onion_arm"]
        if arm not in ("onion_pf0", "onion_pf1"):
            raise Incomplete("the gate's onion arm is not picked (configs: gate.gate_onion_arm, onion_pf0 or onion_pf1)")
        pick = {"whole": "vs_whole", "fixed": "vs_fixed", "every": "vs_every", "live": "vs_live"}
        rows = []
        for tier in ctx.p["tiers"]:
            t = scores[tier]
            ratios = {b: (t[pick[b]][arm]["median"], (t[pick[b]][arm]["ci_lo"], t[pick[b]][arm]["ci_upper"])) for b in C.GATE_BASELINES}
            row = C.gate_row(tier, ratios)
            row["unit"] = tier
            rows.append(row)
        result = GATE_SPEC.evaluate(rows, expected=len(ctx.p["tiers"]))
        aa = {tier: C.aa_verdict(scores[tier]["aa"]["median"], (scores[tier]["aa"]["ci_lo"], scores[tier]["aa"]["ci_upper"]),
                                 float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])) for tier in ctx.p["tiers"]}
        declared = bool(CFG["gate"]["declared"])
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "",
                 (f"Quick run: one mesh, one seed; no verdict (the proposed decision would read {result.verdict}). A wiring check only."
                  if ctx.mode == "quick" else
                  f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail})." if declared else
                  f"No decision: the gate is not declared. The gate would read {result.verdict}, "
                  f"{result.passed}/{result.total} tiers. The gate reads onion arm {arm}."), "",
                 "Where a network runs: always on the GPU, in the tool's compute shaders, FP32. The tool reads no network result "
                 "back in a timed frame. The reference stage's CPU sample is reported only.", "",
                 "## Onion arm against the four baselines (worst seed per mesh, median over meshes; CI upper end)", "",
                 "| tier | vs whole | CI upper | vs fixed (strongest) | CI upper | vs every | CI upper | vs live | CI upper | A/A |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
        for tier in ctx.p["tiers"]:
            t = scores[tier]
            cells = []
            for key in ("vs_whole", "vs_fixed", "vs_every", "vs_live"):
                cells += [f"{t[key][arm]['median']:.4f}", f"{t[key][arm]['ci_upper']:.4f}"]
            lines.append(f"| {tier} | " + " | ".join(cells) + f" | {aa[tier]} ({t['aa']['median']:.4f}) |")
        lines += ["", "## Per arm: p50 / p95 / p99 frame time (us), hit share (decisions), holes (reported, never gated)", "",
                  "| tier | arm | p50 | p95 | p99 | hit | anchor empty | miss | frames with holes | cell share |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for tier in ctx.p["tiers"]:
            t = scores[tier]
            for a, p in t["percentiles_ns"].items():
                hs = t["hit_share"].get(a, {})
                ho = t["holes"].get(a, {})
                fmt = lambda v: "-" if v is None else f"{v:.4f}"  # noqa: E731
                lines.append(f"| {tier} | {a} | {p['p50'] / 1e3:.1f} | {p['p95'] / 1e3:.1f} | {p['p99'] / 1e3:.1f} | "
                             f"{fmt(hs.get('hit'))} | {fmt(hs.get('anchor_empty'))} | {fmt(hs.get('miss'))} | "
                             f"{fmt(ho.get('frames_with_holes'))} | {fmt(ho.get('cell_share'))} |")
        lines += ["", "## What this does not say", "",
                  "- A frame is one mesh drawn into a hidden 1024 x 1024 window, flat shading, one path per mesh (the gate path).",
                  "- The paths are winner 125's recorded paths (speed 0.03 rad, path 0): reused, not generated by this idea.",
                  "- With three meshes per tier the path bootstrap has three units: the CI is coarse by construction.",
                  "- The fixed mask keeps far fewer cells than the live and onion arms (plan section 3): a fail against it is "
                  "expected unless the served masks shrink.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        if ctx.mode == "quick":
            raise Incomplete(f"quick run: one mesh, one seed, the report is written ({_rel(ctx, report)}); no verdict from a quick run")
        if not all(v == "OK" for v in aa.values()):
            raise Incomplete(f"the A/A control is not within its limits {aa}: INCOMPLETE (the gate is not read)")
        if not declared:
            raise Incomplete("the gate is PROPOSED, not declared by the owner yet (configs: gate.declared); the report "
                             f"is written: {_rel(ctx, report)}")
        return ctx.decide_gate(result, report=_rel(ctx, report), note=C.GATE)
    return Stage("summary", guarded(fn), "gate_summary.md; the decision by GateSpec once the owner has declared the gate")


STAGES = [
    source_stage(),
    estimate_stage(),
    tool_stage(),
    paths_stage(),
    reference_stage(),
    anchors_stage(),
    envelopes_stage(),
    timing_stage(),
    score_stage(),
    summary_stage(),
]

PARAMS = Params(
    common={"premeasured_share": CFG["premeasured_share"], "prefetch_ahead": CFG["prefetch_ahead_frames"],
            "cache_slots": CFG["cache_slots"]},
    full={"seeds": CFG["seeds"], "warmup": CFG["warmup"], "repeats": CFG["repeats"], "tiers": CFG["tiers"]},
    quick={"seeds": CFG["quick_seeds"], "warmup": CFG["warmup"], "repeats": CFG["quick_repeats"], "tiers": [CFG["quick_tier"]],
           "meshes": CFG["quick_meshes"], "quick_mode": True},
)

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    refuse_cpu_training_env()   # owner rule 2026-11-18: refused before any stage
    PIPE.main()
