"""
Idea 131 - onion anchor gating: the report's onion solution (192 anchors on six concentric shells store the network's answer,
each with a measured 16-bin anisotropic validity envelope) in front of the networks of ideas 56, 100 and 106. A pose inside its
anchor's envelope is served the stored answer with no inference; a miss runs the network and (reported only) prefetches the
anchor next along the camera's motion. Judged on the decision time removed (per frame, C++ tool, one thread, a reused ONNX
session) and on fidelity to the network's every-frame answer.
Plan: .ignore/implementation/plan_onion_anchor_gating.md (sections 1 to 4). The gate is PROPOSED [ambigious] [need revision].

Stages (plan section 3):
    source     the hosts' state files (pinned), each host's rig centre and unit radius, its tau and its tree; the jobs
    tool       this idea's C++ replay tool at its pin, then --self-check
    export     idea 106's torch state dict as ONNX (onion_host_answers.export_tiled_onnx, checked against torch)
    anchors    the host's answer at each anchor of each job (untimed); anchors.npz
    envelopes  per anchor: the probe rays (rays per 16 azimuth bins), the radius and angle marches, the first-failure radii,
               the conformal lower bounds per bin; env_*.bin for the tool, env_iso_*.bin for the one-radius arm
    paths      held-out paths (seed = the host model seed) and calibration paths (seed + cal_seed_offset); poses_*.f64
    reference  the host's every-frame answers and features along the held-out paths (untimed); feats_*.f32, ref_*.npz
    guard      the degenerate-layer guard on the calibration paths, every job collected before any timing
    timing     the tool per job: arms every, every_b (A/A), anchors, anchors_iso, nearest, fixed8; its recompute flags are
               checked against the Python replay and its answer hashes against the reference. First, per network, the tool's
               ONNX Runtime thread count is picked by measurement (thread_candidates, every-frame arm only; logged)
    score      per network (its own seeds): the pooled ratio, its path-bootstrap CI, fidelity, A/A, unearned marks
    summary    the gate (GateSpec, one row per network), gate_summary.md with the failure breakdown (the only decider)

Not yet verified by a run: every stage here is written against the hosts' state keys named in the config notes; the main
session confirms them on the first run.

2026-11-16 (owner request, performance rework): idea 100's network is read from idea 136's run (idea 100's layout; the ONNX
file each seed recorded, e.g. T100k_1 seed 1337 kept train seed 1340); the per-frame lookup uses build-time constants (no log,
division, acos or atan2 per frame); the untimed stages run batched with build_threads ONNX Runtime threads; the tool's thread
count is measured; the summary reports "lookup + miss inference per frame" and the hit / miss shares beside the gate.

2026-11-18 (owner order: network work on the GPU): the untimed stages (anchors, envelopes, reference, guard) run the host
network in torch on CUDA (onion_host_answers.Host.answers / mismatch_vs), with answers equal to the CPU session's; no CUDA
ends the stage as an error unless NOSP_ALLOW_CPU_TRAIN=1. Each of these stages records the device, the GPU name and the
seconds per job. The timed tool and its decisions are unchanged.
"""
from __future__ import annotations

import csv
import functools
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import onion_anchor_core as Q  # noqa: E402  (this idea's gate, geometry, envelopes, paths, rows)
import onion_host_answers as OH  # noqa: E402  (host answers: hosts loaded by path, the 106 ONNX export)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "onion_anchor.json").read_text(encoding="utf-8"))
GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC
TOOL = fc.REPO / CFG["tool"]
ONION, EVERY, EVERY_B = "anchors", "every", "every_b"
ARMS = (EVERY, EVERY_B, ONION, "anchors_iso", "nearest", "fixed8")
BUCKET, FIXED = "nearest", "fixed8"
FIXED_K = 8
FRAME_HEADER = ("network", "mesh", "seed", "path", "frame", "arm", "ns", "match", "check_ns", "infer_ns", "recompute")
BUILD_THREADS = int(CFG["build_threads"])          # untimed stages (anchors, envelopes, reference, guard); recorded
COST_ARMS = (ONION, "anchors_iso", BUCKET, FIXED)  # the arms whose lookup + miss inference line is reported beside the gate


def _rel(ctx: Context, path: Any) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _key(job: Dict[str, Any]) -> str:
    return f"{job['net']}|{job['mesh']}|{job['seed']}"


def _net_cfg(net: str, mode: str) -> Dict[str, Any]:
    """A network's settings for the mode: the quick block overrides the full one (its states, meshes and seeds)."""
    base = {k: v for k, v in CFG["networks"][net].items() if k != "quick"}
    if mode == "quick":
        base.update(CFG["networks"][net]["quick"])
    return base


