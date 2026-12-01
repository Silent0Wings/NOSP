"""Winner 231 on the user's own splat scene: one cache that gives the cells to draw and the stop level, and a check.

Winner 231 keys ONE cache by where the camera is; a hit gives both the cells to draw and the pixel stop level, and on a miss
two tree models answer for the camera's zone and the answer is stored. This session prepares that cache and the models for
one scene with the winner's own tool (nosp_x231_splat_onion.exe) and the winner's own policy code (idea 231's flow, read
only, called stage by stage with this scene in place of its four recorded scenes):

    scene   checks the .ksplat, decodes it, and sets the scene's frame (the same rule as the 232 entry)
    views   new seeded centre-looking views in three distance bands: calibration views, then training views
    truth   the cells, each view's picture quality at each of the eight stop levels, and which cells each view needs
    policy  the winner's own policy stage: tree fits (CPU), the small network (GPU), the zones, the cache layers, the
            calibration and the forced-route checks; writes 01_policy/<name>/frame.txt, onion.bin and model.bin, the
            three files the app reads
    check   renders the calibration views with the best constant level and with winner 231's rule, and reports quality

Needs: the tree libraries (scikit-learn 1.6.1, LightGBM 4.6.0). The app's training setup installs them (since 2026-12-01);
a developer checkout also has them in tools/tabular/.venv. Without them the session stops in the policy stage and says so
(winner 231 has no rule without its trees).
The network is trained on the GPU by this session's own Python; it is never trained on the CPU.

Not measured here: speed. The recorded speed of winner 231 is for its four scenes (winning_ideas/231_.../GRADUATION.md).
Device: renders and tree fits on the CPU, the network on the GPU, as the winner's own run did.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Sequence

from . import x232
from .common import REPO, Stage, StageFailed, add_paths, mesh_name_of, sha256_of

PLAYGROUND = REPO / "playground"
IDEA_231 = PLAYGROUND / "231_splat_single_onion_cache"   # the same files as winning_ideas/231_...; this copy sits beside its helpers
FLOW = IDEA_231 / "scripts" / "run_flow.py"
CONFIG = IDEA_231 / "configs" / "splat_onion.json"
TABULAR = REPO / "tools" / "tabular" / ".venv" / "Scripts" / "python.exe"
MODULE = "nosp_idea231_flow"
COUNTS = {False: {"train": 384, "calib": 48, "res": 512, "tree_cap": 1000000, "min_own": 2, "infer_calls": 50,
                  "net_max_steps": 4000},
          True: {"train": 96, "calib": 12, "res": 256, "tree_cap": 20, "min_own": 1, "infer_calls": 20,
                 "net_max_steps": 300}}
LIMIT_S = {"truth": 3 * 3600.0, "policy": 6 * 3600.0, "check": 3600.0}   # hard limits of the winner's tool calls


def _cfg() -> Dict[str, Any]:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s: Dict[str, Any] = dict(COUNTS[bool(quick)])
    cfg = _cfg()
    s.update({"quick": bool(quick), "model": "one cache for cells and stop level + two tree models (CPU) + a small network (GPU)",
              "base_idea": "230", "seeds": [], "ladder": cfg["ladder"], "level_db": cfg["quality"]["level_db"],
              "recorded_in": "winning_ideas/231_splat_single_onion_cache/GRADUATION.md"})
    return s


def configure(s: Dict[str, Any], idea: str, args, mesh_src: Path, sessions_dir: Path) -> None:
    """The scene's splat count (the .ksplat header), as the 232 entry: the time estimate scales with it."""
    x232.configure(s, idea, args, mesh_src, sessions_dir)


def expected_files(idea: str, sess) -> List[str]:
    """The three files the app reads from this session."""
    m = mesh_name_of(sess.mesh_src)
    return [f"01_policy/{m}/frame.txt", f"01_policy/{m}/onion.bin", f"01_policy/{m}/model.bin"]


