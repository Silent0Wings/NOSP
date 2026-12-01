"""The 231 Interactive entry (tools/sessions/ideas/x231.py): its sizes, files, stages, estimate, and the sandbox copy.

Small and fast: nothing is rendered or trained here. The real sessions (quick and full sizes on the trimmed bonsai scene,
and one through the app's own Interactive path) were run on 2026-12-01; their numbers are in the estimate's comment.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[1]
SESSIONS = REPO / "tools" / "sessions"
SANDBOX = REPO / "tools" / "sessions_sandbox"
SCENE = REPO / "external" / "splat_scenes" / "markkellogg" / "bonsai" / "bonsai_trimmed.ksplat"
PY = sys.executable

if str(SESSIONS) not in sys.path:
    sys.path.insert(0, str(SESSIONS))

from ideas import x231  # noqa: E402


def test_sandbox_copy_is_the_same_file() -> None:
    assert (SESSIONS / "ideas" / "x231.py").read_bytes() == (SANDBOX / "ideas" / "x231.py").read_bytes()


def test_sizes_follow_the_winner() -> None:
    cfg = json.loads(x231.CONFIG.read_text(encoding="utf-8"))
    full, quick = x231.settings("231", False, None), x231.settings("231", True, None)
    assert full["train"] == cfg["views"]["train"]["count"] and full["calib"] == cfg["views"]["calib"]["count"]
    assert full["res"] == cfg["res"] and full["min_own"] == cfg["onion"]["min_own"]
    assert full["net_max_steps"] == cfg["net"]["max_steps"]
    assert quick["train"] < full["train"] and quick["res"] < full["res"] and quick["quick"] is True
    assert full["ladder"] == cfg["ladder"]


def test_expected_files_are_the_three_the_app_reads() -> None:
    sess = SimpleNamespace(mesh_src=Path("some_scene.ksplat"))
    files = x231.expected_files("231", sess)
    assert [Path(f).name for f in files] == ["frame.txt", "onion.bin", "model.bin"]
    assert all(f.startswith("01_policy/") for f in files)


def test_five_stages_in_order() -> None:
    names = [s.name for s in x231.stages("231", x231.settings("231", True, None))]
    assert names == ["scene", "views", "truth", "policy", "check"]


def test_the_winners_flow_is_the_frozen_copy() -> None:
    frozen = REPO / "winning_ideas" / "231_splat_single_onion_cache" / "scripts" / "run_flow.py"
    assert x231.FLOW.is_file() and x231.FLOW.read_bytes() == frozen.read_bytes()


def test_estimate_scales_with_the_scene_and_is_capped() -> None:
    if not SCENE.is_file():
        return
    out = {}
    for quick in (False, True):
        cmd = [PY, "-I", str(SESSIONS / "train_session.py"), "--idea", "231", "--mesh", str(SCENE), "--estimate"]
        proc = subprocess.run(cmd + (["--quick"] if quick else []), capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, proc.stderr
        out[quick] = json.loads(proc.stdout)
    names = [s["name"] for s in out[False]["stages"]]
    assert names[-5:] == ["scene", "views", "truth", "policy", "check"]
    policy = {q: next(s["seconds"] for s in out[q]["stages"] if s["name"] == "policy") for q in out}
    # measured on this scene: 726 s at the full sizes, 68 s at the quick sizes; the estimate stays within a factor of two
    assert 726.0 / 2 <= policy[False] <= 726.0 * 2 and 68.0 / 2 <= policy[True] <= 68.0 * 2
    sys.path.insert(0, str(SESSIONS))
    import estimate as E
    big = E._model("231", False, 0, {"splats": 50_000_000, "train": 384, "calib": 48})
    assert next(s["seconds"] for s in big if s["name"] == "policy") == E.X231_POLICY_MAX_S


# ---- winner 238 (winner 232's session at a 28 dB floor) ------------------------------------------------------------------

def test_238_is_232_with_its_own_floor_and_folder() -> None:
    from ideas import x232, x238
    for name in ("x232.py", "x238.py"):
        assert (SESSIONS / "ideas" / name).read_bytes() == (SANDBOX / "ideas" / name).read_bytes(), name
    s232, s238 = x232.settings("232", False, None), x238.settings("238", False, None)
    assert s232["level_db"] == 30.0 and s238["level_db"] == 28.0
    assert "238_splat_view_stop_floor_28" in s238["recorded_in"] and "232_splat" in s232["recorded_in"]
    assert s238["train"] == s232["train"] and s238["calib"] == s232["calib"] and s238["ladder"] == s232["ladder"]
    assert [s.name for s in x238.stages("238", s238)] == [s.name for s in x232.stages("232", s232)]
    assert x232.WINNER == "232" and x232.IDEA_232.name.startswith("232_")   # the 232 entry itself is untouched by the copy


def test_238_recorded_files_match_their_hashes() -> None:
    import hashlib
    root = REPO / "assets" / "splat_winners"
    lines = [l.split() for l in (root / "files.sha256").read_text(encoding="utf-8").splitlines() if "238/" in l]
    assert len(lines) == 4
    for digest, rel in lines:
        assert hashlib.sha256((root / rel).read_bytes()).hexdigest() == digest, rel
