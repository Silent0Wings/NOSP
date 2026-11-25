"""
Idea 179: the SKIP-SHARE CHECK (owner 2026-11-25). A measurement aid, never a result and never a verdict.

Question: before any full run, does the FULL-SIZE atlas (the full run's views, anchors and settings) skip enough
triangles on a big mesh for `field` to plausibly beat the whole-mesh draw? The quick run's small atlas (224 anchors)
skipped almost nothing, and the field pays about 4.3 microseconds per frame whatever the mesh.

What it does for ONE mesh (the flow's own stages, unchanged, with the full run's settings and one seed):
    source, tool, labels, headroom, train, check     scripts/run_flow.py (no early stop is read, no gate is evaluated)
    share                                            this file: per held-out view, what each method does not draw
It never runs the flow's timed stages (probe, timing): NO frame is timed here. Training is on CUDA only.

Per held-out view (triangles not drawn, as a share of the mesh; wrongly hidden pixels are reported, never judged):
    field          the trained atlas, blended for the camera, cut at its own threshold
    ceiling        the per-view curved fit of that very view at the same hide budget (the headroom stage's fit)
    exact          every unit with no visible pixel skipped: no unit-level method can skip more
    stored mask    the nearest training view's mask (no model)
    table145       winner 145's stored table (tier meshes), from the tool
The tool draws every held-out view once for field, stored mask and the table (--mode shots, three views per call:
triangles drawn and pixels that differ from the whole mesh). The labels give the same shares for field and mask from
python, as a cross-check.

Projected saving per frame (microseconds) = skipped triangles x the draw rate - the field's cost per frame. The draw
rate and the field's cost are the quick run's numbers (README, "Where the time goes"): a projection, not a timing.

    python scripts/skip_share.py --mesh T500k_1 [--seed 1337] [--stall-seconds 300]
Output: playground/_output/179_curved_occlusion_large_meshes/skip_share/<mesh>/ (skip_share.json, skip_share.md).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import field_core as FC  # noqa: E402

# The quick run's numbers (README, "Where the time goes"; wiring level): the whole-mesh draw on T100k_1 costs about
# 0.29 microseconds per thousand triangles; the gated arm pays about 4.3 microseconds per frame (one rescoring per 10
# frames: 36 on the GPU and 2 on the host).
DRAW_US_PER_KTRI = 0.29
FIELD_US_PER_FRAME = 4.3
STAGES = ("source", "tool", "labels", "headroom", "train", "check", "share")


# -- pure rules (tests/test_skip_share.py) ------------------------------------------------------------------------

def skip_rows(f: np.ndarray, taus: Sequence[float], pixels: np.ndarray, ff: np.ndarray,
              tri_count: np.ndarray) -> List[Dict[str, float]]:
    """One row per view for the cut `drawn <=> f >= tau` (taus: one threshold per view). tri_share = triangles of the
    skipped units / all triangles (back-facing units count: the whole-mesh draw submits them too); facing_share = the
    flow's S (skipped share of the camera-facing units); hidden_px = the flow's P (share of the covered pixels on
    skipped units: the holes)."""
    tri = np.asarray(tri_count, np.float64)
    total = float(tri.sum())
    rows = []
    for v in range(len(f)):
        far = f[v] < float(taus[v])
        p, s = FC.pixel_loss_and_skip(f[v], pixels[v], ff[v], float(taus[v]))
        rows.append({"view": v, "tri_share": float(tri[far].sum() / total), "facing_share": s, "hidden_px": p})
    return rows


def draw_rows(draw: np.ndarray, pixels: np.ndarray, ff: np.ndarray, tri_count: np.ndarray) -> List[Dict[str, float]]:
    """The same row for a method given as a draw list per view (V, U booleans): the stored mask, the exact answer."""
    f = np.where(np.asarray(draw, bool), 1.0, 0.0)
    return skip_rows(f, [0.5] * len(f), pixels, ff, tri_count)


def fold(values: Sequence[float]) -> Dict[str, float]:
    """Median and range of a per-view number (with the quartiles)."""
    a = np.asarray(list(values), np.float64)
    if a.size == 0:
        raise ValueError("no views")
    return {"median": float(np.median(a)), "min": float(a.min()), "max": float(a.max()),
            "p25": float(np.quantile(a, 0.25)), "p75": float(np.quantile(a, 0.75)), "views": int(a.size)}


def saving_us(tri_share: float, triangles: int, draw_us_per_ktri: float = DRAW_US_PER_KTRI,
              field_us_per_frame: float = FIELD_US_PER_FRAME) -> float:
    """Projected saving per frame in microseconds: skipped triangles x the draw rate - the field's cost per frame.
    Positive = the field would be faster than the whole-mesh draw."""
    return float(tri_share) * float(triangles) / 1000.0 * float(draw_us_per_ktri) - float(field_us_per_frame)


def break_even_share(triangles: int, draw_us_per_ktri: float = DRAW_US_PER_KTRI,
                     field_us_per_frame: float = FIELD_US_PER_FRAME) -> float:
    """The share of the mesh the field must skip to pay for itself."""
    return float(field_us_per_frame) / (float(triangles) / 1000.0 * float(draw_us_per_ktri))


def answer(saving_median_us: float, saving_p25_us: float, whole_us: float) -> str:
    """YES: the projected saving is positive on three quarters of the views and its median is at least 2 % of the
    whole-mesh frame. NO: the median saving is not positive. Anything else: borderline."""
    if saving_median_us <= 0.0:
        return "NO"
    if saving_p25_us > 0.0 and saving_median_us >= 0.02 * whole_us:
        return "YES"
    return "borderline"


def groups_of(items: Sequence[Any], n: int = 3) -> List[List[Any]]:
    """The held-out views in groups of n (the tool's shots mode draws the first, middle and last view of a list)."""
    return [list(items[i:i + n]) for i in range(0, len(items), n)]


def parse_shots(text: str) -> List[Dict[str, Any]]:
    """The tool's SHOT lines: arm, view, covered and differing pixels, triangles drawn, fallback."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("SHOT "):
            continue
        kv = dict(tok.split("=", 1) for tok in line.split()[1:] if "=" in tok)
        out.append({"arm": kv["arm"], "view": int(kv["view"]), "covered_px": int(kv["covered_px"]),
                    "differing_px": int(kv["differing_px"]), "triangles": int(kv["triangles"]),
                    "fallback": int(kv["fallback"]), "file": kv.get("file", "")})
    return out


def tool_rows(shots: Sequence[Dict[str, Any]], triangles: int) -> Dict[str, List[Dict[str, float]]]:
    """arm -> one row per view (a view drawn twice is kept once): tri_share, wrong_px, fallback."""
    out: Dict[str, Dict[int, Dict[str, float]]] = {}
    for s in shots:
        out.setdefault(s["arm"], {})[s["view"]] = {
            "view": s["view"], "tri_share": 1.0 - s["triangles"] / float(triangles),
            "wrong_px": s["differing_px"] / max(float(s["covered_px"]), 1.0), "fallback": s["fallback"]}
    return {arm: [rows[v] for v in sorted(rows)] for arm, rows in out.items()}


def view_loss(f: np.ndarray, y: np.ndarray, c: np.ndarray) -> np.ndarray:
    """The data part of the training objective per view (squared hinge, the view's weights sum to 1)."""
    return (c.astype(np.float64) * np.maximum(0.0, 1.0 - y.astype(np.float64) * f.astype(np.float64)) ** 2).sum(axis=1)


# -- the run ------------------------------------------------------------------------------------------------------

class _Context:
    """The parts of pipeline.Context the flow's stages use (as tests/test_mini_flow.py); the run folder is this
    check's own, so the quick and the full run's records are not touched."""

    def __init__(self, root: Path, p: Dict[str, Any]):
        self.root, self.mode, self.p = root, "skip_share", p
        self.stage_dir = root
        self.out: Dict[str, Any] = {}
        self.metrics: Dict[str, float] = {}

    def enter(self, index: int, name: str) -> Path:
        self.stage_dir = self.root / f"{index:02d}_{name}"
        self.stage_dir.mkdir(parents=True, exist_ok=True)
        return self.stage_dir


class _Watch:
    """Stall watch: no progress mark for `seconds` ends this process and the children it started (nothing else)."""

    def __init__(self, seconds: float):
        self.seconds, self.last = float(seconds), time.time()
        if self.seconds > 0:
            threading.Thread(target=self._loop, daemon=True).start()

    def mark(self, text: str) -> None:
        self.last = time.time()
        print(f"[skip-share {time.strftime('%H:%M:%S')}] {text}", flush=True)

    def _loop(self) -> None:
        while True:
            time.sleep(5.0)
            if time.time() - self.last > self.seconds:
                print(f"STALL: no progress for {self.seconds:.0f} s; stopping this check and its children", flush=True)
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(os.getpid())], capture_output=True)
                os._exit(124)


