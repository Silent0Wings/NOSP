"""Pieces shared by the per-idea adapters: the stage record, the errors, and the command lines every idea reuses."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
BIN = REPO / "build" / "bin"
TRAINING = REPO / "tools" / "training"
SHARED = REPO / "playground" / "_shared"
WINNERS = REPO / "winning_ideas"
FOLDERS = {"09": "09_recursive_node_wise_predictor", "59": "59_recursive_node_wise_confirm",
           "47": "47_hybrid_global_local_split", "61": "61_hybrid_root_confirm",
           "56": "56_classifier_vs_sah", "75": "75_root_split_bvh_index"}


class Cancelled(BaseException):
    """Raised by the signal handler; BaseException so no stage's `except Exception` swallows it."""


class StageFailed(RuntimeError):
    pass


class Stage:
    """One stage of a session. `watch`: the stage runs in this process (no child tool to time it), so the runner arms a
    watchdog for it: the stage's estimate times two, and on expiry the session ends as failed (train_session.py)."""

    def __init__(self, name: str, fn: Callable[[Any], None], watch: bool = False):
        self.name = name
        self.fn = fn
        self.watch = bool(watch)


def mesh_name_of(path: Path) -> str:
    name = path.name
    for suffix in (".obj.txt", ".OBJ.TXT", ".obj", ".OBJ", ".txt"):
        if name.endswith(suffix):
            name = name[: -len(suffix)]
            break
    return re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "mesh"


def add_paths(*folders: Path) -> None:
    """Make repo script folders importable (python -I has no script folder and no PYTHONPATH)."""
    for folder in folders:
        if str(folder) not in sys.path:
            sys.path.insert(0, str(folder))


def require_binary(name: str, exe_dir: Path = BIN) -> Path:
    exe = exe_dir / name
    if not exe.is_file():
        raise StageFailed(f"{exe} is not built; build it with `cmake --build --preset release`")
    return exe


def train_recursive_cmd(hier: Path, mesh: Path, out_dir: Path, seed: int, epochs: int, views_holdout: int,
                        device: str) -> List[Any]:
    """The winners' trainer call (idea 09/59 stage `train`, idea 47/61 stage `train_below_root`), on the session's mesh.
    The only change from the recorded runs: --device is the GPU, not cpu (owner rule: training runs on the GPU)."""
    return [TRAINING / "train_recursive_predictor.py", "--hier", hier, "--mesh", mesh, "--out-dir", out_dir,
            "--seed", seed, "--epochs", epochs, "--views-holdout", views_holdout, "--device", device]


def default_seeds(seeds: Optional[Sequence[int]], fallback: Sequence[int] = (1337,)) -> List[int]:
    return [int(s) for s in (seeds if seeds else fallback)]


def read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


# -- sessions that build on another session (160, 165 on 149; 62 on 56; 81 on 75) -----------------------------

_SHA_CACHE: Dict[Tuple[str, int, int], str] = {}  # (path, size, mtime) -> digest: an estimate of every idea hashes the mesh once


def sha256_of(path: Path) -> str:
    import hashlib
    import os

    st = os.stat(path)
    key = (str(Path(path).resolve()), st.st_size, st.st_mtime_ns)
    if key in _SHA_CACHE:
        return _SHA_CACHE[key]
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    _SHA_CACHE[key] = h.hexdigest()
    return _SHA_CACHE[key]


def find_base(sessions_dir: Path, base_idea: str, mesh_src: Path, quick: bool,
              explicit: Optional[Path] = None, match: Optional[Callable[[Dict[str, Any]], str]] = None) -> Optional[Path]:
    """The finished session of `base_idea` on the same mesh (same file bytes, same short name) that a follow-up idea reuses.

    `explicit` (a session folder) is checked and used as it is, or refused with a StageFailed that says why. Without it the
    newest done session with the same quick flag wins, else the newest done one of any size. None when there is none.
    `match` (optional): a further check of the candidate's session.json, '' when it fits, else the reason (175 asks a 169
    session for the same fill settings)."""
    want_sha, want_name = sha256_of(mesh_src), mesh_name_of(mesh_src)

    def usable(folder: Path) -> str:
        """'' when the folder is a done session of the base idea on this mesh with every listed file; else the reason."""
        try:
            d = json.loads((folder / "session.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return "no readable session.json"
        if d.get("idea") != base_idea:
            return f"it is idea {d.get('idea')}, not {base_idea}"
        if d.get("status") != "done":
            return f"its status is {d.get('status')}"
        if d.get("mesh_sha256") != want_sha or d.get("mesh_name") != want_name:
            return "it was trained on another mesh"
        missing = [rel for rel in d.get("files", []) if not (folder / rel).is_file()]
        if missing:
            return f"files missing: {', '.join(missing[:3])}"
        return match(d) if match is not None else ""

    if explicit is not None:
        why = usable(explicit)
        if why:
            raise StageFailed(f"the base session {explicit.name} cannot be used: {why}")
        return explicit
    found: List[Tuple[int, str, Path]] = []
    for sj in sessions_dir.glob("*/session.json") if sessions_dir.is_dir() else []:
        folder = sj.parent
        if usable(folder):
            continue
        d = json.loads(sj.read_text(encoding="utf-8"))
        same = bool(d.get("settings", {}).get("quick")) == bool(quick)
        found.append((1 if same else 0, folder.name, folder))
    return max(found)[2] if found else None


def base_settings_of(folder: Path) -> Dict[str, Any]:
    return dict(json.loads((folder / "session.json").read_text(encoding="utf-8")).get("settings", {}))


def copy_base_files(sess, base: Path, extra: Sequence[str] = ()) -> List[str]:
    """Copy the base session's output files into this session, same relative names (the app reads them from here).
    `extra`: more files of the base folder the follow-up needs (copied when they exist, listed or not)."""
    import shutil

    files = list(json.loads((base / "session.json").read_text(encoding="utf-8")).get("files", []))
    files += [rel for rel in extra if rel not in files and (base / rel).is_file()]
    for rel in files:
        dst = sess.out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(base / rel, dst)
    sess.log(f"reused {len(files)} files of session {base.name}")
    return list(files)


def configure_base(s: Dict[str, Any], base_idea: str, args, mesh_src: Path, sessions_dir: Path,
                   own_keys: Sequence[str]) -> Optional[Path]:
    """Find the base session (the command line's --base-session, else the newest on this mesh) and fold its settings into `s`.
    `own_keys` keep the follow-up idea's own values. Sets s['base_session'] (folder name, None = the base trains inside this
    session) and s['_base_path']."""
    base = find_base(sessions_dir, base_idea, mesh_src, bool(s["quick"]), Path(args.base_session) if args.base_session else None)
    if base is not None:
        keep = {k: s[k] for k in own_keys}
        s.update(base_settings_of(base))
        s.update(keep)
        s["base_idea"] = base_idea
        s["base_session"] = base.name
        s["_base_path"] = str(base)
    return base
