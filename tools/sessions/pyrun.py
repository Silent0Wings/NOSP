"""Run a repo script under `python -I` with the script's own folder on sys.path (isolated mode drops it).

    python -I pyrun.py <script.py> [args...]
"""
import runpy
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ next to the winners' scripts

if len(sys.argv) < 2:
    sys.exit("usage: pyrun.py script.py [args...]")
script = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(script.parent))
sys.argv = [str(script), *sys.argv[2:]]
runpy.run_path(str(script), run_name="__main__")
