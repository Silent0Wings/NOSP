"""Idea 81 on the user's mesh: idea 75's per-view root-split pick, timed against the default SAH tree.

Idea 81 asks whether 75's counted gain shows in traversal time on other meshes. The session does it on one mesh: the files of a
75 session are copied (or 75's own stages run first inside this session when there is none), then the winners' timer
(build-variants/x80, idea 80's tool, called not edited) traces the held-out views through the pick's tree, the default SAH tree,
the plain bvh-index tree and a second copy of the SAH tree (the A/A control), and idea 80's own scoring (imported read-only)
turns the timings into pooled ratios with the direction bootstrap.

Nothing is trained. Timing is a single quick pass of the tool (5 repeats quick, 50 full, the winner's), one thread, run here on
whatever power the laptop is on (the tool's --allow-battery), so the numbers are indicative; the A/A ratio says how noisy they are.
The new file is 06_time/<mesh>/scores.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from . import x75
from .common import (REPO, SHARED, WINNERS, Stage, StageFailed, add_paths, configure_base, copy_base_files, mesh_name_of, read_json,
                     require_binary)

BASE_IDEA = "75"
TOOL_DIR = REPO / "build-variants" / "x80" / "bin"
TOOL = "nosp_x80_timer.exe"
RECORDED_RAYS = 64
PLAYGROUND = REPO / "playground"
CONFIG = WINNERS / "81_root_bvh_time_wider" / "configs" / "sweep.json"


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    cfg = read_json(CONFIG)
    s = x75.settings(BASE_IDEA, quick, seeds)
    s.update({"base_idea": BASE_IDEA, "base_session": None, "timer_repeats": int(cfg["quick_repeats"] if quick else cfg["repeats"]),
              "timer_warmup": int(cfg["warmup"]), "order_seed": 20261181, "allow_battery": True})
    return s


def configure(s: Dict[str, Any], idea: str, args, mesh_src: Path, sessions_dir: Path) -> None:
    configure_base(s, BASE_IDEA, args, mesh_src, sessions_dir, ("timer_repeats", "timer_warmup", "order_seed", "allow_battery"))


def expected_files(idea: str, sess) -> List[str]:
    m = mesh_name_of(sess.mesh_src)
    return x75.expected_files(BASE_IDEA, sess) + [f"06_time/{m}/scores.json", f"06_time/{m}/timing.csv"]


def _f80():
    import importlib.util

    add_paths(SHARED)
    name = "idea80_flow"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, PLAYGROUND / "80_root_bvh_retime" / "scripts" / "run_flow.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    def reuse(sess) -> None:
        copy_base_files(sess, Path(s["_base_path"]))

    def time_it(sess) -> None:
        exe = require_binary(TOOL, TOOL_DIR)
        F80 = _f80()
        T, R = F80.T, F80.R
        m = mesh_name_of(sess.mesh_src)
        src = sess.out / "03_picks" / m / "picks.npz"
        z = np.load(src)
        cap, picks = np.asarray(z["cap"], np.int64), np.asarray(z["picks"], np.int64)
        d = sess.stage_dir(f"06_time/{m}")
        # idea 80's picks file: the 75 session's, with the plain column under idea 80's name
        np.savez(d / "picks.npz", cap=cap, picks=picks, rejected=np.asarray(z["rejected"], bool), sah_cap=z["sah_cap"],
                 plain_cap=z["plain75_cap"], pick_cost=z["pick_cost"], direction_id=z["direction_id"])
        T.write_arms(d / "arms.csv", T.arm_rows(cap.tolist(), picks.tolist()))
        rays = int(s["rays"])  # the dataset's rays: the counted pass then reproduces the 75 session's costs
        out = d / "timing.csv"
        cmd = [exe, "--poses", sess.out / "02_measure" / m / "poses.csv", "--arms", d / "arms.csv", "--out", out, "--mesh", sess.mesh,
               "--rays", rays, "--bucket", s["bucket"], "--bins", s["bins"], "--ct", s["ct"], "--ci", s["ci"],
               "--warmup", s["timer_warmup"], "--repeats", s["timer_repeats"], "--order-seed", s["order_seed"]]
        if s.get("allow_battery"):
            cmd.append("--allow-battery")
        sess.set_fraction(0.05)
        sess.run(cmd)
        problems = R.header_problems(T.read_header(out), int(s["order_seed"]))
        if problems:
            raise StageFailed("timing.csv header: " + "; ".join(problems))
        rows = T.read_timing(out)
        tool_rejected = T.by_arm(rows, cap.tolist(), "rejected")["pick"] > 0.5
        if not np.array_equal(tool_rejected, np.asarray(z["rejected"], bool)):
            raise StageFailed("the timer rejected different planes than the 75 session did")
        composite = T.by_arm(rows, cap.tolist(), "composite")
        f32, same = float(F80.CFG.get("parity_float32_tolerance", 1e-6)), 1e-9
        parity = {"sah": F80.check_parity("session", "sah", composite["sah"], np.asarray(z["sah_cap"]), f32),
                  "sah_b": F80.check_parity("session", "sah_b", composite["sah_b"], np.asarray(z["sah_cap"]), f32),
                  "plain": F80.check_parity("session", "plain", composite["plain"], np.asarray(z["plain75_cap"]), f32),
                  "pick": F80.check_parity("session", "pick", composite["pick"], np.asarray(z["pick_cost"]), same)}
        sess.set_fraction(0.7)
        picks_info = {"dir": d.relative_to(sess.out).as_posix(), "fit_predict_ms_per_view": 0.0, "knn": {},
                      "rejected_picks": int(np.asarray(z["rejected"]).sum())}
        timing_info = {"dir": d.relative_to(sess.out).as_posix(), "parity": parity, "repeats": int(s["timer_repeats"])}
        score = F80.score_mesh(m, picks_info, timing_info, sess.out)
        if rays != RECORDED_RAYS:  # idea 80 assumes 64 x 64 rays: its per-ray columns scale by (64 / rays)^2 (idea 81's sweep_core)
            factor = (RECORDED_RAYS / rays) ** 2
            for key in ("sah_ns_per_ray", "plain_ns_per_ray", "pick_ns_per_ray"):
                score[key] = score[key] * factor
        (d / "scores.json").write_text(json.dumps(score, indent=1, default=float), encoding="utf-8")
        views = len(cap)
        sess.info["summary"] = [
            f"81: traversal time of the 75 pick / the default SAH tree: {score['ratio_vs_sah']:.4f} (95 % CI upper "
            f"{score['ci_upper_vs_sah']:.4f}) on {views} held-out views; pick / plain bvh-index {score['ratio_vs_plain']:.4f}",
            f"counted pick / SAH {score['counted_ratio_vs_sah']:.4f}; A/A control {score['aa_ratio']:.4f} (+-{100 * score['aa_half_width']:.2f} %), "
            f"{s['timer_repeats']} repeats, one thread, no quiet-machine control: indicative only"]
        for line in sess.info["summary"]:
            sess.log(line)

    own = [Stage("time", time_it)]
    if s.get("base_session"):
        return [Stage("reuse", reuse)] + own
    return x75.stages(BASE_IDEA, s) + own
