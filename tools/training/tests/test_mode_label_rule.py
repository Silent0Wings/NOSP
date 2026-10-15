"""
`view_depth_mode_label` rule pins (backlog `view-depth-mode-label-skew`,
sub-task `label-rule-tests`): view wins / axis wins / tie goes to the axis /
a non-finite headroom on either side never promotes VIEW; plus the canonical
bunny counts when the datasets are present.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

TESTS_DIR = Path(__file__).resolve().parent
TRAINING_DIR = TESTS_DIR.parent
REPO_ROOT = TRAINING_DIR.parent.parent
for p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from nosp_train.model1 import VIEW_DEPTH_MODE, view_depth_mode_label  # noqa: E402

RESULTS = REPO_ROOT / ".ignore" / "benchmark_results"


def _records(best_axis, ah, vh):
    dt = np.dtype([("bestAxis", "<u4"), ("headroomPct", "<f4"), ("viewDepthHeadroomPct", "<f4")])
    r = np.zeros(len(best_axis), dtype=dt)
    r["bestAxis"], r["headroomPct"], r["viewDepthHeadroomPct"] = best_axis, ah, vh
    return r


def test_rule_cases():
    nan, inf = float("nan"), float("inf")
    r = _records(
        best_axis=[0, 1, 2, 0, 1, 2, 0],
        ah=[1.0, 2.0, 1.5, 1.0, nan, 1.0, -inf],
        vh=[2.0, 1.0, 1.5, nan, 5.0, inf, -1.0],
    )
    got = view_depth_mode_label(r)
    assert list(got) == [
        VIEW_DEPTH_MODE,  # view beats axis
        1,                # axis beats view -> bestAxis
        2,                # exact tie -> the axis family (strict >)
        0,                # view headroom NaN -> never VIEW
        1,                # axis headroom NaN -> never VIEW, even with a large vh
        2,                # vh = +inf is non-finite -> never VIEW
        0,                # ah = -inf non-finite -> never VIEW
    ]


@pytest.mark.parametrize("name,expected_view", [
    ("bunny_dataset_5000.nospds", 5),
    ("bunny_dataset_multidist.nospds", 26),
])
def test_canonical_bunny_counts(name, expected_view):
    path = RESULTS / name
    if not path.is_file():
        pytest.skip(f"{name} not present")
    from nosp_schema import load_nosp_dataset

    _, records = load_nosp_dataset(path)
    assert int((view_depth_mode_label(records) == VIEW_DEPTH_MODE).sum()) == expected_view