def _pinned(ctx: Context) -> Dict[str, str]:
    pins: Dict[str, str] = {}
    for net in CFG["networks"]:
        nc = _net_cfg(net, ctx.mode)
        pins[nc["state"]] = nc["state_sha256"]
        if "norm_stats" in nc:
            pins[nc["norm_stats"]] = nc["norm_stats_sha256"]
    return pins


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE) and must match the file as it stands."""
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
        except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
            raise fc.StepFailed(f"{type(exc).__name__}: {exc}") from exc
    return inner


def _open(ctx: Context, job: Dict[str, Any]) -> OH.Host:
    """The host of one job. 56 and 100 use their own ONNX files (REPO-relative); 106 uses the export of this stage."""
    if job["net"] == "tiled_106":
        onnx = ctx.root / ctx.out["exports"][job["key"]]
    else:
        onnx = fc.REPO / job["onnx"]
    return OH.open_host(job["net"], job["mesh"], int(job["seed"]), onnx, job["info"], threads=BUILD_THREADS)


def _host_note(host: OH.Host, seconds: float) -> Dict[str, Any]:
    """One job's build-time record: seconds, and what the device path did (poses, rows redone on the CPU, time per part)."""
    st = host.stats
    return {"seconds": round(float(seconds), 3), "poses": int(st.get("poses", 0)),
            "feature_rows": int(st.get("feature_rows", 0)), "cpu_recheck_rows": int(st.get("recheck_rows", 0)),
            "featurise_s": round(float(st.get("featurise_s", 0.0)), 3), "network_s": round(float(st.get("network_s", 0.0)), 3),
            "decode_s": round(float(st.get("decode_s", 0.0)), 3), "cpu_recheck_s": round(float(st.get("recheck_s", 0.0)), 3)}


def _job_dir(ctx: Context, job: Dict[str, Any]) -> Path:
    folder = ctx.stage_dir / job["net"] / job["mesh"] / f"s{job['seed']}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _load_npz(ctx: Context, rel: str) -> Dict[str, np.ndarray]:
    with np.load(ctx.root / rel) as z:
        return {k: np.asarray(z[k]) for k in z.files}


# -- stages -----------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """The hosts' states and files of the mode (pinned, read, not re-run), and the jobs: one per (network, mesh, seed)."""
    def fn(ctx: Context):
        _pin_check(_pinned(ctx))
        image = json.loads((fc.REPO / CFG["image_config"]).read_text(encoding="utf-8"))["image"]
        jobs: List[Dict[str, Any]] = []
        networks: Dict[str, Dict[str, Any]] = {}
        for net in CFG["networks"]:
            nc = _net_cfg(net, ctx.mode)
            st = json.loads((fc.REPO / nc["state"]).read_text(encoding="utf-8"))["stages"]
            networks[net] = {"meshes": list(nc["meshes"]), "seeds": [int(s) for s in nc["seeds"]],
                             "shells": [float(x) for x in nc["shells"]]}
            for mesh in nc["meshes"]:
                for seed in nc["seeds"]:
                    seed = int(seed)
                    job: Dict[str, Any] = {"net": net, "mesh": mesh, "seed": seed, "decode": nc["decode"],
                                           "rows": int(nc["rows"]), "in_dim": int(nc["in_dim"]),
                                           "out_dim": int(nc.get("out_dim", 0)), "shells": networks[net]["shells"],
                                           "onnx": ""}
                    job["key"] = _key(job)
                    if net == "classifier_56":
                        stats = json.loads((fc.REPO / nc["norm_stats"]).read_text(encoding="utf-8"))
                        job["rig"], job["r0"] = [float(v) for v in stats["center"]], float(stats["radius"])
                        job["onnx"] = nc["onnx_pattern"].format(seed=seed)
                        job["info"] = {"norm_stats": nc["norm_stats"], "in_dim": 10}
                    elif net == "occlusion_100":
                        # Idea 136's run (idea 100's layout): the ONNX file and tau each seed recorded; train_seed is the
                        # seed the kept network was trained with (a retry may differ from the gate seed, e.g. 1337 -> 1340).
                        geo = st["source"]["outputs"]["meshes"][mesh]
                        job["rig"], job["r0"] = [float(v) for v in geo["rig_centre"]], float(geo["unit_radius"])
                        trained = st["train"]["outputs"]["trained"][mesh][str(seed)]
                        job["onnx"] = (f"{nc['run_root']}/{trained['onnx']}" if trained.get("onnx")
                                       else nc["onnx_pattern"].format(mesh=mesh, seed=seed))
                        job["train_seed"] = int(trained.get("train_seed", seed))
                        tau = float(trained["tau"])
                        tree_rel = nc["tree_pattern"].format(mesh=mesh)
                        # The keep_prob width is the tree's node count (the walk reads one value per node), not its groups.
                        job["out_dim"] = int(np.load(fc.REPO / tree_rel)["left"].shape[0])
                        job["info"] = {"rig_centre": job["rig"], "unit_radius": job["r0"], "tree": tree_rel, "tau": tau}
                    elif net == "tiled_106":
                        geo = st["source"]["outputs"]["meshes"][mesh]
                        job["rig"] = [float(v) for v in geo["rig_centre"]]
                        job["r0"] = float(st["scene"]["outputs"]["scene"][mesh]["region_radius"])
                        tau = float(st["calibrate"]["outputs"]["calibration"][mesh]["taus"][f"net_seed{seed}"])
                        job["pt"] = f"{nc['model_root']}/{st['train']['outputs']['models'][mesh][str(seed)]}"
                        job["hidden"] = [int(h) for h in nc["hidden"]]
                        job["info"] = {"rig_centre": job["rig"], "region_radius": job["r0"], "width": int(image["width"]),
                                       "height": int(image["height"]), "tile": int(image["tile"]), "tau": tau}
                    else:
                        raise ValueError(f"unknown network {net}")
                    jobs.append(job)
            print(f"  {net}: {len(nc['meshes'])} meshes x {len(nc['seeds'])} seeds")
        return {"jobs": jobs, "networks": networks, "expected_units": Q.UNITS_EXPECTED}
    return Stage("source", guarded(fn), "the hosts' state files (pinned), each job's rig centre, R0 (unit radius), tau and tree")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/131_onion_anchor_gating/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/onion_anchor.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "this idea's C++ replay tool at its pin, then its --self-check")