def _flow():
    """Idea 231's flow as a module (read only). Its module code only reads its config and builds its pipeline object."""
    if MODULE in sys.modules:
        return sys.modules[MODULE]
    if not FLOW.is_file():
        raise StageFailed(f"winner 231's flow is missing: {FLOW}")
    add_paths(PLAYGROUND / "_shared", IDEA_231 / "scripts", PLAYGROUND / "230_splat_cells_view_stop" / "scripts",
              PLAYGROUND / "220_opacity_stop_real_scenes" / "scripts",
              PLAYGROUND / "219_constant_splat_cutoff_real_scenes" / "scripts", REPO / "tools" / "runq")
    spec = importlib.util.spec_from_file_location(MODULE, FLOW)
    if spec is None or spec.loader is None:
        raise StageFailed(f"cannot load winner 231's flow at {FLOW}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(MODULE, None)
        raise
    module.TRAINING = Path(sys.executable)   # the network trains on the GPU with this session's own Python
    python = x232.tree_python()               # the trees: this Python when it has the tree libraries, else tools/tabular
    if python is not None:
        module.TABULAR = python
    return module


def _scene_record(sess) -> Dict[str, Any]:
    """This scene in the form of the winner's scene records (name, file, camera frame)."""
    frame = x232._frame_of(sess)
    return {"name": mesh_name_of(sess.mesh_src), "file": str(sess.mesh), "look_at": frame["look_at"], "up": frame["up"],
            "position": frame["demo_pos"]}


def _views_record(sess) -> Dict[str, Any]:
    d = sess.out / "02_views" / mesh_name_of(sess.mesh_src)
    rec: Dict[str, Any] = {}
    for name in ("calib", "train"):
        path = d / f"{name}.csv"
        if not path.is_file():
            raise StageFailed(f"the {name} view list is missing: {path}")
        rec[name] = {"path": str(path), "count": int(sess.settings[name]), "sha256": sha256_of(path)}
    return rec


def _context(sess, stage: str, out: Dict[str, Any]) -> Any:
    """What the winner's stage bodies read from their run: the mode, the stage folder, the sizes, earlier outputs."""
    frame = x232._frame_of(sess)
    s = sess.settings
    p = {"res": int(s["res"]), "cells_depth": int(frame["cells_depth"]), "train": int(s["train"]), "calib": int(s["calib"]),
         "tree_cap": int(s["tree_cap"]), "min_own": int(s["min_own"]), "infer_calls": int(s["infer_calls"]),
         "net_max_steps": int(s["net_max_steps"])}
    return SimpleNamespace(mode="full", stage_dir=sess.stage_dir(stage), p=p, out=out, root=sess.out, metrics={})


def _bind(F, sess, stage: str) -> None:
    """Points the winner's scene and view lookups at this session's one scene, and sets the tool's time limit."""
    sc = _scene_record(sess)
    views = _views_record(sess)
    F._scene_or_none = lambda mode, slot: sc if int(slot) == 0 else None
    F._require_views = lambda ctx, name: views
    F._slot_out = lambda ctx, prefix, name: ctx.out[f"{prefix}_slot_0"]
    F._STAGE["deadline"] = time.time() + LIMIT_S[stage]


def _call(sess, what: str, fn, *args):
    """Runs one of the winner's stage bodies; its own failure types become this session's stage failure."""
    F = _flow()
    try:
        return fn(*args)
    except (F.fc.StepFailed, F.Incomplete) as exc:
        raise StageFailed(f"{what}: {exc}") from exc


def _truth(sess) -> None:
    """The cells, each view at the eight stop levels, and the cells each view needs (the winner's own truth stage)."""
    F = _flow()
    _bind(F, sess, "truth")
    ctx = _context(sess, "03_truth", {})
    out = _call(sess, "truth", F.body_truth_slot, ctx, 0)["truth_slot_0"]
    (sess.out / "03_truth" / "truth.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    sess.log(f"truth: {out['cells']} cells; every view rendered at the eight stop levels with the cells it needs")


def _policy(sess) -> None:
    """The winner's own policy stage on this scene, then the three files the app reads."""
    if x232.tree_python() is None:
        raise StageFailed("the tree libraries (scikit-learn 1.6.1, LightGBM 4.6.0) are not installed; install the training "
                          "dependencies again (winner 231 cannot be prepared without its tree models)")
    F = _flow()
    _bind(F, sess, "policy")
    m = mesh_name_of(sess.mesh_src)
    truth = json.loads((sess.out / "03_truth" / "truth.json").read_text(encoding="utf-8"))
    ctx = _context(sess, "04_work", {"truth_slot_0": truth})
    pol = _call(sess, "policy", F.body_policy_slot, ctx, 0)["policy_slot_0"]
    d = sess.stage_dir(f"01_policy/{m}")
    shutil.copyfile(pol["onion"], d / "onion.bin")
    shutil.copyfile(pol["model"], d / "model.bin")
    f = x232._frame_of(sess)
    (d / "frame.txt").write_text(" ".join(f"{float(x):.9g}" for x in (*f["look_at"], *f["up"], *f["demo_pos"])) +
                                 f" {int(f['cells_depth'])} {int(f['splats'])}\n", encoding="utf-8")
    keep = {k: pol[k] for k in ("scene", "cells", "const_best", "contrib_eps", "policy", "onion", "model", "net",
                                "mask_family", "level_family", "level_margin", "onion_entries", "calibration_clean",
                                "layers", "model_ok", "net_ok", "route_checks", "infer_ns_median", "memory_mb")}
    (sess.out / "04_work" / "policy.json").write_text(json.dumps(keep, indent=1, default=float), encoding="utf-8")
    # the large truth arrays are not needed after the policy is written; the app rebuilds the same cells at load
    for extra in (sess.out / "03_truth" / m).rglob("*.f32"):
        extra.unlink()
    ns = pol["infer_ns_median"]
    routes = pol["route_checks"]
    lines = [f"best constant stop level of this scene: {pol['const_best']['level']:g}",
             f"cache: {pol['onion_entries']} entries; cell model: {pol['mask_family']}; level model: {pol['level_family']} "
             f"(margin {pol['level_margin']:.2f})",
             f"one cache lookup takes {float(ns.get('onion_lookup', float('nan'))):.0f} ns; the tree models on a miss "
             f"{float(ns.get('zone_rf', float('nan'))) / 1000.0:.1f} us (forest) and {float(ns.get('zone_gbt', float('nan'))) / 1000.0:.1f} us "
             "(boosted), on the CPU (median)",
             f"forced-route checks passed: {sum(1 for c in routes if c['passed'])} of {len(routes)}; calibration clean: "
             f"{'yes' if pol['calibration_clean'] else 'no (a setting fell back to its safe value; see 04_work/policy.json)'}"]
    sess.info["const_level"] = float(pol["const_best"]["level"])
    sess.info["summary"] = list(sess.info.get("summary", [])) + lines
    for line in lines:
        sess.log(line)


def _check(sess) -> None:
    """The calibration views with the best constant level and with winner 231's rule: their quality, as measured."""
    F = _flow()
    _bind(F, sess, "check")
    m = mesh_name_of(sess.mesh_src)
    pol = json.loads((sess.out / "04_work" / "policy.json").read_text(encoding="utf-8"))
    ctx = _context(sess, f"05_check/{m}", {})
    sc = _scene_record(sess)
    frame = x232._frame_of(sess)
    calib = _views_record(sess)["calib"]["path"]
    out = Path(ctx.stage_dir) / "quality.csv"
    const_level = float(pol["const_best"]["level"])
    args = F._scene_args(ctx, sc) + F._cells_args(ctx) + [
        "--views", calib, "--policy", pol["policy"], "--onion", pol["onion"], "--model", pol["model"], "--net", pol["net"],
        "--arm", "full=none", "--arm", f"const_best=stop:{const_level:.9g}", "--arm", "onion=onion",
        "--quality-out", str(out), "--bad-level", f"{float(F.BAD_LEVEL):.9g}"]
    _call(sess, "check", F._run_tool, args, out.with_suffix(".log"))
    rows = x232._rows(out)
    level_db = float(_cfg()["quality"]["level_db"])
    n = int(sess.settings["calib"])
    lines: List[str] = []
    doc: Dict[str, Any] = {"views": n, "level_db": level_db, "arms": {}}
    for arm, who in (("const_best", "best constant level"), ("onion", "winner 231's rule")):
        mine = [r for r in rows if r["arm"] == arm and r.get("ok", "").strip() == "1"]
        ps = sorted(float(r["psnr_vs_full"]) for r in mine)
        if len(ps) != n:
            raise StageFailed(f"the check holds {len(ps)} rows of arm {arm}, expected {n}")
        at = sum(1 for p in ps if p >= level_db)
        walked = sorted(float(r["splats_walked"]) / float(frame["splats"]) for r in mine)
        doc["arms"][arm] = {"worst_db": ps[0], "median_db": ps[len(ps) // 2], "views_at_level": at,
                            "median_splats_walked_share": walked[len(walked) // 2]}
        lines.append(f"check on {n} calibration views, {who}: worst {ps[0]:.2f} dB, median {ps[len(ps) // 2]:.2f} dB, "
                     f"{at} of {n} at {level_db:g} dB or more; splats walked {100.0 * walked[len(walked) // 2]:.0f} % (median)")
    (Path(ctx.stage_dir) / "check.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    lines.append("speed is not measured here; the calibration views also chose the settings, so this is a wiring check, not a result")
    sess.info["summary"] = list(sess.info.get("summary", [])) + lines
    for line in lines:
        sess.log(line)


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    """Five stages. Scene and views are the 232 entry's; truth, policy and check call the winner's own code in this
    process, so they are watched."""
    return [Stage("scene", x232._scene), Stage("views", x232._views), Stage("truth", _truth, watch=True),
            Stage("policy", _policy, watch=True), Stage("check", _check, watch=True)]
