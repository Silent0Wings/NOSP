"""
Idea 15 off-trajectory probe on MEASURED costs (backlog `model2-learned-lut` ->
`off-trajectory-probe`, rebuilt 2026-10-16 after the 2026-10-10 rule-9 voiding).

The old probe priced perturbed poses with the cost tables of the UNperturbed
poses and decided its fallback by a distance formula. Here every number is a
real measurement at the perturbed pose:

  1. anchors = the trajectory's dataset rows; their exact cameras (position,
     target, up, fovy) come from `nosp_datagen --dump-poses` with the dataset's
     own orbit flags (record order);
  2. perturbations per anchor and shell: radial (distance scaled by 1 +/- s,
     s = 0.05 / 0.10 / 0.25) and angular (view direction rotated about the target
     by 5 / 10 / 15 degrees around a seeded axis perpendicular to it), plus one
     shell OUTSIDE the trust region (s = 0.40, 25 degrees) so the proximity gate
     is seen firing; the anchors themselves are shell "anchor";
  3. the perturbed poses are COLLECTED (`nosp_datagen --poses`, real rebuild +
     rays), so every perturbed view has its own SAH cost and oracle;
  4. the LUT's (axis, offset) at each perturbed pose (features from the same
     encoder the trajectory uses) and the best constant (axis, t) chosen on the
     anchors are written as CSV v1 root predictions and scored by
     `nosp_pred_eval` (rebuild + rays at the perturbed pose);
  5. per shell: LUT and best-constant pooled C/C_SAH, the oracle, and the
     efficiency ratio LUT cost / oracle cost; the efficiency fallback (ratio
     > 1.20) is MEASURED per view, and the proximity gate (dd > 0.25R or
     dtheta > 15 deg) is reported as a second column, never as the trigger.
"""
from __future__ import annotations

import csv
import json
import math
import subprocess
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np

EFFICIENCY_LIMIT = 1.20
TRUST_DD, TRUST_DTHETA = 0.25, 15.0
SHELLS: List[Tuple[str, float, float]] = [  # (name, radial s, angular deg); one perturbation kind per shell
    ("anchor", 0.0, 0.0),
    ("radial_0.05", 0.05, 0.0), ("radial_0.10", 0.10, 0.0), ("radial_0.25", 0.25, 0.0),
    ("angular_5", 0.0, 5.0), ("angular_10", 0.0, 10.0), ("angular_15", 0.0, 15.0),
    ("outside_r0.40", 0.40, 0.0), ("outside_a25", 0.0, 25.0),
]
HEADER = "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius"


def read_poses(path: Path) -> np.ndarray:
    rows = [r for r in csv.reader(path.read_text(encoding="utf-8").splitlines()) if r and not r[0].startswith("#")]
    assert rows[0][0] == "index", f"{path}: not a --dump-poses file"
    return np.asarray([[float(x) for x in r] for r in rows[1:]], dtype=np.float64)


def write_poses(path: Path, poses: np.ndarray, comment: str) -> None:
    lines = [f"# {comment}", HEADER]
    for i, p in enumerate(poses):
        vals = [np.float32(x) for x in p[1:]]
        lines.append(",".join([str(i)] + [f"{float(v):.9g}" for v in vals]))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _rotate(v: np.ndarray, axis: np.ndarray, deg: float) -> np.ndarray:
    a = math.radians(deg)
    axis = axis / np.linalg.norm(axis)
    return v * math.cos(a) + np.cross(axis, v) * math.sin(a) + axis * np.dot(axis, v) * (1 - math.cos(a))


GOLDEN_DEG = 137.50776405003785  # golden angle: spreads the rotation axes without any RNG


def perturb(anchor: np.ndarray, s: float, deg: float, i: int) -> np.ndarray:
    """anchor row: index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,az,el,radius -> perturbed row.
    Deterministic (no RNG): the radial sign alternates with the anchor index i; the
    rotation axis is perpendicular to the view direction u, built from the world axis
    least parallel to u and turned about u by i golden angles."""
    out = anchor.copy()
    pos, tgt = anchor[1:4], anchor[4:7]
    d = pos - tgt
    r = float(np.linalg.norm(d))
    u = d / r
    if s != 0.0:
        r = r * (1.0 + (s if i % 2 == 0 else -s))
    if deg != 0.0:
        e = np.eye(3)[int(np.argmin(np.abs(u)))]
        k = _rotate(np.cross(u, e), u, GOLDEN_DEG * i)
        u = _rotate(u, k, deg)
        u /= np.linalg.norm(u)
    out[1:4] = tgt + r * u
    out[13] = r
    return out


def run(cmd: Sequence, log: Path, ok=(0,)) -> int:
    # Record the C++ tool in the flow's binary ledger like flow_common.run does, so
    # the verdict's provenance lists nosp_datagen / nosp_pred_eval and the integrity
    # check can see a later relink (integrity-relink-not-flagged-observation, 2026-10-17).
    try:
        import flow_common as fc  # playground/_shared, on sys.path when run by the flow
        fc._record_binary(str(cmd[0]))
    except ImportError:
        pass
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    log.write_text(subprocess.list2cmdline([str(c) for c in cmd]) + "\n" + r.stdout + r.stderr, encoding="utf-8")
    if r.returncode not in ok:
        raise RuntimeError(f"{Path(str(cmd[0])).name} exited {r.returncode} (log {log})")
    return r.returncode