def export_stage() -> Stage:
    """Idea 106 has no ONNX on the host: its torch state dict is exported here, with the sigmoid inside and a torch check."""
    def fn(ctx: Context):
        exports: Dict[str, str] = {}
        checks: Dict[str, float] = {}
        for job in ctx.out["jobs"]:
            if job["net"] != "tiled_106":
                continue
            folder = _job_dir(ctx, job)
            onnx = folder / "net.onnx"
            res = OH.export_tiled_onnx(fc.REPO / job["pt"], onnx, tuple(job["hidden"]))
            exports[job["key"]] = _rel(ctx, onnx)
            checks[job["key"]] = res["max_abs_diff"]
        return {"exports": exports, "export_max_abs_diff": checks}
    return Stage("export", guarded(fn), "idea 106's torch state dict as ONNX, sigmoid inside, checked against torch (< 1e-5)")


def anchors_stage() -> Stage:
    """Per job: the 6 x 32 anchors (or the trained shells of 106) and the host's answer at each (untimed)."""
    def fn(ctx: Context):
        out: Dict[str, str] = {}
        device = OH.pick_device()                      # no CUDA: an error here, never a silent CPU run
        notes: Dict[str, Any] = {}
        for job in ctx.out["jobs"]:
            t0 = time.perf_counter()
            host = _open(ctx, job)
            lat = Q.anchor_lattice(job["rig"], job["r0"], job["shells"])
            answers = host.answers(lat["pos"], lat["view"])
            notes[job["key"]] = _host_note(host, time.perf_counter() - t0)
            path = _job_dir(ctx, job) / "anchors.npz"
            np.savez(path, answers=answers, pos=lat["pos"], view=lat["view"], dirs=lat["dirs"], shells=lat["shells"],
                     centre=lat["centre"], r0=np.float64(job["r0"]))
            out[job["key"]] = _rel(ctx, path)
            print(f"  {job['key']}: {answers.shape[0]} anchors, answers {answers.shape[1]} bytes")
        return {"anchors": out, "build_threads": BUILD_THREADS, "build_device": device, "anchors_build": notes}
    return Stage("anchors", guarded(fn), "the host's answer at each anchor (untimed)")


def envelopes_stage() -> Stage:
    """Per anchor: probe rays per azimuth bin, a radius march and an angle march along each ray. A probe is ok when its answer
    differs from the anchor's stored answer in at most mismatch_max of the cells. The first-failure radius of each ray goes
    into the bin's conformal lower bound (alpha, the engine's rule). The bins, the one-radius variant and the tool's files."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        alpha = float(CFG["alpha"])
        tol = float(CFG["mismatch_max"])
        steps = int(CFG["probe_steps"])
        rays_n = int(CFG["rays_per_bin"])
        rays = Q.split_probe_rays(rays_n, int(CFG["probe_seed"]))
        bins = rays["bins"]
        if np.bincount(bins, minlength=Q.BINS).min() < Q.MIN_RAYS_PER_BIN:
            raise fc.StepFailed(f"rays_per_bin {rays_n} gives fewer than {Q.MIN_RAYS_PER_BIN} rays in a bin")
        device = OH.pick_device()                      # no CUDA: an error here, never a silent CPU run
        for job in ctx.out["jobs"]:
            t0 = time.perf_counter()
            host = _open(ctx, job)
            z = _load_npz(ctx, ctx.out["anchors"][job["key"]])
            ans = z["answers"]
            n_anchor = ans.shape[0]
            env_r = np.zeros((n_anchor, Q.BINS))
            env_b = np.zeros((n_anchor, Q.BINS))
            env_c = np.zeros((n_anchor, Q.BINS), bool)
            hashes = [Q.fnv1a64(ans[a]) for a in range(n_anchor)]
            n_rays = rays["dirs"].shape[0]
            per_anchor = 2 * n_rays * steps                     # radius march + view march poses of one anchor
            block = max(1, int(CFG["probe_batch_poses"]) // per_anchor)
            for lo in range(0, n_anchor, block):
                # One host call over a block of anchors (both marches of every anchor in it): batched, not per anchor.
                group = list(range(lo, min(n_anchor, lo + block)))
                pps = [Q.probe_poses(z["pos"][a], z["view"][a], float(job["r0"]), rays, steps,
                                     float(CFG["probe_max_dist_r0"]), float(CFG["probe_max_angle_deg"])) for a in group]
                pos = np.concatenate([np.concatenate([pp["radius_pos"].reshape(-1, 3), pp["angle_pos"].reshape(-1, 3)])
                                      for pp in pps])
                view = np.concatenate([np.concatenate([pp["radius_view"].reshape(-1, 3), pp["angle_view"].reshape(-1, 3)])
                                       for pp in pps])
                # The share of cells that differ from the anchor's stored answer, counted on the device (the same value
                # as Q.mismatch_share of the answers; the answers, up to 32768 bytes per pose, never leave the device).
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
            iso = Q.isotropic_envelope(env)
            folder = _job_dir(ctx, job)
            (folder / "env.bin").write_bytes(Q.pack_envelope(z["centre"], float(job["r0"]), z["shells"], z["dirs"],
                                                             z["pos"], z["view"], env, hashes))
            (folder / "env_iso.bin").write_bytes(Q.pack_envelope(z["centre"], float(job["r0"]), z["shells"], z["dirs"],
                                                                 z["pos"], z["view"], iso, hashes))
            npz = folder / "envelopes.npz"
            np.savez(npz, r=env_r, beta=env_b, calibrated=env_c, r_iso=iso["r"], beta_iso=iso["beta"],
                     cal_iso=iso["calibrated"], hashes=np.asarray(hashes, np.uint64), pos=z["pos"], view=z["view"],
                     centre=z["centre"], r0=np.float64(job["r0"]), shells=z["shells"], dirs=z["dirs"], answers=ans)
            out[job["key"]] = {"npz": _rel(ctx, npz), "env": _rel(ctx, folder / "env.bin"),
                               "env_iso": _rel(ctx, folder / "env_iso.bin"),
                               "calibrated_share": float(env_c.mean()),
                               "radius_median_by_shell": [float(np.median(env_r[s * Q.DIRECTIONS:(s + 1) * Q.DIRECTIONS]))
                                                          for s in range(len(job["shells"]))],
                               "build": _host_note(host, time.perf_counter() - t0)}
            print(f"  {job['key']}: calibrated bins {100.0 * env_c.mean():.1f} %, {out[job['key']]['build']['seconds']:.1f} s "
                  f"on {device['device']}", flush=True)
        return {"envelopes": out, "build_threads": BUILD_THREADS, "probe_batch_poses": int(CFG["probe_batch_poses"]),
                "build_device": device}
    return Stage("envelopes", guarded(fn), "per anchor: probe rays, first-failure radii, conformal bounds per bin (env_*.bin)")


def paths_stage() -> Stage:
    """Per job: the held-out paths (seed = the host model seed) and the calibration paths (seed + cal_seed_offset), at the
    host's trained shell (r0 times path_shell_factor)."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        held_n = int(ctx.p["paths"])
        cal_n = int(ctx.p["cal_paths"])
        frames = int(ctx.p["frames"])
        for job in ctx.out["jobs"]:
            rad = float(job["r0"]) * float(CFG["path_shell_factor"])
            held = Q.split_camera_paths(job["rig"], rad, int(job["seed"]), held_n, frames, float(CFG["orbit_step_rad"]),
                                        float(CFG["rotation_step_rad"]), float(CFG["pitch_max_deg"]))
            cal = Q.split_camera_paths(job["rig"], rad, int(job["seed"]) + int(CFG["cal_seed_offset"]), cal_n, frames,
                                       float(CFG["orbit_step_rad"]), float(CFG["rotation_step_rad"]),
                                       float(CFG["pitch_max_deg"]))
            folder = _job_dir(ctx, job)
            npz = folder / "paths.npz"
            np.savez(npz, held_pos=held["pos"], held_view=held["view"], cal_pos=cal["pos"], cal_view=cal["view"])
            out[job["key"]] = {"npz": _rel(ctx, npz), "frames": frames, "held_paths": held_n, "cal_paths": cal_n}
        return {"paths": out}
    return Stage("paths", guarded(fn), "held-out and calibration free-view paths per job (seeds from the host model seed)")


