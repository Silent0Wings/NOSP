"""Idea 183 on the user's mesh: the curved occlusion field (the app's feature 183) and the stored mask at the field's wrong pixels.

Mirrors winning_ideas/183_curved_occlusion_statues/ (its equal_quality rule, imported read only) and idea 179 (the field:
playground/179_curved_occlusion_large_meshes/scripts and its tool, called unchanged; the settings are copied from its
configs/field.yaml, 2026-11-24). Every network stage runs on the GPU: the training refuses a CPU device (resolve_cuda), and the
check is the tool's own GPU-against-CPU comparison.

Stages (each has a time estimate in estimate.py and a time limit of twice that; a child tool passing it is stopped):
    rig     the tool's info mode: the bounds centre and radius of the mesh (the field's frame), the unit count; the training and
            held-out view files: a seeded sphere over 3 shells (3, 6, 12 unit radii) and 36 directions x 3 shells held out
    labels  the tool's labels mode, exact per-unit pixel counts, for the training and the held-out views (04_labels/)
    train   the atlas of per-view weight sets (idea 179's train_per_view, 300 steps, lr 0.05) on CUDA, its threshold on the
            validation views (never an anchor's own view), atlas.x179f.bin; the stored mask of the anchors, mask.x179m.bin
    widen   the stored mask widened to its k nearest stored views (idea 183's equal_quality rule: the smallest k whose median
            hidden-pixel share on the validation views is at or below the field's there): 07_check/<mesh>/equal.json, key "k"
            (null when no k reaches the field's wrong pixels; the widened_k key is the same value)
    check   the tool's check mode: the GPU scores against the CPU reference on 16 held-out views: 07_check/<mesh>/atlas_check.txt

Layout the app opens (the session folder, <m> = the mesh name; the app widens the stored mask at load from these files alone:
the mask carries its anchors' eyes, the centre, the radius and rho_weight, and k is in equal.json; no other file is needed):
    01_rig/<m>/rig.json                        rig_centre, unit_radius (the field's frame)
    05_views/<m>/train.csv, 05_views/<m>/held.csv  the training and the held-out camera poses
    06_train/<m>/seed1337/atlas.x179f.bin      the field (idea 179's X179FLD1 atlas, seed 1337)
    06_train/<m>/seed1337/mask.x179m.bin       the stored mask of the anchors (X179MSK1: anchor eyes, draw bits per unit)
    07_check/<m>/equal.json                    the widened mask's k (the app's 183 reads k here)
    07_check/<m>/atlas_check.txt               the GPU-against-CPU check line

Not ported: idea 179's table145 arm (it needs idea 145's tables, which exist for the tier meshes only). The app's 183 reads the
field and the stored mask; the widened mask is the mask with k nearest views, widened at run time by the app's own rule.
Quick settings (--quick): 256 training views, 32 validation, 12 held-out: wiring and rates only.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

import estimate as E
from .common import REPO, SHARED, WINNERS, Stage, StageFailed, add_paths, mesh_name_of, require_binary

FIELD_DIR = REPO / "playground" / "179_curved_occlusion_large_meshes"
TOOL_DIR = REPO / "build-variants" / "x179" / "bin"
TOOL = "nosp_x179_curved_field.exe"
EQUAL_DIR = WINNERS / "183_curved_occlusion_statues" / "scripts"

# idea 179's configs/field.yaml (fixed before any run), copied: the field, the hide budget, the views and the training
FIELD = {"cluster": 64, "D": 256, "sigma_x": 0.15, "sigma_omega": 0.35, "sigma_rho": 0.5, "rff_seed": 2026, "rho_weight": 0.25,
         "reg": 0.001, "kappa": 1.0, "budget_B": 0.0025, "p95_cap": 0.02, "p99_cap": 0.05, "width": 1024, "height": 1024,
         "zone_deg": 2.0, "shells_per_octave": 2.0, "score_pass": "vertex", "max_group": 64, "fovy": 45.0,
         "shells_units": [3.0, 6.0, 12.0], "view_seed": 20261791, "held_view_seed": 20261792, "steps": 300, "lr": 0.05,
         "max_elements": 67108864}
VIEWS = {False: {"train_views": 2048, "validation_views": 256, "held_views": 108, "check_views": 16},
         True: {"train_views": 256, "validation_views": 32, "held_views": 12, "check_views": 16}}
SEED = 1337   # idea 179's first seed; the app loads seed1337


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s: Dict[str, Any] = dict(FIELD)
    s.update(VIEWS[bool(quick)])
    s.update({"quick": bool(quick), "model": "atlas", "mask": "stored mask (k nearest views, k picked on validation views)",
              "seeds": [SEED], "base_idea": "179", "field_source": "playground/179_curved_occlusion_large_meshes/configs/field.yaml"})
    return s


def expected_files(idea: str, sess) -> List[str]:
    m = mesh_name_of(sess.mesh_src)
    return [f"01_rig/{m}/rig.json", f"05_views/{m}/train.csv", f"05_views/{m}/held.csv",
            f"06_train/{m}/seed{SEED}/atlas.x179f.bin", f"06_train/{m}/seed{SEED}/mask.x179m.bin",
            f"07_check/{m}/equal.json", f"07_check/{m}/atlas_check.txt"]


def _field():
    """Idea 179's field code, imported from its folder (read only): the field's maths, the GPU trainer, the stored mask."""
    add_paths(FIELD_DIR / "scripts", SHARED)
    import field_core as FC  # type: ignore
    return FC


def _timeout(sess, stage: str) -> float:
    return E.timeout_of(sess.idea, stage, bool(sess.settings["quick"]), int(sess.info.get("triangles", 0)), sess.settings)


def _tool_json(out: str) -> Dict[str, Any]:
    """The one JSON line the tool prints on stdout (info and labels)."""
    for line in reversed(out.splitlines()):
        if line.startswith("{"):
            return json.loads(line)
    raise StageFailed("the tool printed no result line")


def _tool_args(sess) -> List[Any]:
    s = sess.settings
    return ["--mesh", sess.mesh, "--cluster", s["cluster"], "--width", s["width"], "--height", s["height"],
            "--zone-deg", s["zone_deg"], "--shells-per-octave", s["shells_per_octave"], "--score-pass", s["score_pass"]]


def _read_rig(sess) -> Dict[str, Any]:
    m = mesh_name_of(sess.mesh_src)
    return json.loads((sess.out / "01_rig" / m / "rig.json").read_text(encoding="utf-8"))


def tau_line(tau: float, validation: int, budget: float) -> str:
    """The plain summary line for the hide threshold; budget is the share of visible pixels allowed to be hidden."""
    return (f"hide threshold tau = {tau:.4g}, set on {validation} validation views so that at most {budget * 100:.2f} % of "
            "visible pixels are hidden")


def check_summary(line: str) -> Tuple[str, bool]:
    """The one plain summary line for the tool's FIELD_CHECK line, and whether the check passed (the raw line stays in the log)."""
    diff = re.search(r"\bdiffering_units=(\d+)", line)
    ok = re.search(r"\bok=([01])\b", line)
    views = re.search(r"\bviews=(\d+)", line)
    if diff is None or ok is None or views is None:
        raise StageFailed("the tool's check line has no views, differing_units or ok field")
    n_diff = int(diff.group(1))
    if ok.group(1) == "1" and n_diff == 0:
        return f"check: the app's scoring equals the trained field on {int(views.group(1))} views (0 differing units)", True
    return f"check FAILED: {n_diff} differing units", False


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    def rig(sess) -> None:
        FC = _field()
        exe = require_binary(TOOL, TOOL_DIR)
        m = mesh_name_of(sess.mesh_src)
        info = _tool_json(sess.run([exe, "--mode", "info", "--mesh", sess.mesh, "--cluster", s["cluster"]],
                                   timeout=_timeout(sess, "rig")))
        centre = [float(v) for v in info["centre"]]
        unit = float(info["radius"])
        if not unit > 0.0:
            raise StageFailed("the mesh has no extent: the field's frame needs a bounding radius")
        shells = [float(k) * unit for k in s["shells_units"]]
        train = FC.split_shell_views(int(s["train_views"]), shells, centre, 1.0, int(s["view_seed"]))
        held = FC.split_shell_views(int(s["held_views"]), shells, centre, 1.0, int(s["held_view_seed"]))
        d5 = sess.stage_dir(f"05_views/{m}")
        FC.write_views_csv(d5 / "train.csv", train, centre, float(s["fovy"]))
        FC.write_views_csv(d5 / "held.csv", held, centre, float(s["fovy"]))
        d1 = sess.stage_dir(f"01_rig/{m}")
        rig_doc = {"rig_centre": centre, "unit_radius": unit, "units": int(info["units"]), "triangles": int(info["triangles"]),
                   "shell_distances": shells, "fovy": float(s["fovy"]),
                   "rule": "idea 179: the bounds centre and radius of the tool's info mode; views on 3 shells (idea 179's rule)"}
        (d1 / "rig.json").write_text(json.dumps(rig_doc, indent=1), encoding="utf-8")
        sess.info["units"] = int(info["units"])
        sess.log(f"rig: {info['units']} units ({info['triangles']} triangles), centre {centre}, radius {unit:.6g}; "
                 f"{len(train)} training and {len(held)} held-out views")

    def labels(sess) -> None:
        FC = _field()
        exe = require_binary(TOOL, TOOL_DIR)
        m = mesh_name_of(sess.mesh_src)
        rig = _read_rig(sess)
        d = sess.stage_dir(f"04_labels/{m}")
        for which, count in (("train", int(s["train_views"])), ("held", int(s["held_views"]))):
            sess.set_fraction(0.0 if which == "train" else 0.5)
            out = sess.run([exe, "--mode", "labels", *_tool_args(sess), "--poses", sess.out / "05_views" / m / f"{which}.csv",
                            "--out", d / which], timeout=_timeout(sess, "labels"))
            j = _tool_json(out)
            if int(j["views"]) != count or int(j["units"]) != int(rig["units"]) or not float(j["mean_covered_pixels"]) > 0:
                raise StageFailed(f"{which} labels are not as planned: {j}")
            sess.log(f"labels {which}: {count} views, {j['units']} units, mean covered pixels {float(j['mean_covered_pixels']):.0f}")
        sess.set_fraction(1.0)

    def train(sess) -> None:
        FC = _field()
        import field_train_gpu as TG  # type: ignore
        import stored_mask as SM  # type: ignore
        dev = TG.resolve_cuda()   # CUDA or an error: the field never trains on the CPU (owner rule)
        m = mesh_name_of(sess.mesh_src)
        rig = _read_rig(sess)
        centre, unit = np.asarray(rig["rig_centre"], np.float64), float(rig["unit_radius"])
        d_lab = sess.out / "04_labels" / m
        train_eyes = FC.read_views_csv(sess.out / "05_views" / m / "train.csv")
        train = FC.read_labels(d_lab / "train", train_eyes)
        xn = FC.normalized_points(train.points, centre, unit)
        omega, rho = FC.view_terms(train.eyes, centre, unit)
        anchors, val = FC.split_anchor_validation(len(train.eyes), int(s["validation_views"]), SEED)
        cap = int(s["max_elements"])
        rff = FC.train_sample_rff(int(s["D"]), float(s["sigma_x"]), float(s["sigma_omega"]), float(s["sigma_rho"]), int(s["rff_seed"]))
        a_omega, a_rho = omega[anchors], rho[anchors]
        sess.log(f"training the atlas on {dev.get('device_name', 'cuda')}: {len(anchors)} anchors, {len(val)} validation views, "
                 f"{int(rig['units'])} units, {int(s['steps'])} steps")
        W, r = TG.train_per_view(xn, rff, a_omega, a_rho, train.pixels[anchors], train.flags[anchors], reg=float(s["reg"]),
                                 kappa=float(s["kappa"]), steps=int(s["steps"]), lr=float(s["lr"]), device_info=dev,
                                 max_elements=cap)
        mdl = FC.FieldModel(FC.KIND_ATLAS, rff, 0.0, centre, unit, int(rig["units"]), FC.units_hash(train.points),
                            float(s["rho_weight"]), float(a_rho.min()), float(a_rho.max()))
        mdl.anchors = train.eyes[anchors].astype(np.float32)
        mdl.weights = W
        f_val = TG.scores_cuda(xn, rff, mdl.weights_for(train.eyes[val]), omega[val], rho[val], device_info=dev, max_elements=cap)
        mdl.tau, tau_stats = FC.select_tau(list(f_val.astype(np.float64)), [train.pixels[v].astype(np.float64) for v in val],
                                           float(s["budget_B"]), float(s["p95_cap"]), float(s["p99_cap"]))
        d = sess.stage_dir(f"06_train/{m}/seed{SEED}")
        FC.write_field(d / "atlas.x179f.bin", mdl)
        sub = FC.Labels(train.units, train.pixels[anchors], train.flags[anchors], train.eyes[anchors])
        SM.write(d / "mask.x179m.bin", sub, centre, unit, float(s["rho_weight"]))
        np.save(d / "validation_scores.npy", f_val.astype(np.float32))
        np.save(d / "validation_rows.npy", np.asarray(val, np.int64))
        record = {"device": dev.get("device"), "device_name": dev.get("device_name"), "seconds_atlas": float(r["seconds"]),
                  "anchors": int(len(anchors)), "validation": int(len(val)), "tau": float(mdl.tau), "tau_stats": tau_stats}
        (d / "train.json").write_text(json.dumps(record, indent=1, default=str), encoding="utf-8")
        sess.info["summary"] = [tau_line(float(mdl.tau), len(val), float(s["budget_B"]))]
        sess.log(f"atlas trained in {r['seconds']:.1f} s on {dev.get('device')}; tau {mdl.tau:.4g}")

    def widen(sess) -> None:
        FC = _field()
        import stored_mask as SM  # type: ignore
        add_paths(EQUAL_DIR)
        import equal_quality as EQ  # type: ignore  (winner 183's rule, read only)
        m = mesh_name_of(sess.mesh_src)
        rig = _read_rig(sess)
        centre, unit = np.asarray(rig["rig_centre"], np.float64), float(rig["unit_radius"])
        d = sess.out / "06_train" / m / f"seed{SEED}"
        train_eyes = FC.read_views_csv(sess.out / "05_views" / m / "train.csv")
        train = FC.read_labels(sess.out / "04_labels" / m / "train", train_eyes)
        anchors, val = FC.split_anchor_validation(len(train.eyes), int(s["validation_views"]), SEED)
        f_val = np.load(d / "validation_scores.npy").astype(np.float64)
        omega, rho = FC.view_terms(train.eyes, centre, unit)
        tri = train.units["tri_count"].astype(np.float64)
        # the field's hidden-pixel share on the validation views (its own threshold, per view: 179's cut)
        field_hidden = [EQ.cut_at_hidden_px(f_val[i], train.pixels[v].astype(np.float64), tri, float(s["budget_B"]))["hidden_px"]
                        for i, v in enumerate(val)]
        target = float(np.median(field_hidden))
        sub = FC.Labels(train.units, train.pixels[anchors], train.flags[anchors], train.eyes[anchors])
        draw = SM.build(sub)   # (K, U): a unit is drawn when its stored view saw it
        a_omega, a_rho = omega[anchors], rho[anchors]
        order = EQ.nearest_order(a_omega, a_rho, omega[val], rho[val], float(s["rho_weight"]), max(EQ.KS))
        curve = EQ.medians(EQ.mask_curve(draw, order, train.pixels[val], tri))
        by_k = {k: curve[k]["hidden_px_median"] for k in sorted(curve)}
        k_pick = EQ.pick_k(by_k, target)
        doc = {"k": k_pick, "widened_k": k_pick, "field_hidden_px_median_on_validation": target, "hidden_px_median_by_k": by_k,
               "rule": "winner 183 equal_quality: the smallest k whose median hidden-pixel share on the validation views is at or "
                       "below the field's; None when no k reaches it (the widest stored mask is then the reported one)"}
        (sess.stage_dir(f"07_check/{m}") / "equal.json").write_text(json.dumps(doc, indent=1, default=str), encoding="utf-8")
        sess.info["summary"] = list(sess.info.get("summary", [])) + [
            f"stored mask widened to k = {k_pick} nearest views" if k_pick is not None else
            "no widened stored mask reaches the field's wrong pixels on the validation views (reported as such)"]
        sess.log(f"widened mask: field hidden px {target:.4%} on validation; k = {k_pick}")

    def check(sess) -> None:
        exe = require_binary(TOOL, TOOL_DIR)
        m = mesh_name_of(sess.mesh_src)
        d = sess.stage_dir(f"07_check/{m}")
        model = sess.out / "06_train" / m / f"seed{SEED}" / "atlas.x179f.bin"
        out = sess.run([exe, "--mode", "check", *_tool_args(sess), "--poses", sess.out / "05_views" / m / "held.csv",
                        "--model", model, "--max-views", int(s["check_views"])], ok_codes=(0, 1), timeout=_timeout(sess, "check"))
        lines = [ln for ln in out.splitlines() if "FIELD_CHECK" in ln]
        if len(lines) != 1:
            raise StageFailed(f"the tool's check printed {len(lines)} FIELD_CHECK lines, expected one")
        line = lines[0].strip()
        (d / "atlas_check.txt").write_text(line + "\n", encoding="utf-8")
        sess.log(f"the tool's check line (full): {line}")
        text, passed = check_summary(line)
        sess.info["summary"] = list(sess.info.get("summary", [])) + [text]
        if not passed:
            raise StageFailed(text)

    # every stage is watched: the train and widen stages run in this process, and the runner's watchdog ends a session whose
    # stage passes its limit (estimate times two) even when the stage is inside a native call
    return [Stage("rig", rig, watch=True), Stage("labels", labels, watch=True), Stage("train", train, watch=True),
            Stage("widen", widen, watch=True), Stage("check", check, watch=True)]
