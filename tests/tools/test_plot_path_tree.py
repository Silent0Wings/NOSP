"""plot_path_tree.py: PNGs from a small fixture, skipped panels, and refusals.

    python tests/tools/test_plot_path_tree.py

Exit 0 on success, 1 on a failed check.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "training" / "plot_path_tree.py"
PNG_MAGIC = b"\x89PNG"

REPORT = """tree,alpha,raySet,rays,boxTests,triTests,cost,costRatioVsSah,leaves,maxDepth,buildMs
sah,,train,4,1,1,1,1,1,1,1
sah,,heldout,4,1,1,1,1,1,1,1
path,0,train,4,1,1,1,1,1,1,1
path,0,heldout,4,1,1,1,1,1,1,1
path,1,train,4,1,1,1,0.96,1,1,1
path,1,heldout,4,1,1,1,0.97,1,1,1
root_plane,,train,4,1,1,1,1.01,1,1,1
root_plane,,heldout,4,1,1,1,1.01,1,1,1
"""
FRAMES = """tree,alpha,frame,pathCost,sahCost,costRatio
path,0,0,1,1,1
path,0,1,1,1,1
path,1,0,1,1,0.96
path,1,1,1,1,0.95
root_plane,,0,1,1,1.01
"""
DEPTH = """tree,alpha,depth,leafCount,primCount
sah,,1,1,3
sah,,2,1,5
path,1,1,1,2
path,1,2,1,6
"""


def run(*args: str) -> int:
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True).returncode


def main() -> int:
    failures = 0

    def check(ok: bool, what: str) -> None:
        nonlocal failures
        print(("PASS " if ok else "FAIL ") + what)
        failures += 0 if ok else 1

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "runs"
        path = root / "front_arc"
        path.mkdir(parents=True)
        (path / "report.csv").write_text(REPORT, encoding="utf-8")
        (path / "per_frame.csv").write_text(FRAMES, encoding="utf-8")
        (path / "leaf_depth.csv").write_text(DEPTH, encoding="utf-8")

        out = Path(tmp) / "plots"
        check(run(str(root), "--out", str(out)) == 0, "full fixture exits 0")
        for name in ("per_frame_ratio.png", "alpha_sweep.png", "leaf_depth.png"):
            png = out / name
            check(png.is_file() and png.read_bytes()[:4] == PNG_MAGIC, f"{name} is a PNG")

        # The default output folder must not be read back as a path on a second run.
        check(run(str(root)) == 0 and run(str(root)) == 0, "default --out survives a second run")

        (path / "leaf_depth.csv").unlink()
        out2 = Path(tmp) / "plots2"
        check(run(str(root), "--out", str(out2)) == 0, "missing leaf_depth.csv still exits 0")
        check(not (out2 / "leaf_depth.png").exists(), "its panel is skipped, not faked")

        (path / "report.csv").write_text("tree,alpha\npath,1\n", encoding="utf-8")
        out3 = Path(tmp) / "plots3"
        check(run(str(root), "--out", str(out3)) == 0, "wrong report.csv columns still exit 0")
        check(not (out3 / "alpha_sweep.png").exists(), "its panel is skipped")

        empty = Path(tmp) / "empty"
        empty.mkdir()
        check(run(str(empty), "--out", str(Path(tmp) / "plots4")) == 2, "nothing to plot exits 2")
        check(run(str(Path(tmp) / "nope")) == 2, "missing DIR exits 2")

    print(f"plot_path_tree: {failures} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
