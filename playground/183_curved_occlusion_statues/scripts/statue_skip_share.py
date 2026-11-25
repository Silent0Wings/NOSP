"""
Idea 183 step 1: idea 179's SKIP-SHARE CHECK on one large statue. A measurement aid: NO frame is timed, it is never a
result and never a verdict.

Idea 179 is called unchanged: its flow stages (source, tool, labels, headroom, train, check), its share stage
(scripts/skip_share.py `_share_stage`), its tool and its settings (2048 training views, 1792 anchors, 108 held-out
views, seed 1337, D = 256, CUDA only). Nothing of idea 179 is edited. What this file changes, in memory only:

    the mesh list      idea 179's flow knows 14 meshes; the statue is added to the copy of its settings this process holds
    the output folder  playground/_output/183_curved_occlusion_statues/skip_share/<mesh>/ (idea 179's records untouched)
    reported arms      idea 179's reported models one_set, hyper and the D sweep are not trained: the check reads only
                       the gated model (the atlas) and the stored mask
    the tool's pass over every held-out view   skipped above configs/statues.yaml tool_views_max_triangles (36 tool
                       starts, each loads the mesh); the shares then come from the labels (idea 179 found them equal)

Added stage `equal` (scripts/equal_quality.py): the stored mask widened until its wrong pixels are at the field's level.

    python scripts/statue_skip_share.py --mesh armadillo [--no-tool-views] [--wait-minutes 15]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import yaml

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SPEC: Dict[str, Any] = yaml.safe_load((IDEA / "configs" / "statues.yaml").read_text(encoding="utf-8"))
IDEA179 = REPO / SPEC["idea179"]
for _p in (Path(__file__).resolve().parent, IDEA179 / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import equal_quality as EQ  # noqa: E402

STAGES = ("source", "tool", "labels", "headroom", "train", "check", "share", "equal")
OUT = REPO / "playground" / "_output" / IDEA.name / "skip_share"
BUSY_PREFIX = "nosp_x180"      # another session's short timing checks: start a GPU stage when none runs


def gpu_state() -> Dict[str, Any]:
    """Temperature (C), memory used (MiB) and load (%) of the GPU, from nvidia-smi."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu,memory.used,utilization.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=30).stdout
        t, m, u = (float(x) for x in out.strip().splitlines()[0].split(","))
        return {"temperature_c": t, "memory_used_mib": m, "utilization_pct": u}
    except Exception as exc:  # the check goes on without the reading
        return {"error": str(exc)}


def busy_processes(prefix: str = BUSY_PREFIX) -> List[str]:
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return []
    names = [line.split(",")[0].strip('"') for line in out.splitlines() if line]
    return [n for n in names if n.lower().startswith(prefix)]


def wait_quiet(minutes: float, mark: Any) -> float:
    """Wait (at most `minutes`) for a moment with no timing process of the other session; then go either way."""
    t0 = time.time()
    while busy_processes() and time.time() - t0 < 60.0 * minutes:
        time.sleep(5.0)
    waited = time.time() - t0
    mark(f"GPU stage starts after waiting {waited:.0f} s ({'still busy: going on' if busy_processes() else 'no ' + BUSY_PREFIX + '* process'})")
    return waited


def install_mesh(RF: Any, mesh: str) -> None:
    """Add the statue to the settings idea 179's flow holds IN THIS PROCESS (its files are not touched)."""
    spec = SPEC["meshes"][mesh]
    rel = spec["path"] if "path" in spec else (Path(SPEC["converted_dir"]) / spec["file"]).as_posix()
    if not (REPO / rel).is_file():
        raise SystemExit(f"{mesh}: {rel} is missing; make it with scripts/mesh_prep.py (README, 'The meshes')")
    RF.CFG["meshes"][mesh] = {"path": rel, "source": "bounds"}
    if mesh not in RF.LARGE:
        RF.LARGE.append(mesh)
    # Only the gated model and the stored mask are needed: the reported models are left out.
    for arm in [k for k, a in RF.CFG["arms"].items() if str(a.get("model", "")).startswith(("one_set", "hyper", "atlas_d"))]:
        del RF.CFG["arms"][arm]


