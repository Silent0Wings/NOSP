"""Ideas 171 and 175 on the user's mesh: visibility caches (171) and the whole frame, sun shadows plus the visibility cache (175).

171 runs idea 149's network of the mesh, with a cache of 4 stored answers per object (onion4: zone 4 degrees) in a scene of copies of
the mesh. The network is the 149 session's (copied, or trained first inside this session by 149's own stages). 175 is 171's camera
pass plus 169's sun pass: the 149 network and the sun table of the mesh (the GPU fill of ideas/x169.py).

Output: a 149 session's files (05_export/<mesh>/seed1337_all.x149net is the network the app reads), the one-mesh scene under scene/
(ideas/scene.py) whose scene_manifest.json carries the rig centre, the unit radius and the network's sha256 (the app checks the
network file against it), and for 175 also 03_tables/mesh.sun.bin (+ .sha256) and 04_check/fill_check.txt.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import scene as sc
from . import x149, x169
from .common import Stage, StageFailed, base_settings_of, copy_base_files, find_base, mesh_name_of, sha256_of

BASE_IDEA = "149"


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s = x149.settings(BASE_IDEA, quick, seeds)
    s.update({"base_idea": BASE_IDEA, "base_session": None, "scene_sizes": list(sc.SIZES), "scene": "one mesh, idea 166's grid",
              "cache": "onion4 (4 stored answers, 4 degree zone)"})
    if idea == "175":
        s.update({k: v for k, v in x169.settings("169", quick, seeds).items() if k not in s})
    return s


def configure(s: Dict[str, Any], idea: str, args, mesh_src: Path, sessions_dir: Path) -> None:
    base = find_base(sessions_dir, BASE_IDEA, mesh_src, bool(s["quick"]), Path(args.base_session) if args.base_session else None)
    if base is not None:
        keep = {k: s[k] for k in ("scene_sizes", "scene", "cache", "sub", "margin", "check_directions", "check_seed") if k in s}
        s.update(base_settings_of(base))
        s.update(keep)
        s["base_idea"] = BASE_IDEA
        s["base_session"] = base.name
        s["_base_path"] = str(base)


def expected_files(idea: str, sess) -> List[str]:
    files = x149.expected_files(BASE_IDEA, sess) + sc.scene_files()
    return files + (x169.expected_files("169", sess)[:3] if idea == "175" else [])


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    def scene_stage(sess) -> None:
        m = mesh_name_of(sess.mesh_src)
        centre, unit = sc.read_rig(sess)
        net = sess.out / "05_export" / m / "seed1337_all.x149net"
        if not net.is_file():
            raise StageFailed(f"the 149 network {net.name} is missing")
        report = sc.write_scene(sess, centre, unit, network_sha256=sha256_of(net))
        sess.info["summary"] = [idea + " on your mesh: idea 149's network with 4 stored answers per object (4 degree zone)"
                                + (" and 169's sun table" if idea == "175" else "") + ".", sc.summary_line(idea, report)]
        sess.log("scene: " + ", ".join(k + " " + str(v["objects"]) + " objects" for k, v in report.items()))

    own = [Stage("scene", scene_stage)]
    if s.get("base_session"):
        def reuse(sess) -> None:
            copy_base_files(sess, Path(s["_base_path"]))

        out: List[Stage] = [Stage("reuse", reuse)] + own
    else:
        out = x149.stages(BASE_IDEA, s) + own
    if idea == "175":
        out += x169.stages("169", s)[1:]   # fill, check (the scene stage of 169 is replaced by this one)

        def summary(sess) -> None:
            line = sess.info.get("summary", [])
            sess.info["summary"] = [x for x in line if x]

        out.append(Stage("summary", summary))
    return out