def _share_stage(ctx: _Context, RF: Any, mesh: str, seed: int, watch: _Watch, tool_views: bool) -> Dict[str, Any]:
    import field_train_gpu as TG
    import stored_mask as SM

    CFG, fc = RF.CFG, RF.fc
    dev = TG.resolve_cuda()   # CUDA or an error
    cap = int(CFG["max_elements"])
    info = ctx.out["meshes"][mesh]
    rec = ctx.out["models"][mesh][str(seed)]
    train, held = RF._load_labels(ctx, mesh, "train"), RF._load_labels(ctx, mesh, "held")
    tri = train.units["tri_count"].astype(np.int64)
    triangles = int(tri.sum())
    if triangles != int(info["triangles"]):
        raise ValueError(f"{mesh}: the units hold {triangles} triangles, the mesh {info['triangles']}")
    xn = FC.normalized_points(train.points, info["rig"], info["unit"])
    omega, rho = FC.view_terms(train.eyes, info["rig"], info["unit"])
    h_omega, h_rho = FC.view_terms(held.eyes, info["rig"], info["unit"])
    ff = held.front_facing() | held.visible()
    anchors, _val = FC.split_anchor_validation(len(train.eyes), int(ctx.p["validation_views"]), int(seed))

    # The trained field on the held-out views (the camera's blended weights, the model's own threshold).
    model = FC.read_field(ctx.root / rec["files"]["atlas"])
    f_held = TG.scores_cuda(xn, model.rff, model.weights_for(held.eyes), h_omega, h_rho, device_info=dev, max_elements=cap)
    rows = {"field": skip_rows(f_held.astype(np.float64), [model.tau] * len(f_held), held.pixels, ff, tri)}
    watch.mark(f"{mesh}: field scored on {len(f_held)} held-out views ({len(model.anchors)} anchors, tau {model.tau:.4f})")

    # The loss of the fit: the anchors' own views (planar start, fitted) and the held-out views (blended weights).
    y_a, c_a, _ = TG._prepare_targets(train.pixels[anchors], train.flags[anchors], float(CFG["kappa"]))
    f_own = TG.scores_cuda(xn, model.rff, model.weights, omega[anchors], rho[anchors], device_info=dev, max_elements=cap)
    y_h, c_h, _ = TG._prepare_targets(held.pixels, held.flags, float(CFG["kappa"]))
    loss = {"anchor_views_start": float(view_loss((omega[anchors] @ xn.T), y_a, c_a).mean()),
            "anchor_views_fitted": float(view_loss(f_own, y_a, c_a).mean()),
            "held_views_start": float(view_loss(h_omega @ xn.T, y_h, c_h).mean()),
            "held_views_blended": float(view_loss(f_held, y_h, c_h).mean())}
    del f_own, y_a, c_a

    # The ceiling: the per-view fit of each held-out view at the same hide budget (the headroom stage's fit, again).
    W, fit = TG.train_per_view(xn, model.rff, h_omega, h_rho, held.pixels, held.flags, reg=float(CFG["reg"]),
                               kappa=float(CFG["kappa"]), steps=int(CFG["per_view"]["steps"]),
                               lr=float(CFG["per_view"]["lr"]), device_info=dev, max_elements=cap)
    f_fit = TG.scores_cuda(xn, model.rff, W, h_omega, h_rho, device_info=dev, max_elements=cap).astype(np.float64)
    rows["ceiling"] = skip_rows(f_fit, [FC.per_view_tau(f_fit[v], held.pixels[v], float(CFG["budget_B"]))
                                        for v in range(len(f_fit))], held.pixels, ff, tri)
    loss["held_views_own_fit"] = float(view_loss(f_fit, y_h, c_h).mean())
    rows["exact"] = draw_rows(held.visible(), held.pixels, ff, tri)

    # The stored mask of the same anchors (the nearest training view's draw list).
    sub = FC.Labels(train.units, train.pixels[anchors], train.flags[anchors], train.eyes[anchors])
    near = SM.evaluate(sub, held, info["rig"], info["unit"], float(CFG["rho_weight"]))
    rows["stored_mask"] = draw_rows(SM.build(sub)[[r["anchor"] for r in near]], held.pixels, ff, tri)
    watch.mark(f"{mesh}: ceiling fit {fit['seconds']:.1f} s on {fit['device']}; stored mask read")

    # The tool draws every held-out view once per method: triangles drawn and pixels that differ from the whole mesh.
    tool: Dict[str, List[Dict[str, float]]] = {}
    if tool_views:
        csv_path = Path(info["held_csv"])
        csv_path = csv_path if csv_path.is_absolute() else ctx.root / csv_path
        if info.get("held_rows"):
            ids = [int(x) for x in (ctx.root / info["held_rows"]).read_text(encoding="utf-8").split()]
        else:
            ids = list(range(len(held.eyes)))
        tier = mesh in RF.TIER
        arms = ["whole=whole", f"field=field:{RF._model_path(ctx, mesh, seed, 'atlas')}",
                f"stored_mask=mask:{RF._model_path(ctx, mesh, seed, 'mask')}"]
        if tier:
            arms.append(f"table145=table:{RF._model_path(ctx, mesh, seed, 'table')}")
        shots: List[Dict[str, Any]] = []
        work = ctx.stage_dir / "views"
        work.mkdir(parents=True, exist_ok=True)
        for g, group in enumerate(groups_of(ids, 3)):
            rows_file = work / f"g{g:03d}_rows.txt"
            rows_file.write_text("".join(f"{v}\n" for v in group), encoding="utf-8")
            proc = fc.run([RF.TOOL, "--mode", "shots", *RF._tool_mesh_args(info, table=tier), "--poses", csv_path,
                           "--rows", rows_file, *[x for s in arms for x in ("--arm", s)], "--out", work / f"g{g:03d}"],
                          cwd=fc.REPO, log=work / f"g{g:03d}.log")
            got = parse_shots(proc.stdout)
            for s in got:   # the pictures of this pass are not kept (the check stage's pictures are the ones to read)
                if s["file"] and Path(s["file"]).is_file():
                    Path(s["file"]).unlink()
                s.pop("file", None)
            shots += got
            watch.mark(f"{mesh}: tool views {min(3 * (g + 1), len(ids))} of {len(ids)}")
        tool = tool_rows(shots, triangles)
        bad = [r for r in tool.get("whole", []) if r["tri_share"] != 0.0 or r["wrong_px"] != 0.0]
        if bad or any(len(v) != len(ids) for v in tool.values()):
            raise ValueError(f"{mesh}: the tool's view pass is not as planned (whole-mesh rows off: {len(bad)}; "
                             f"views per arm: { {k: len(v) for k, v in tool.items()} })")

    # Fold, project, answer.
    whole_us = triangles / 1000.0 * DRAW_US_PER_KTRI
    methods: Dict[str, Any] = {}
    for name, rs in rows.items():
        methods[name] = {"source": "labels", "tri_share": fold([r["tri_share"] for r in rs]),
                         "facing_share": fold([r["facing_share"] for r in rs]),
                         "hidden_px": fold([r["hidden_px"] for r in rs])}
    for name, rs in tool.items():
        if name == "whole":
            continue
        methods[name + "_tool"] = {"source": "tool", "tri_share": fold([r["tri_share"] for r in rs]),
                                   "wrong_px": fold([r["wrong_px"] for r in rs]),
                                   "fallback_views": int(sum(r["fallback"] for r in rs))}
    head_field = methods.get("field_tool", methods["field"])   # the tool's own count where it ran
    t = head_field["tri_share"]
    sav = {k: saving_us(t[k], triangles) for k in ("median", "min", "max", "p25", "p75")}
    result = {"mesh": mesh, "seed": int(seed), "triangles": triangles, "units": int(info["units"]),
              "train_views": int(ctx.p["train_views"]), "anchors": int(len(anchors)), "held_views": int(len(held.eyes)),
              "nearest_anchor_deg_median": float(np.median([r["angle_deg"] for r in near])),
              "methods": methods, "loss": loss, "atlas_metrics": rec["metrics"]["atlas"],
              "atlas_fit_seconds": rec["seconds"]["atlas"], "label_seconds": {k: v["seconds"] for k, v in ctx.out["labels"][mesh].items()},
              "train_device": rec.get("device"), "headroom_row": next(r for r in ctx.out["headroom_rows"] if r["mesh"] == mesh),
              "projection": {"draw_us_per_ktri": DRAW_US_PER_KTRI, "field_us_per_frame": FIELD_US_PER_FRAME,
                             "whole_us": whole_us, "break_even_share": break_even_share(triangles), "saving_us": sav,
                             "answer": answer(sav["median"], sav["p25"], whole_us),
                             "basis": "quick run rates (README, Where the time goes): a projection, no frame was timed"},
              "per_view": {**rows, **{k + "_tool": v for k, v in tool.items() if k != "whole"}}}
    (ctx.stage_dir / "skip_share.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    (ctx.root / "skip_share.json").write_text(json.dumps({k: v for k, v in result.items() if k != "per_view"}, indent=1),
                                              encoding="utf-8")
    (ctx.root / "skip_share.md").write_text("\n".join(report_lines(result)) + "\n", encoding="utf-8")
    return result


