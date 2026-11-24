"""The write guard of the sandboxed session runner (tools/sessions_sandbox/train_session.py, the one the app calls).

A session may write only inside its own folder, and that folder lives outside the repository, in
%LOCALAPPDATA%\\NOSP\\sessions\\<stamp>_<idea>_<mesh>\\. The recorded runs that decided the winners (winning_ideas/,
playground/, every other file of the repository) and the other sessions (the base sessions a follow-up idea copies from)
are read only. Three layers:

    1. check_command     every output argument (--out, --out-dir, --stats-out, --dump-poses, --rows-json ...) of a child
                         tool must resolve inside the session folder, or the tool is not started (SandboxRefused).
    2. child_env / cwd   every child runs with its working directory, TEMP, TMP and TMPDIR inside the session folder and
                         with PYTHONDONTWRITEBYTECODE=1 (no __pycache__ next to the winners' scripts it imports).
    3. install_hook      a Python audit hook (in the runner and in every Python child, via pyrun.py) refuses any write,
                         rename, delete or mkdir inside the repository or inside another session; refusals are counted,
                         so a stage that swallows the error still ends the session as failed.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any, Iterable, List, Optional, Sequence

REPO = Path(__file__).resolve().parents[2]
SANDBOX_FLAG = "--sandbox-session"
ENV_SESSION = "NOSP_SANDBOX_SESSION"
ENV_ROOT = "NOSP_SANDBOX_ROOT"
TMP_NAME = "_tmp"

# a flag whose value a tool writes: --out, --out-dir, --stats-out, --table-out ... and the few named otherwise
_OUTPUT_FLAG = re.compile(r"^--(?:[a-z0-9]+-)*out(?:-[a-z0-9]+)*$|^--(?:dump-poses|dump-features|rows-json|fixture)$")


class SandboxRefused(PermissionError):
    """A write outside the session folder (or into the repository) was refused."""


def sessions_root() -> Path:
    """%LOCALAPPDATA%\\NOSP\\sessions (resolved). Refused when LOCALAPPDATA is unset or points into the repository."""
    base = os.environ.get("LOCALAPPDATA", "").strip()
    if not base:
        raise SandboxRefused("LOCALAPPDATA is not set: the sandboxed sessions live in %LOCALAPPDATA%\\NOSP\\sessions")
    root = Path(os.path.realpath(Path(base) / "NOSP" / "sessions"))
    if inside(root, REPO):
        raise SandboxRefused(f"the sessions root {root} is inside the repository {REPO}; it must be outside")
    return root


def _norm(path: Any) -> Optional[str]:
    if isinstance(path, int) or path is None:
        return None  # a file descriptor: its path was checked when it was opened
    if isinstance(path, bytes):
        path = os.fsdecode(path)
    try:
        return os.path.normcase(os.path.realpath(os.fspath(path)))
    except (TypeError, ValueError, OSError):
        return None


def inside(path: Any, folder: Any) -> bool:
    """True when `path` resolves (symlinks, .., case on Windows) to `folder` or below it."""
    p, f = _norm(path), _norm(folder)
    if p is None or f is None:
        return False
    try:
        return os.path.commonpath([p, f]) == f
    except ValueError:  # another drive
        return False


def check_out(path: Path, root: Path) -> Path:
    """--out of the runner: a direct child folder of the sessions root (not the root, not inside another session)."""
    out = Path(os.path.realpath(path))
    if _norm(out.parent) != _norm(root):
        raise SandboxRefused(f"--out {path} resolves to {out}, which is not a session folder directly inside {root}")
    return out


def check_inside_root(path: Path, root: Path, what: str) -> Path:
    p = Path(os.path.realpath(path))
    if not inside(p, root):
        raise SandboxRefused(f"{what} {path} resolves to {p}, outside the sessions root {root}")
    return p


def output_args(cmd: Sequence[str]) -> List[str]:
    """The values of the output flags of a command line (both `--out X` and `--out=X`)."""
    found: List[str] = []
    for i, arg in enumerate(cmd):
        if arg.startswith("--") and "=" in arg:
            flag, value = arg.split("=", 1)
            if _OUTPUT_FLAG.match(flag):
                found.append(value)
        elif _OUTPUT_FLAG.match(arg) and i + 1 < len(cmd):
            found.append(cmd[i + 1])
    return found


def check_command(cmd: Sequence[str], session: Path) -> None:
    """Refuses a child command whose output argument does not resolve inside `session` (relative = from the session)."""
    for value in output_args(cmd):
        target = Path(value) if os.path.isabs(value) else session / value
        if not inside(target, session) or inside(target, REPO):
            raise SandboxRefused(f"refused to start {Path(cmd[0]).name}: its output {value} is outside the session folder {session}")


def child_env(session: Path, root: Path, base: Optional[dict] = None) -> dict:
    tmp = session / TMP_NAME
    tmp.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ if base is None else base)
    env.update({"TEMP": str(tmp), "TMP": str(tmp), "TMPDIR": str(tmp), "PYTHONDONTWRITEBYTECODE": "1",
                ENV_SESSION: str(session), ENV_ROOT: str(root)})
    env.pop("PYTHONPYCACHEPREFIX", None)
    return env


# -- the audit hook ---------------------------------------------------------------------------------------------

_WRITE_MODE = set("wax+")
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
_ONE = {"os.mkdir": 0, "os.remove": 0, "os.rmdir": 0, "os.truncate": 0, "os.chmod": 0, "os.utime": 0, "shutil.rmtree": 0,
        "os.removexattr": 0, "os.setxattr": 0}
_BOTH = ("os.rename", "os.replace", "shutil.move")
_DEST = ("shutil.copyfile", "shutil.copytree", "os.link", "os.symlink", "shutil.copymode", "shutil.copystat")
REFUSED: List[str] = []
_installed: List[Path] = []


def _written(event: str, args: tuple) -> Iterable[Any]:
    if event == "open":
        path, mode, flags = (tuple(args) + (None, None, None))[:3]
        if isinstance(mode, str):
            if _WRITE_MODE & set(mode):
                yield path
        elif isinstance(flags, int) and flags & _WRITE_FLAGS:
            yield path
    elif event in _ONE:
        yield args[0]
    elif event in _BOTH:
        yield args[0]
        yield args[1]
    elif event in _DEST:
        yield args[1]


def install_hook(session: Path, root: Path) -> None:
    """Refuse every write into the repository or into another session, in this process, from now on."""
    if _installed:
        return
    session_n, root_n, repo_n = _norm(session), _norm(root), _norm(REPO)
    events = frozenset(("open",) + tuple(_ONE) + _BOTH + _DEST)

    def allowed(path: Any) -> bool:
        p = _norm(path)
        if p is None:
            return True

        def under(f: Optional[str]) -> bool:
            try:
                return f is not None and os.path.commonpath([p, f]) == f
            except ValueError:
                return False

        if under(repo_n):
            return False
        if under(root_n) and not under(session_n):
            return False
        return True

    def hook(event: str, args: tuple) -> None:
        if event not in events:
            return
        for path in _written(event, args):
            if not allowed(path):
                msg = f"{event} of {os.fsdecode(path) if isinstance(path, (bytes, str)) else path} refused: outside the session folder"
                REFUSED.append(msg)
                raise SandboxRefused(msg)

    sys.addaudithook(hook)
    _installed.append(session)
