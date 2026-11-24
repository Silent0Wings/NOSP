"""Ideas 160 and 165 on the user's mesh: idea 149's network with a cache of stored answers (the onion cache).

Both run the network of a 149 session on the same mesh and differ only in the cache the app uses on top of it:

    160  V2: one stored answer, a 2-degree zone (winners/160's judged variant)
    165  the configurable onion: K stored answers (anchors, 1 to 64) and a zone of 0.5 to 8 degrees (the winner's grid is
         K 1, 4, 16, 64 and zone 1, 2, 4 degrees; the app's own default is 4 anchors and 4 degrees)

The session holds a copy of the 149 session's files (the same relative layout, which is what the app reads) plus
07_onion/<mesh>/onion.json: the chosen cache and what it does on this mesh's held-out camera paths (the network runs per view
of 64 frames, from winner 165's host-side rule, onion_rule.py, imported read-only; the winner's 4-degree sway path).
When no 149 session of this mesh exists, 149's own stages run first inside this session (same code, same settings).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from . import x149
from .common import (REPO, SHARED, WINNERS, Stage, StageFailed, add_paths, base_settings_of, copy_base_files, find_base,
                     mesh_name_of)

BASE_IDEA = "149"
DEFAULTS = {"160": {"onion_anchors": 1, "zone_deg": 2.0}, "165": {"onion_anchors": 4, "zone_deg": 4.0}}
ANCHORS_MAX = 64      # the app keeps one list slot per anchor and has 64 slots
ZONE_MAX_DEG = 8.0    # winner 165's own limit (OnionConfig)
PATH_FRAMES, PATH_AMP_DEG = 64, 4.0   # the app's and the winners' camera path of one view


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s = x149.settings(BASE_IDEA, quick, seeds)
    s.update(DEFAULTS[idea])
    s.update({"shells_per_octave": 2.0, "path_frames": PATH_FRAMES, "path_amp_deg": PATH_AMP_DEG, "base_idea": BASE_IDEA,
              "base_session": None, "cache": "V2" if idea == "160" else "165"})
    return s


def configure(s: Dict[str, Any], idea: str, args, mesh_src: Path, sessions_dir: Path) -> None:
    """Called by the runner once the mesh is known: the cache settings of the command line, and the 149 session to reuse."""
    if idea == "165":
        if args.anchors is not None:
            s["onion_anchors"] = int(args.anchors)
        if args.zone_deg is not None:
            s["zone_deg"] = float(args.zone_deg)
        if not 1 <= s["onion_anchors"] <= ANCHORS_MAX:
            raise StageFailed(f"stored answers K must be 1 to {ANCHORS_MAX}, got {s['onion_anchors']}")
        if not 0.0 < s["zone_deg"] <= ZONE_MAX_DEG:
            raise StageFailed(f"the zone must be above 0 and at most {ZONE_MAX_DEG:g} degrees, got {s['zone_deg']}")
    elif args.anchors is not None or args.zone_deg is not None:
        raise StageFailed("160 is idea 149's V2: one stored answer, a 2-degree zone; --anchors and --zone-deg belong to 165")
    base = find_base(sessions_dir, BASE_IDEA, mesh_src, bool(s["quick"]), Path(args.base_session) if args.base_session else None)
    if base is not None:
        keep = {k: s[k] for k in ("onion_anchors", "zone_deg", "shells_per_octave", "path_frames", "path_amp_deg", "cache")}
        s.update(base_settings_of(base))
        s.update(keep)
        s["base_idea"] = BASE_IDEA
        s["base_session"] = base.name
        s["_base_path"] = str(base)


def expected_files(idea: str, sess) -> List[str]:
    return x149.expected_files(BASE_IDEA, sess) + [f"07_onion/{mesh_name_of(sess.mesh_src)}/onion.json"]


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    def reuse(sess) -> None:
        copy_base_files(sess, Path(s["_base_path"]))

    def onion(sess) -> None:
        V = x149._modules()
        add_paths(WINNERS / "165_configurable_onion_cache" / "scripts")
        import onion_rule as O  # type: ignore  (winner 165's host-side rule: the zone test and the K stored answers)

        m = mesh_name_of(sess.mesh_src)
        rig = json.loads((sess.out / "01_rig" / m / "rig.json").read_text(encoding="utf-8"))
        centre, unit = np.asarray(rig["rig_centre"], np.float64), float(rig["unit_radius"])
        poses = np.loadtxt(sess.out / "05_costs" / m / "poses.csv", delimiter=",", skiprows=2, ndmin=2)
        cfg = O.OnionConfig(K=int(s["onion_anchors"]), zone_deg=float(s["zone_deg"]), shells_per_octave=float(s["shells_per_octave"]))
        frames, amp = int(s["path_frames"]), float(s["path_amp_deg"])
        cache = O.OnionCache(cfg, centre, unit, arithmetic="float32")
        runs: List[int] = []
        for row in poses:  # one held-out view = one camera path of 64 frames; the cache starts empty on each (per-view reset)
            eyes = V.path_eyes(row[1:4], row[4:7], row[7:10], frames, amp)
            cache.reset()
            runs.append(sum(int(cache.step(e, k)["runs"]) for k, e in enumerate(eyes)))
            sess.set_fraction(len(runs) / len(poses))
        mean = float(np.mean(runs))
        hit = 1.0 - mean / frames
        line = (f"{'160 V2' if idea == '160' else '165'}: {cfg.K} stored answer{'s' if cfg.K > 1 else ''}, {cfg.zone_deg:g} degree zone: "
                f"the network runs {mean:.1f} times in {frames} frames ({100 * hit:.0f} % answered from the cache), "
                f"on {len(runs)} held-out views")
        d = sess.stage_dir(f"07_onion/{m}")
        (d / "onion.json").write_text(json.dumps({
            "idea": idea, "mode": "V2" if idea == "160" else "165", "anchors": cfg.K, "zone_deg": cfg.zone_deg,
            "shells_per_octave": cfg.shells_per_octave, "views": len(runs), "frames": frames, "path_amp_deg": amp,
            "network_runs_per_view": runs, "mean_network_runs": mean, "cache_hit_share": hit,
            "base_session": s["base_session"], "rule": "winner 165 onion_rule.OnionCache, float32 zone test, ring store"},
            indent=1), encoding="utf-8")
        sess.info["summary"] = [line, "The network of the 149 session runs only on a miss; every other frame reuses a stored list."]
        sess.log(line)

    own = [Stage("onion", onion)]
    if s.get("base_session"):
        return [Stage("reuse", reuse)] + own
    return x149.stages(BASE_IDEA, s) + own
