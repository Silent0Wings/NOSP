"""Ideas 171 and 175 on the user's mesh: visibility caches (171) and the whole frame, sun shadows plus the visibility cache (175).

171 runs idea 149's network of the mesh, with a cache of 4 stored answers per object (onion4: zone 4 degrees) in a scene of copies of
the mesh. The network is the 149 session's (copied, or trained first inside this session by 149's own stages). 175 is 171's camera
pass plus 169's sun pass: the 149 network and the sun table of the mesh. The sun table is a finished 169 session's when there is
one on the same mesh with the same fill settings (copied, its sha256 checked; the fill stage is then a file copy), else the GPU fill
of ideas/x169.py runs inside this session.

175 has two bases, each found the same way (common.find_base: done, same mesh bytes and short name, every listed file present,
the same quick flag preferred): the 149 session (--base-session, else the newest) and the 169 session (always the newest that
matches; the runner has one --base-session, which names the 149 session). The table is copied only when the 169 session's one-mesh
scene is the same as this session's (the three scene texts byte for byte, the rig centre and unit radius of the manifest): then the
fill would draw the same depth maps and write the same bytes. Otherwise the fill runs here and the reason is logged.

Output: a 149 session's files (05_export/<mesh>/seed1337_all.x149net is the network the app reads), the one-mesh scene under scene/
(ideas/scene.py) whose scene_manifest.json carries the rig centre, the unit radius and the network's sha256 (the app checks the
network file against it), and for 175 also 03_tables/mesh.sun.bin (+ .sha256) and 04_check/fill_check.txt. session.json's settings
record the 169 session a table was copied from (sun_base_session, sun_table_sha256), or why none was (sun_base_refused).
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import scene as sc
from . import x149, x169
from .common import Stage, StageFailed, base_settings_of, copy_base_files, find_base, mesh_name_of, sha256_of

BASE_IDEA = "149"
SUN_IDEA = "169"
FILL_KEYS = ("max_group", "sub", "margin", "scene_sizes", "scene")   # the settings of 169 the sun table depends on


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s = x149.settings(BASE_IDEA, quick, seeds)
    s.update({"base_idea": BASE_IDEA, "base_session": None, "scene_sizes": list(sc.SIZES), "scene": "one mesh, idea 166's grid",
              "cache": "onion4 (4 stored answers, 4 degree zone)"})
    if idea == "175":
        s.update({k: v for k, v in x169.settings(SUN_IDEA, quick, seeds).items() if k not in s})
        s.update({"sun_base_idea": SUN_IDEA, "sun_base_session": None})
    return s


def same_fill(s: Dict[str, Any]):
    """The match of a 169 session for this 175 session: '' when its fill settings are this session's, else the reason."""
    def match(d: Dict[str, Any]) -> str:
        other = d.get("settings", {})
        diff = [k for k in FILL_KEYS if other.get(k) != s.get(k)]
        return f"its fill settings differ ({', '.join(diff)})" if diff else ""
    return match


def configure(s: Dict[str, Any], idea: str, args, mesh_src: Path, sessions_dir: Path) -> None:
    base = find_base(sessions_dir, BASE_IDEA, mesh_src, bool(s["quick"]), Path(args.base_session) if args.base_session else None)
    if base is not None:
        keep = {k: s[k] for k in ("scene_sizes", "scene", "cache", "sub", "margin", "check_directions", "check_seed",
                                  "sun_base_idea", "sun_base_session") if k in s}
        s.update(base_settings_of(base))
        s.update(keep)
        s["base_idea"] = BASE_IDEA
        s["base_session"] = base.name
        s["_base_path"] = str(base)
    if idea == "175":
        # the fill is the same for quick and full sessions (only the check's sun count differs), so a 169 session of either size
        # serves; the same size is preferred
        sun = find_base(sessions_dir, SUN_IDEA, mesh_src, bool(s["quick"]), None, match=same_fill(s))
        s["sun_base_idea"] = SUN_IDEA
        s["sun_base_session"] = sun.name if sun is not None else None
        if sun is not None:
            s["_sun_base_path"] = str(sun)