def reference_stage() -> Stage:
    """Per job: the held-out poses (poses_held.f64: 6 doubles per frame) and the host's features (feats_held.f32) and every-frame
    answers (ref_held.npz, with the FNV-1a hash of each answer) along the held-out paths."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        device = OH.pick_device()                      # no CUDA: an error here, never a silent CPU run
        for job in ctx.out["jobs"]:
            t0 = time.perf_counter()
            host = _open(ctx, job)
            z = _load_npz(ctx, ctx.out["paths"][job["key"]]["npz"])
            pos = z["held_pos"].reshape(-1, 3)
            view = z["held_view"].reshape(-1, 3)
            feats = host.featurise(pos, view).astype(np.float32)          # (frames, rows, in_dim)
            answers = host.answers(pos, view)                             # on the device, equal to the CPU session's
            hashes = np.asarray([Q.fnv1a64(a) for a in answers], np.uint64)
            folder = _job_dir(ctx, job)
            poses = np.concatenate([pos, view], axis=1).astype("<f8")
            poses.tofile(folder / "poses_held.f64")
            feats.astype("<f4").tofile(folder / "feats_held.f32")
            np.savez(folder / "ref_held.npz", answers=answers, hashes=hashes)
            out[job["key"]] = {"poses": _rel(ctx, folder / "poses_held.f64"), "feats": _rel(ctx, folder / "feats_held.f32"),
                               "ref": _rel(ctx, folder / "ref_held.npz"), "frames": int(pos.shape[0]),
                               "build": _host_note(host, time.perf_counter() - t0)}
        return {"reference": out, "build_threads": BUILD_THREADS, "build_device": device}
    return Stage("reference", guarded(fn), "the host's features and every-frame answers along the held-out paths (untimed)")


def guard_stage() -> Stage:
    """The degenerate-layer guard on the calibration paths, every job first. The host answer constant on them is 'unearned'
    (serving everything is correct); otherwise a hit rate outside [hit_min, hit_max] is INCOMPLETE."""
    def fn(ctx: Context):
        report: Dict[str, Any] = {}
        device = OH.pick_device()                      # no CUDA: an error here, never a silent CPU run
        for job in ctx.out["jobs"]:
            t0 = time.perf_counter()
            host = _open(ctx, job)
            z = _load_npz(ctx, ctx.out["paths"][job["key"]]["npz"])
            pos = z["cal_pos"].reshape(-1, 3)
            view = z["cal_view"].reshape(-1, 3)
            ref = host.answers(pos, view)
            build = _host_note(host, time.perf_counter() - t0)
            constant = bool(np.all(ref == ref[0]))
            env_z = _load_npz(ctx, ctx.out["envelopes"][job["key"]]["npz"])
            env = {"centre": env_z["centre"], "r0": float(env_z["r0"]), "shells": env_z["shells"], "dirs": env_z["dirs"],
                   "apos": env_z["pos"], "aview": env_z["view"], "r": env_z["r"], "beta": env_z["beta"],
                   "calibrated": env_z["calibrated"]}
            _, hit = Q.replay_decisions(env, np.concatenate([pos, view], axis=1))
            rate = float(hit.mean())
            status, text = Q.guard_verdict(rate, constant)
            report[job["key"]] = {"status": status, "text": text, "hit_rate": rate, "reference_constant": constant,
                                  "build": build}
        blocked = {k: v["text"] for k, v in report.items() if v["status"] == "incomplete"}
        path = ctx.stage_dir / "guard_report.json"
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        if blocked:
            raise Incomplete("guard: " + "; ".join(f"{k}: {v}" for k, v in blocked.items()))
        return {"guard": report, "guard_report": _rel(ctx, path), "build_device": device}
    return Stage("guard", guarded(fn), "degenerate-layer guard on the calibration paths, every job before any timing")


def _phase_infer_sum(path: Path, arm: str) -> float:
    """The arm's summed per-frame inference time from the tool's phases.csv (the thread pick reads it)."""
    with path.open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(ln for ln in fh if not ln.startswith("#")):
            if r["arm"] == arm:
                return float(r["infer_ns_sum"])
    raise fc.StepFailed(f"{path.name} has no row for arm {arm}")


def _write_tree_file(ctx: Context, job: Dict[str, Any]) -> Path:
    """Idea 100's tree (left, right, group, removable) packed for the tool."""
    z = np.load(fc.REPO / job["info"]["tree"])
    path = _job_dir(ctx, job) / "tree.bin"
    path.write_bytes(Q.pack_tree(z["left"], z["right"], z["group"], z["removable"]))
    return path


