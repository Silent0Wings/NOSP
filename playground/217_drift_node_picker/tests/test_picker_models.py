"""Idea 217 - the flat model files and the small helpers of the learned arms. numpy only: no scikit-learn, no LightGBM, no
torch, no GPU, no built tool. Files are written to pytest's temporary folder only."""
import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import fit_trees as FT  # noqa: E402  (imports numpy, picker_core and picker_models only)
import picker_core as PC  # noqa: E402
import picker_models as PM  # noqa: E402


def _leaf(value):
    return {"feature": -1, "threshold": 0.0, "left": -1, "right": -1, "value": value}


def _growth_forest(threshold=1.2):
    """One tree: 1 when input 2 (area growth) is above the threshold, else 0. With tau 0.5 this is the growth rule."""
    return [[{"feature": 2, "threshold": threshold, "left": 1, "right": 2, "value": 0.0}, _leaf(0.0), _leaf(1.0)]]


def _rows(values):
    x = np.zeros((len(values), PC.NODE_FEATURES), np.float32)
    x[:, 2] = values
    return x


# -- thresholds -------------------------------------------------------------------------------------------------------

def test_floor_float32_never_rounds_up():
    values = np.array([0.1, 1.2, 2.5, -0.3, 1.0, 1e-9, 12345.678901234])
    out = PM.floor_float32(values)
    assert out.dtype == np.float32
    assert (out.astype(np.float64) <= values).all()
    # and it is the nearest such float32: the next float32 up is above the value
    assert (np.nextafter(out, np.float32(np.inf)).astype(np.float64) > values).all()
    assert PM.floor_float32([1.0, 2.5])[0] == np.float32(1.0)  # an exact float32 stays


def test_floored_threshold_routes_a_float32_input_as_the_float64_threshold_does():
    t = 0.1 + 1e-12                       # float32(t) rounds UP past the float32 just below it
    x = np.float32(t)                     # an input that sits between t and float32(t)
    assert float(x) > t                   # the library sends it right (x <= t is false)
    header, arrays = PM.flatten_trees([[{"feature": 0, "threshold": t, "left": 1, "right": 2, "value": 0.0},
                                       _leaf(0.0), _leaf(1.0)]], PM.MODE_SUM)
    row = np.zeros((1, PC.NODE_FEATURES), np.float32)
    row[0, 0] = x
    assert PM.forest_predict(header, arrays, row)[0] == 1.0


# -- the flat forest ------------------------------------------------------------------------------------------------------

def test_hand_forest_equals_the_growth_rule():
    header, arrays = PM.flatten_trees(_growth_forest(), PM.MODE_MEAN)
    assert [int(v) for v in header] == [PM.FOREST_MAGIC, PM.MODE_MEAN, 1, 3]
    growth = np.array([0.9, 1.0, 1.19, 1.21, 2.5, 7.0], np.float32)
    scores = PM.forest_predict(header, arrays, _rows(growth))
    assert ((scores > 0.5) == (growth > np.float32(1.2))).all()
    for g, s in zip(growth, scores):
        assert PC.node_decision(float(g), float(s), 0.5)[0] == (PC.REBUILD if g > 1.2 else PC.KEEP)


def test_mean_and_sum_modes_and_global_child_ids():
    trees = _growth_forest(1.2) + _growth_forest(2.0)
    header, arrays = PM.flatten_trees(trees, PM.MODE_SUM)
    assert arrays["roots"].tolist() == [0, 3]
    assert arrays["left"].tolist() == [1, -1, -1, 4, -1, -1] and arrays["right"].tolist() == [2, -1, -1, 5, -1, -1]
    x = _rows([1.0, 1.5, 3.0])
    assert PM.forest_predict(header, arrays, x).tolist() == [0.0, 1.0, 2.0]
    header_m, arrays_m = PM.flatten_trees(trees, PM.MODE_MEAN)
    assert PM.forest_predict(header_m, arrays_m, x).tolist() == [0.0, 0.5, 1.0]
    assert PM.forest_depth(arrays) == 1


