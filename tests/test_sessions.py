"""Session runner of the interactive mode (tools/sessions/train_session.py): layout, session.json, progress, cancel; and its
sandboxed copy the app calls (tools/sessions_sandbox/train_session.py): refusals, the write guard, and a fingerprint of the
repository before and after one quick sandboxed session per adapter family (the recorded runs must not change).

Quick runs on assets/models/curved_torus.obj.txt (768 triangles) for idea 09 and idea 75; they train on the GPU (small, allowed).
Every run has a hard deadline and a stall check (no change of progress.json / log.txt for STALL_SECONDS ends it as a failure).

    timeout 600 tools/training/.venv/Scripts/python.exe -I tests/test_sessions.py
    (also collected by pytest: the test_* functions below)

Exit 0 when every check passes, 1 otherwise.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional

REPO = Path(__file__).resolve().parents[1]
RUNNER = REPO / "tools" / "sessions" / "train_session.py"
MESH = REPO / "assets" / "models" / "curved_torus.obj.txt"
PY = sys.executable
DEADLINE_SECONDS = 540   # per run, under the 600 s of the whole test
STALL_SECONDS = 180      # nothing written to progress.json or log.txt for this long = stuck

SESSION_FIELDS = ("idea", "mesh_source", "mesh_sha256", "triangles", "settings", "device", "started", "ended",
                  "stage_seconds", "status", "files")
PROGRESS_FIELDS = ("stage", "index", "count", "percent", "last_line")
EXPECTED_FILES = {
    "09": ["02_hier-datagen/trees.hier", "04_train/seed1337/model.onnx", "05_eval/rows.json"],
    "75": ["02_measure/curved_torus/x75_costs.bin", "02_measure/curved_torus/x75_plain.csv",
           "02_measure/curved_torus/poses.csv", "02_measure/curved_torus/costs.npz",
           "03_picks/curved_torus/picks.npz"],
    "149": ["01_rig/curved_torus/rig.json", "05_costs/curved_torus/poses.csv", "03_labels/curved_torus/held_rows.txt",
            "05_export/curved_torus/seed1337_all.x149net", "06_guard/curved_torus/seed1337_all_logits.bin"],
    "56": ["01_dataset/dataset.nospds", "02_prepare/norm_stats_cap_holdout.json", "state.json", "04_picks/picks.json",
           "03_train/cap_holdout/seed1337/model.onnx", "03_train/cap_holdout/seed7/model.onnx",
           "03_train/cap_holdout/seed42/model.onnx"],
    "14": ["01_poses/poses.csv", "02_select/structures.nospstruct", "02_select/entrants.csv", "03_picks/picks.csv",
           "03_picks/summary.json"],
}
EXPECTED_FILES["157"] = ["01_dataset/dataset.nospds", "01_dataset/dataset.nospds.nospfam", "02_features/features.npy",
                         "02_features/split.json", "03_scene/scene.f64", "03_scene/test_views.f32", "04_export/offset_bins.x157w",
                         "04_export/offset_bins.x157w.sha256", "04_export/held_out.json"]
EXPECTED_FILES["146"] = ["02_groups/groups_group_of.bin", "02_groups/groups_boxes.bin", "02_groups/groups_radius.txt",
                         "03_poses/heldout_lights.csv", "03_poses/train_lights.csv", "04_labels/heldout_visible.bin",
                         "04_labels/train_visible.bin", "05_table/table_seed4242.bin", "05_table/table.json"]
EXPECTED_FILES["162"] = EXPECTED_FILES["146"]
EXPECTED_FILES["145"] = ["01_rig/curved_torus/rig.json", "05_costs/curved_torus/poses.csv", "07_prepare/curved_torus/groups.csv",
                         "07_prepare/curved_torus/topology.json", "03_tree/curved_torus/tree.npz", "04_labels/curved_torus/train_rows.txt",
                         "04_labels/curved_torus/labels_train_visible.bin", "04_labels/curved_torus/labels_cap_visible.bin",
                         "05_train/curved_torus/node_net_seed1337.onnx", "05_train/curved_torus/train.json",
                         "05_table/curved_torus/table_seed1337.tbl", "05_table/curved_torus/table_meta.txt",
                         "05_table/curved_torus/view_rows.txt", "05_table/curved_torus/table.json"]
EXPECTED_FILES["147"] = EXPECTED_FILES["145"] + ["05_table/curved_torus/bins.json"]
EXPECTED_FILES["125"] = [f for f in EXPECTED_FILES["145"] if "05_table" not in f] + [
    "05_tree/curved_torus/tree.csv", "05_tree/curved_torus/removable.bin", "05_tree/curved_torus/constant_mask.bin",
    "05_tree/curved_torus/tier.json", "06_weights/curved_torus/seed1337/weights_i8.bin",
    "06_weights/curved_torus/seed1337/weights_f16.bin", "06_weights/curved_torus/seed1337/weights_f32.bin",
    "07_paths/speed_0/curved_torus/camera_paths.csv"]
EXPECTED_FILES["160"] = EXPECTED_FILES["149"] + ["07_onion/curved_torus/onion.json"]
EXPECTED_FILES["165"] = EXPECTED_FILES["160"]
EXPECTED_FILES["62"] = EXPECTED_FILES["56"] + ["01_dataset/dataset.nospds.provenance.json", "05_rejitter/rejitter.json",
                                              "05_rejitter/scorer_seed1337.csv"]
EXPECTED_FILES["81"] = EXPECTED_FILES["75"] + ["06_time/curved_torus/scores.json", "06_time/curved_torus/timing.csv"]


SCENE_FILES = ["scene/scene_manifest.json"] + [f"scene/{z}.{n}" for z in ("S10", "S40", "S160") for n in ("scene.txt", "mix_1.path.txt")]
EXPECTED_FILES["168"] = EXPECTED_FILES["145"] + ["scene/meshes_168.txt"] + SCENE_FILES
EXPECTED_FILES["174"] = EXPECTED_FILES["168"] + ["06_bins/bins.json"]
EXPECTED_FILES["169"] = ["03_tables/mesh.sun.bin", "03_tables/mesh.sun.bin.sha256", "04_check/fill_check.txt"] + SCENE_FILES
EXPECTED_FILES["171"] = EXPECTED_FILES["149"] + SCENE_FILES
EXPECTED_FILES["175"] = EXPECTED_FILES["171"] + EXPECTED_FILES["169"][:3]
EXPECTED_FILES["164"] = [f"01_scene/{n}" for n in ("lights.csv", "train_cameras.csv", "train_offsets.csv", "held_out_cameras.csv",
                                                   "held_out_offsets.csv", "scene.json")]


def command(idea: str, out: Path, *extra: str) -> List[str]:
    return [PY, "-I", str(RUNNER), "--idea", idea, "--mesh", str(MESH), "--out", str(out), "--quick", *extra]


def newest_write(out: Path) -> float:
    times = [time.time() - 1e9]
    for name in ("progress.json", "log.txt", "session.json"):
        p = out / name
        if p.is_file():
            times.append(p.stat().st_mtime)
    return max(times)


def read_json(path: Path) -> Optional[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def watch(proc: subprocess.Popen, out: Path, on_poll: Optional[Callable[[], None]] = None) -> int:
    """Wait for the runner under the deadline and the stall check; returns its exit code."""
    start = time.time()
    while proc.poll() is None:
        now = time.time()
        if now - start > DEADLINE_SECONDS:
            kill_tree(proc)
            raise AssertionError(f"deadline: {out.name} still running after {DEADLINE_SECONDS} s")
        if now - max(newest_write(out), start) > STALL_SECONDS:
            kill_tree(proc)
            raise AssertionError(f"stall: {out.name} wrote nothing for {STALL_SECONDS} s")
        if on_poll:
            on_poll()
        time.sleep(0.1)
    return proc.returncode


def kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)


def run_session(idea: str, out: Path, *extra: str) -> float:
    t0 = time.time()
    proc = subprocess.Popen(command(idea, out, *extra), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    code = watch(proc, out)
    seconds = time.time() - t0
    assert code == 0, f"idea {idea}: exit {code}\n" + ((proc.stdout.read() if proc.stdout else "") or "")[-2000:]
    return seconds


def check_done_session(idea: str, out: Path) -> Dict:
    session = read_json(out / "session.json")
    assert session is not None, "session.json missing or unreadable"
    for field in SESSION_FIELDS:
        assert field in session, f"session.json has no '{field}'"
    assert session["idea"] == idea
    assert session["status"] == "done", session["status"] + f" ({session.get('error')})"
    assert session["triangles"] == 768, session["triangles"]
    assert Path(session["mesh_source"]).samefile(MESH)
    assert len(session["mesh_sha256"]) == 64
    assert session["device"]["device"] == "cuda" and session["device"]["cpu_fallback"] is False, session["device"]
    assert session["started"] and session["ended"]
    assert session["stage_seconds"] and all(v >= 0 for v in session["stage_seconds"].values())
    assert set(session["stage_seconds"]) == set(session["stages"]), "a stage has no recorded seconds"
    assert (out / "mesh.obj").is_file() and (out / "mesh.obj").read_bytes() == MESH.read_bytes(), "mesh.obj is not a copy"
    assert (out / "log.txt").stat().st_size > 0
    progress = read_json(out / "progress.json")
    assert progress is not None
    for field in PROGRESS_FIELDS:
        assert field in progress, f"progress.json has no '{field}'"
    assert progress["percent"] == 100.0 and progress["index"] == progress["count"] == len(session["stages"])
    for rel in EXPECTED_FILES[idea]:
        assert (out / rel).is_file() and (out / rel).stat().st_size > 0, f"missing output {rel}"
        assert rel in session["files"], f"{rel} is not listed in session.json files"
    return session


def with_temp(fn: Callable[[Path], None]) -> None:
    root = Path(tempfile.mkdtemp(prefix="nosp_sessions_"))
    try:
        fn(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)


# -- tests ----------------------------------------------------------------------------------------------

def test_quick_idea_09() -> None:
    def body(root: Path) -> None:
        out = root / "s09"
        seconds = run_session("09", out)
        session = check_done_session("09", out)
        print(f"  idea 09 quick: {seconds:.1f} s on {session['device']['device_name']}, stages {session['stage_seconds']}")
    with_temp(body)


def test_quick_idea_75() -> None:
    def body(root: Path) -> None:
        out = root / "s75"
        seconds = run_session("75", out)
        session = check_done_session("75", out)
        print(f"  idea 75 quick: {seconds:.1f} s on {session['device']['device_name']}, stages {session['stage_seconds']}")
    with_temp(body)


def test_quick_idea_149() -> None:
    def body(root: Path) -> None:
        out = root / "s149"
        seconds = run_session("149", out)
        session = check_done_session("149", out)
        print(f"  idea 149 quick: {seconds:.1f} s on {session['device']['device_name']}, stages {session['stage_seconds']}")
        guard = json.loads((out / "06_guard" / "curved_torus" / "guard.json").read_text(encoding="utf-8"))
        assert guard["roundtrip_max_abs"] < 1e-3, guard
    with_temp(body)


MEASURED_QUICK = {"09": 11.0, "75": 5.0, "149": 11.0, "14": 7.0, "157": 11.6, "146": 8.9, "168": 13.6, "169": 24.1, "175": 28.3}  # wall seconds of the quick runs on the torus (this machine; 149: the app's session 20261123-162914, 11 s)

# The app's real full sessions (%LOCALAPPDATA%/NOSP/sessions, wall seconds from started to ended, RTX 3080 laptop): (idea, triangles,
# wall seconds). The --idea all call answers every idea, and the model alone (no past sessions) lands within 30 % of each.
REAL_FULL = [("160", 20, 9.0), ("165", 672768, 20.0), ("165", 5382144, 264.0), ("145", 871414, 50.0), ("169", 871414, 1052.0),
             ("169", 4968, 24.0)]
# Every real session of the app (done or stopped), copied from %LOCALAPPDATA%/NOSP/sessions/*/session.json on 2026-11-24.
REAL_SESSIONS = REPO / "tests" / "sessions_real.json"


def test_estimate_quick_within_factor_two() -> None:
    # the model alone (an empty sessions folder): a 169 session in sessions/ would make 175 copy its table instead of filling it
    empty = Path(tempfile.mkdtemp(prefix="nosp_est_"))
    try:
        _quick_estimates(empty)
    finally:
        shutil.rmtree(empty, ignore_errors=True)


def _quick_estimates(empty: Path) -> None:
    for idea, wall in MEASURED_QUICK.items():
        proc = subprocess.run([PY, "-I", str(RUNNER), "--idea", idea, "--mesh", str(MESH), "--quick", "--estimate",
                               "--sessions-dir", str(empty)], capture_output=True, text=True, timeout=60)
        assert proc.returncode == 0, proc.stderr
        est = json.loads(proc.stdout)
        assert est["stages"] and abs(est["total_seconds"] - sum(s["seconds"] for s in est["stages"])) < 0.5
        assert wall / 2 <= est["total_seconds"] <= wall * 2, (idea, est["total_seconds"], wall)
        print(f"  estimate {idea} quick: {est['total_seconds']} s against {wall} s measured ({est['source']})")


def test_estimate_all_matches_the_real_full_sessions() -> None:
    """--idea all answers every idea, quick and full, in one call; the model matches the app's real full sessions."""
    root = Path(tempfile.mkdtemp(prefix="nosp_est_"))
    try:
        empty = root / "sessions"
        empty.mkdir()
        for idea, tris, wall in REAL_FULL:
            proc = subprocess.run([PY, "-I", str(RUNNER), "--idea", "all", "--mesh", str(MESH), "--triangles", str(tris), "--estimate",
                                   "--sessions-dir", str(empty)], capture_output=True, text=True, timeout=120)
            assert proc.returncode == 0, proc.stderr
            out = json.loads(proc.stdout)
            assert out["triangles"] == tris and len(out["estimates"]) == 2 * 38, len(out["estimates"])  # 24 ideas + 180, 183, 212, 205 + 222, 223, 220 + 190, 191, 209, 211, 213 + 232 + 231
            for e in out["estimates"]:
                assert "error" not in e, e
                assert abs(e["total_seconds"] - sum(s["seconds"] for s in e["stages"])) < 0.5, e
                assert "total_seconds_cold" not in e and "cold_note" not in e, e  # no first-run term: it did not show again
            full = next(e for e in out["estimates"] if e["idea"] == idea and not e["quick"])
            assert wall * 0.7 <= full["total_seconds"] <= wall * 1.3, (idea, tris, full["total_seconds"], wall)
            print(f"  estimate {idea} full on {tris} triangles: {full['total_seconds']} s against {wall} s real")
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_estimate_matches_every_real_session() -> None:
    """The model (no past sessions) against every done real session of the app: the estimate's total (with the runner's start)
    within 30 % of the wall time, or within 1 s for runs of a few seconds (session.json's times are whole seconds). The runs
    marked slow_run in the fixture (named reason) are held to 2.2 times instead. A stopped 145-chain run on a small mesh is
    foreseen by the note, not by a fake time."""
    sys.path.insert(0, str(REPO / "tools" / "sessions"))
    try:
        import estimate as E
    finally:
        sys.path.pop(0)
    rows = json.loads(REAL_SESSIONS.read_text(encoding="utf-8"))["sessions"]
    done = [r for r in rows if r["status"] == "done"]
    assert len(done) >= 40, len(done)
    root = Path(tempfile.mkdtemp(prefix="nosp_est_"))
    bad, slow, worst = [], [], 0.0
    try:
        for r in rows:
            settings = {"quick": r["quick"], "base_session": r["session"] if r["base_session"] else None}
            if r.get("lights"):
                settings["lights"] = r["lights"]
            est = E.estimate(r["idea"], r["quick"], int(r["triangles"]), settings, root)
            if r["status"] != "done":
                if "hides nothing" in r.get("error", ""):
                    assert "may stop early" in est.get("note", ""), (r["session"], est.get("note"))
                continue
            wall, total = float(r["wall_seconds"]), float(est["total_seconds"])
            if r.get("slow_run"):
                slow.append(r["session"])
                if not wall / 2.2 <= total <= wall * 1.3:
                    bad.append((r["session"], total, wall, "slow run, held to 2.2x"))
                continue
            worst = max(worst, abs(total - wall) / wall)
            if abs(total - wall) > max(0.30 * wall, 1.0):
                bad.append((r["session"], total, wall))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    assert not bad, bad
    assert len(slow) <= 2, slow   # a new slow run needs its own reason in the fixture
    print(f"  {len(done)} real done sessions: worst {worst * 100:.0f} % off (1 s floor on runs of a few seconds); "
          f"slow runs held to 2.2x: {slow}")