def timing_stage() -> Stage:
    """Per job: the tool's replay, then the checks: the recompute flags of the anchors, anchors_iso and nearest arms against
    the Python replay, the out_hash of every served answer against the reference, and the fidelity match per frame."""
    def fn(ctx: Context):
        if "guard" not in ctx.out:
            raise Incomplete("the guard stage has not run")
        rows_out: List[Dict[str, Any]] = []
        phases: Dict[str, str] = {}
        threads_by_net: Dict[str, int] = {}
        thread_log: Dict[str, Dict[str, float]] = {}
        repeats = int(ctx.p["repeats"])
        inner = int(CFG["inner"]) if ctx.mode == "full" else int(CFG["quick_inner"])
        frames = int(ctx.p["frames"])
        for job in ctx.out["jobs"]:
            k = job["key"]
            folder = _job_dir(ctx, job)
            ref_z = _load_npz(ctx, ctx.out["reference"][k]["ref"])
            ref = ref_z["answers"]
            ref_hash = ref_z["hashes"].astype(np.uint64)
            env_z = _load_npz(ctx, ctx.out["envelopes"][k]["npz"])
            anc = _load_npz(ctx, ctx.out["anchors"][k])
            env = {"centre": env_z["centre"], "r0": float(env_z["r0"]), "shells": env_z["shells"], "dirs": env_z["dirs"],
                   "apos": env_z["pos"], "aview": env_z["view"], "r": env_z["r"], "beta": env_z["beta"],
                   "calibrated": env_z["calibrated"]}
            env_iso = dict(env, r=env_z["r_iso"], beta=env_z["beta_iso"], calibrated=env_z["cal_iso"])
            poses = np.fromfile(ctx.root / ctx.out["reference"][k]["poses"], "<f8").reshape(-1, 6)
            n = poses.shape[0]
            anchor_hit, hit_flags = Q.replay_decisions(env, poses)          # (anchor, hit) of the envelope arm
            iso_anchor, iso_hit = Q.replay_decisions(env_iso, poses)
            tree_args: List[str] = []
            if job["net"] == "occlusion_100":
                tree_args = ["--tree", str(_write_tree_file(ctx, job))]
            tau = job["info"].get("tau")
            if job["decode"] == "argmax":
                decode = "argmax"
            elif job["decode"] == "threshold":
                decode = f"threshold:{float(np.float32(tau)):.9g}"
            else:
                decode = f"tree:{float(np.float32(tau)):.9g}"
            onnx = (ctx.root / ctx.out["exports"][k]) if job["net"] == "tiled_106" else (fc.REPO / job["onnx"])
            log = folder / "tool.log"
            prefix = folder / "timing"
            base_cmd = [TOOL, "--onnx", onnx, "--features", ctx.root / ctx.out["reference"][k]["feats"],
                        "--poses", ctx.root / ctx.out["reference"][k]["poses"], "--rows", str(job["rows"]),
                        "--in-dim", str(job["in_dim"]), "--out-dim", str(job["out_dim"] or ref.shape[1] // job["rows"]),
                        "--path-frames", str(frames), "--order-seed", str(CFG["order_seed"]), "--decode", decode] + tree_args
            if job["net"] not in threads_by_net:
                # The tool's ONNX Runtime thread count, picked by measurement on the network's first job (every-frame arm
                # only, a short run); the same count then serves every arm of every job of the network (A/A included).
                measured: Dict[int, float] = {}
                for th in CFG["thread_candidates"]:
                    pick_prefix = folder / f"threads{int(th)}"
                    fc.run(base_cmd + ["--threads", str(int(th)), "--warmup", str(int(CFG["warmup"])),
                                       "--repeats", str(int(CFG["thread_pick_repeats"])), "--inner", "1",
                                       "--out", str(pick_prefix), "--arm", f"{EVERY}=every"],
                           log=folder / f"threads{int(th)}.log")
                    measured[int(th)] = _phase_infer_sum(Path(f"{pick_prefix}_phases.csv"), EVERY)
                threads_by_net[job["net"]] = Q.pick_threads(measured)
                thread_log[job["net"]] = {str(t): v for t, v in measured.items()}
                print(f"  {job['net']}: tool threads {threads_by_net[job['net']]} (every-frame inference ns: {measured})")
            specs = {EVERY: "every", EVERY_B: "every", ONION: f"anchors:{ctx.root / ctx.out['envelopes'][k]['env']}",
                     "anchors_iso": f"anchors:{ctx.root / ctx.out['envelopes'][k]['env_iso']}",
                     BUCKET: f"nearest:{ctx.root / ctx.out['envelopes'][k]['env']}", FIXED: f"fixed:{FIXED_K}"}
            cmd = base_cmd + ["--threads", str(threads_by_net[job["net"]]),
                              "--warmup", str(int(ctx.p.get("warmup", CFG["warmup"]))), "--repeats", str(repeats),
                              "--inner", str(inner), "--out", str(prefix)]
            for name, spec in specs.items():
                cmd += ["--arm", f"{name}={spec}"]
            fc.run(cmd, log=log)
            frames_csv = Path(f"{prefix}_frames.csv")
            if not frames_csv.is_file():
                raise fc.StepFailed(f"{k}: the tool wrote no frames.csv")
            phases[k] = _rel(ctx, f"{prefix}_phases.csv")
            tool_rows = []
            with frames_csv.open(newline="", encoding="utf-8") as fh:
                lines = [ln for ln in fh if not ln.startswith("#")]
            for r in csv.DictReader(lines):
                tool_rows.append(r)
            if len(tool_rows) != n * len(specs):
                raise fc.StepFailed(f"{k}: the tool wrote {len(tool_rows)} rows, expected {n * len(specs)}")
            by_arm: Dict[str, List[Dict[str, Any]]] = {name: [] for name in specs}
            for r in tool_rows:
                by_arm[r["arm"]].append(r)
            # Replay checks per arm.
            flags = {EVERY: None, EVERY_B: None,
                     ONION: (~hit_flags).astype(int), "anchors_iso": (~iso_hit).astype(int),
                     BUCKET: (anchor_hit < 0).astype(int)}
            for name, want in flags.items():
                if want is None:
                    continue
                got = np.asarray([int(r["recompute"]) for r in sorted(by_arm[name], key=lambda r: (int(r["path"]), int(r["frame"])))])
                if not np.array_equal(got, want):
                    raise fc.StepFailed(f"{k}: arm {name} recompute flags differ from the Python replay on "
                                        f"{int(np.sum(got != want))} frames")
            # Every-frame arms: the served answer is the reference answer.
            for name in (EVERY, EVERY_B):
                for i, r in enumerate(sorted(by_arm[name], key=lambda r: (int(r["path"]), int(r["frame"])))):
                    if int(r["out_hash"], 16) != int(ref_hash[i]):
                        raise fc.StepFailed(f"{k}: arm {name} frame {i} hash differs from the reference")
            # Fixed-interval arm: recompute on frames with global index % K == 0; others serve the last recompute.
            fixed_rows = sorted(by_arm[FIXED], key=lambda r: (int(r["path"]), int(r["frame"])))
            last = -1
            fixed_served = np.zeros(n, np.int64)
            for i, r in enumerate(fixed_rows):
                if i % FIXED_K == 0:
                    last = i
                fixed_served[i] = last
                if int(r["recompute"]) != int(i % FIXED_K == 0):
                    raise fc.StepFailed(f"{k}: fixed arm recompute flags differ from the schedule at frame {i}")
            # Onion, iso and nearest: a hit serves the anchor's stored answer (its hash checked).
            hash_env = env_z["hashes"].astype(np.uint64)
            for name, anchors_of in ((ONION, anchor_hit), ("anchors_iso", iso_anchor), (BUCKET, anchor_hit)):
                for i, r in enumerate(sorted(by_arm[name], key=lambda r: (int(r["path"]), int(r["frame"])))):
                    if int(r["recompute"]) == 0:
                        if int(r["out_hash"], 16) != int(hash_env[anchors_of[i]]):
                            raise fc.StepFailed(f"{k}: arm {name} frame {i} served a hash that is not its anchor's")
                    elif int(r["out_hash"], 16) != int(ref_hash[i]):
                        raise fc.StepFailed(f"{k}: arm {name} frame {i} recomputed answer differs from the reference")
            # Fidelity (match per frame) and the per-frame time.
            tol = float(CFG["mismatch_max"])
            for name in specs:
                srt = sorted(by_arm[name], key=lambda r: (int(r["path"]), int(r["frame"])))
                for i, r in enumerate(srt):
                    ns = float(r["check_ns"]) + float(r["infer_ns"])
                    if name in (EVERY, EVERY_B):
                        match = 1
                    elif name == FIXED:
                        served = ref[fixed_served[i]]
                        match = int(Q.mismatch_share(served[None, :], ref[i][None, :])[0] <= tol)
                    else:
                        anchors_of = {ONION: anchor_hit, "anchors_iso": iso_anchor, BUCKET: anchor_hit}[name]
                        if int(r["recompute"]) == 1:
                            match = 1
                        else:
                            served = anc["answers"][anchors_of[i]]
                            match = int(Q.mismatch_share(served[None, :], ref[i][None, :])[0] <= tol)
                    rows_out.append({"network": job["net"], "mesh": job["mesh"], "seed": job["seed"],
                                     "path": int(r["path"]), "frame": int(r["frame"]), "arm": name, "ns": ns, "match": match,
                                     "check_ns": float(r["check_ns"]), "infer_ns": float(r["infer_ns"]),
                                     "recompute": int(r["recompute"])})
            print(f"  {k}: {n} frames, {len(specs)} arms, checks OK")
        frames_path = ctx.stage_dir / "frames.csv"
        with frames_path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(FRAME_HEADER)
            for r in rows_out:
                w.writerow([r["network"], r["mesh"], r["seed"], r["path"], r["frame"], r["arm"], f"{r['ns']:.17g}", r["match"],
                            f"{r['check_ns']:.17g}", f"{r['infer_ns']:.17g}", r["recompute"]])
        pick = ctx.stage_dir / "thread_pick.json"
        pick.write_text(json.dumps({"picked": threads_by_net, "every_infer_ns_sum": thread_log}, indent=2), encoding="utf-8")
        return {"frames": _rel(ctx, frames_path), "phases": phases, "tool_threads": threads_by_net,
                "thread_pick": _rel(ctx, pick)}
    return Stage("timing", guarded(fn), "the tool per job (every, every_b, anchors, anchors_iso, nearest, fixed8) with the checks")


def _read_frames(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in FRAME_HEADER if c not in (reader.fieldnames or [])]
        if missing:
            raise fc.StepFailed(f"{path.name} lacks the columns {missing}")
        for r in reader:
            rows.append({"network": r["network"], "mesh": r["mesh"], "seed": int(r["seed"]), "path": int(r["path"]),
                         "arm": r["arm"], "ns": float(r["ns"]), "match": int(r["match"]), "check_ns": float(r["check_ns"]),
                         "infer_ns": float(r["infer_ns"]), "recompute": int(r["recompute"])})
    return rows


def score_stage() -> Stage:
    """Per network, over its own meshes and seeds: the pooled ratio of the anchors arm over every-frame with its path-bootstrap
    CI, the fidelity share, the A/A control, and the unearned marks (the nearest arm, or the fixed-interval arm, at least as fast
    at equal fidelity)."""
    def fn(ctx: Context):
        rows = _read_frames(ctx.root / ctx.out["frames"])
        paths = list(range(int(ctx.p["paths"])))
        boot_n, boot_seed = int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"])
        units: List[Dict[str, Any]] = []
        aa: Dict[str, Any] = {}
        unearned: Dict[str, str] = {}
        breakdown: Dict[str, Any] = {}
        for net, spec in ctx.out["networks"].items():
            meshes, seeds = spec["meshes"], spec["seeds"]
            net_rows = [r for r in rows if r["network"] == net]
            if not net_rows:
                raise Incomplete(f"network {net}: no frames measured")
            row = Q.network_gate(net_rows, net, meshes, seeds, paths, boot_n, boot_seed, onion=ONION, every=EVERY)
            units.append(row)
            aa[net] = Q.aa_control(net_rows, meshes, seeds, paths, boot_n, boot_seed, every=EVERY, every_b=EVERY_B)
            reasons = []
            for arm, label in ((BUCKET, "bucket (nearest-anchor) arm"), (FIXED, "fixed-interval arm")):
                cheap = Q.network_gate(net_rows, net, meshes, seeds, paths, boot_n, boot_seed, onion=arm, every=EVERY)
                why = Q.unearned_reason(row["median_ratio_vs_every"], cheap["median_ratio_vs_every"], cheap["fidelity_share"], label)
                if why:
                    reasons.append(why)
            if reasons:
                unearned[net] = "; ".join(reasons)
            onion_rows = [r for r in net_rows if r["arm"] == ONION]
            breakdown[net] = {"fidelity_share": row["fidelity_share"],
                              "mean_match": float(np.mean([r["match"] for r in onion_rows])) if onion_rows else None,
                              "cost": {arm: Q.cost_breakdown(net_rows, arm, every=EVERY) for arm in COST_ARMS}}
        scores = {"units": units, "aa": aa, "unearned": unearned, "breakdown": breakdown}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(scores, indent=2), encoding="utf-8")
        return {"scores": _rel(ctx, path), "units": units, "aa": aa, "unearned": unearned, "breakdown": breakdown}
    return Stage("score", guarded(fn), "per network: the pooled ratio, its path-bootstrap CI, fidelity, A/A and unearned marks")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        if "units" not in ctx.out:
            raise Incomplete("the score stage has not run")
        units, aa, unearned = ctx.out["units"], ctx.out["aa"], ctx.out["unearned"]
        guard = ctx.out.get("guard", {})
        for net, control in aa.items():
            if not control["ok"]:
                raise Incomplete(f"{net}: the A/A control failed (ratio {control['ratio']:.5f}, half-width "
                                 f"{100.0 * control['half_width']:.3f} %); the gate is INCOMPLETE")
        for u in units:
            if not all(np.isfinite(v) for v in (u["median_ratio_vs_every"], u["ci_upper_vs_every"], u["fidelity_share"])):
                raise fc.StepFailed(f"{u['unit']}: a statistic is not finite; no verdict is read from it")
        result = GATE_SPEC.evaluate(Q.gate_rows_to_decision_input(units), expected=int(ctx.p["expected_units"]))
        constant_nets = {k.split("|")[0]: v["text"] for k, v in guard.items() if v.get("status") == "unearned"}
        notes = [DECLARED]
        if constant_nets:
            notes.append("CONSTANT HOST ANSWER (unearned, verdict kept): " + "; ".join(f"{k}: {v}" for k, v in constant_nets.items()))
        if unearned:
            notes.append("UNEARNED (verdict kept): " + "; ".join(f"{k}: {v}" for k, v in unearned.items()))
        note = "; ".join(notes)

        def f(v: Any) -> str:
            return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"

        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} networks pass ({result.detail}).", ""]
        lines += ["## Gate, per network", "", "| network | onion / every | CI upper | fidelity share | A/A ratio | gate |",
                  "|---|---:|---:|---:|---:|---|"]
        for u in units:
            word = "pass" if GATE_SPEC.unit_passes(Q.gate_rows_to_decision_input([u])[0]) else "fail"
            if word == "pass" and (u["unit"] in unearned or u["unit"] in constant_nets):
                word = "pass (unearned)"
            lines.append(f"| {u['unit']} | {f(u['median_ratio_vs_every'])} | {f(u['ci_upper_vs_every'])} | "
                         f"{f(u['fidelity_share'])} | {f(aa[u['unit']]['ratio'])} | {word} |")
        lines += ["", "## Failure breakdown", "", "| network | ratio < 0.5 | CI upper < 0.5 | fidelity >= 0.97 | A/A | guard |",
                  "|---|---|---|---|---|---|"]
        for u in units:
            net = u["unit"]
            g_status = sorted({v["status"] for k, v in guard.items() if k.split("|")[0] == net}) or ["not run"]
            lines.append(f"| {net} | {'ok' if u['median_ratio_vs_every'] < 0.5 else 'FAIL'} | "
                         f"{'ok' if u['ci_upper_vs_every'] < 0.5 else 'FAIL'} | "
                         f"{'ok' if u['fidelity_share'] >= Q.FIDELITY_MIN else 'FAIL'} | "
                         f"{'ok' if aa[net]['ok'] else 'FAIL'} | {', '.join(g_status)} |")
        lines += ["", "## Lookup + miss inference per frame (reported beside the gate)", "",
                  f"Tool ONNX Runtime threads (measured pick): {ctx.out.get('tool_threads', {})}; untimed stages: "
                  f"{BUILD_THREADS} threads, batched.", "",
                  "| network | arm | lookup ns / frame | miss inference ns / frame | total ns / frame | every-frame ns | "
                  "total / every | hit share | miss share (network ran) |", "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        for net, b in ctx.out.get("breakdown", {}).items():
            for arm, c in b.get("cost", {}).items():
                lines.append(f"| {net} | {arm} | {c['lookup_ns_per_frame']:.1f} | {c['miss_inference_ns_per_frame']:.1f} | "
                             f"{c['total_ns_per_frame']:.1f} | {c['every_ns_per_frame']:.1f} | {f(c['ratio_vs_every'])} | "
                             f"{f(c['hit_share'])} | {f(c['miss_share'])} |")
        lines += ["", "## Reported, never gated", ""]
        for net, b in ctx.out.get("breakdown", {}).items():
            lines.append(f"- {net}: mean match of the anchors arm {f(b['mean_match'])}, lowest mesh x seed fidelity {f(b['fidelity_share'])}.")
        lines += ["", "What this does not say", "",
                  "- The gate is PROPOSED and [ambigious] [need revision]; the owner confirms it before any run.",
                  "- Fidelity is to the host's own answer on the held-out paths; quality against the oracle is not gated.",
                  "- One camera speed; calibration paths are separate from the held-out paths.",
                  "- A hit rate and the report's 82 % skip claim are reported, not assumed.",
                  f"- Quick runs are a wiring smoke test, never a verdict ({CFG['quick_repeats']} timed rounds).", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:6]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md (failure breakdown) and the PASS/FAIL decision (GateSpec, per network)")


def _digests() -> Dict[str, str]:
    return {rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "") for rel in _pinned_mode_paths()}


