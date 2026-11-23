"""Session runner of the interactive mode (tools/sessions/train_session.py): layout, session.json, progress, cancel.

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


MEASURED_QUICK = {"09": 11.0, "75": 5.0, "149": 19.0, "14": 7.0, "157": 11.6, "146": 8.9, "168": 13.6, "169": 24.1, "175": 28.3}  # wall seconds of the quick runs on the torus (this machine, warm; a cold first run took 36)


def test_estimate_quick_within_factor_two() -> None:
    for idea, wall in MEASURED_QUICK.items():
        proc = subprocess.run([PY, "-I", str(RUNNER), "--idea", idea, "--mesh", str(MESH), "--quick", "--estimate"],
                              capture_output=True, text=True, timeout=60)
        assert proc.returncode == 0, proc.stderr
        est = json.loads(proc.stdout)
        assert est["stages"] and abs(est["total_seconds"] - sum(s["seconds"] for s in est["stages"])) < 0.5
        assert wall / 2 <= est["total_seconds"] <= wall * 2, (idea, est["total_seconds"], wall)
        print(f"  estimate {idea} quick: {est['total_seconds']} s against {wall} s measured ({est['source']})")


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

        # the estimate is 149's typical (warm GPU) time plus the cache stage; the first run after idle (labels 17 s, not 4 s) is reported apart as total_seconds_cold
        total = estimate("160")
        assert abs(total - estimate("149") - 0.2) < 0.15, (total, estimate("149"))
        assert seconds / 2 <= total <= seconds * 3, (total, seconds)
        cold = json.loads(subprocess.run([PY, "-I", str(RUNNER), "--idea", "160", "--mesh", str(MESH), "--quick", "--estimate", "--sessions-dir", str(empty_sessions(root))], capture_output=True, text=True, timeout=60).stdout)
        assert cold["total_seconds_cold"] > total + 10 and "first run" in cold["cold_note"], cold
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


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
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