def test_estimate_of_175_with_a_169_session_copies_the_table() -> None:
    """With a done 169 session of the mesh (same fill settings) the 175 estimate has no fill (a copy) and says so; without it the
    fill is there. No GPU: the sessions are written by hand."""
    def body(root: Path) -> None:
        import hashlib

        sessions = root / "sessions"
        s169 = sessions / "20260101-000000_169_curved_torus"
        (s169 / "03_tables").mkdir(parents=True)
        (s169 / "03_tables" / "mesh.sun.bin").write_bytes(b"X169SUN1")
        sha = hashlib.sha256(MESH.read_bytes()).hexdigest()
        settings = {"quick": True, "max_group": 64, "sub": 6, "margin": 1, "scene_sizes": ["S10", "S40", "S160"],
                    "scene": "one mesh, idea 166's grid"}
        doc = {"idea": "169", "status": "done", "mesh_sha256": sha, "mesh_name": "curved_torus", "settings": settings,
               "files": ["03_tables/mesh.sun.bin"]}
        (s169 / "session.json").write_text(json.dumps(doc), encoding="utf-8")

        def est() -> dict:
            proc = subprocess.run([PY, "-I", str(RUNNER), "--idea", "175", "--mesh", str(MESH), "--estimate", "--sessions-dir",
                                   str(sessions)], capture_output=True, text=True, timeout=60)
            assert proc.returncode == 0, proc.stderr
            return json.loads(proc.stdout)

        with_sun = est()
        fill = next(s["seconds"] for s in with_sun["stages"] if s["name"] == "fill")
        assert fill <= 0.2 and s169.name in with_sun["note"], with_sun
        doc["settings"] = dict(settings, sub=8)   # another fill: not a match
        (s169 / "session.json").write_text(json.dumps(doc), encoding="utf-8")
        other = est()
        assert next(s["seconds"] for s in other["stages"] if s["name"] == "fill") > 10, other
        print(f"  175 estimate: fill {fill} s with a 169 session, {other['total_seconds']} s total without")
    with_temp(body)


