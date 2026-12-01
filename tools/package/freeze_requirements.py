"""Write tools/install/requirements-training.lock from the developer venv (read-only: only `pip freeze`).

The lock pins every package the training scripts use to the exact version in tools/training/.venv, so the
in-app installer (tools/install/install_training_deps.ps1) rebuilds the same environment on a user's machine.
Dev-only packages (pytest and its helpers) are dropped. torch comes from the PyTorch CUDA 12.6 index.
The tree libraries of the splat winners 232 and 231 (scikit-learn, LightGBM and what they import) are added with the exact
versions of tools/tabular/.venv, the environment their recorded runs used (owner 2026-12-01).

Usage: python -I tools/package/freeze_requirements.py [--venv-python PATH] [--out PATH] [--check]
  --check: compare the existing lock with the venv and exit 1 on any difference (no write).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_PY = REPO / "tools" / "training" / ".venv" / "Scripts" / "python.exe"
DEFAULT_OUT = REPO / "tools" / "install" / "requirements-training.lock"
TORCH_INDEX = "https://download.pytorch.org/whl/cu126"
# pytest and the packages only pytest pulls in (Python 3.9): not needed to train.
DEV_ONLY = {"pytest", "iniconfig", "pluggy", "exceptiongroup", "tomli", "pygments"}
REQUIRED = {"torch", "numpy", "onnx", "onnxruntime"}
TREE_PY = REPO / "tools" / "tabular" / ".venv" / "Scripts" / "python.exe"
# the tree libraries and the packages only they import; numpy is shared and must be the same version in both environments
TREE_NAMES = ("joblib", "lightgbm", "scikit-learn", "scipy", "threadpoolctl")


def tree_pins(training: list[str]) -> list[str]:
    """The tree-library pins of tools/tabular/.venv (read-only: only `pip freeze`)."""
    if not TREE_PY.exists():
        raise SystemExit(f"freeze: no tree-library environment at {TREE_PY}")
    out = subprocess.run([str(TREE_PY), "-I", "-m", "pip", "freeze", "--all", "--exclude-editable"],
                         capture_output=True, text=True, timeout=120, check=True).stdout
    found = {}
    for line in out.splitlines():
        line = line.strip()
        if "==" in line and not line.startswith("#"):
            found[line.split("==", 1)[0].strip().lower().replace("_", "-")] = line
    missing = [n for n in TREE_NAMES if n not in found]
    if missing:
        raise SystemExit(f"freeze: the tree-library environment lacks {missing}")
    numpy_here = [l for l in training if l.lower().startswith("numpy==")]
    if not numpy_here or found.get("numpy") != numpy_here[0]:
        raise SystemExit(f"freeze: numpy differs between the two environments: {numpy_here} and {found.get('numpy')}")
    have = {l.split("==", 1)[0].lower().replace("_", "-") for l in training}
    return [found[n] for n in TREE_NAMES if n not in have]


def frozen(python: Path) -> list[str]:
    out = subprocess.run([str(python), "-I", "-m", "pip", "freeze", "--all", "--exclude-editable"],
                         capture_output=True, text=True, timeout=120, check=True).stdout
    keep = []
    for line in out.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "==" not in line:
            continue
        name = line.split("==", 1)[0].strip().lower().replace("_", "-")
        if name in DEV_ONLY or name in {"pip", "setuptools", "wheel"}:
            continue
        keep.append(line)
    names = {l.split("==", 1)[0].lower() for l in keep}
    missing = REQUIRED - names
    if missing:
        raise SystemExit(f"freeze: the venv lacks {sorted(missing)}")
    torch = [l for l in keep if l.lower().startswith("torch==")]
    if not torch or "+cu126" not in torch[0]:
        raise SystemExit(f"freeze: torch is not the cu126 build: {torch}")
    return sorted(keep + tree_pins(keep), key=str.lower)


def render(lines: list[str], python: Path) -> str:
    version = subprocess.run([str(python), "-I", "-c", "import sys; print('%d.%d.%d' % sys.version_info[:3])"],
                             capture_output=True, text=True, timeout=60, check=True).stdout.strip()
    head = [
        "# NOSP training dependencies, exact versions frozen from tools/training/.venv by tools/package/freeze_requirements.py.",
        "# The tree libraries (scikit-learn, LightGBM, scipy, joblib, threadpoolctl) are frozen from tools/tabular/.venv.",
        f"# Python {version} x64. Installed by tools/install/install_training_deps.ps1 with --no-deps --only-binary=:all:.",
        f"--extra-index-url {TORCH_INDEX}",
    ]
    return "\n".join(head + lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--venv-python", type=Path, default=DEFAULT_PY)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if not a.venv_python.exists():
        print(f"freeze: no venv python at {a.venv_python}", file=sys.stderr)
        return 2
    text = render(frozen(a.venv_python), a.venv_python)
    if a.check:
        old = a.out.read_text(encoding="utf-8") if a.out.exists() else ""
        pins = lambda t: sorted(l for l in t.splitlines() if "==" in l and not l.startswith("#"))
        if pins(old) != pins(text):
            print("freeze: the lock differs from the venv", file=sys.stderr)
            return 1
        print(f"freeze: {a.out} matches the venv ({len(pins(text))} pins)")
        return 0
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_bytes(text.encode("utf-8"))
    print(f"freeze: wrote {a.out} ({text.count('==')} pins)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
