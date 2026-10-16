"""
Lint: the camera module's quaternion conventions have ONE implementation
(orbit-generator-reconciliation `stage2-one-quaternion`, entry `one-quaternion-lint`).

Until 2026-10-15 the direction-only (yaw/pitch) pose quaternion was copied
byte-for-byte into four files and the basis quaternion lived privately inside
TrajectorySmoother.cpp. Both now live in include/nosp/camera/CameraQuaternion.hpp.
This test fails when either is re-implemented anywhere else in src/ or include/.

Signatures (chosen so unrelated code does not match: PoseTensorEncoder.cpp also
calls atan2(uz, ux) for an azimuth FEATURE, which is not a quaternion):
  * yaw/pitch composition:   `w = cy * cp`  (q = Ry(yaw) * Rx(pitch))
  * basis conversion:        a `QuatFromBasis(...) {` function definition
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
HOME = "include/nosp/camera/CameraQuaternion.hpp"

YAW_PITCH_RE = re.compile(r"\bw\s*=\s*cy\s*\*\s*cp\b")

# Files allowed to re-encode on purpose, with the reason. The E06 model DECODES
# a record (yaw/pitch from the stored quaternion) and re-encodes the decoded
# angles to measure reconstruction error: an independent check of the shared
# encoder, which would be vacuous if it called the encoder it is checking.
ALLOWED_REENCODERS = {
    "src/render/example/models/CollectionLoopModel.cpp":
        "ReconstructionError: decode -> re-encode round-trip check (variable `qw`)",
}
BASIS_DEF_RE = re.compile(r"\bQuatFromBasis\s*\([^;{)]*\)\s*(?:const\s*)?(?:noexcept\s*)?\{")


def find_violations(files):
    """files: iterable of (repo-relative path, text). Returns [(path, kind)]."""
    out = []
    for rel, text in files:
        if rel.replace("\\", "/") == HOME:
            continue
        if YAW_PITCH_RE.search(text) and rel.replace("\\", "/") not in ALLOWED_REENCODERS:
            out.append((rel, "yaw/pitch quaternion"))
        if BASIS_DEF_RE.search(text):
            out.append((rel, "QuatFromBasis definition"))
    return out


def repo_files():
    for base in ("src", "include"):
        for path in (REPO_ROOT / base).rglob("*"):
            if path.suffix in (".cpp", ".hpp", ".h", ".cc"):
                yield str(path.relative_to(REPO_ROOT)).replace("\\", "/"), path.read_text(
                    encoding="utf-8", errors="replace")


def test_single_implementation():
    home = (REPO_ROOT / HOME).read_text(encoding="utf-8")
    assert YAW_PITCH_RE.search(home), "the yaw/pitch signature no longer matches its home"
    assert BASIS_DEF_RE.search(home), "the QuatFromBasis signature no longer matches its home"
    violations = find_violations(repo_files())
    assert not violations, f"quaternion re-implemented outside {HOME}: {violations}"


def test_detector_is_not_vacuous():
    seeded = [
        ("src/x/Copy.cpp", "    double w = cy * cp;\n    double x = cy * sp;\n"),
        ("src/x/Basis.cpp", "Quat QuatFromBasis(Vector3 f, Vector3 r, Vector3 u) {\n  return {};\n}\n"),
        ("src/neural/PoseTensorEncoder.cpp", "const double theta = std::atan2(uz, ux);\n"),
        (HOME, "double w = cy * cp;"),
    ]
    got = find_violations(seeded)
    assert got == [("src/x/Copy.cpp", "yaw/pitch quaternion"),
                   ("src/x/Basis.cpp", "QuatFromBasis definition")], got


if __name__ == "__main__":
    failures = 0
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {name}: {exc}")
    print(f"one_quaternion: {len(tests)} tests, {failures} failures")
    sys.exit(1 if failures else 0)
