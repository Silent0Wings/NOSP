"""Shared paths for the idea 178 tests (small and fast: no flow run, no timing, no network)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
IDEA = HERE.parents[1]
REPO = HERE.parents[3]
BIN = REPO / "build" / "bin"
for p in (IDEA / "scripts", REPO / "playground" / "_shared"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
