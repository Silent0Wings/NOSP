"""Winner 232 on the user's own splat scene: the scene's cells, a stop level per view (a zone cache), and a check.

Winner 232 skips the splat cells outside the view (an exact box test, nothing to prepare) and gives each view its own pixel
stop level from a zone cache, with level trees on a cache miss. This session prepares the stop levels for one scene with the
winner's own tool (idea 230's nosp_x230_splat_cells.exe, read only) and the winner's own Python helpers (read only):

    scene   checks the .ksplat, decodes it, and sets the scene's frame: the look-at point is the middle of the scene's
            bounds, up is (0, -1, 0) (the usual capture up), and the demo camera sits two robust radii away, 20 degrees up
    views   new seeded centre-looking views in three distance bands: calibration views, then training views (2 degrees apart)
    truth   the cells, and the picture quality of each view at each of the eight stop levels (CPU renders, the slow stage)
    policy  the loosest safe level per view (30 dB), the best constant level of the scene, the zone cache, and the level
            model; writes 01_policy/<name>/policy.bin and frame.txt, the two files the app reads
    check   renders the calibration views with the best constant and with winner 232's rule, and reports their quality

Level model on a cache miss: the winner fits a random forest and boosted trees (scikit-learn 1.6.1, LightGBM 4.6.0, on the
CPU, as the winner's run did). The app's training setup installs those libraries (since 2026-12-01); a developer checkout
also has them in tools/tabular/.venv. When neither has them (an older training setup), a cache miss uses the scene's best
constant level instead (one-leaf tree), and the summary says so.

Not measured here: speed. The recorded speed of winner 232 is for its four scenes (winning_ideas/232_.../GRADUATION.md).
Device: the renders and the tree fits run on the CPU, as the winner's own run did; no network is trained or run.
"""
from __future__ import annotations

import csv
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .common import REPO, WINNERS, Stage, StageFailed, add_paths, mesh_name_of, require_binary
from .x220 import check_ksplat

WINNER = "232"   # the winner this module prepares; x238 loads a second copy of this module with its own values
IDEA_232 = WINNERS / "232_splat_frustum_cells_view_stop"
CONFIG = IDEA_232 / "configs" / "frustum_view_stop.json"
PARENT_SCRIPTS = REPO / "playground" / "230_splat_cells_view_stop" / "scripts"
TOOL_DIR = REPO / "build-variants" / "x230" / "bin"
TOOL = "nosp_x230_splat_cells.exe"
TABULAR = REPO / "tools" / "tabular" / ".venv" / "Scripts" / "python.exe"
UP = (0.0, -1.0, 0.0)          # the usual splat-capture up (y down), as the app's own-scene rule of feature 220
DEMO_RADII = 2.0               # demo camera distance in robust radii, as feature 220's own-scene rule
DEMO_ELEV_DEG = 20.0           # demo camera height above the ground plane
MAX_DEPTH = 12                 # 4096 cells, the record's count
MIN_SPLATS_PER_CELL = 16
# the record's view guard rejects foggy or nearly empty views of its four scenes; an unknown scene gets a loose guard
GUARD = {"res": 128, "fog_share": 1.0, "fog_depth_frac": 0.15, "min_filled_share": 0.02, "max_boxes": 1000}
COUNTS = {False: {"train": 384, "calib": 48, "res": 512, "tree_cap": 200},
          True: {"train": 24, "calib": 6, "res": 256, "tree_cap": 20}}


def _cfg() -> Dict[str, Any]:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s: Dict[str, Any] = dict(COUNTS[bool(quick)])
    s.update({"quick": bool(quick), "model": "zone cache of stop levels + level trees (CPU, as the record)",
              "base_idea": "230", "seeds": [], "ladder": _cfg()["ladder"], "level_db": _cfg()["quality"]["level_db"],
              "recorded_in": f"winning_ideas/{IDEA_232.name}/GRADUATION.md"})
    return s


