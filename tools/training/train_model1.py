#!/usr/bin/env python3
"""Thin entry point for Model 1 training: the code lives in nosp_train/model1_cli.py.

    python tools/training/train_model1.py --dataset path/to/dataset.nospds --epochs 25

`import train_model1` returns that module itself, so its functions and constants, private
ones included, keep their names and can still be patched by tests.
"""
from __future__ import annotations

import sys
from pathlib import Path

TRAINING_DIR = Path(__file__).resolve().parent
for _path in (str(TRAINING_DIR), str(TRAINING_DIR.parents[1])):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from nosp_train import model1_cli  # noqa: E402

if __name__ == "__main__":
    model1_cli.main()
else:
    sys.modules[__name__] = model1_cli