def _pinned_mode_paths() -> List[str]:
    out: List[str] = []
    for net in CFG["networks"]:
        for mode in ("full", "quick"):
            nc = _net_cfg(net, mode)
            out.append(nc["state"])
            if "norm_stats" in nc:
                out.append(nc["norm_stats"])
    return out


PARAMS = Params(
    # The digests of the pinned host files are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, pinned_sha256=_digests(), gate_spec=GATE_SPEC.to_dict()),
    # Full: 9 + 9 + 1 meshes, their seeds, 8 held-out paths of 240 frames and 4 calibration paths; 20 timed rounds.
    full=dict(seeds=sorted({s for n in CFG["networks"].values() for s in n["seeds"]}), repeats=int(CFG["repeats"]),
              paths=int(CFG["paths"]), frames=int(CFG["frames"]), cal_paths=int(CFG["cal_paths"]), warmup=int(CFG["warmup"]),
              expected_units=Q.UNITS_EXPECTED),
    # Quick: each host's quick run (its own state and the quick mesh), one seed, 3 timed rounds, short paths. Never a verdict.
    quick=dict(seeds=sorted({s for n in CFG["networks"].values() for s in n["quick"]["seeds"]}),
               repeats=int(CFG["quick_repeats"]), paths=int(CFG["quick_paths"]), frames=int(CFG["quick_frames"]),
               cal_paths=int(CFG["quick_cal_paths"]), warmup=int(CFG["warmup"]), expected_units=Q.UNITS_EXPECTED),
)

STAGES = [source_stage(), tool_stage(), export_stage(), anchors_stage(), envelopes_stage(), paths_stage(), reference_stage(),
          guard_stage(), timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