def expected_files(idea: str, sess) -> List[str]:
    files = x149.expected_files(BASE_IDEA, sess) + sc.scene_files()
    return files + (x169.expected_files(SUN_IDEA, sess)[:3] if idea == "175" else [])


def scene_differs(here: Path, there: Path) -> str:
    """'' when the one-mesh scene of session `there` is the one of session `here` (scene texts and rig), else the first difference."""
    for size in sc.SIZES:
        a, b = here / "scene" / f"{size}.scene.txt", there / "scene" / f"{size}.scene.txt"
        if not b.is_file():
            return f"it has no scene/{size}.scene.txt"
        if a.read_bytes() != b.read_bytes():
            return f"its scene {size} is another layout"
    try:
        pa = json.loads((here / "scene" / "scene_manifest.json").read_text(encoding="utf-8"))["pool"][sc.POOL_NAME]
        pb = json.loads((there / "scene" / "scene_manifest.json").read_text(encoding="utf-8"))["pool"][sc.POOL_NAME]
    except (OSError, ValueError, KeyError):
        return "its scene manifest is unreadable"
    for k in ("sha256", "triangles", "rig_centre", "unit_radius"):
        if pa.get(k) != pb.get(k):
            return f"its scene manifest has another {k}"
    return ""


def copy_sun_table(sess, s: Dict[str, Any], src: Path, state: Dict[str, Any]) -> bool:
    """Copy the 169 session's sun table into this session (a copy, not a link) and check it. False (logged) when it cannot be used."""
    why = scene_differs(sess.out, src)
    table, digest_file = src / x169.TABLE, src / (x169.TABLE + ".sha256")
    if not why and not (table.is_file() and digest_file.is_file()):
        why = "its table or the table's sha256 is missing"
    recorded = digest_file.read_text(encoding="ascii").strip() if not why else ""
    if not why and sha256_of(table) != recorded:
        why = "its table does not match its recorded sha256"
    if why:
        sess.log(f"the sun table of 169 session {src.name} is not reused: {why}; filling it here")
        s["sun_base_session"] = None
        s["sun_base_refused"] = f"{src.name}: {why}"
        s.pop("_sun_base_path", None)
        return False
    dst = sess.out / x169.TABLE
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(table, dst)
    got = sha256_of(dst)
    if got != recorded:
        raise StageFailed(f"the copied sun table's sha256 {got[:12]} is not the 169 session's {recorded[:12]}")
    (sess.out / (x169.TABLE + ".sha256")).write_text(got + "\n", encoding="ascii")
    s["sun_table_sha256"] = got
    # the 169 session's FILL_DONE line (groups, kept share), for the check stage's summary
    try:
        done = [ln for ln in (src / "log.txt").read_text(encoding="utf-8", errors="replace").splitlines() if "FILL_DONE" in ln]
    except OSError:
        done = []
    if done:
        state["fill"] = done[-1].split("FILL_DONE", 1)[1].strip()
    sess.log(f"sun table copied from 169 session {src.name} (sha256 {got}, same mesh, fill settings and scene): no fill here")
    return True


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
        state: Dict[str, Any] = {}
        _, fill, check = x169.stages(SUN_IDEA, s, state)   # the scene stage of 169 is replaced by this one

        def fill_or_copy(sess) -> None:
            src = s.get("_sun_base_path")
            if src and copy_sun_table(sess, s, Path(src), state):
                return
            fill.fn(sess)

        def summary(sess) -> None:
            line = sess.info.get("summary", [])
            if s.get("sun_base_session"):
                line = line + [f"The sun table is the one of your 169 session {s['sun_base_session']} (copied, same sha256), "
                               "not filled again."]
            sess.info["summary"] = [x for x in line if x]

        out += [Stage("fill", fill_or_copy), check, Stage("summary", summary)]
    return out
