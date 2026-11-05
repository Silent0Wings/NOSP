"""nosp_structsel --rays: the sidecar header must record the ray count actually traced.

GenerateRayGrid clamps M to [16, 128], so --rays 8 traces 256 rays. It used to write 64 in
raysPerView. Values of 16 or more must keep their count.

    python tests/tools/test_structsel_rays_header.py <path to nosp_structsel>

Exit 0 on success, 1 on a failed check.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools" / "training"))

from nosp_struct_schema import read_nospstruct  # noqa: E402

POSES = (
    "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius\n"
    "0,0.0349,-0.0305,-0.0024,-0.0168,0.1102,-0.0015,0,1,0,45,359.0,-69.8,0.15\n"
    "1,-0.1800,0.1100,-0.0015,-0.0168,0.1102,-0.0015,0,1,0,45,180.0,0.0,0.16\n"
    "2,-0.0168,0.2700,-0.0015,-0.0168,0.1102,-0.0015,0,0,1,45,0.0,89.0,0.16\n"
)


def run_tool(exe: str, poses: Path, out: Path, rays: int) -> dict:
    subprocess.run([str(Path(exe).resolve()), "--poses", str(poses), "--out", str(out), "--rays", str(rays),
                    "--threads", "2", "--no-nosp-oracle"], check=True, capture_output=True, text=True)
    return read_nospstruct(out / "structures.nospstruct")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        poses = tmp_dir / "poses.csv"
        poses.write_text(POSES, encoding="utf-8")
        for rays, expected in ((1, 256), (8, 256), (15, 256), (16, 256), (17, 289), (64, 4096), (128, 16384),
                               (500, 16384)):
            ds = run_tool(sys.argv[1], poses, tmp_dir / f"r{rays}", rays)
            got = ds["header"]["rays_per_view"]
            print(f"--rays {rays}: raysPerView {got} (expected {expected})")
            if got != expected:
                failures.append(f"--rays {rays}: raysPerView {got}, expected {expected}")
        # Below the bound the same grid is traced, so the header's claim can be checked against the work.
        a = (tmp_dir / "r8" / "structures.nospstruct").read_bytes()
        b = (tmp_dir / "r16" / "structures.nospstruct").read_bytes()
        if a != b:
            failures.append("--rays 8 and --rays 16 wrote different sidecars")
    for failure in failures:
        print("FAIL:", failure, file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
