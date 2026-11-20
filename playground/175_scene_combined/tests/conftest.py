"""Shared paths for the idea 175 tests (no GPU, no tool run, no timing)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
IDEA = HERE.parents[1]
REPO = HERE.parents[3]
for p in (IDEA / "scripts", REPO / "playground" / "_shared", REPO / "tools" / "runq"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