def test_deeper_tree_walks_to_the_right_leaf():
    tree = [{"feature": 0, "threshold": 0.5, "left": 1, "right": 2, "value": 0.0},
            {"feature": 1, "threshold": 0.5, "left": 3, "right": 4, "value": 0.0}, _leaf(30.0), _leaf(10.0), _leaf(20.0)]
    header, arrays = PM.flatten_trees([tree], PM.MODE_SUM)
    x = np.zeros((3, PC.NODE_FEATURES), np.float32)
    x[1, 1] = 1.0
    x[2, 0] = 1.0
    assert PM.forest_predict(header, arrays, x).tolist() == [10.0, 20.0, 30.0]
    assert PM.forest_depth(arrays) == 2


def test_forest_file_round_trips(tmp_path):
    header, arrays = PM.flatten_trees(_growth_forest(1.2) + _growth_forest(2.0), PM.MODE_SUM)
    path = tmp_path / "forest.bin"
    size = PM.write_forest(path, header, arrays)
    assert size == 16 + 4 * 2 + 5 * 4 * 6
    header2, arrays2 = PM.read_forest(path)
    assert header2.tolist() == header.tolist()
    for key in PM.FOREST_KEYS:
        assert arrays2[key].tolist() == arrays[key].tolist(), key
    x = _rows([1.0, 1.5, 3.0])
    assert PM.forest_predict(header2, arrays2, x).tolist() == PM.forest_predict(header, arrays, x).tolist()
    path.write_bytes(path.read_bytes() + b"\0\0\0\0")
    try:
        PM.read_forest(path)
    except ValueError:
        return
    raise AssertionError("expected ValueError for trailing bytes")


def test_flatten_refuses_what_the_tool_would_refuse():
    bad_child = [[{"feature": 2, "threshold": 1.0, "left": 0, "right": 2, "value": 0.0}, _leaf(0.0), _leaf(1.0)]]
    bad_feature = [[{"feature": 12, "threshold": 1.0, "left": 1, "right": 2, "value": 0.0}, _leaf(0.0), _leaf(1.0)]]
    for trees, mode in ((bad_child, PM.MODE_MEAN), (bad_feature, PM.MODE_MEAN), ([], PM.MODE_MEAN), (_growth_forest(), 5)):
        try:
            PM.flatten_trees(trees, mode)
        except ValueError:
            continue
        raise AssertionError("expected ValueError")


def test_parity_check_raises_above_the_tolerance():
    assert PM.check_flat_parity([1.0, 2.0], [1.0, 2.00005], "case") < 1e-4
    for flat, ref in (([1.0, 2.0], [1.0, 2.001]), ([1.0], [1.0, 2.0]), ([float("nan")], [1.0]), ([], [])):
        try:
            PM.check_flat_parity(flat, ref, "case")
        except PM.ParityError:
            continue
        raise AssertionError("expected ParityError")


# -- the networks' helpers ----------------------------------------------------------------------------------------------

def _params(hidden, rounds):
    """Deterministic weights without a random draw."""
    def grid(shape, k):
        n = int(np.prod(shape))
        return (np.sin(np.arange(n) * 0.7 + k) * 0.5).reshape(shape)
    p = {"w_in": grid((hidden, PC.NODE_FEATURES), 1), "b_in": grid((hidden,), 2), "rounds": [],
         "w_out": grid((hidden,), 3), "b_out": 0.125}
    for r in range(rounds):
        p["rounds"].append({"w_self": grid((hidden, hidden), 4 + r), "w_parent": grid((hidden, hidden), 14 + r),
                            "w_child": grid((hidden, hidden), 24 + r), "b": grid((hidden,), 34 + r)})
    return p


