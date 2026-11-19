"""
examples_manifest.json determinism (audit_20261006-182259, W2).

    python tests/lint/test_manifest_determinism.py <build_dir> <source_dir>

Configures the project a SECOND time into a throwaway build directory, with the
generator and compilers recorded in <build_dir>/CMakeCache.txt, then
byte-compares the two manifests. Rows hold paths relative to the build
directory, so two independent configures must produce identical bytes.
Exit 0 = identical, 1 = different, 2 = the scratch configure failed.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def cache_value(cache: str, key: str) -> str | None:
    m = re.search(rf"^{re.escape(key)}:[A-Z]+=(.*)$", cache, re.MULTILINE)
    return m.group(1).strip() if m else None


def main() -> int:
    build = Path(sys.argv[1]).resolve()
    source = Path(sys.argv[2]).resolve()
    cache = (build / "CMakeCache.txt").read_text(encoding="utf-8", errors="replace")
    # The cmake that configured <build_dir>: plain "cmake" may not be on PATH where
    # CTest runs (e.g. a VS-bundled cmake outside a developer prompt).
    args = [cache_value(cache, "CMAKE_COMMAND") or "cmake", "-S", str(source)]
    gen = cache_value(cache, "CMAKE_GENERATOR")
    if gen:
        args += ["-G", gen]
    for key in ("CMAKE_MAKE_PROGRAM", "CMAKE_C_COMPILER", "CMAKE_CXX_COMPILER", "CMAKE_BUILD_TYPE",
                "NOSP_BUILD_BENCHMARKS"):
        val = cache_value(cache, key)
        if val:
            args.append(f"-D{key}={val}")
    # Tests must be ON so every test-registering example fragment runs exactly
    # as in the main build (the manifest records each row's smoke/verify flags).
    args.append("-DNOSP_BUILD_TESTS=ON")

    scratch = Path(tempfile.mkdtemp(prefix="nosp_manifest_det_"))
    try:
        proc = subprocess.run(args + ["-B", str(scratch)], capture_output=True, text=True)
        if proc.returncode != 0:
            print(proc.stdout[-2000:], proc.stderr[-2000:], sep="\n", file=sys.stderr)
            print("manifest_determinism: scratch configure failed", file=sys.stderr)
            return 2
        a = (build / "examples" / "examples_manifest.json").read_bytes()
        b = (scratch / "examples" / "examples_manifest.json").read_bytes()
        if a == b:
            print(f"PASS  manifest_deterministic: two independent configures -> identical "
                  f"{len(a)}-byte manifest")
            return 0
        print("FAIL  manifest_deterministic: the scratch configure wrote a different manifest")
        for i, (x, y) in enumerate(zip(a.splitlines(), b.splitlines())):
            if x != y:
                print(f"  first difference at line {i + 1}:\n    {x[:200]!r}\n    {y[:200]!r}")
                break
        return 1
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