def equal_stage(ctx: Any, RF: Any, mesh: str, seed: int, share: Dict[str, Any]) -> Dict[str, Any]:
    """The stored mask at the field's wrong-pixel level, and the field at the mask's (see equal_quality.py)."""
    import field_core as FC
    import field_train_gpu as TG

    CFG = RF.CFG
    dev = TG.resolve_cuda()   # CUDA or an error
    cap = int(CFG["max_elements"])
    info = ctx.out["meshes"][mesh]
    rec = ctx.out["models"][mesh][str(seed)]
    train, held = RF._load_labels(ctx, mesh, "train"), RF._load_labels(ctx, mesh, "held")
    tri = train.units["tri_count"].astype(np.int64)
    xn = FC.normalized_points(train.points, info["rig"], info["unit"])
    omega, rho = FC.view_terms(train.eyes, info["rig"], info["unit"])
    h_omega, h_rho = FC.view_terms(held.eyes, info["rig"], info["unit"])
    anchors, val = FC.split_anchor_validation(len(train.eyes), int(ctx.p["validation_views"]), int(seed))
    model = FC.read_field(ctx.root / rec["files"]["atlas"])
    rw = float(CFG["rho_weight"])

    def field_rows(eyes: np.ndarray, om: np.ndarray, rh: np.ndarray, pixels: np.ndarray) -> Any:
        f = TG.scores_cuda(xn, model.rff, model.weights_for(eyes), om, rh, device_info=dev, max_elements=cap)
        return f, [EQ.view_numbers(f[v] >= model.tau, pixels[v], tri) for v in range(len(f))]

    _, f_val_rows = field_rows(train.eyes[val], omega[val], rho[val], train.pixels[val])
    f_held, f_held_rows = field_rows(held.eyes, h_omega, h_rho, held.pixels)
    target = float(np.median([r["hidden_px"] for r in f_val_rows]))

    draw = train.visible()[anchors]
    kmax = max(EQ.KS)
    val_curve = EQ.mask_curve(draw, EQ.nearest_order(omega[anchors], rho[anchors], omega[val], rho[val], rw, kmax),
                              train.pixels[val], tri)
    held_curve = EQ.mask_curve(draw, EQ.nearest_order(omega[anchors], rho[anchors], h_omega, h_rho, rw, kmax),
                               held.pixels, tri)
    val_med, held_med = EQ.medians(val_curve), EQ.medians(held_curve)
    k_eq = EQ.pick_k({k: m["hidden_px_median"] for k, m in val_med.items()}, target)
    # The other direction: the field cut, per held-out view, at the hidden pixels the plain stored mask had there.
    at_mask = [EQ.cut_at_hidden_px(f_held[v], held.pixels[v], tri, held_curve[1][v]["hidden_px"])
               for v in range(len(f_held))]
    field_held = EQ.fold(f_held_rows)
    out = {"mesh": mesh, "rule": "widened mask (k): a unit is drawn when any of the k nearest stored views saw it; k is "
                                 "the smallest whose median hidden-pixel share on the validation views is at or below "
                                 "the field's there; both are then read on the held-out views",
           "field_validation_hidden_px_median": target, "k_equal": k_eq,
           "field_held": field_held,
           "mask_k1_held": EQ.fold(held_curve[1]),
           "mask_equal_held": EQ.fold(held_curve[k_eq]) if k_eq is not None else None,
           "field_at_mask_px_held": EQ.fold(at_mask),
           "curve_validation": {str(k): v for k, v in val_med.items()},
           "curve_held": {str(k): v for k, v in held_med.items()},
           "cross_check_field_tri_share_median": share["methods"]["field"]["tri_share"]["median"]}
    if abs(field_held["tri_share"]["median"] - out["cross_check_field_tri_share_median"]) > 1e-9:
        raise ValueError(f"{mesh}: the field's skipped share differs from idea 179's share stage")
    (ctx.root / "equal_quality.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="idea 183: idea 179's skip-share check on one statue (no frame timing)")
    ap.add_argument("--mesh", required=True, choices=sorted(SPEC["meshes"]))
    ap.add_argument("--until", choices=STAGES, default="equal")
    ap.add_argument("--no-tool-views", action="store_true")
    ap.add_argument("--wait-minutes", type=float, default=15.0, help="wait for a moment with no nosp_x180* process")
    a = ap.parse_args(argv)
    if os.environ.get("NOSP_ALLOW_CPU_TRAIN"):
        raise SystemExit("NOSP_ALLOW_CPU_TRAIN is set: refused (CPU training is never allowed)")
    import run_flow as RF      # idea 179's flow: importing it runs nothing
    import skip_share as SS    # idea 179's skip-share check

    mesh, seed = a.mesh, int(SPEC["seed"])
    if seed not in RF.SEEDS:
        raise SystemExit(f"seed {seed} is not one of idea 179's seeds {RF.SEEDS}")
    install_mesh(RF, mesh)
    p = dict(RF.PARAMS.resolve(False), meshes=[mesh], seeds=[seed], D_sweep=[])
    ctx = SS._Context(OUT / mesh, p)
    ctx.root.mkdir(parents=True, exist_ok=True)
    watch = SS._Watch(float(SPEC["stall_seconds"]))
    flow = {s.name: s for s in RF.STAGES}
    t0 = time.time()
    gpu = {"before": gpu_state()}
    waited = 0.0
    seconds: Dict[str, float] = {}
    share: Dict[str, Any] = {}
    for i, name in enumerate(STAGES, 1):
        ctx.enter(i, name)
        watch.mark(f"{mesh}: stage {name}")
        if name in ("tool", "labels", "train"):
            # The full wait once per run (before its first GPU stage); the later GPU stages of the same run follow
            # within seconds of each other and wait 2 minutes at most.
            waited += wait_quiet(a.wait_minutes if name == "tool" else min(a.wait_minutes, 2.0), watch.mark)
        ts = time.time()
        if name == "share":
            tool_views = (not a.no_tool_views
                          and int(ctx.out["meshes"][mesh]["triangles"]) <= int(SPEC["tool_views_max_triangles"]))
            share = SS._share_stage(ctx, RF, mesh, seed, watch, tool_views)
            share["tool_views"] = bool(tool_views)
            print("\n".join(SS.report_lines(share)), flush=True)
        elif name == "equal":
            eq = equal_stage(ctx, RF, mesh, seed, share)
            k = eq["k_equal"]
            me = eq["mask_equal_held"]
            watch.mark(f"{mesh}: field {100 * eq['field_held']['tri_share']['median']:.1f} % skipped at "
                       f"{100 * eq['field_held']['hidden_px']['median']:.3f} % wrong pixels; stored mask at equal wrong "
                       f"pixels (k = {k}): " + ("no k reaches it" if me is None else
                                                f"{100 * me['tri_share']['median']:.1f} % at "
                                                f"{100 * me['hidden_px']['median']:.3f} %"))
        else:
            # As idea 179's skip_share.py: the train stage runs as the full run does (no synthetic timing probe); every
            # other stage runs with no early stop read and nothing decided.
            ctx.mode = "full" if name == "train" else "skip_share"
            ctx.out.update(flow[name].fn(ctx) or {})
            ctx.mode = "skip_share"
        seconds[name] = time.time() - ts
        if name == a.until:
            break
    gpu["after"] = gpu_state()
    run = {"mesh": mesh, "statue": SPEC["meshes"][mesh]["statue"], "simplified": bool(SPEC["meshes"][mesh]["simplified"]),
           "published_triangles": int(SPEC["meshes"][mesh]["published_triangles"]), "file": SPEC["meshes"][mesh]["file"],
           "stage_seconds": seconds, "seconds": time.time() - t0, "waited_for_quiet_gpu_seconds": waited, "gpu": gpu,
           "tool_views": share.get("tool_views"), "idea179_tool_sha256": RF.PINS["tool_sha256"],
           "arms_left_out": "one_set, hyper, field_d64, field_d128 (reported arms of idea 179, not needed here)"}
    (ctx.root / "run.json").write_text(json.dumps(run, indent=1), encoding="utf-8")
    watch.mark(f"{mesh}: done in {time.time() - t0:.0f} s; GPU {gpu['before'].get('temperature_c')} C before, "
               f"{gpu['after'].get('temperature_c')} C after")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