def test_neighbour_matrices_give_the_forward_pass_of_picker_core():
    p = _params(8, 2)
    x = np.cos(np.arange(31 * PC.NODE_FEATURES) * 0.3).reshape(31, PC.NODE_FEATURES)
    pm, cm = PM.neighbour_matrices(31)
    assert pm[0].sum() == 0.0 and pm[1, 0] == 1.0 and pm[30, 14] == 1.0
    assert cm[0, 1] == 0.5 and cm[0, 2] == 0.5 and cm[15:].sum() == 0.0
    h = np.maximum(x @ p["w_in"].T + p["b_in"], 0.0)
    for r in p["rounds"]:
        h = np.maximum(h @ r["w_self"].T + (pm @ h) @ r["w_parent"].T + (cm @ h) @ r["w_child"].T + r["b"], 0.0)
    assert np.allclose(h @ p["w_out"] + p["b_out"], PC.gnn_forward(x, p))


def test_network_file_round_trips_as_float32(tmp_path):
    p = _params(16, 1)
    path = tmp_path / "net.bin"
    assert PM.write_gnn(path, p) == 4 * (PC.GNN_HEADER_WORDS + PC.gnn_flat_size(16, 1))
    back = PM.read_gnn(path)
    x = np.cos(np.arange(2 * 31 * PC.NODE_FEATURES) * 0.3).reshape(2, 31, PC.NODE_FEATURES)
    got = PM.gnn_scores(back, x)
    assert got.shape == (2, 31)
    assert np.allclose(got[1], PC.gnn_forward(x[1], p), atol=1e-5)


def test_cpu_training_is_refused():
    PM.refuse_cpu_training_env({})
    PM.refuse_cpu_training_env({PM.ALLOW_CPU_ENV: "0"})
    try:
        PM.refuse_cpu_training_env({PM.ALLOW_CPU_ENV: "1"})
    except PM.CpuRefused:
        pass
    else:
        raise AssertionError("expected CpuRefused")
    PM.require_cuda({"device": "cuda", "cpu_fallback": False})
    for record in ({"device": "cpu"}, {"device": "cuda", "cpu_fallback": True}, "cuda"):
        try:
            PM.require_cuda(record)
        except RuntimeError:
            continue
        raise AssertionError("expected RuntimeError")


def test_network_training_refuses_before_any_tensor():
    x = np.zeros((2, 31, PC.NODE_FEATURES), np.float32)
    y = np.zeros((2, 31), np.float32)
    m = np.ones((2, 31), bool)
    try:
        PM.train_gnn(x, y, m, x, y, m, seed=1, hidden=8, rounds=1, loss="bce",
                     fit={"learning_rate": 0.01, "patience": 1, "max_steps": 1}, device_info={"device": "cpu"})
    except RuntimeError:
        return
    raise AssertionError("expected RuntimeError: a network is never fitted on the CPU")


def test_a_missing_library_is_loud():
    try:
        PM.require_library("a_library_that_does_not_exist_217")
    except ImportError as exc:
        assert "no arm is dropped" in str(exc)
        return
    raise AssertionError("expected ImportError")


# -- the tree job's rows ------------------------------------------------------------------------------------------------

def test_node_rows_keep_only_the_rows_that_count_for_the_choice():
    x = np.arange(2 * 31 * PC.NODE_FEATURES, dtype=np.float32).reshape(2, 31, PC.NODE_FEATURES)
    lr = np.zeros((2, 31), np.float32)
    lr[0, 0] = 1.0          # state 0: the root is rebuilt, the 30 nodes under it are left out
    lr[1, 3] = 1.0          # state 1: node 3 is rebuilt, its subtree (7, 8, 15 to 18) is left out
    rows, y = FT.node_rows(x, lr, "choice", 0.5)
    assert rows.shape == (1 + 31 - 6, PC.NODE_FEATURES)
    assert y.sum() == 2.0 and y[0] == 1.0
    rows_r, y_r = FT.node_rows(x, lr, "ratio", 0.5)
    assert rows_r.shape == (62, PC.NODE_FEATURES) and y_r.shape == (62,) and y_r.sum() == 2.0
    try:
        FT.node_rows(x, lr, "other", 0.5)
    except ValueError:
        return
    raise AssertionError("expected ValueError")