def test_progress_updates_between_stages() -> None:
    """progress.json moves forward while the run is going: the stage index never goes down and reaches the stage count."""
    def body(root: Path) -> None:
        out = root / "s09p"
        proc = subprocess.Popen(command("09", out), stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        seen: List[int] = []

        def poll() -> None:
            p = read_json(out / "progress.json")
            if p and (not seen or seen[-1] != p["index"]):
                seen.append(int(p["index"]))

        assert watch(proc, out, poll) == 0
        poll()
        assert seen == sorted(seen), f"stage index went backwards: {seen}"
        assert len(set(seen)) >= 3, f"progress.json showed too few stages: {seen}"
        print(f"  progress stage indexes seen: {seen}")
    with_temp(body)


def test_cancel_after_first_stage() -> None:
    """Start, wait for the first stage to finish, send CTRL_BREAK: status cancelled, no tool left running."""
    def body(root: Path) -> None:
        out = root / "s09c"
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        proc = subprocess.Popen(command("09", out), stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, creationflags=flags)
        sent = {"at": 0.0}

        def poll() -> None:
            if sent["at"]:
                return
            p = read_json(out / "progress.json")
            if p and int(p["index"]) >= 1 and p["status"] == "running":
                sent["at"] = time.time()
                if os.name == "nt":
                    proc.send_signal(signal.CTRL_BREAK_EVENT)
                else:
                    proc.send_signal(signal.SIGTERM)

        code = watch(proc, out, poll)
        assert sent["at"], "the run ended before the first stage finished: nothing was cancelled"
        session = read_json(out / "session.json")
        assert session is not None and session["status"] == "cancelled", session and session["status"]
        assert code == 3, f"exit code {code}, expected 3 (cancelled)"
        assert session["ended"]
        progress = read_json(out / "progress.json")
        assert progress and progress["status"] == "cancelled"
        time.sleep(1.0)
        size = (out / "log.txt").stat().st_size
        time.sleep(1.5)
        assert (out / "log.txt").stat().st_size == size, "a tool is still writing to log.txt after the cancel"
        print(f"  cancelled {sent['at'] and time.time() - sent['at']:.1f} s ago: status cancelled, exit {code}")
    with_temp(body)


def test_mesh_missing_is_refused() -> None:
    proc = subprocess.run([PY, "-I", str(RUNNER), "--idea", "09", "--mesh", str(REPO / "no_such_mesh.obj")],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 2, proc.returncode


# -- the five ideas that build on a session of another idea, or need none (160, 165, 62, 81, 14) -------------------------

def base_session(root: Path, idea: str) -> Path:
    """A finished quick session of `idea` inside root/sessions: what a follow-up idea reuses."""
    out = root / "sessions" / f"20260101-000000_{idea}_curved_torus"
    run_session(idea, out)
    return out


def empty_sessions(root: Path) -> Path:
    path = root / "no_sessions"
    path.mkdir(exist_ok=True)
    return path


def test_quick_idea_14() -> None:
    def body(root: Path) -> None:
        out = root / "s14"
        seconds = run_session("14", out)
        session = check_done_session("14", out)
        rows = (out / "03_picks" / "picks.csv").read_text(encoding="utf-8").strip().splitlines()
        assert len(rows) == 1 + 32 * 6, len(rows)  # 32 directions x 6 distance shells, one pick each
        assert session["summary"] and "tinybvh" in session["summary"][0], session["summary"]
        print(f"  idea 14 quick: {seconds:.1f} s, stages {session['stage_seconds']}")
    with_temp(body)


def test_quick_ideas_160_and_165_reuse_a_149_session() -> None:
    def body(root: Path) -> None:
        base = base_session(root, "149")
        sessions = base.parent
        out160 = root / "s160"
        seconds = run_session("160", out160, "--sessions-dir", str(sessions))
        s160 = check_done_session("160", out160)
        assert s160["settings"]["base_session"] == base.name and list(s160["stage_seconds"]) == ["reuse", "onion"], s160["stages"]
        assert (out160 / "05_export/curved_torus/seed1337_all.x149net").read_bytes() ==             (base / "05_export/curved_torus/seed1337_all.x149net").read_bytes(), "the network is not the base session's"
        onion = json.loads((out160 / "07_onion/curved_torus/onion.json").read_text(encoding="utf-8"))
        assert onion["anchors"] == 1 and onion["zone_deg"] == 2.0 and onion["mode"] == "V2", onion
        out165 = root / "s165"
        run_session("165", out165, "--base-session", str(base), "--anchors", "8", "--zone-deg", "3")
        s165 = check_done_session("165", out165)
        o165 = json.loads((out165 / "07_onion/curved_torus/onion.json").read_text(encoding="utf-8"))
        assert o165["anchors"] == 8 and o165["zone_deg"] == 3.0 and s165["settings"]["onion_anchors"] == 8, o165
        # more stored answers and a wider zone never run the network more often than one answer and 2 degrees
        assert o165["mean_network_runs"] <= onion["mean_network_runs"] + 1e-9, (o165["mean_network_runs"], onion["mean_network_runs"])
        print(f"  idea 160 quick reusing 149: {seconds:.1f} s; network runs per 64 frames: 160 {onion['mean_network_runs']:.1f}, "
              f"165 (8 answers, 3 deg) {o165['mean_network_runs']:.1f}")
        # settings out of range are refused before anything is made
        bad = subprocess.run(command("165", root / "s165bad", "--sessions-dir", str(sessions), "--anchors", "100"),
                             capture_output=True, text=True, timeout=60)
        assert bad.returncode == 2 and not (root / "s165bad").exists(), bad.returncode
    with_temp(body)


def test_idea_160_trains_the_149_network_when_there_is_no_session() -> None:
    def body(root: Path) -> None:
        out = root / "s160"
        seconds = run_session("160", out, "--sessions-dir", str(empty_sessions(root)))
        session = check_done_session("160", out)
        assert session["settings"]["base_session"] is None and session["stages"][0] == "rig-poses", session["stages"]
        assert "train" in session["stages"] and session["stages"][-1] == "onion", session["stages"]
        def estimate(idea: str) -> float:
            est = subprocess.run([PY, "-I", str(RUNNER), "--idea", idea, "--mesh", str(MESH), "--quick", "--estimate",
                                  "--sessions-dir", str(empty_sessions(root))], capture_output=True, text=True, timeout=60)
            assert est.returncode == 0, est.stderr
            return json.loads(est.stdout)["total_seconds"]

        # the estimate is 149's time plus the cache stage (quick: 0.1 s); no separate first-run term (it did not show in the real sessions)
        total = estimate("160")
        assert abs(total - estimate("149") - 0.1) < 0.15, (total, estimate("149"))
        assert seconds / 2 <= total <= seconds * 3, (total, seconds)
        again = json.loads(subprocess.run([PY, "-I", str(RUNNER), "--idea", "160", "--mesh", str(MESH), "--quick", "--estimate", "--sessions-dir", str(empty_sessions(root))], capture_output=True, text=True, timeout=60).stdout)
        assert "total_seconds_cold" not in again and "cold_note" not in again, again
        print(f"  idea 160 quick with no 149 session: {seconds:.1f} s (estimate {total} s), stages {session['stage_seconds']}")
    with_temp(body)


def test_quick_idea_62_reuses_a_56_session() -> None:
    def body(root: Path) -> None:
        base = base_session(root, "56")
        out = root / "s62"
        seconds = run_session("62", out, "--sessions-dir", str(base.parent))
        session = check_done_session("62", out)
        assert session["settings"]["base_session"] == base.name and list(session["stage_seconds"]) == ["reuse", "rejitter"]
        rec = json.loads((out / "05_rejitter/rejitter.json").read_text(encoding="utf-8"))
        assert set(rec["seeds"]) == {"1337", "7", "42"} and rec["jitters"] == [1, 2, 3, 4], rec["jitters"]
        for seed, m in rec["seeds"].items():
            assert 0.5 < m["classifier_vs_sah"][0] < 2.0 and m["classifier_vs_sah"][2] >= m["classifier_vs_sah"][0], (seed, m)
        print(f"  idea 62 quick reusing 56: {seconds:.1f} s, stages {session['stage_seconds']}")
    with_temp(body)


def test_quick_idea_81_reuses_a_75_session() -> None:
    def body(root: Path) -> None:
        base = base_session(root, "75")
        out = root / "s81"
        seconds = run_session("81", out, "--sessions-dir", str(base.parent))
        session = check_done_session("81", out)
        assert session["settings"]["base_session"] == base.name and list(session["stage_seconds"]) == ["reuse", "time"]
        score = json.loads((out / "06_time/curved_torus/scores.json").read_text(encoding="utf-8"))
        assert score["ratio_vs_sah"] > 0 and score["ci_upper_vs_sah"] >= score["ratio_vs_sah"], score["ratio_vs_sah"]
        # the timer's counted pass reproduces the 75 session's own costs (the stage refuses to go on otherwise)
        assert 0.5 < score["counted_ratio_vs_sah"] < 1.5, score["counted_ratio_vs_sah"]
        print(f"  idea 81 quick reusing 75: {seconds:.1f} s, time ratio {score['ratio_vs_sah']:.3f}, A/A {score['aa_ratio']:.3f}")
    with_temp(body)


def test_quick_idea_157() -> None:
    def body(root: Path) -> None:
        import hashlib
        import struct

        out = root / "s157"
        seconds = run_session("157", out)
        session = check_done_session("157", out)
        weights = (out / "04_export/offset_bins.x157w").read_bytes()
        magic, n_in, hidden, classes, bins, t_lo, t_hi = struct.unpack("<8sIIIIff", weights[:32])
        assert magic == b"X157MLP1" and (n_in, classes, bins) == (30, 21, 25), (magic, n_in, classes, bins)
        want = 32 + 4 * (hidden * n_in + hidden + hidden * hidden + hidden + classes * hidden + classes + classes * bins * hidden + classes * bins)
        assert len(weights) == want, (len(weights), want)  # the layout GridClassifier157Net.cpp reads, to the byte
        sha = (out / "04_export/offset_bins.x157w.sha256").read_text(encoding="utf-8").strip()
        assert sha == hashlib.sha256(weights).hexdigest(), "the sidecar is not the weights file's sha256"
        held = json.loads((out / "04_export/held_out.json").read_text(encoding="utf-8"))
        assert held["views"] > 0 and held["weights_vs_torch_max_abs"] < 1e-4 and held["best_over_aa_sah"] <= held["picked_over_aa_sah"], held
        views = (out / "03_scene/test_views.f32").stat().st_size
        assert views == 16 * held["views"] and (out / "03_scene/scene.f64").stat().st_size == 21 * 8, views
        assert session["summary"] and "157" in session["summary"][0], session["summary"]
        print(f"  idea 157 quick: {seconds:.1f} s, stages {session['stage_seconds']}; {session['summary'][0]}")
    with_temp(body)


def test_quick_ideas_146_and_162() -> None:
    def body(root: Path) -> None:
        import struct

        import numpy as np

        out = root / "sessions" / "20260101-000000_146_curved_torus"
        seconds = run_session("146", out)
        session = check_done_session("146", out)
        table = (out / "05_table/table_seed4242.bin").read_bytes()
        assert table[:8] == b"X146TBL1", table[:8]
        n_groups, dir_bins, shells, _ = struct.unpack_from("<4I", table, 8)
        report = json.loads((out / "05_table/table.json").read_text(encoding="utf-8"))
        assert n_groups == report["groups"] == int(np.fromfile(out / "02_groups/groups_group_of.bin", "int32").max()) + 1
        assert (dir_bins, shells) == (4, 2) and report["filled_cells"] > 0, (dir_bins, shells, report)
        assert len((out / "03_poses/heldout_lights.csv").read_text(encoding="utf-8").strip().splitlines()) == 1 + 128
        assert report["hit_rate_heldout"] > 0 and report["kept_share_heldout"] <= report["frustum_kept_share_heldout"], report
        # the table never drops more than a few visible groups on the held-out light poses it was not built from
        assert report["hole_share_heldout"] < 0.05, report
        print(f"  idea 146 quick: {seconds:.1f} s, stages {session['stage_seconds']}; {session['summary'][0]}")
        # 162 reuses the finished 146 session of the same mesh (same table, same labels) ...
        out162 = root / "s162"
        run_session("162", out162, "--sessions-dir", str(out.parent))
        s162 = check_done_session("162", out162)
        assert list(s162["stage_seconds"]) == ["reuse"] and s162["settings"]["base_session"] == out.name, s162["stages"]
        assert (out162 / "05_table/table_seed4242.bin").read_bytes() == (out / "05_table/table_seed4242.bin").read_bytes()
        # ... and with none it makes the same table itself
        alone = root / "s162_alone"
        run_session("162", alone, "--sessions-dir", str(empty_sessions(root)))
        sa = check_done_session("162", alone)
        assert list(sa["stage_seconds"]) == ["groups", "poses", "labels", "table"], sa["stages"]
        assert (alone / "05_table/table_seed4242.bin").read_bytes() == (out / "05_table/table_seed4242.bin").read_bytes(),             "162's own table differs from 146's"
    with_temp(body)


def test_quick_ideas_145_147_and_125() -> None:
    """One chain, three ideas: 145 builds the network and the table; 147 and 125 reuse that session; 125 alone trains its own."""
    def body(root: Path) -> None:
        import struct

        import numpy as np

        out = root / "sessions" / "20260101-000000_145_curved_torus"
        seconds = run_session("145", out)
        session = check_done_session("145", out)
        assert list(session["stage_seconds"]) == ["poses", "groups", "labels", "train", "table"], session["stages"]
        m = out / "05_table" / "curved_torus"
        n_groups = len((out / "07_prepare/curved_torus/groups.csv").read_text(encoding="utf-8").strip().splitlines()) - 1
        raw = (m / "table_seed1337.tbl").read_bytes()
        magic, keys, groups = struct.unpack_from("<3i", raw, 0)
        assert (magic, keys, groups) == (0x38363154, 288, n_groups), (magic, keys, groups, n_groups)
        assert len(raw) == 12 + keys * groups + groups
        rows = np.frombuffer(raw, np.uint8, keys * groups, 12)
        assert set(np.unique(rows).tolist()) <= {0, 1} and rows.any() and not rows.all(), "the table keeps all or none of the groups"
        report = json.loads((m / "table.json").read_text(encoding="utf-8"))
        assert report["groups"] == n_groups and report["buckets"] == 288 and report["heldout_views"] > 0, report
        assert report["hole_share_heldout"] < 0.05 and 0.0 < report["kept_share_heldout"] < 1.0, report
        train = json.loads((out / "05_train/curved_torus/train.json").read_text(encoding="utf-8"))
        assert train["device"] == "cuda" and train["attempts"][-1]["degenerate"] == "", train
        # the held-out views are the cap rule's: unit direction y > 0.7, at the three far shells
        view_rows = [int(v) for v in (m / "view_rows.txt").read_text(encoding="utf-8").split()]
        poses = np.loadtxt(out / "05_costs/curved_torus/poses.csv", delimiter=",", skiprows=2)
        assert len(view_rows) == report["heldout_views"] and len(view_rows) % 3 == 0
        d = poses[:, 1:4] - poses[:, 1:4].mean(axis=0)
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        assert all(d[r, 1] > 0.7 for r in view_rows) and {r // 60 for r in view_rows} == {3, 4, 5}
        print(f"  idea 145 quick: {seconds:.1f} s, stages {session['stage_seconds']}; {session['summary'][0]}")
        # 147 and 125 reuse the 145 session (one chain, three ideas)
        out147 = root / "s147"
        run_session("147", out147, "--sessions-dir", str(out.parent))
        s147 = check_done_session("147", out147)
        assert list(s147["stage_seconds"]) == ["reuse", "bins"] and s147["settings"]["base_session"] == out.name, s147["stages"]
        assert (out147 / "05_table/curved_torus/table_seed1337.tbl").read_bytes() == raw
        out125 = root / "s125"
        run_session("125", out125, "--sessions-dir", str(out.parent))
        s125 = check_done_session("125", out125)
        assert list(s125["stage_seconds"]) == ["reuse", "tree", "paths", "weights"], s125["stages"]
        assert (out125 / "05_train/curved_torus/node_net_seed1337.onnx").read_bytes() == (out / "05_train/curved_torus/node_net_seed1337.onnx").read_bytes()
        t125 = out125 / "05_tree" / "curved_torus"
        tier = json.loads((t125 / "tier.json").read_text(encoding="utf-8"))
        assert tier["weights"] in ("weights_i8.bin", "weights_f16.bin", "weights_f32.bin") and tier["tau"] == train["tau"], tier
        assert (out125 / "06_weights/curved_torus/seed1337" / tier["weights"]).read_bytes()[:8] == b"X125MLP1"
        assert (t125 / "removable.bin").stat().st_size == (t125 / "constant_mask.bin").stat().st_size == n_groups
        assert len((t125 / "tree.csv").read_text(encoding="utf-8").strip().splitlines()) == 1 + 2 * n_groups - 1
        assert len((out125 / "07_paths/speed_0/curved_torus/camera_paths.csv").read_text(encoding="utf-8").strip().splitlines()) == 1 + 8 * 240
        # 125 with no 145 session trains the network itself (and makes no table)
        alone = root / "s125_alone"
        run_session("125", alone, "--sessions-dir", str(empty_sessions(root)))
        sa = check_done_session("125", alone)
        assert list(sa["stage_seconds"]) == ["poses", "groups", "labels", "train", "tree", "paths", "weights"], sa["stages"]
        assert not (alone / "05_table").exists()
    with_temp(body)


def write_open_box(path: Path, n: int = 4) -> int:
    """A cube with its top face missing (5 faces of n x n quads): no closed part, so idea 79's groups have 0 removable cells.
    Returns its triangle count."""
    verts: List[str] = []
    faces: List[str] = []

    def face(origin, du, dv) -> None:
        base = len(verts)
        for j in range(n + 1):
            for i in range(n + 1):
                p = [origin[k] + du[k] * i / n + dv[k] * j / n for k in range(3)]
                verts.append(f"v {p[0]:.6f} {p[1]:.6f} {p[2]:.6f}")
        for j in range(n):
            for i in range(n):
                a = base + j * (n + 1) + i + 1
                b, c, d = a + 1, a + n + 2, a + n + 1
                faces.extend([f"f {a} {b} {c}", f"f {a} {c} {d}"])

    face((0, 0, 0), (1, 0, 0), (0, 0, 1))  # bottom
    face((0, 0, 0), (1, 0, 0), (0, 1, 0))  # front
    face((0, 0, 1), (1, 0, 0), (0, 1, 0))  # back
    face((0, 0, 0), (0, 0, 1), (0, 1, 0))  # left
    face((1, 0, 0), (0, 0, 1), (0, 1, 0))  # right (no top)
    path.write_text("\n".join(verts + faces) + "\n", encoding="utf-8")
    return len(faces)


def test_nothing_to_learn_stops_after_the_groups_stage() -> None:
    """Owner 2026-11-23: 125 on a mesh with 0 removable cells trained 4 seeds, then failed with the usable-network guard's
    wording. Now the 145 chain (145, 147, 168, 174, 125) stops right after its groups stage with a plain sentence. Checked
    for 125 with the direct runner and for 147 with the sandboxed one the app calls (no training runs, so it is quick)."""
    def body(root: Path) -> None:
        mesh = root / "open_box.obj"
        tris = write_open_box(mesh)
        runs = [("125", [PY, "-I", str(RUNNER), "--idea", "125", "--mesh", str(mesh), "--out", str(root / "s125"), "--quick",
                          "--sessions-dir", str(empty_sessions(root))], root / "s125", None)]
        sandbox_root = root / "NOSP" / "sessions"
        sandbox_root.mkdir(parents=True)
        runs.append(("147", [PY, "-I", str(SANDBOX_RUNNER), "--sandbox-session", "--idea", "147", "--mesh", str(mesh), "--quick",
                             "--out", str(sandbox_root / "s147")], sandbox_root / "s147", sandbox_env(root)))
        for idea, cmd, out, env in runs:
            t0 = time.time()
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
            code = watch(proc, out)
            seconds = time.time() - t0
            output = (proc.stdout.read() if proc.stdout else "") or ""
            assert code == 1, f"idea {idea}: exit {code}, expected 1 (failed)\n{output[-2000:]}"
            session = read_json(out / "session.json")
            assert session is not None and session["status"] == "failed", session
            want = (f"This mesh hides nothing from any view (0 removable cells), so {idea} has nothing to learn. "
                    "Pick a heavier mesh, e.g. dragon resolution 1.")
            assert session["error"] == "StageFailed: " + want, session["error"]
            assert set(session["stage_seconds"]) == {"poses", "groups"}, f"it went past the groups stage: {session['stage_seconds']}"
            assert not (out / "04_labels").exists() and not (out / "05_train").exists(), "labels or training ran"
            progress = read_json(out / "progress.json") or {}
            assert progress.get("last_line") == session["error"], progress
            print(f"  idea {idea} on an open box ({tris} triangles): stopped after the groups stage in {seconds:.1f} s")
    with_temp(body)


APP = REPO / "build" / "bin" / "nosp_app.exe"


def processes_matching(text: str) -> List[str]:
    """Command lines of the running processes that contain `text` (Windows CIM; this process's own query excluded)."""
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($env:NOSP_PROBE) -and "
          "$_.Name -ne 'powershell.exe' } | ForEach-Object { \"$($_.ProcessId) $($_.CommandLine)\" }")
    env = dict(os.environ, NOSP_PROBE=text)
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=60, env=env)
    return [line for line in out.stdout.splitlines() if line.strip()]


def run_app_smoke(base: Path, *args: str, timeout: int = 240) -> str:
    """nosp_app.exe with LOCALAPPDATA = `base` (its sessions and training-dependency folders are then temp folders)."""
    assert APP.is_file(), f"{APP} is not built"
    proc = subprocess.run([str(APP), *args], cwd=str(REPO), capture_output=True, text=True, timeout=timeout,
                          env=sandbox_env(base))
    out = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode == 0, f"nosp_app exit {proc.returncode}\n{out[-3000:]}"
    return out


def test_gui_main_menu_cancels_the_runner() -> None:
    """Main menu while a training runs: the confirm opens, Yes stops the runner (CTRL_BREAK, then the kill), the session is
    marked cancelled, the menu comes back, and no process of that run is left."""
    def body(root: Path) -> None:
        shot = root / "mm_train"
        out = run_app_smoke(root, "--gui-smoke-mesh", str(MESH), "--gui-smoke-idea", "149", "--gui-smoke-quick",
                            "--gui-smoke-main-menu-after", "2", "--gui-smoke-confirm", "yes", "--gui-smoke-shot", str(shot))
        # 2 s, not 6: a quick 149 session now finishes in about 4 to 5 s on this machine (Turbo), so at 6 s there was nothing
        # left to cancel and the session read "done" (found 2026-11-27; the cancel itself works at 1 s and at 2 s)
        assert "runner pid" in out, out[-2000:]
        assert "confirm answered yes" in out, out[-2000:]
        assert "at the menu; runner none, session status cancelled" in out, out[-2000:]
        assert "active session none, scene unloaded" in out, out[-2000:]
        for tag in ("before", "confirm", "menu"):
            assert Path(f"{shot}_{tag}.png").is_file(), f"no {tag} screenshot"
        left = processes_matching(str(root))
        assert not left, f"processes of the run still alive: {left}"
        sessions = list((root / "NOSP" / "sessions").glob("*/session.json"))
        assert len(sessions) == 1 and read_json(sessions[0])["status"] == "cancelled", sessions
        print("  main menu during training: confirm, runner stopped, session cancelled, nothing left running")
    with_temp(body)


def test_gui_main_menu_stops_the_install_console() -> None:
    """Main menu while the training-dependencies console runs (a stand-in: cmd -> ping, never the real install): "Stop the
    install" ends the whole console tree and status.json says stopped; "Keep it running" leaves it running."""
    def body(root: Path) -> None:
        probe = "ping -n 120 127.0.0.1"
        assert not processes_matching(probe), "a stand-in console is already running"
        shot = root / "mm_deps"
        out = run_app_smoke(root, "--gui-smoke-screen", "deps-fake", "--gui-smoke-main-menu-after", "3", "--gui-smoke-confirm",
                            "yes", "--gui-smoke-shot", str(shot))
        assert "install console pid" in out and "install stopped" in out, out[-2000:]
        assert Path(f"{shot}_confirm.png").is_file()
        left = processes_matching(probe)
        assert not left, f"the console tree survived Stop the install: {left}"
        status = read_json(root / "NOSP" / "python" / "status.json") or {}
        assert status.get("state") == "stopped", status
        out = run_app_smoke(root, "--gui-smoke-screen", "deps-fake", "--gui-smoke-main-menu-after", "3", "--gui-smoke-confirm",
                            "keep", "--gui-smoke-shot", str(root / "mm_keep"))
        assert "install running" in out, out[-2000:]
        kept = processes_matching(probe)
        try:
            assert kept, "Keep it running did not keep the console"
        finally:
            for line in kept:
                subprocess.run(["taskkill", "/T", "/F", "/PID", line.split()[0]], capture_output=True)
        print("  main menu during the install: stopped (tree gone, status stopped) and kept (still running)")
    with_temp(body)


def fake_session(sessions: Path, name: str, idea: str, files: Dict[str, bytes], status: str = "done") -> Path:
    """A small finished session folder as the runner leaves it (session.json, mesh.obj, log.txt and the listed files)."""
    import hashlib

    folder = sessions / name
    for rel, data in files.items():
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_bytes(data)
    mesh = MESH.read_bytes()
    (folder / "mesh.obj").write_bytes(mesh)
    (folder / "log.txt").write_text("not exported\n", encoding="utf-8")
    session = {"schema": 1, "idea": idea, "mesh_source": str(MESH), "mesh_name": "curved_torus",
               "mesh_sha256": hashlib.sha256(mesh).hexdigest(), "triangles": 768, "settings": {"quick": True, "seeds": [1337]},
               "started": "2026-11-24T12:00:00-05:00", "ended": "2026-11-24T12:00:10-05:00", "stage_seconds": {"train": 10.0},
               "stages": ["train"], "status": status, "error": None, "files": list(files), "files_expected": list(files)}
    (folder / "session.json").write_text(json.dumps(session, indent=2), encoding="utf-8")
    return folder


def test_gui_export_model_copies_the_session_result() -> None:
    """Export model (--gui-smoke-export DIR, the folder picker's answer): a new NOSP_<idea>_<name> folder holds the session's
    listed result files, mesh.obj, session.json and export.json (sha256 of each copy); the session is unchanged; a second
    export gets its own folder; an idea without an ONNX network says so; a folder inside the sessions root is refused."""
    import hashlib

    def body(root: Path) -> None:
        sessions = root / "NOSP" / "sessions"
        net = fake_session(sessions, "20261124-120000_09_curved_torus", "09", {
            "02_hier-datagen/trees.hier": b"HIER" * 64, "04_train/seed1337/model.onnx": b"ONNX" * 128,
            "05_eval/rows.json": b"[]"})
        table = fake_session(sessions, "20261124-110000_14_curved_torus", "14", {
            "01_poses/poses.csv": b"x,y,z\n", "02_select/structures.nospstruct": b"S" * 32, "03_picks/picks.csv": b"pick\n"})
        fake_session(sessions, "20261124-130000_09_curved_torus", "09", {"02_hier-datagen/trees.hier": b"H"}, status="failed")
        before = {p: folder_hashes(p) for p in (net, table)}
        dest = root / "exports"
        dest.mkdir()

        out = run_app_smoke(root, "--gui-smoke-screen", "load", "--gui-smoke-export", str(dest), "--gui-smoke-shot",
                            str(root / "export_load.png"))
        assert "[NOSP] export: Exported 5 files" in out, out[-2000:]  # the newest done session (the failed one is newer)
        got = dest / "NOSP_09_20261124-120000_curved_torus"
        exported = read_json(got / "export.json")
        assert exported and exported["idea"]["id"] == "09" and exported["model"]["onnx"] is True, exported
        assert exported["mesh"]["triangles"] == 768 and exported["settings"] == {"quick": True, "seeds": [1337]}
        assert exported["session"]["name"] == net.name and exported["nosp_version"] not in ("", "unknown"), exported
        listed = {f["path"]: f for f in exported["files"]}
        assert set(listed) == {"02_hier-datagen/trees.hier", "04_train/seed1337/model.onnx", "05_eval/rows.json", "mesh.obj",
                               "session.json"}, sorted(listed)
        on_disk = sorted(p.relative_to(got).as_posix() for p in got.rglob("*") if p.is_file())
        assert on_disk == sorted(set(listed) | {"export.json"}), on_disk
        for rel, f in listed.items():
            data = (got / rel).read_bytes()
            assert data == (net / rel).read_bytes() and f["sha256"] == hashlib.sha256(data).hexdigest() and f["bytes"] == len(data), rel
        assert listed["04_train/seed1337/model.onnx"]["role"] == "onnx network"
        assert (root / "export_load.png").is_file(), "no screenshot"

        out = run_app_smoke(root, "--gui-smoke-screen", "load", "--gui-smoke-session", net.name, "--gui-smoke-export", str(dest),
                            "--gui-smoke-shot", str(root / "export_again.png"))
        assert (dest / (got.name + "_2") / "export.json").is_file(), "a second export did not get its own folder"
        out = run_app_smoke(root, "--gui-smoke-screen", "load", "--gui-smoke-session", table.name, "--gui-smoke-export", str(dest),
                            "--gui-smoke-shot", str(root / "export_table.png"))
        assert "Not an ONNX network" in out, out[-2000:]
        tex = read_json(dest / "NOSP_14_20261124-110000_curved_torus" / "export.json")
        assert tex and tex["model"]["onnx"] is False and "not an ONNX model" in tex["model"]["note"], tex
        out = run_app_smoke(root, "--gui-smoke-screen", "load", "--gui-smoke-session", net.name, "--gui-smoke-export", str(sessions),
                            "--gui-smoke-shot", str(root / "export_refused.png"))
        assert "Not exported: pick a folder outside the sessions folder" in out, out[-2000:]
        assert sorted(p.name for p in dest.iterdir()) == ["NOSP_09_20261124-120000_curved_torus",
                                                          "NOSP_09_20261124-120000_curved_torus_2",
                                                          "NOSP_14_20261124-110000_curved_torus"], list(dest.iterdir())
        assert sorted(p.name for p in sessions.iterdir()) == sorted(["20261124-120000_09_curved_torus", "20261124-110000_14_curved_torus",
                                                                     "20261124-130000_09_curved_torus"]), "the sessions folder changed"
        for p, h in before.items():
            assert folder_hashes(p) == h, f"{p.name} changed during the export"
        print("  export: 5 files with sha256, a second folder _2, 14 marked not ONNX, the sessions folder refused, sessions unchanged")
    with_temp(body)


def check_one_mesh_scene(out: Path) -> None:
    """The scene files of a scene session: idea 166's layout with every object the session's mesh (mesh 0), the sizes 10, 40 and 160,
    the lowest point of each object on the ground, no two objects in the same place, and 600-frame camera paths."""
    import hashlib

    sha = hashlib.sha256((out / "mesh.obj").read_bytes()).hexdigest()
    for size, n in (("S10", 10), ("S40", 40), ("S160", 160)):
        lines = (out / "scene" / f"{size}.scene.txt").read_text(encoding="utf-8").splitlines()
        meshes = [ln for ln in lines if ln.startswith("mesh ")]
        objs = [ln.split() for ln in lines if ln.startswith("obj ")]
        assert meshes == [f"mesh 0 mesh.obj  # sha256 {sha}"], meshes
        assert len(objs) == n and all(o[1] == "0" and len(o) == 2 + 16 + 6 for o in objs), (size, len(objs))
        centres = set()
        for o in objs:
            v = [float(x) for x in o[2:]]       # 16 transform numbers (row-major), then the world box min xyz, max xyz
            box = v[16:]
            assert abs(box[1]) < 1e-5, f"{size}: the lowest point is not on the ground: {box[1]}"
            assert v[12:16] == [0.0, 0.0, 0.0, 1.0], "the transform is not affine"
            centres.add((round((box[0] + box[3]) / 2, 4), round((box[2] + box[5]) / 2, 4)))
        assert len(centres) == n, f"{size}: two objects share a place"
        for path in ("mix_1", "mix_4", "slow_5", "fast_7", "inplace_9"):
            rows = (out / "scene" / f"{size}.{path}.path.txt").read_text(encoding="utf-8").strip().splitlines()
            assert len(rows) == 600 and all(len(r.split()) == 6 for r in rows), (size, path, len(rows))
    manifest = json.loads((out / "scene" / "scene_manifest.json").read_text(encoding="utf-8"))
    assert manifest["pool"]["mesh"]["sha256"] == sha and manifest["pool"]["mesh"]["unit_radius"] > 0, manifest["pool"]


def test_quick_ideas_168_and_174_reuse_a_145_session() -> None:
    def body(root: Path) -> None:
        import struct

        base = base_session(root, "145")
        out = root / "s168"
        seconds = run_session("168", out, "--sessions-dir", str(base.parent))
        session = check_done_session("168", out)
        assert list(session["stage_seconds"]) == ["reuse", "scene"] and session["settings"]["base_session"] == base.name, session["stages"]
        check_one_mesh_scene(out)
        raw = (out / "05_table/curved_torus/table_seed1337.tbl").read_bytes()
        assert raw == (base / "05_table/curved_torus/table_seed1337.tbl").read_bytes(), "the table is not the 145 session's"
        magic, keys, groups = struct.unpack_from("<3i", raw, 0)
        line = [ln for ln in (out / "scene/meshes_168.txt").read_text(encoding="utf-8").splitlines() if not ln.startswith("#")]
        parts = line[0].split()
        assert len(line) == 1 and parts[:3] == ["0", "mesh.obj", "64"] and parts[-1] == "05_table/curved_torus/table_seed1337.tbl", line
        assert (magic, keys) == (0x38363154, 288) and groups > 1
        out174 = root / "s174"
        run_session("174", out174, "--sessions-dir", str(base.parent))
        s174 = check_done_session("174", out174)
        assert list(s174["stage_seconds"]) == ["reuse", "scene"]
        assert (out174 / "scene/meshes_168.txt").read_bytes() == (out / "scene/meshes_168.txt").read_bytes()
        assert any("bins" in x for x in s174["summary"]), s174["summary"]
        print(f"  idea 168 quick reusing 145: {seconds:.1f} s, stages {session['stage_seconds']}")
    with_temp(body)


def test_quick_idea_169_fills_the_sun_table() -> None:
    def body(root: Path) -> None:
        import hashlib
        import struct

        out = root / "s169"
        seconds = run_session("169", out)
        session = check_done_session("169", out)
        assert list(session["stage_seconds"]) == ["scene", "fill", "check"], session["stages"]
        check_one_mesh_scene(out)
        raw = (out / "03_tables/mesh.sun.bin").read_bytes()
        assert raw[:8] == b"X169SUN1"
        cells, groups, sub, margin = struct.unpack_from("<4i", raw, 8)
        assert (cells, sub, margin) == (256, 6, 1) and groups > 1 and len(raw) == 24 + 256 * groups, (cells, groups, sub, margin, len(raw))
        assert (out / "03_tables/mesh.sun.bin.sha256").read_text(encoding="ascii").strip() == hashlib.sha256(raw).hexdigest()
        check = (out / "04_check/fill_check.txt").read_text(encoding="utf-8")
        assert "FILL_CHECK" in check and "wrongly_dropped_groups=" in check, check
        assert not (out / "scene" / "tool").exists(), "the tool's scene copies were not removed"
        print(f"  idea 169 quick: {seconds:.1f} s, stages {session['stage_seconds']}; {session['summary'][1]}")
    with_temp(body)


def test_quick_ideas_171_and_175_reuse_a_149_session() -> None:
    def body(root: Path) -> None:
        import hashlib

        base = base_session(root, "149")
        net = base / "05_export/curved_torus/seed1337_all.x149net"
        out = root / "s171"
        seconds = run_session("171", out, "--sessions-dir", str(base.parent))
        session = check_done_session("171", out)
        assert list(session["stage_seconds"]) == ["reuse", "scene"] and session["settings"]["base_session"] == base.name, session["stages"]
        check_one_mesh_scene(out)
        assert (out / "05_export/curved_torus/seed1337_all.x149net").read_bytes() == net.read_bytes()
        manifest = json.loads((out / "scene/scene_manifest.json").read_text(encoding="utf-8"))["pool"]["mesh"]
        assert manifest["network_sha256"] == hashlib.sha256(net.read_bytes()).hexdigest(), manifest
        rig = json.loads((base / "01_rig/curved_torus/rig.json").read_text(encoding="utf-8"))
        assert manifest["rig_centre"] == rig["rig_centre"] and manifest["unit_radius"] == rig["unit_radius"], manifest
        out175 = root / "s175"
        run_session("175", out175, "--sessions-dir", str(base.parent))
        s175 = check_done_session("175", out175)
        assert list(s175["stage_seconds"]) == ["reuse", "scene", "fill", "check", "summary"], s175["stages"]
        raw = (out175 / "03_tables/mesh.sun.bin").read_bytes()
        assert raw[:8] == b"X169SUN1" and len(raw) == 24 + 256 * int.from_bytes(raw[12:16], "little")
        assert len(s175["summary"]) == 4, s175["summary"]
        print(f"  idea 171 quick reusing 149: {seconds:.1f} s; 175: {s175['stage_seconds']}")
    with_temp(body)


def test_quick_idea_164_writes_the_light_scene() -> None:
    def body(root: Path) -> None:
        import numpy as np

        out = root / "s164"
        seconds = run_session("164", out)
        session = check_done_session("164", out)
        d = out / "01_scene"
        scene = json.loads((d / "scene.json").read_text(encoding="utf-8"))
        assert scene["lights"] == 128 and scene["region_radius"] > 0 and scene["table_estimate_mb"] < 512, scene
        lights = np.loadtxt(d / "lights.csv", delimiter=",", skiprows=1)
        assert lights.shape == (128, 4) and (lights[:, 3] > 0).all()
        held = np.loadtxt(d / "held_out_cameras.csv", delimiter=",", skiprows=1)
        rig, unit = np.array(scene["rig_centre"]), scene["unit_radius"]
        rel = held[:, :3] - rig
        dist = np.linalg.norm(rel, axis=1)
        assert held.shape == (36, 7) and (rel[:, 1] / dist >= 0.7 - 1e-9).all(), "the held-out views are not above the cap"
        assert set(np.round(dist / unit, 6).tolist()) == {2.0, 4.0, 8.0}, set(np.round(dist / unit, 6).tolist())
        assert (held[:, 6] == 45.0).all() and len((d / "held_out_offsets.csv").read_text(encoding="utf-8").splitlines()) == 37
        assert len((d / "train_cameras.csv").read_text(encoding="utf-8").splitlines()) == 129
        assert "512 MB" in session["summary"][1], session["summary"]
        # more lights than the app's 512 MB table limit holds are refused with the reason
        bad = subprocess.run(command("164", root / "s164bad", "--lights", "200"), capture_output=True, text=True, timeout=60)
        assert bad.returncode == 2 and "512 MB" in bad.stderr and not (root / "s164bad").exists(), (bad.returncode, bad.stderr)
        print(f"  idea 164 quick: {seconds:.1f} s; {session['summary'][1]}")
    with_temp(body)


def test_base_session_of_another_mesh_is_refused() -> None:
    def body(root: Path) -> None:
        other = root / "sessions" / "20260101-000000_75_other"
        other.mkdir(parents=True)
        (other / "session.json").write_text(json.dumps({"idea": "75", "status": "done", "mesh_sha256": "0" * 64,
                                                        "mesh_name": "other", "files": []}), encoding="utf-8")
        proc = subprocess.run(command("81", root / "s81", "--base-session", str(other)), capture_output=True, text=True, timeout=60)
        assert proc.returncode == 2 and "another mesh" in proc.stderr, (proc.returncode, proc.stderr)
    with_temp(body)


# -- the sandboxed runner (tools/sessions_sandbox/, the one the app calls): sessions outside the repo, recorded runs untouched --

SANDBOX = REPO / "tools" / "sessions_sandbox"
SANDBOX_RUNNER = SANDBOX / "train_session.py"
PROTECTED = ("winning_ideas", "playground")          # the recorded runs that decided the winners: never written
ALLOWED_NEW = (".git", "build", "build-variants", ".pytest_cache")  # build and test artifacts (no session writes there either)
EXPECTED_FILES["47"] = ["01_dataset/dataset.nospds", "02_labels/trees.hier", "04_choose_root/root.json",
                        "05_label_below_root/below_root.hier", "06_train_below_root/seed1337/model.onnx"]
# one quick sandboxed session per adapter family; the follow-ups (second list) reuse a base session of the first list
SANDBOX_FIRST = ("09", "47", "56", "75", "149", "14", "157", "146", "145", "169", "164")
SANDBOX_FOLLOW = {"160": "149", "62": "56", "81": "75", "162": "146", "147": "145", "125": "145", "168": "145", "175": "149"}


def sandbox_env(base: Path) -> Dict[str, str]:
    env = dict(os.environ)
    env["LOCALAPPDATA"] = str(base)  # the sandbox's root is %LOCALAPPDATA%/NOSP/sessions: here a temp folder outside the repo
    return env


def sandbox_cmd(idea: str, *extra: str, flag: bool = True) -> List[str]:
    return [PY, "-I", str(SANDBOX_RUNNER), *(["--sandbox-session"] if flag else []), "--idea", idea, "--mesh", str(MESH), "--quick",
            *extra]


def sha256_path(path: Path) -> str:
    import hashlib

    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def repo_snapshot() -> Dict[str, tuple]:
    """Every file of the repository: (size, mtime_ns, sha256). The hash covers winning_ideas/ whole and playground/ outside
    playground/_output (42 GB: size and mtime there). Build folders and .git are left out (listed in ALLOWED_NEW)."""
    snap: Dict[str, tuple] = {}
    for top, dirs, files in os.walk(REPO):
        rel_top = Path(top).relative_to(REPO)
        if rel_top == Path("."):
            dirs[:] = [d for d in dirs if d not in ALLOWED_NEW]
        parts = rel_top.parts
        protected = bool(parts) and parts[0] in PROTECTED
        if not protected:
            dirs[:] = [d for d in dirs if d != "__pycache__"]  # the tests' own imports, outside the recorded runs
        for name in files:
            p = Path(top) / name
            try:
                st = p.stat()
            except OSError:
                continue
            rel = (rel_top / name).as_posix()
            hashed = protected and not (parts[0] == "playground" and len(parts) > 1 and parts[1] == "_output")
            snap[rel] = (st.st_size, st.st_mtime_ns, sha256_path(p) if hashed else "")
    return snap


def folder_hashes(folder: Path) -> Dict[str, str]:
    return {p.relative_to(folder).as_posix(): sha256_path(p) for p in folder.rglob("*") if p.is_file()}


def run_sandbox(base: Path, idea: str) -> Path:
    out = base / "NOSP" / "sessions" / f"q_{idea}"
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(sandbox_cmd(idea, "--out", str(out)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            env=sandbox_env(base))
    code = watch(proc, out)
    assert code == 0, f"sandboxed idea {idea}: exit {code}\n" + ((proc.stdout.read() if proc.stdout else "") or "")[-2000:]
    check_done_session(idea, out)
    assert not (out / "_tmp").exists(), f"{idea}: the session's temp folder was not removed"
    return out


def test_sandbox_175_reuses_a_169_sun_table() -> None:
    """Sandboxed quick sessions on the torus (GPU, sessions in a temp LOCALAPPDATA): 169, then 175, which finds the 169 session,
    copies its sun table (a file, not a link) instead of filling, and records it; the table's bytes and sha256 are the 169's."""
    def body(base: Path) -> None:
        s169 = run_sandbox(base, "169")
        before = folder_hashes(s169)
        s175 = run_sandbox(base, "175")
        session = read_json(s175 / "session.json") or {}
        st = session["settings"]
        assert st.get("sun_base_session") == s169.name and not st.get("sun_base_refused"), st
        assert session["stage_seconds"]["fill"] < 1.0, session["stage_seconds"]
        table, src = s175 / "03_tables/mesh.sun.bin", s169 / "03_tables/mesh.sun.bin"
        assert table.read_bytes() == src.read_bytes() and not table.is_symlink()
        digest = (s169 / "03_tables/mesh.sun.bin.sha256").read_text(encoding="ascii").strip()
        assert sha256_path(table) == digest == st["sun_table_sha256"]
        assert (s175 / "03_tables/mesh.sun.bin.sha256").read_text(encoding="ascii").strip() == digest
        log = (s175 / "log.txt").read_text(encoding="utf-8")
        assert "sun table copied from 169 session" in log and "FILL_DONE" not in log, log[-1500:]   # the fill tool never ran
        assert "FILL_CHECK" in (s175 / "04_check/fill_check.txt").read_text(encoding="utf-8")
        assert folder_hashes(s169) == before, "the 169 session changed under 175"
        assert any(s169.name in x for x in session["summary"]), session["summary"]
        print(f"  175 reused 169's table: stages {session['stage_seconds']}")
    with_temp(body)


def test_sandbox_adapters_match_the_originals() -> None:
    """The sandbox's adapters are a byte copy of tools/sessions/ideas/ (and estimate.py): the guard is the only difference."""
    orig = {p.name: p.read_bytes() for p in (REPO / "tools" / "sessions" / "ideas").glob("*.py")}
    copy = {p.name: p.read_bytes() for p in (SANDBOX / "ideas").glob("*.py")}
    assert set(orig) == set(copy), sorted(set(orig) ^ set(copy))
    drift = [n for n in orig if orig[n] != copy[n]]
    assert not drift, f"tools/sessions_sandbox/ideas differs from tools/sessions/ideas in {drift}"
    assert (SANDBOX / "estimate.py").read_bytes() == (REPO / "tools" / "sessions" / "estimate.py").read_bytes()


def test_sandbox_refuses_without_the_flag_and_outside_the_root() -> None:
    def body(base: Path) -> None:
        root = base / "NOSP" / "sessions"
        env = sandbox_env(base)
        cases = [
            ("no --sandbox-session", sandbox_cmd("09", "--out", str(root / "a"), flag=False), root / "a"),
            ("--out in a recorded run", sandbox_cmd("09", "--out", str(REPO / "winning_ideas" / "_output" / "_sandbox_probe")),
             REPO / "winning_ideas" / "_output" / "_sandbox_probe"),
            ("--out in playground/_output", sandbox_cmd("09", "--out", str(REPO / "playground" / "_output" / "_sandbox_probe")),
             REPO / "playground" / "_output" / "_sandbox_probe"),
            ("--out in the repo's sessions/", sandbox_cmd("09", "--out", str(REPO / "sessions" / "_sandbox_probe")),
             REPO / "sessions" / "_sandbox_probe"),
            ("--out escaping with ..", sandbox_cmd("09", "--out", str(root / ".." / "escaped")), base / "NOSP" / "escaped"),
            ("--out nested in another session", sandbox_cmd("09", "--out", str(root / "other" / "nested")), root / "other" / "nested"),
            ("--base-session outside the root", sandbox_cmd("160", "--out", str(root / "b"), "--base-session",
                                                            str(REPO / "winning_ideas" / "_output" / "149_gpu_resident_visibility")),
             root / "b"),
            ("--sessions-dir outside the root", sandbox_cmd("160", "--out", str(root / "c"), "--sessions-dir", str(REPO / "sessions")),
             root / "c"),
        ]
        for what, cmd, must_not_exist in cases:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=env)
            assert proc.returncode == 2 and "refused" in proc.stderr, (what, proc.returncode, proc.stderr[-500:])
            assert not must_not_exist.exists(), f"{what}: {must_not_exist} was created"
        no_root = dict(env)
        no_root.pop("LOCALAPPDATA", None)
        proc = subprocess.run(sandbox_cmd("09"), capture_output=True, text=True, timeout=60, env=no_root)
        assert proc.returncode == 2 and "LOCALAPPDATA" in proc.stderr, proc.stderr[-500:]
        in_repo = dict(env, LOCALAPPDATA=str(REPO))
        proc = subprocess.run(sandbox_cmd("09"), capture_output=True, text=True, timeout=60, env=in_repo)
        assert proc.returncode == 2 and "inside the repository" in proc.stderr, proc.stderr[-500:]
        assert not (REPO / "NOSP").exists()
    with_temp(body)


def test_sandbox_guard_refuses_child_outputs_outside_the_session() -> None:
    sys.path.insert(0, str(SANDBOX))
    try:
        import sandbox_guard as G  # the checks only: the audit hook is never installed in the test process
    finally:
        sys.path.remove(str(SANDBOX))
    with tempfile.TemporaryDirectory(prefix="nosp_guard_") as tmp:
        session = Path(tmp) / "NOSP" / "sessions" / "s1"
        session.mkdir(parents=True)
        ok = [["tool.exe", "--out", str(session / "a.bin")], ["tool.exe", "--out-dir", "02_x"], ["tool.exe", "--dump-poses", "p.csv"],
              ["tool.exe", "--stats-out", str(session / "s.txt")], ["tool.exe", "--mesh", str(MESH), "--rows-json", "r.json"]]
        bad = [["tool.exe", "--out", str(REPO / "winning_ideas" / "_output" / "x")], ["tool.exe", "--out-dir", "../s2"],
               ["tool.exe", f"--out={REPO / 'playground' / '_output' / 'x'}"], ["tool.exe", "--dump-poses", str(Path(tmp) / "p.csv")],
               ["tool.exe", "--rows-json", str(REPO / "tests" / "r.json")], ["tool.exe", "--fixture", "..\\..\\x"]]
        for cmd in ok:
            G.check_command(cmd, session)
        for cmd in bad:
            try:
                G.check_command(cmd, session)
            except G.SandboxRefused:
                continue
            raise AssertionError(f"not refused: {cmd}")
        # the audit hook, in a child process (an audit hook cannot be removed again)
        probe = REPO / "winning_ideas" / "_output" / "_sandbox_probe.txt"
        other = session.parent / "s2"
        other.mkdir()
        script = (
            "import os, sys, shutil\n"
            f"sys.path.insert(0, {str(SANDBOX)!r})\n"
            "import sandbox_guard as G\n"
            f"session, root = {str(session)!r}, {str(session.parent)!r}\n"
            "G.install_hook(G.Path(session), G.Path(root))\n"
            f"targets = [({str(probe)!r}, 'w'), ({str(REPO / 'playground' / '_output' / '_sandbox_probe.bin')!r}, 'ab'),\n"
            f"           ({str(other / 'x.txt')!r}, 'w'), ({str(REPO / 'tests' / '_sandbox_probe.txt')!r}, 'x')]\n"
            "bad = 0\n"
            "for path, mode in targets:\n"
            "    try:\n"
            "        open(path, mode).close(); bad += 1; print('WROTE', path)\n"
            "    except G.SandboxRefused:\n"
            "        pass\n"
            "for fn in (lambda: os.mkdir(os.path.join(" + repr(str(REPO / "playground")) + ", '_sandbox_probe')),\n"
            "           lambda: shutil.copyfile(" + repr(str(MESH)) + ", " + repr(str(REPO / "winning_ideas" / "_probe.obj")) + "),\n"
            "           lambda: os.replace(os.path.join(session, 'a.txt'), " + repr(str(other / "a.txt")) + ")):\n"
            "    try:\n"
            "        fn(); bad += 1; print('CHANGED')\n"
            "    except (G.SandboxRefused, FileNotFoundError):\n"
            "        pass\n"
            "open(os.path.join(session, 'inside.txt'), 'w').write('ok')\n"
            "open(" + repr(str(MESH)) + ", 'rb').read(10)\n"
            "print('BAD', bad, 'REFUSED', len(G.REFUSED))\n")
        proc = subprocess.run([PY, "-I", "-B", "-c", script], capture_output=True, text=True, timeout=60)
        assert proc.returncode == 0 and "BAD 0 REFUSED" in proc.stdout, (proc.stdout, proc.stderr[-800:])
        assert int(proc.stdout.split("REFUSED")[1].split()[0]) >= 6, proc.stdout
        assert (session / "inside.txt").is_file()
        for p in (probe, REPO / "playground" / "_output" / "_sandbox_probe.bin", other / "x.txt", REPO / "tests" / "_sandbox_probe.txt",
                  REPO / "playground" / "_sandbox_probe", REPO / "winning_ideas" / "_probe.obj"):
            assert not p.exists(), f"{p} was written"
        # pyrun.py of the sandbox runs only as the runner's child (with the guard's environment)
        env = {k: v for k, v in os.environ.items() if k not in (G.ENV_SESSION, G.ENV_ROOT)}
        proc = subprocess.run([PY, "-I", str(SANDBOX / "pyrun.py"), str(REPO / "tools" / "training" / "nosp_schema.py")],
                              capture_output=True, text=True, timeout=60, env=env)
        assert proc.returncode != 0 and "only as a child" in proc.stderr, proc.stderr[-500:]


def test_sandbox_sessions_never_touch_the_recorded_runs() -> None:
    """Fingerprint of the whole repository (hashes of winning_ideas/ and playground/ outside its 42 GB _output, size and time
    everywhere), one quick sandboxed session per adapter family on the torus (GPU), then the same fingerprint: no protected
    file changed, nothing new anywhere in the repo, every base session byte-identical after its follow-ups."""
    def body(base: Path) -> None:
        t0 = time.time()
        before = repo_snapshot()
        snap_s = time.time() - t0
        bases: Dict[str, Path] = {}
        times: List[str] = []
        for idea in SANDBOX_FIRST:
            t = time.time()
            bases[idea] = run_sandbox(base, idea)
            times.append(f"{idea} {time.time() - t:.0f}s")
        base_hashes = {idea: folder_hashes(p) for idea, p in bases.items()}
        for idea, base_idea in SANDBOX_FOLLOW.items():
            t = time.time()
            out = run_sandbox(base, idea)
            session = read_json(out / "session.json") or {}
            assert session.get("settings", {}).get("base_session") == bases[base_idea].name, (idea, session.get("settings"))
            times.append(f"{idea} {time.time() - t:.0f}s")
        for idea, p in bases.items():
            assert folder_hashes(p) == base_hashes[idea], f"the base session of {idea} changed under a follow-up"
        after = repo_snapshot()
        new = sorted(set(after) - set(before))
        gone = sorted(set(before) - set(after))
        changed = sorted(k for k in set(before) & set(after) if before[k] != after[k])
        protected_changed = [k for k in changed + gone if k.split("/", 1)[0] in PROTECTED]
        other_changed = [k for k in changed if k.split("/", 1)[0] not in PROTECTED]
        assert not new, f"{len(new)} new file(s) in the repository after the sessions, e.g. {new[:10]}"
        assert not protected_changed, f"{len(protected_changed)} recorded file(s) changed or removed, e.g. {protected_changed[:10]}"
        if other_changed:  # other work on the machine (notes, todo lists) may edit tracked files meanwhile: reported, not failed
            print(f"  note: {len(other_changed)} file(s) outside the recorded runs changed meanwhile (not by the sandbox, "
                  f"which refuses repo writes): {other_changed[:5]}")
        print(f"  {len(before)} repo files fingerprinted ({snap_s:.0f} s), {len(SANDBOX_FIRST) + len(SANDBOX_FOLLOW)} sessions: "
              + ", ".join(times))
    with_temp(body)


# -- the four ports of 2026-11-27 (180 mode of 160, 183, 212, 205): pure checks, no run on a GPU --------------------------

PORT_STAGES = {
    "180": ["rig-poses", "labels", "train", "export", "guard", "two_layer"],
    "183": ["rig", "labels", "train", "widen", "check"],
    "212": ["rig-poses", "scene", "labels", "train", "export"],
    "205": ["prepare", "tree", "motion", "replay", "report"],
}


def test_estimate_of_the_four_ports() -> None:
    """The runner's --estimate (no run) for 180, 183, 212 and 205, quick and full: the stage names in order, the total as the sum
    of the stages, a full run longer than a quick one, and no training stage for 205 (a CPU method)."""
    empty = Path(tempfile.mkdtemp(prefix="nosp_est_"))
    try:
        for idea, names in PORT_STAGES.items():
            totals: Dict[bool, float] = {}
            for quick in (True, False):
                args = [PY, "-I", str(RUNNER), "--idea", idea, "--mesh", str(MESH), "--estimate", "--sessions-dir", str(empty)]
                if quick:
                    args.append("--quick")
                proc = subprocess.run(args, capture_output=True, text=True, timeout=60)
                assert proc.returncode == 0, (idea, proc.stderr)
                est = json.loads(proc.stdout)
                got = [st["name"] for st in est["stages"]]
                assert got == ["device check"] + names, (idea, got)
                assert abs(est["total_seconds"] - sum(st["seconds"] for st in est["stages"])) < 0.5, est
                totals[quick] = est["total_seconds"]
            assert totals[True] > 0 and totals[False] > 0, (idea, totals)
            if idea == "183":   # 180 and 212 inherit 149's chain, whose small-mesh full stages are shorter than its quick ones;
                assert totals[False] > totals[True], (idea, totals)   # 205's replay has a 1 s floor on a small mesh (equal is fine)
            if idea == "205":
                assert totals[False] >= totals[True], (idea, totals)
            print(f"  estimate {idea}: quick {totals[True]} s, full {totals[False]} s, stages {names}")
        assert "train" not in PORT_STAGES["205"], "205 is a CPU method: nothing is trained"
    finally:
        shutil.rmtree(empty, ignore_errors=True)


def test_time_limits_are_twice_the_estimate() -> None:
    """Every stage of a port has a time limit of twice its estimate (never under the 30 s floor)."""
    sys.path.insert(0, str(SANDBOX))
    import estimate as E  # type: ignore

    for idea in ("183", "212", "205"):
        settings = {"quick": False, "train_views": 2048, "held_views": 108, "check_views": 16}
        tris = 200000
        for st in E.model(idea, False, tris, settings):
            lim = E.timeout_of(idea, st["name"], False, tris, settings)
            assert lim == max(E.TIMEOUT_FLOOR_S, E.TIMEOUT_FACTOR * st["seconds"]), (idea, st, lim)
            assert lim >= E.TIMEOUT_FACTOR * st["seconds"] - 1e-9, (idea, st, lim)


def test_port_180_is_the_winners_arm_two160() -> None:
    """The 180 mode's config is winner 180's two160 (mode arc2, the frozen layer 2), and its replay on one synthetic camera
    orbit runs the network within the rule's cap (one run per frame and up to 1 + chain prefetch runs in a frame)."""
    import numpy as np

    sys.path.insert(0, str(SANDBOX))
    from ideas import x160 as X  # type: ignore
    from ideas.common import WINNERS  # type: ignore

    scripts = WINNERS / "180_two_layer_prefetch_onion" / "scripts"
    sys.dont_write_bytecode = True   # no __pycache__ next to the winners' scripts (the runner does the same)
    sys.path.insert(0, str(scripts))
    import two_layer_rule as TL  # type: ignore

    cfg = X.two_layer_config(TL, X.settings("180", True, None))
    assert (cfg.mode, cfg.K, cfg.zone_deg, cfg.chain, cfg.same_frame, cfg.wide_steps, cfg.retire_miss) == \
        ("arc2", 1, 2.0, 2, True, 1, True), cfg
    cache = TL.TwoLayerCache(cfg, np.zeros(3), 1.0, "float64")
    frames = 256
    eyes = [np.array([2.5 * np.sin(np.radians(0.5 * k)), 0.3, 2.5 * np.cos(np.radians(0.5 * k))]) for k in range(frames)]
    runs = sum(int(cache.step(e, k)["runs"]) for k, e in enumerate(eyes))
    assert 1 <= runs <= (1 + cfg.chain) * frames, runs


def test_port_205_tables_and_tool_files() -> None:
    """205's group table reader, the tool's tree file layout (node count, arrays, boxes, triangles) and the tool CSV reader."""
    import numpy as np

    sys.path.insert(0, str(SANDBOX))
    from ideas import x205 as X  # type: ignore

    root = Path(tempfile.mkdtemp(prefix="nosp_205_"))
    try:
        (root / "groups.csv").write_text("group,removable,cx,cy,cz,area,triangles\n0,1,0,0,0,2.5,64\n1,false,1,0,0,1.0,32\n"
                                         "2,0,0,1,0,0.5,16\n", encoding="utf-8")
        removable, centre, area, tris = X.read_group_table(root / "groups.csv")
        assert removable.tolist() == [True, False, False] and tris.tolist() == [64, 32, 16] and centre.shape == (3, 3)

        class Tree:
            left = np.array([1, -1], np.int32)
            right = np.array([-1, -1], np.int32)
            group = np.array([-1, 0], np.int32)

        boxes = np.zeros((2, 3))
        path = X.write_tool_tree(root / "tree.bin", Tree, boxes, boxes + 1.0, tris)
        nodes, groups = 2, 3
        assert path.stat().st_size == 4 + 3 * nodes * 4 + 2 * nodes * 3 * 4 + groups * 4, path.stat().st_size
        (root / "t.csv").write_text("# order_seed=20261318\n# warmup=2\narm,block_ns_median\nbaseline,100\ngrowth,80\n", encoding="utf-8")
        header, rows = X.read_tool_csv(root / "t.csv")
        assert header["order_seed"] == "20261318" and rows[1]["arm"] == "growth" and float(rows[1]["block_ns_median"]) == 80.0
    finally:
        shutil.rmtree(root, ignore_errors=True)


class _FakeSession:
    """The attributes the adapters read in expected_files and stages (nothing runs)."""

    def __init__(self, mesh: Path) -> None:
        self.mesh_src = mesh
        self.idea = ""
        self.settings: Dict[str, object] = {}
        self.info: Dict[str, object] = {}


def test_180_expects_two_layer_json() -> None:
    """A 180 session's cache file is 07_onion/<mesh>/two_layer.json (its two_layer stage writes it); 160 and 165 keep onion.json.
    Expecting onion.json for 180 failed every 180 session after its last stage."""
    sys.path.insert(0, str(SANDBOX))
    from ideas import x160 as X  # type: ignore

    m = "curved_torus"
    names180 = X.expected_files("180", _FakeSession(MESH))
    names160 = X.expected_files("160", _FakeSession(MESH))
    assert f"07_onion/{m}/two_layer.json" in names180 and f"07_onion/{m}/onion.json" not in names180, names180
    assert f"07_onion/{m}/onion.json" in names160 and f"07_onion/{m}/two_layer.json" not in names160, names160
    assert f"05_export/{m}/seed1337_all.x149net" in names180, names180


def test_port_stages_are_watched_and_existing_ideas_are_not() -> None:
    """The in-process stages of 180, 183, 212 and 205 carry the watchdog flag; the existing ideas (160, 165) do not."""
    sys.path.insert(0, str(SANDBOX))
    from ideas import x160, x183, x205, x212  # type: ignore

    for idea, mod in (("183", x183), ("212", x212), ("205", x205)):
        stages = mod.stages(idea, mod.settings(idea, True, None))
        # 205's replay stage is a child tool with its own time limit: every other stage runs in this process and is watched
        inproc = [st for st in stages if not (idea == "205" and st.name == "replay")]
        assert stages and all(st.watch for st in inproc), (idea, [(st.name, st.watch) for st in stages])
    s180 = x160.settings("180", True, None)
    flags180 = [(st.name, st.watch) for st in x160.stages("180", s180)]
    assert flags180[-1] == ("two_layer", True) and not any(w for _, w in flags180[:-1]), flags180
    flags160 = [st.watch for st in x160.stages("160", x160.settings("160", True, None))]
    assert not any(flags160), flags160


def test_183_session_layout_is_the_apps() -> None:
    """The names the app opens a 183 session through: held.csv, atlas and mask in 06_train, and equal.json (k) in 07_check."""
    sys.path.insert(0, str(SANDBOX))
    from ideas import x183 as X  # type: ignore

    m = "curved_torus"
    names = X.expected_files("183", _FakeSession(MESH))
    for want in (f"05_views/{m}/held.csv", f"06_train/{m}/seed1337/atlas.x179f.bin", f"06_train/{m}/seed1337/mask.x179m.bin",
                 f"07_check/{m}/equal.json"):
        assert want in names, (want, names)
    assert f"06_train/{m}/seed1337/equal.json" not in names, names


def test_212_layout_and_network_sha_in_the_scene_manifest() -> None:
    """The names the app opens a 212 session through, and the manifest's network_sha256 (idea 171's schema) written after export."""
    sys.path.insert(0, str(SANDBOX))
    from ideas import x212 as X  # type: ignore

    m = "curved_torus"
    names = X.expected_files("212", _FakeSession(MESH))
    for want in ("scene/scene_manifest.json", "scene/S160.scene.txt", "scene/S160.mix_1.path.txt", f"05_export/{m}/seed1337_all.x149net"):
        assert want in names, (want, names)
    root = Path(tempfile.mkdtemp(prefix="nosp_212_"))
    try:
        man = root / "scene_manifest.json"
        man.write_text(json.dumps({"pool": {"mesh": {"sha256": "a" * 64, "triangles": 4}}, "scenes": {}}), encoding="utf-8")
        X.add_network_sha(man, "b" * 64)
        pool = json.loads(man.read_text(encoding="utf-8"))["pool"]["mesh"]
        assert pool["network_sha256"] == "b" * 64 and pool["sha256"] == "a" * 64 and pool["triangles"] == 4, pool
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_183_212_summary_lines_are_plain() -> None:
    """The yellow summary lines of 183 and 212 carry no file path, no backslash and no raw tool dump, and each fits a panel line."""
    sys.path.insert(0, str(SANDBOX))
    from ideas import x183, x212  # type: ignore

    raw = ("FIELD_CHECK model=C:\\Users\\Gica\\sessions\\s_183\\atlas.x179f.bin kind=0 D=256 K=224 views=12 fallback_views=0 "
           "units=144 max_abs_err=9.54e-07 differing_units=0 ok=1")
    text_ok, passed_ok = x183.check_summary(raw)
    assert passed_ok and text_ok == "check: the app's scoring equals the trained field on 12 views (0 differing units)", text_ok
    text_bad, passed_bad = x183.check_summary(raw.replace("differing_units=0", "differing_units=3").replace("ok=1", "ok=0"))
    assert not passed_bad and text_bad == "check FAILED: 3 differing units", text_bad
    lines = [x183.tau_line(0.0123, 32, 0.0025), text_ok, text_bad,
             *x212.summary_lines({"S160": {"objects": 160}, "S640": {"objects": 640}})]
    for line in lines:
        assert "\\" not in line and "FIELD_CHECK" not in line and len(line) < 150, line


def test_stage_watchdog_fires_once_and_cancel_stops_it() -> None:
    """The runner's stage watchdog: an expired stage calls its expiry once; a cancelled one never fires; the failure text is
    the one session.json carries."""
    sys.path.insert(0, str(SANDBOX))
    import train_session as T  # type: ignore

    fired: List[int] = []
    T.StageWatchdog(0.05, lambda: fired.append(1)).start()
    time.sleep(0.4)
    assert fired == [1], fired
    quiet: List[int] = []
    dog = T.StageWatchdog(0.2, lambda: quiet.append(1)).start()
    dog.cancel()
    time.sleep(0.4)
    assert quiet == [], quiet
    assert T.stage_fail_text("train") == "stage train exceeded its time limit"


def test_watchdog_expiry_keeps_its_reason_and_never_raises() -> None:
    """An expiry writes session.json as failed with the stage's reason, and a timer thread whose log is already closed (the
    main thread got there first) raises nothing: os._exit is patched, so the test process survives."""
    import threading
    from unittest import mock
    sys.path.insert(0, str(SANDBOX))
    import train_session as T  # type: ignore

    work = Path(tempfile.mkdtemp(prefix="watchdog_"))
    try:
        out = work / "session"
        out.mkdir()
        exits: List[int] = []
        with mock.patch.object(T.os, "_exit", lambda code: exits.append(code)):
            (out / "progress.json.4242.tmp").write_text("{}", encoding="utf-8")  # a write the kill cut short
            sess = T.Session("09", out, MESH, {}, {})
            sess.expire("train", 1.0)
            assert exits == [T.EXIT_FAILED], exits
            assert sess.expired == "train" and sess.status == "failed"
            written = json.loads((out / "session.json").read_text(encoding="utf-8"))
            assert written["status"] == "failed" and written["error"] == T.stage_fail_text("train"), written
            assert not list(out.glob("*.tmp")), "a temporary file was left behind"
            # a second session whose log the main thread has closed: the timer thread must end quietly
            closed = T.Session("09", out, MESH, {}, {})
            closed.log_file.close()
            escaped: List[BaseException] = []
            hook = lambda args: escaped.append(args.exc_value)  # noqa: E731
            with mock.patch.object(threading, "excepthook", hook):
                timer = threading.Thread(target=closed.expire, args=("train", 1.0))
                timer.start()
                timer.join(10.0)
            assert not timer.is_alive() and escaped == [], escaped
            assert exits == [T.EXIT_FAILED, T.EXIT_FAILED], exits
    finally:
        shutil.rmtree(work, ignore_errors=True)


def load_direct_runner():
    """tools/sessions/train_session.py (the direct runner, no guard) under its own module name."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("train_session_direct", RUNNER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_direct_main(T, root: Path, stage_fn: Callable[..., None]):
    """The direct runner's main() on one fake stage. No GPU (resolve_device is faked), no job object, no signal handlers,
    and no wait for an expiry (wait_for_expiry is patched). Returns (exit code, session.json)."""
    import types
    from unittest import mock

    fake_mod = types.SimpleNamespace(
        settings=lambda idea, quick, seeds: {"quick": True},
        stages=lambda idea, settings: [types.SimpleNamespace(name="train", fn=stage_fn)],
        expected_files=lambda idea, sess: [])
    gpu = types.ModuleType("gpu_train")
    gpu.resolve_device = lambda name: {"device": "cuda", "device_name": "fake", "torch_build": "fake", "cpu_fallback": False}
    out = root / "session"
    with mock.patch.dict(sys.modules, {"gpu_train": gpu}), \
            mock.patch.object(T, "load_idea_module", lambda idea: fake_mod), \
            mock.patch.object(T, "_bind_children_to_runner", lambda: False), \
            mock.patch.object(T.signal, "signal", lambda *a: None), \
            mock.patch.object(T.Session, "wait_for_expiry", lambda self, seconds=60.0: None):
        code = T.main(["--idea", "09", "--mesh", str(MESH), "--out", str(out), "--quick"])
    return code, read_json(out / "session.json")


def test_watchdog_main_failure_keeps_expiry_reason() -> None:
    """A stage that fails after its watchdog expired keeps the expiry's reason and status in session.json (not its own error)."""
    T = load_direct_runner()

    def failing(sess) -> None:
        sess.expired = "train"   # what expire() sets first; the child's failure is the consequence
        sess.status, sess.error = "failed", T.stage_fail_text("train")
        raise T.StageFailed("command failed with exit 1: tool.exe")

    def body(root: Path) -> None:
        code, session = run_direct_main(T, root, failing)
        assert code == T.EXIT_FAILED, code
        assert session["status"] == "failed" and session["error"] == "stage train exceeded its time limit", session
    with_temp(body)


def test_watchdog_cancelled_branch_does_not_overwrite_expiry() -> None:
    """The Cancelled branch leaves an expiry in progress with its own status, error and reason."""
    T = load_direct_runner()

    def cancelled(sess) -> None:
        sess.expired = "train"
        sess.status, sess.error = "failed", T.stage_fail_text("train")
        raise T.Cancelled()

    def body(root: Path) -> None:
        code, session = run_direct_main(T, root, cancelled)
        assert code == T.EXIT_CANCELLED, code
        assert session["status"] == "failed" and session["error"] == "stage train exceeded its time limit", session
    with_temp(body)


def test_stage_watchdog_cancel_reports_a_fired_expiry() -> None:
    """cancel() returns True once the watchdog has fired, False when it was stopped before its limit."""
    sys.path.insert(0, str(SANDBOX))
    import train_session as T  # type: ignore

    fired = T.StageWatchdog(0.02, lambda: None).start()
    time.sleep(0.3)
    assert fired.cancel() is True
    idle = T.StageWatchdog(10.0, lambda: None).start()
    assert idle.cancel() is False


def test_watchdog_wait_for_expiry_waits_once() -> None:
    """The first call waits its time; the second returns at once (the fired path and the run's finally both call it)."""
    import shutil as _shutil
    sys.path.insert(0, str(SANDBOX))
    import train_session as T  # type: ignore

    work = Path(tempfile.mkdtemp(prefix="watchdog_wait_"))
    try:
        out = work / "session"
        out.mkdir()
        sess = T.Session("09", out, MESH, {}, {})
        t0 = time.time()
        sess.wait_for_expiry(0.2)
        assert time.time() - t0 >= 0.15, "the first call did not wait"
        t1 = time.time()
        sess.wait_for_expiry()
        assert time.time() - t1 < 0.5, "the second call waited again"
        sess.log_file.close()
    finally:
        _shutil.rmtree(work, ignore_errors=True)


def main() -> int:
    tests =[(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    t_all = time.time()
    for name, fn in tests:
        t0 = time.time()
        try:
            fn()
            print(f"PASS {name} ({time.time() - t0:.1f} s)")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {name} ({time.time() - t0:.1f} s): {exc}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"ERROR {name}: {type(exc).__name__}: {exc}")
    print(f"{len(tests) - failed}/{len(tests)} passed in {time.time() - t_all:.1f} s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
