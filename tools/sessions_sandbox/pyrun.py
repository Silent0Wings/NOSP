"""Run a repo script under `python -I` with the script's own folder on sys.path (isolated mode drops it), inside the sandbox.

    python -I pyrun.py <script.py> [args...]

The sandboxed runner starts it with NOSP_SANDBOX_SESSION and NOSP_SANDBOX_ROOT set: the write guard (sandbox_guard.py) is
installed before the script runs, so the script cannot write into the repository or another session. Without those
variables it refuses to run. No bytecode is written next to the imported scripts.
"""
import os
import runpy
import sys
from pathlib import Path

sys.dont_write_bytecode = True
if len(sys.argv) < 2:
    sys.exit("usage: pyrun.py script.py [args...]")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sandbox_guard as G  # noqa: E402

session, root = os.environ.get(G.ENV_SESSION, ""), os.environ.get(G.ENV_ROOT, "")
if not session or not root:
    sys.exit("pyrun.py of the sandbox runs only as a child of tools/sessions_sandbox/train_session.py")
G.install_hook(Path(session), Path(root))
sys.path.pop(0)
script = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(script.parent))
sys.argv = [str(script), *sys.argv[2:]]
runpy.run_path(str(script), run_name="__main__")
