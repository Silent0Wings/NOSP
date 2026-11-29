"""Idea 230 - the flat tree format and the union rule of the tree helpers. Hand-made trees only: numpy and pytest, no
scikit-learn, no LightGBM, no GPU, no built tool. Nothing is written to disk."""
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import tree_flat as TF  # noqa: E402  (imports numpy only; the libraries are imported inside its functions)


def _leaf(value):
    return {"feature": -1, "threshold": 0.0, "left": -1, "right": -1, "value": value}


def _two_trees():
    """Tree a splits on input 0 at 0.5 (left leaf 1.0, right leaf 3.0). Tree b splits on input 1 at 0.0 (left -2.0,
    right 4.0). Both are written with tree-local child ids, as the helpers take them."""
    tree_a = [{"feature": 0, "threshold": 0.5, "left": 1, "right": 2, "value": 0.0}, _leaf(1.0), _leaf(3.0)]
    tree_b = [{"feature": 1, "threshold": 0.0, "left": 1, "right": 2, "value": 0.0}, _leaf(-2.0), _leaf(4.0)]
    return [tree_a, tree_b]


# -- thresholds -----------------------------------------------------------------------------------------------------------

def test_floor_float32_never_rounds_up():
    values = np.array([0.1, 1.2, 2.5, -0.3, 1.0, 1e-9, 12345.678901234])
    out = TF.floor_float32(values)
    assert out.dtype == np.float32
    assert (out.astype(np.float64) <= values).all()
    assert (np.nextafter(out, np.float32(np.inf)).astype(np.float64) > values).all()
    assert TF.floor_float32([1.0, 2.5])[0] == np.float32(1.0)  # an exact float32 stays


def test_float32_input_routes_as_the_float64_library_threshold_does():
    # x = float32(0.1) is 0.10000000149 > 0.1, so the library's float64 test sends it right. The flat file must too.
    trees = [[{"feature": 0, "threshold": 0.1, "left": 1, "right": 2, "value": 0.0}, _leaf(-1.0), _leaf(1.0)]]
    header, arrays = TF.flatten_trees(trees, TF.MODE_MEAN, 1)
    x = np.array([[np.float32(0.1)]], np.float32)
    assert float(x[0, 0]) > 0.1
    assert TF.forest_predict(header, arrays, x)[0] == pytest.approx(1.0)


# -- flattening -------------------------------------------------------------------------------------------------------------

def test_flatten_layout_header_roots_and_global_child_ids():
    header, arrays = TF.flatten_trees(_two_trees(), TF.MODE_MEAN, 2)
    assert header.tolist() == [TF.FOREST_MAGIC, TF.MODE_MEAN, 2, 6]
    assert arrays["roots"].tolist() == [0, 3]
    assert arrays["feature"].tolist() == [0, -1, -1, 1, -1, -1]
    assert arrays["left"].tolist() == [1, -1, -1, 4, -1, -1]
    assert arrays["right"].tolist() == [2, -1, -1, 5, -1, -1]
    assert arrays["value"].tolist() == [0.0, 1.0, 3.0, 0.0, -2.0, 4.0]
    assert arrays["threshold"].dtype == np.float32
    assert arrays["threshold"].tolist()[0] == pytest.approx(0.5)


def test_flatten_refuses_bad_trees():
    with pytest.raises(ValueError):
        TF.flatten_trees([], TF.MODE_MEAN, 2)                       # no trees
    with pytest.raises(ValueError):
        TF.flatten_trees(_two_trees(), 2, 2)                        # unknown mode
    with pytest.raises(ValueError):
        TF.flatten_trees(_two_trees(), TF.MODE_MEAN, 1)             # feature 1 is not one of 1 input
    back = [[{"feature": 0, "threshold": 0.5, "left": 0, "right": 2, "value": 0.0}, _leaf(1.0), _leaf(3.0)]]
    with pytest.raises(ValueError):
        TF.flatten_trees(back, TF.MODE_MEAN, 2)                     # a child id that is not later than its parent


# -- walking the forest -----------------------------------------------------------------------------------------------------

def test_forest_predict_mean_and_sum_modes():
    x = np.array([[0.2, -1.0], [0.9, 0.5]], np.float32)
    header, arrays = TF.flatten_trees(_two_trees(), TF.MODE_MEAN, 2)
    assert TF.forest_predict(header, arrays, x).tolist() == pytest.approx([-0.5, 3.5])
    header_s, arrays_s = TF.flatten_trees(_two_trees(), TF.MODE_SUM, 2)
    assert TF.forest_predict(header_s, arrays_s, x).tolist() == pytest.approx([-1.0, 7.0])


def test_forest_apply_gives_global_leaf_ids_per_tree():
    _, arrays = TF.flatten_trees(_two_trees(), TF.MODE_MEAN, 2)
    x = np.array([[0.2, -1.0], [0.9, 0.5]], np.float32)
    leaves = TF.forest_apply(arrays, x)
    assert leaves.tolist() == [[1, 4], [2, 5]]
    local = leaves - arrays["roots"].astype(np.int64)           # tree-local ids, as scikit-learn's apply() gives
    assert local.tolist() == [[1, 1], [2, 2]]


def test_leaf_union_masks_ors_the_needed_rows_of_each_leaf():
    _, arrays = TF.flatten_trees(_two_trees(), TF.MODE_MEAN, 2)
    x = np.array([[0.2, -1.0], [0.9, 0.5], [0.1, 0.3], [0.7, -2.0]], np.float32)
    need = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [0, 0, 1]], bool)
    ids, masks = TF.leaf_union_masks(TF.forest_apply(arrays, x), need)
    assert ids.tolist() == [1, 2, 4, 5]
    assert masks.tolist() == [[True, False, True],    # leaf 1: rows 0 and 2
                              [False, True, True],    # leaf 2: rows 1 and 3
                              [True, False, True],    # leaf 4: rows 0 and 3
                              [False, True, True]]    # leaf 5: rows 1 and 2
    assert masks.dtype == bool


def test_leaf_union_masks_refuses_mismatched_rows():
    with pytest.raises(ValueError):
        TF.leaf_union_masks(np.zeros((3, 2), np.int64), np.zeros((2, 4), bool))
    with pytest.raises(ValueError):
        TF.leaf_union_masks(np.zeros(4, np.int64), np.zeros((4, 4), bool))


# -- checks -------------------------------------------------------------------------------------------------------------------

def test_check_flat_parity_passes_within_tolerance_and_raises_above():
    assert TF.check_flat_parity([1.0, 2.0], [1.0000001, 2.0], "ok") < 1e-4
    with pytest.raises(TF.ParityError):
        TF.check_flat_parity([1.0, 2.0], [1.0, 2.1], "bad")
    with pytest.raises(TF.ParityError):
        TF.check_flat_parity([1.0, 2.0], [1.0], "length")
    with pytest.raises(TF.ParityError):
        TF.check_flat_parity([1.0, np.nan], [1.0, 1.0], "nan")


def test_require_library_names_the_missing_library():
    with pytest.raises(ImportError, match="no_such_library_230"):
        TF.require_library("no_such_library_230")