def configure(s: Dict[str, Any], idea: str, args, mesh_src: Path, sessions_dir: Path) -> None:
    """Puts the scene's splat count in the settings (the .ksplat header, bytes 16 to 19): the time estimate scales with it."""
    s["splats"] = 0
    if str(mesh_src).lower().endswith(".ksplat") and Path(mesh_src).is_file():
        with open(mesh_src, "rb") as fh:
            head = fh.read(20)
        if len(head) == 20:
            s["splats"] = int.from_bytes(head[16:20], "little")


def expected_files(idea: str, sess) -> List[str]:
    """The two files the app reads from this session."""
    m = mesh_name_of(sess.mesh_src)
    return [f"01_policy/{m}/frame.txt", f"01_policy/{m}/policy.bin"]


def _vec(xs: Sequence[float]) -> str:
    return ",".join(f"{float(x):.9g}" for x in xs)


def _base(sess, frame: Dict[str, Any], *, radius: Optional[float] = None) -> List[Any]:
    """The tool's scene arguments (the winner's own, with this scene's frame)."""
    args: List[Any] = [require_binary(TOOL, TOOL_DIR), "--scene", sess.mesh, "--res", int(sess.settings["res"]),
                       "--look-at", _vec(frame["look_at"]), "--up", _vec(frame["up"]), "--demo-pos", _vec(frame["demo_pos"]),
                       "--rot-order", "wxyz", "--colour", "display", "--max-keys", int(_cfg()["max_tile_keys"])]
    if radius is not None:
        args += ["--robust-radius", f"{float(radius):.9g}"]
    return args