def write_root_csv(path: Path, view_ids, axis, t, train_sha: str, eval_sha: str) -> None:
    lines = ["# nosp_predictions v1", "# mode=root", f"# train_dataset_sha256={train_sha}",
             f"# eval_dataset_sha256={eval_sha}", f"# model_sha256={'0' * 64}"]
    for v, a, tt in zip(view_ids, axis, t):
        lines.append(f"{int(v)},0,{float(int(a)):.9g},{float(tt):.9g},0,0")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def score(pred_eval: Path, labels: Path, csv_path: Path, out_prefix: Path, log: Path) -> Dict[int, Dict[str, float]]:
    run([pred_eval, "--labels", labels, "--predictions", csv_path, "--out", out_prefix,
         "--allow-unbound-forensics"], log, ok=(0, 1, 6))
    rows = list(csv.DictReader(open(str(out_prefix) + "_views.csv", encoding="utf-8")))
    return {int(r["view_id"]): {"pred": float(r["pred_cost"]), "sah": float(r["sah_cost_dataset"]),
                                "opt": float(r["opt_cost"])} for r in rows}


def run_probe(*, stage_dir: Path, bin_dir: Path, dataset: Path, datagen_args: Sequence[str], rays: int,
              trajectory: Dict, model, encode, sha256) -> Dict:
    """Run the measured probe; returns {"table": [...], "probe_passed": bool, ...}."""
    import torch

    stage_dir.mkdir(parents=True, exist_ok=True)
    anchors_all = stage_dir / "anchors_all.csv"
    run([bin_dir / "nosp_datagen.exe", "--dump-poses", anchors_all, *datagen_args], stage_dir / "dump.log")
    all_poses = read_poses(anchors_all)
    idx = np.asarray(trajectory["record_indices"], dtype=np.int64)
    anchors = all_poses[idx]
    rows, shell_of, dd_rel, dtheta = [], [], [], []
    for name, s, deg in SHELLS:
        for ai, a in enumerate(anchors):
            p = perturb(a, s, deg, ai) if (s or deg) else a.copy()
            rows.append(p)
            shell_of.append(name)
            d0, d1 = a[1:4] - a[4:7], p[1:4] - p[4:7]
            dd_rel.append(abs(np.linalg.norm(d1) - np.linalg.norm(d0)) / np.linalg.norm(d0))
            c = float(np.dot(d0, d1) / (np.linalg.norm(d0) * np.linalg.norm(d1)))
            dtheta.append(math.degrees(math.acos(max(-1.0, min(1.0, c)))))
    poses = np.asarray(rows)
    poses_csv = stage_dir / "probe_poses.csv"
    write_poses(poses_csv, poses, f"idea 15 probe: {len(anchors)} anchors x {len(SHELLS)} shells (deterministic)")
    probe_ds = stage_dir / "probe.nospds"
    for suf in ("", ".ckpt", ".provenance.json"):
        Path(str(probe_ds) + suf).unlink(missing_ok=True)
    run([bin_dir / "nosp_datagen.exe", "--out", probe_ds, "--rays", rays, "--poses", poses_csv],
        stage_dir / "collect.log")

    # LUT predictions at the perturbed poses (same encoder + radius as the trajectory).
    feats = encode(poses[:, 1], poses[:, 2], poses[:, 3], trajectory["radius"], poses[:, 10])
    with torch.no_grad():
        axis_offset, _ = model(torch.as_tensor(np.asarray(feats, dtype=np.float32)))
    ao = axis_offset.numpy()
    lut_axis, lut_t = np.argmax(ao[:, :3], axis=1), ao[:, 3]
    # Best constant (axis, t) chosen on the ANCHOR views (their stored cost vectors).
    cc = np.asarray(trajectory["candidate_costs"], dtype=np.float64)
    sah = np.asarray(trajectory["sah_costs"], dtype=np.float64) if "sah_costs" in trajectory else None
    rel = np.where(np.isfinite(cc), cc, np.inf)
    if sah is not None:
        rel = rel / sah[:, None]
    k = int(np.argmin(np.mean(rel, axis=0)))
    const_axis, const_t = k // 51, (k % 51) / 50.0
    views = list(range(len(poses)))
    ds_sha = sha256(probe_ds)
    lut_csv, const_csv = stage_dir / "lut_root.csv", stage_dir / "const_root.csv"
    write_root_csv(lut_csv, views, lut_axis, lut_t, sha256(dataset), ds_sha)
    write_root_csv(const_csv, views, [const_axis] * len(views), [const_t] * len(views), sha256(dataset), ds_sha)
    pe = bin_dir / "nosp_pred_eval.exe"
    lut = score(pe, probe_ds, lut_csv, stage_dir / "lut_eval", stage_dir / "lut_eval.log")
    cst = score(pe, probe_ds, const_csv, stage_dir / "const_eval", stage_dir / "const_eval.log")

    table = []
    for name, s, deg in SHELLS:
        ids = [i for i in views if shell_of[i] == name and i in lut and i in cst]
        sp = sum(lut[i]["pred"] for i in ids)
        ss = sum(lut[i]["sah"] for i in ids)
        so = sum(lut[i]["opt"] for i in ids)
        sc = sum(cst[i]["pred"] for i in ids)
        eff = [lut[i]["pred"] / lut[i]["opt"] for i in ids if lut[i]["opt"] > 0]
        # eta (eta-gate-conditioning): per-view eta = (SAH - pred) / (SAH - oracle) is unstable
        # where SAH is already near-optimal, so the pooled eta (ratio of sums) is printed beside it.
        gap = [lut[i]["sah"] - lut[i]["opt"] for i in ids]
        gain = [lut[i]["sah"] - lut[i]["pred"] for i in ids]
        per_eta = [g / d for g, d in zip(gain, gap) if d > 1e-6 * max(1.0, lut[ids[0]]["sah"] if ids else 1.0)]
        # Tolerance: a perturbation of exactly 0.25R / 15 deg, recomputed from float32
        # positions, lands a few ulps over the limit; it is inside the trust region by construction.
        prox = [dd_rel[i] > TRUST_DD + 1e-4 or dtheta[i] > TRUST_DTHETA + 1e-3 for i in ids]
        table.append({
            "shell": name, "views": len(ids), "inside_trust_region": (s <= TRUST_DD and deg <= TRUST_DTHETA),
            "lut_ratio_pooled": sp / ss if ss else float("nan"),
            "const_ratio_pooled": sc / ss if ss else float("nan"),
            "oracle_ratio_pooled": so / ss if ss else float("nan"),
            "lut_efficiency_mean": float(np.mean(eff)) if eff else float("nan"),
            "lut_eta_pooled": float(sum(gain) / sum(gap)) if ids and sum(gap) > 0 else float("nan"),
            "lut_eta_mean": float(np.mean(per_eta)) if per_eta else float("nan"),
            "efficiency_fallback_frac": float(np.mean([e > EFFICIENCY_LIMIT for e in eff])) if eff else float("nan"),
            "proximity_gate_frac": float(np.mean(prox)) if prox else float("nan"),
            "mean_dd_rel": float(np.mean([dd_rel[i] for i in ids])) if ids else 0.0,
            "mean_dtheta_deg": float(np.mean([dtheta[i] for i in ids])) if ids else 0.0,
        })
    inside = [r for r in table if r["inside_trust_region"]]
    # Owner decision 2026-10-16 (model2-probe-efficiency-gate-weak): efficiency <= 1.20 alone passed a
    # LUT worse than SAH, so every in-trust-region shell must ALSO have pooled eta > 0 (LUT beats SAH).
    probe_passed = bool(inside) and all(r["lut_efficiency_mean"] <= EFFICIENCY_LIMIT and r["lut_eta_pooled"] > 0.0
                                        for r in inside)
    md = ["# Idea 15 off-trajectory probe (measured)", "",
          f"{len(anchors)} anchors x {len(SHELLS)} shells = {len(poses)} collected views ({rays}x{rays} rays); "
          f"best constant = axis {const_axis}, t {const_t:.2f} (chosen on the anchors). Efficiency = LUT cost / oracle "
          f"cost at the perturbed pose; fallback = efficiency > {EFFICIENCY_LIMIT} (measured per view); proximity gate "
          f"= dd > {TRUST_DD}R or dtheta > {TRUST_DTHETA} deg (reported, not the trigger).", "",
          "| shell | views | in trust region | LUT C/SAH | best-const C/SAH | oracle C/SAH | LUT eta pooled | "
          "LUT eta mean | LUT efficiency | fallback frac | proximity frac |",
          "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in table:
        md.append(f"| {r['shell']} | {r['views']} | {'yes' if r['inside_trust_region'] else 'no'} | "
                  f"{r['lut_ratio_pooled']:.4f} | {r['const_ratio_pooled']:.4f} | {r['oracle_ratio_pooled']:.4f} | "
                  f"{r['lut_eta_pooled']:.4f} | {r['lut_eta_mean']:.4f} | "
                  f"{r['lut_efficiency_mean']:.4f} | {r['efficiency_fallback_frac']:.3f} | "
                  f"{r['proximity_gate_frac']:.3f} |")
    md += ["", f"probe_passed (on every in-trust-region shell: LUT mean efficiency <= {EFFICIENCY_LIMIT} AND pooled "
               f"eta > 0): "
               f"{probe_passed}", "Model 1 column: unavailable (no bound Model 1 for these views)."]
    (stage_dir / "probe.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (stage_dir / "probe.json").write_text(json.dumps({"table": table, "probe_passed": probe_passed}, indent=2),
                                          encoding="utf-8")
    return {"table": table, "probe_passed": probe_passed, "probe_dataset": str(probe_ds),
            "best_constant": [const_axis, const_t]}