def _pct(v: float, nd: int = 1) -> str:
    return f"{100.0 * v:.{nd}f} %"


def report_lines(r: Dict[str, Any]) -> List[str]:
    """The short report of one mesh (plain words, simple percentages)."""
    p, m = r["projection"], r["methods"]
    lines = [f"# Idea 179 skip-share check: {r['mesh']} (a measurement aid: no frame timed, never a result)", "",
             f"{r['triangles']} triangles, {r['units']} units of 64; {r['train_views']} training views, {r['anchors']} anchors, "
             f"{r['held_views']} held-out views, seed {r['seed']}; trained on {r['train_device']}.", "",
             "Triangles NOT drawn, as a share of the mesh, per held-out view. Wrong pixels are reported only.", "",
             "| method | counted by | median | lowest view | highest view | wrong or hidden pixels (median) |",
             "|---|---|---:|---:|---:|---:|"]
    names = {"field": "trained field", "field_tool": "trained field", "ceiling": "ceiling: per-view fit of the view itself",
             "exact": "exact: every unseen unit skipped", "stored_mask": "nearest-view stored mask",
             "stored_mask_tool": "nearest-view stored mask", "table145_tool": "winner 145's table"}
    for key in ("field_tool", "field", "ceiling", "exact", "stored_mask_tool", "stored_mask", "table145_tool"):
        if key not in m:
            continue
        t = m[key]["tri_share"]
        wrong = m[key].get("wrong_px", m[key].get("hidden_px"))["median"]
        lines.append(f"| {names[key]} | {m[key]['source']} | {_pct(t['median'])} | {_pct(t['min'])} | {_pct(t['max'])} | "
                     f"{_pct(wrong, 3)} |")
    a, lo = r["atlas_metrics"], r["loss"]
    s = p["saving_us"]
    lines += ["",
              f"Of the camera-facing units the field skips {_pct(m['field']['facing_share']['median'])} (median); the "
              f"per-view fit {_pct(m['ceiling']['facing_share']['median'])}; the stored mask "
              f"{_pct(m['stored_mask']['facing_share']['median'])}.",
              f"Fit: {r['atlas_fit_seconds']:.1f} s for the atlas; loss per view {lo['anchor_views_start']:.3f} at the start, "
              f"{lo['anchor_views_fitted']:.3f} fitted (the anchors' own views), {lo['held_views_blended']:.3f} on the held-out "
              f"views with blended weights (their own fit: {lo['held_views_own_fit']:.3f}); held-out AUC "
              f"{a.get('auc_median') if a.get('auc_median') is None else round(a['auc_median'], 3)}; threshold {a['tau']:.3f}; "
              f"nearest anchor {r['nearest_anchor_deg_median']:.1f} degrees away (median).",
              "",
              f"Break-even: the field must skip {_pct(p['break_even_share'])} of this mesh ({p['field_us_per_frame']} us per "
              f"frame against {p['draw_us_per_ktri']} us per thousand triangles; whole mesh about {p['whole_us']:.0f} us).",
              f"Projected saving per frame: {s['median']:+.1f} us at the median view ({s['min']:+.1f} to {s['max']:+.1f}; "
              f"quarter marks {s['p25']:+.1f} and {s['p75']:+.1f}).",
              f"Does the field skip enough here? **{p['answer']}** (projection from the quick run's rates, not a timing)."]
    return lines


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="idea 179 skip-share check of one mesh (no frame timing; never a result)")
    ap.add_argument("--mesh", required=True)
    ap.add_argument("--seed", type=int, default=None, help="default: the gate's first seed")
    ap.add_argument("--until", choices=STAGES, default="share", help="stop after this stage")
    ap.add_argument("--no-tool-views", action="store_true", help="skip the tool's pass over every held-out view")
    ap.add_argument("--stall-seconds", type=float, default=300.0)
    a = ap.parse_args(argv)
    if os.environ.get("NOSP_ALLOW_CPU_TRAIN"):
        raise SystemExit("NOSP_ALLOW_CPU_TRAIN is set: refused (CPU training is never allowed)")
    import run_flow as RF   # the flow's stages and settings; importing it runs nothing

    if a.mesh not in RF.LARGE:
        raise SystemExit(f"{a.mesh} is not one of the gate's large meshes: {RF.LARGE}")
    seed = int(a.seed) if a.seed is not None else RF.SEEDS[0]
    if seed not in RF.SEEDS:
        raise SystemExit(f"seed {seed} is not one of the gate's seeds {RF.SEEDS}")
    # The full run's settings for this one mesh and seed; the D sweep (reported arms) is left out.
    p = dict(RF.PARAMS.resolve(False), meshes=[a.mesh], seeds=[seed], D_sweep=[])
    ctx = _Context(RF.fc.output_root(RF.IDEA, "skip_share") / a.mesh, p)
    ctx.root.mkdir(parents=True, exist_ok=True)
    watch = _Watch(a.stall_seconds)
    flow = {s.name: s for s in RF.STAGES}
    t0 = time.time()
    for i, name in enumerate(STAGES, 1):
        ctx.enter(i, name)
        watch.mark(f"{a.mesh}: stage {name}")
        if name == "share":
            r = _share_stage(ctx, RF, a.mesh, seed, watch, not a.no_tool_views)
            print("\n".join(report_lines(r)), flush=True)
        else:
            # The train stage adds a synthetic step-timing probe outside "full" (the quick run's estimate aid); this
            # check times nothing, so that one stage runs as the full run does. Every other stage runs as "skip_share":
            # no early stop is read and nothing is decided.
            ctx.mode = "full" if name == "train" else "skip_share"
            ctx.out.update(flow[name].fn(ctx) or {})
            ctx.mode = "skip_share"
        if name == a.until:
            break
    watch.mark(f"{a.mesh}: done in {time.time() - t0:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