def _rows(path: Path) -> List[Dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _frame_of(sess) -> Dict[str, Any]:
    return json.loads((sess.out / "00_scene" / mesh_name_of(sess.mesh_src) / "frame.json").read_text(encoding="utf-8"))


def depth_for(splats: int) -> int:
    """The cell depth: 4096 cells when the scene has 16 splats per cell or more, fewer cells for a small scene."""
    depth = MAX_DEPTH
    while depth > 1 and splats < MIN_SPLATS_PER_CELL * (1 << depth):
        depth -= 1
    return depth


def demo_position(centre: Sequence[float], radius: float) -> List[float]:
    """The demo camera: DEMO_RADII robust radii from the centre along +x, DEMO_ELEV_DEG up (up is -y)."""
    d = DEMO_RADII * float(radius)
    e = math.radians(DEMO_ELEV_DEG)
    return [float(centre[0]) + d * math.cos(e), float(centre[1]) - d * math.sin(e), float(centre[2])]


def _scene(sess) -> None:
    """Checks the file, decodes it twice (bounds, then the robust radius about their middle) and writes the frame."""
    if not sess.mesh.is_file():
        raise StageFailed(f"the splat scene file is missing: {sess.mesh}")
    header = check_ksplat(sess.mesh)
    m = mesh_name_of(sess.mesh_src)
    d = sess.stage_dir(f"00_scene/{m}")
    first = {"look_at": [0.0, 0.0, 0.0], "up": list(UP), "demo_pos": [0.0, 0.0, 1.0]}
    sess.run(_base(sess, first) + ["--decode-report", d / "decode_bounds.json"])
    rep = json.loads((d / "decode_bounds.json").read_text(encoding="utf-8"))
    if int(rep.get("non_finite_values", 0)) != 0:
        raise StageFailed(f"the scene holds {rep['non_finite_values']} values that are not finite")
    lo, hi = rep["bounds_3sigma_min"], rep["bounds_3sigma_max"]
    centre = [0.5 * (float(lo[k]) + float(hi[k])) for k in range(3)]
    second = {"look_at": centre, "up": list(UP), "demo_pos": [centre[0], centre[1], centre[2] + 1.0]}
    sess.set_fraction(0.4)
    sess.run(_base(sess, second) + ["--decode-report", d / "decode_radius.json"])
    radius = float(json.loads((d / "decode_radius.json").read_text(encoding="utf-8"))["robust_radius"])
    if not (radius > 0.0 and math.isfinite(radius)):
        raise StageFailed("the scene's robust radius is not a positive number")
    splats = int(rep["decoded_splats"])
    frame = {"look_at": centre, "up": list(UP), "demo_pos": demo_position(centre, radius), "robust_radius": radius,
             "splats": splats, "cells_depth": depth_for(splats)}
    if splats < 4 * (1 << frame["cells_depth"]):
        raise StageFailed(f"the scene has only {splats} splats: too few for cells")
    (d / "frame.json").write_text(json.dumps(frame, indent=1), encoding="utf-8")
    text = (f"scene: {sess.mesh_src.name}, {header['splats']} splats; frame: look-at the middle of the bounds, up (0, -1, 0), "
            f"demo camera {DEMO_RADII:g} robust radii away ({DEMO_RADII * radius:.4g}), {DEMO_ELEV_DEG:g} degrees up; "
            f"{1 << frame['cells_depth']} cells")
    sess.info["summary"] = [text]
    sess.log(text)


def _views(sess) -> None:
    """Seeded centre-looking views in the record's three distance bands: calibration views, then training views."""
    cfg = _cfg()
    vcfg = cfg["views"]
    m = mesh_name_of(sess.mesh_src)
    frame = _frame_of(sess)
    d = sess.stage_dir(f"02_views/{m}")
    bands = ",".join(f"{float(b):.9g}" for b in vcfg["bands"])
    done: List[Path] = []
    for i, name in enumerate(("calib", "train")):
        sess.set_fraction(i / 2.0)
        out = d / f"{name}.csv"
        dumps = d / "dumps" / name
        dumps.mkdir(parents=True, exist_ok=True)
        rec = vcfg[name]
        args = _base(sess, frame, radius=frame["robust_radius"]) + [
            "--emit-views", out, "--count", int(sess.settings[name]), "--seed", int(rec["seed"]),
            "--id-base", int(rec["id_base"]), "--set", name, "--bands", bands,
            "--elev-band", f"{float(vcfg['elev_band_deg']):.9g}", "--elev-min", f"{float(vcfg['elev_min_deg']):.9g}",
            "--guard-res", int(GUARD["res"]), "--guard-fog-share", f"{GUARD['fog_share']:.9g}",
            "--guard-fog-depth", f"{GUARD['fog_depth_frac']:.9g}", "--guard-filled", f"{GUARD['min_filled_share']:.9g}",
            "--guard-boxes", int(GUARD["max_boxes"]), "--emit-log", d / f"{name}_candidates.csv", "--emit-dump-dir", dumps]
        if done:
            avoid = d / f"avoid_{name}.csv"
            shutil.copyfile(done[0], avoid)
            args += ["--avoid", avoid, "--min-angle", f"{float(vcfg['min_angle_deg']):.9g}"]
        sess.run(args)
        got = len(_rows(out))
        if got != int(sess.settings[name]):
            raise StageFailed(f"the tool wrote {got} {name} views, expected {sess.settings[name]}")
        shutil.rmtree(dumps, ignore_errors=True)  # the guard pictures are not needed after the views are chosen
        done.append(out)
    sess.log(f"views: {sess.settings['calib']} calibration and {sess.settings['train']} training views written")


def _truth(sess) -> None:
    """The cells (with the tool's reorder check) and each view's picture quality at each stop level."""
    cfg = _cfg()
    m = mesh_name_of(sess.mesh_src)
    frame = _frame_of(sess)
    views = sess.out / "02_views" / m
    d = sess.stage_dir(f"03_truth/{m}")
    base = _base(sess, frame) + ["--cells-depth", int(frame["cells_depth"])]
    sess.run(base + ["--cells-out", d / "cells.json", "--views", views / "calib.csv", "--reorder-check-out", d / "reorder.txt",
                     "--arm", "full=none"])
    kv = dict(line.split("=", 1) for line in (d / "reorder.txt").read_text(encoding="utf-8").split() if "=" in line)
    if float(kv.get("psnr_min", "nan")) < 60.0 or math.isnan(float(kv.get("psnr_min", "nan"))):
        raise StageFailed(f"the cell order changes the picture (reorder check: {kv})")
    (d / "cells.json").unlink(missing_ok=True)  # large (the splat order); the app rebuilds the same cells at load
    ladder = ",".join(f"{float(v):.9g}" for v in cfg["ladder"])
    for i, split in enumerate(("calib", "train")):
        sess.set_fraction(0.05 + 0.95 * (0.0 if i == 0 else float(sess.settings["calib"]) /
                                         float(sess.settings["calib"] + sess.settings["train"])))
        out = d / f"truth_{split}"
        out.mkdir(parents=True, exist_ok=True)
        sess.run(base + ["--views", views / f"{split}.csv", "--ladder", ladder, "--truth-out", out, "--truth-cellfeat", "0"])
        rows = _rows(out / "truth.csv")
        if len(rows) != int(sess.settings[split]) or any(r.get("ok", "").strip() != "1" for r in rows):
            raise StageFailed(f"the {split} truth rows are incomplete ({len(rows)} rows)")
        for extra in out.glob("*.f32"):
            extra.unlink()
    sess.log("truth: every view rendered at the eight stop levels")


def _load_truth(d: Path, rungs: int):
    import numpy as np
    rows = _rows(d / "truth.csv")
    return {"view_id": np.array([int(r["view_id"]) for r in rows], dtype=np.int64),
            "key": np.array([int(r["key"]) for r in rows], dtype=np.uint32),
            "feat": np.array([[float(r[f"f{i}"]) for i in range(8)] for r in rows], dtype=np.float64),
            "psnr": np.array([[min(200.0, float(r[f"psnr_{i}"])) for i in range(rungs)] for r in rows], dtype=np.float64)}


def tree_python() -> Optional[Path]:
    """The Python that fits the trees: this session's own when it has the tree libraries (the app's training setup installs
    them), else the developer's tree-library environment (tools/tabular/.venv), else None."""
    probe = subprocess.run([sys.executable, "-I", "-c", "import sklearn, lightgbm"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=120, creationflags=0x08000000 if os.name == "nt" else 0)
    if probe.returncode == 0:
        return Path(sys.executable)
    return TABULAR if TABULAR.is_file() else None


def _fit_trees(sess, cfg: Dict[str, Any], truth: Path, models: Path) -> Optional[str]:
    """Runs the winner's own fit script in the tabular environment. Returns None when it ran, else why it did not."""
    if os.environ.get("NOSP_X232_NO_TREES") == "1":
        return "switched off by NOSP_X232_NO_TREES"
    python = tree_python()
    if python is None:
        return "the tree libraries (scikit-learn, LightGBM) are not installed (install the training dependencies again)"
    cap = int(sess.settings["tree_cap"])
    sizes = {k: (min(int(v), cap) if "trees" in k else v) for k, v in cfg["sizes"].items() if not k.startswith("_")}
    job = {"truth_dir_train": str(truth / "truth_train"), "truth_dir_calib": str(truth / "truth_calib"),
           "ladder": cfg["ladder"], "level_db": float(cfg["quality"]["level_db"]),
           "slack_db": float(cfg["quality"]["truth_slack_db"]), "seed": int(cfg["fit_seed"]), "sizes": sizes,
           "require_versions": cfg["tabular_versions"], "out_dir": str(models), "result": str(models / "result.json")}
    models.mkdir(parents=True, exist_ok=True)
    (models / "fit_job.json").write_text(json.dumps(job, indent=1), encoding="utf-8")
    cmd = [str(python), "-B", str(IDEA_232 / "scripts" / "fit_level_trees.py"), "--job", str(models / "fit_job.json")]
    sess.log("$ " + " ".join(cmd))
    # The winner's script looks for idea 230's helpers beside its old place in playground/; give it their folder.
    env = dict(os.environ)
    env["PYTHONPATH"] = str(PARENT_SCRIPTS) + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(cmd, cwd=str(REPO), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env,
                          encoding="utf-8", errors="replace", timeout=1800,
                          creationflags=0x08000000 if os.name == "nt" else 0)
    sess.log(proc.stdout[-2000:])
    if proc.returncode == 4:
        return "the tree libraries are not the pinned versions (scikit-learn 1.6.1, LightGBM 4.6.0)"
    if proc.returncode != 0:
        raise StageFailed(f"the tree fit failed (exit {proc.returncode}); see log.txt")
    return None


def _policy(sess) -> None:
    """The loosest safe level per view, the best constant, the level model, the zone cache; writes the app's two files."""
    import numpy as np
    add_paths(PARENT_SCRIPTS, IDEA_232 / "scripts")
    import cells_core as CC            # idea 230's helpers (read only)
    import frustum_level_core as FLC   # winner 232's helpers (read only)

    cfg = _cfg()
    ladder = [float(v) for v in cfg["ladder"]]
    q, cal, key = cfg["quality"], cfg["calibration"], cfg["key"]
    m = mesh_name_of(sess.mesh_src)
    frame = _frame_of(sess)
    truth = sess.out / "03_truth" / m
    d = sess.stage_dir(f"01_policy/{m}")
    cells = 1 << int(frame["cells_depth"])
    tr = _load_truth(truth / "truth_train", len(ladder))
    ca = _load_truth(truth / "truth_calib", len(ladder))
    l_tr = CC.loosest_rung(tr["psnr"], float(q["level_db"]), float(q["truth_slack_db"]))
    l_ca = CC.loosest_rung(ca["psnr"], float(q["level_db"]), float(q["truth_slack_db"]))
    try:
        const_rung = int(CC.pick_const_best(ca["psnr"], float(q["calib_level_db"])))
    except ValueError:
        const_rung = 0  # even the tightest level of the ladder is under the bar on a view: the constant stays at 0.03
    sess.set_fraction(0.2)

    models = sess.stage_dir(f"04_models/{m}")
    why_not = _fit_trees(sess, cfg, truth, models)
    if why_not is None:
        def npz(path: Path) -> Dict[str, Any]:
            with np.load(path) as f:
                return {k: np.asarray(f[k]) for k in f.files}

        def pred(arr: Dict[str, Any], mode: int):
            pol = {"lvl": arr, "lvl_mode": mode}
            return np.array([CC._level_pred(pol, np.asarray(x, dtype=np.float32)) for x in ca["feat"]], dtype=np.float64)

        grid_cfg = cal["level_margin_grid"]
        steps = int(round((float(grid_cfg["max"]) - float(grid_cfg["min"])) / float(grid_cfg["step"])))
        grid = [round(float(grid_cfg["min"]) + i * float(grid_cfg["step"]), 4) for i in range(steps + 1)]
        best = None
        for family, fname, mode in (("forest", "level_rf.npz", 0), ("boosted", "level_gbt.npz", 1)):
            arr = npz(models / fname)
            p = pred(arr, mode)
            margin = float(CC.pick_level_margin(p, l_ca, ladder, grid, float(cal["level_margin_extra"])))
            mean_rung = float(np.mean(CC.rung_of(p, ladder, margin)))
            if best is None or mean_rung > best[0]:
                best = (mean_rung, family, arr, mode, margin)
        _, family, lvl, lvl_mode, margin = best
        model_text = f"level trees fitted ({family}, margin {margin:.2f})"
    else:
        # One leaf holding the best constant level: a cache miss then uses the scene's best constant.
        lvl = {"roots": np.array([0], dtype=np.int32), "feature": np.array([-1], dtype=np.int32),
               "thr": np.array([0.0], dtype=np.float32), "left": np.array([-1], dtype=np.int32),
               "right": np.array([-1], dtype=np.int32),
               "value": np.array([math.log10(ladder[const_rung]) + 1.0e-4], dtype=np.float32)}
        lvl_mode, margin = 0, 0.0
        model_text = f"no level trees: {why_not}; a cache miss uses the best constant level {ladder[const_rung]:g}"
    sess.set_fraction(0.7)

    picked = FLC.pick_level_cache(tr["key"], l_tr, ca["key"], l_ca, cells=cells, zone_rings=cal["zone_ring"],
                                  az_bins=int(key["az_bins"]), min_views=int(key["min_views"]),
                                  extra_choices=cal["cache_extra_choices"])
    cache = picked["cache"]
    pol = {"cells": cells, "ladder": ladder, "az_step_deg": float(key["az_step_deg"]), "el_step_deg": float(key["el_step_deg"]),
           "dist_log_step": float(key["dist_log_step"]), "off_axis_deg": float(key["off_axis_deg"]),
           "level_margin": float(margin), "gbt_tau": 0.0, "mask_model": 0, "both_extra_rungs": 0, "lvl_mode": int(lvl_mode),
           "cache_key": cache["keys"], "cache_rung": cache["rungs"], "cache_mask": cache["masks"],
           "rf": FLC.identity_rf(cells), "gbt": FLC.dummy_gbt(cells), "lvl": lvl}
    CC.write_policy(str(d / "policy.bin"), pol)
    f = frame
    (d / "frame.txt").write_text(" ".join(f"{float(x):.9g}" for x in (*f["look_at"], *f["up"], *f["demo_pos"])) +
                                 f" {int(f['cells_depth'])} {int(f['splats'])}\n", encoding="utf-8")
    sess.info["const_rung"] = const_rung
    hist = [int(np.count_nonzero(l_tr == r)) for r in range(len(ladder))]
    lines = [f"best constant stop level of this scene: {ladder[const_rung]:g} (every calibration view at {float(q['calib_level_db']):g} dB or more)",
             f"zone cache: {int(np.asarray(cache['keys']).size)} entries; it answers {100.0 * float(picked['calib_hit_rate']):.0f} % of the calibration views",
             model_text,
             "loosest safe level per training view (count per level " + ", ".join(f"{v:g}: {n}" for v, n in zip(ladder, hist)) + ")"]
    sess.info["summary"] = list(sess.info.get("summary", [])) + lines
    for line in lines:
        sess.log(line)


def _check(sess) -> None:
    """The calibration views rendered with the best constant and with winner 232's rule: their quality, as measured."""
    cfg = _cfg()
    ladder = [float(v) for v in cfg["ladder"]]
    m = mesh_name_of(sess.mesh_src)
    frame = _frame_of(sess)
    d = sess.stage_dir(f"05_check/{m}")
    const_level = ladder[int(sess.info.get("const_rung", 0))]
    out = d / "quality.csv"
    sess.run(_base(sess, frame) + ["--cells-depth", int(frame["cells_depth"]), "--views", sess.out / "02_views" / m / "calib.csv",
                                   "--policy", sess.out / "01_policy" / m / "policy.bin",
                                   "--arm", "full=none", "--arm", f"const_best=stop:{const_level:.9g}",
                                   "--arm", "frustum_level=both", "--quality-out", out,
                                   "--bad-level", f"{float(cfg['quality']['bad_level']):.9g}"])
    rows = _rows(out)
    level_db = float(cfg["quality"]["level_db"])
    lines: List[str] = []
    doc: Dict[str, Any] = {"views": int(sess.settings["calib"]), "level_db": level_db, "arms": {}}
    for arm in ("const_best", "frustum_level"):
        ps = sorted(float(r["psnr_vs_full"]) for r in rows if r["arm"] == arm and r.get("ok", "").strip() == "1")
        if len(ps) != int(sess.settings["calib"]):
            raise StageFailed(f"the check holds {len(ps)} rows of arm {arm}, expected {sess.settings['calib']}")
        at = sum(1 for p in ps if p >= level_db)
        walked = [float(r["splats_walked"]) / float(frame["splats"]) for r in rows if r["arm"] == arm]
        doc["arms"][arm] = {"worst_db": ps[0], "median_db": ps[len(ps) // 2], "views_at_level": at,
                            "median_splats_walked_share": sorted(walked)[len(walked) // 2]}
        who = "best constant level" if arm == "const_best" else f"winner {WINNER}'s rule"
        lines.append(f"check on {len(ps)} calibration views, {who}: worst {ps[0]:.2f} dB, median {ps[len(ps) // 2]:.2f} dB, "
                     f"{at} of {len(ps)} at {level_db:g} dB or more; splats walked {100.0 * doc['arms'][arm]['median_splats_walked_share']:.0f} % (median)")
    (d / "check.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    lines.append("speed is not measured here; the calibration views also chose the levels, so this is a wiring check, not a result")
    sess.info["summary"] = list(sess.info.get("summary", [])) + lines
    for line in lines:
        sess.log(line)


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    """Five stages. The tool stages time their own child process; policy runs here, so it is watched."""
    return [Stage("scene", _scene), Stage("views", _views), Stage("truth", _truth), Stage("policy", _policy, watch=True),
            Stage("check", _check)]
