"""
Split-mode classification head coverage (`view-depth-mode-classification-head`,
plan stage 3, item 1, head A).

The mode head replaces the post-hoc derived split-mode choice with a learned
4-way classifier: 0=X, 1=Y, 2=Z, 3=VIEW_DEPTH_MODE, whose target is exactly
`view_depth_mode_label(records)`. Properties pinned here each fail SILENTLY if
they break:

  1. Both architectures carry a 4-wide `mode_logits` head BESIDE the frozen
     3-wide `axis_logits` head (whose name, width and semantics must not move).
  2. L_mode is a cross-entropy against the `view_depth_mode_label` target,
     weighted by `lambda_mode`, in both composite objectives
     (`model1.compute_loss` and `HybridMultiTaskLoss`).
  3. The exported Model 1 ONNX graph carries EXACTLY the outputs
     {axis_logits, split_offset, view_depth_distance, mode_logits} with
     `axis_logits` still [B, 3].
  4. Held-out mode predictions are evaluable against `view_depth_mode_label`
     as an accuracy plus a 4x4 confusion matrix (rows = ground truth).

Kept separate from test_model1_generalizer.py so the frozen head contracts
there stay untouched; the depth-head companion coverage lives in
test_view_depth_head.py.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

TESTS_DIR = Path(__file__).resolve().parent
TRAINING_DIR = TESTS_DIR.parent
REPO_ROOT = TRAINING_DIR.parent.parent
for _p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

torch = pytest.importorskip("torch")
import torch.nn.functional as F  # noqa: E402

from nosp_schema import DATASET_RECORD_DTYPE, write_nosp_dataset  # noqa: E402
from nosp_train import model1  # noqa: E402
from nosp_train.loss import HybridMultiTaskLoss  # noqa: E402
from nosp_train.model1_architecture import MODE_CLASSES, Model1ResMLP  # noqa: E402
import train_model1 as train_cli  # noqa: E402


def _split_model(hidden: int = 32, depth: int = 2, bands: int = 2):
    return model1.SplitResMLP(in_dim=model1.POSE_DIM, hidden_width=hidden,
                              depth=depth, bands=bands)


def _batch(n: int = 8, seed: int = 21):
    g = torch.Generator().manual_seed(seed)
    return {
        "pose": torch.randn(n, model1.POSE_DIM, generator=g),
        "axis": torch.zeros(n, dtype=torch.long),
        "offset": torch.rand(n, 1, generator=g),
        "costs": torch.rand(n, 153, generator=g) * 100.0 + 1.0,
        "best_cost": torch.full((n,), 50.0),
        "depth": torch.rand(n, generator=g),
        "mode": torch.tensor([0, 1, 2, 3, 3, 0, 2, 1], dtype=torch.long)[:n],
    }


_T_GRID = torch.linspace(0.0, 1.0, 51)


# ---------------------------------------------------------------------------
# 1. Both architectures carry the 4-way mode head beside the frozen axis head
# ---------------------------------------------------------------------------

def test_mode_head_shapes_and_class_semantics_in_both_architectures():
    torch.manual_seed(0)
    pose = torch.randn(6, model1.POSE_DIM)

    split = _split_model().eval()
    with torch.no_grad():
        axis_logits, offset, depth_t, mode_logits = split.forward_with_mode(pose)
    assert axis_logits.shape == (6, 3)          # frozen 3-wide contract
    assert offset.shape == (6, 1)
    assert depth_t.shape == (6, 1)
    assert mode_logits.shape == (6, model1.MODE_CLASS_COUNT)

    resmlp = Model1ResMLP(input_dim=7, hidden_width=16, depth=1,
                          fourier_bands=2).eval()
    with torch.no_grad():
        out = resmlp(pose)
    assert len(out) == 4
    assert out[0].shape == (6, 3)               # axis_logits unchanged
    assert out[1].shape == (6, 1)
    assert out[2].shape == (6, 1)
    assert out[3].shape == (6, MODE_CLASSES)

    # Class semantics: 0=X, 1=Y, 2=Z, 3=VIEW_DEPTH_MODE == view_depth_mode_label.
    assert model1.MODE_CLASS_COUNT == MODE_CLASSES == 4
    assert model1.VIEW_DEPTH_MODE == 3 == model1.MODE_CLASS_COUNT - 1


def test_model1_resmlp_forward_order_is_the_export_contract():
    """forward returns (axis_logits, split_offset, view_depth_distance, mode_logits)."""
    resmlp = Model1ResMLP(input_dim=7, hidden_width=16, depth=1,
                          fourier_bands=2).eval()
    with torch.no_grad():
        axis_logits, split_offset, depth_t, mode_logits = resmlp(
            torch.randn(5, 7))
    assert axis_logits.shape[1] == 3
    assert float(split_offset.min()) > resmlp.offset_min - 1e-6
    assert float(split_offset.max()) < resmlp.offset_max + 1e-6
    assert float(depth_t.min()) >= resmlp.VIEW_DEPTH_T_MIN
    assert float(depth_t.max()) <= resmlp.VIEW_DEPTH_T_MAX
    assert mode_logits.shape[1] == 4


# ---------------------------------------------------------------------------
# 2. L_mode: weighted cross-entropy against the view_depth_mode_label target
# ---------------------------------------------------------------------------

def test_dataset_mode_target_is_view_depth_mode_label():
    """The loader target must be exactly the derived label, nothing else."""
    records = np.zeros(4, dtype=DATASET_RECORD_DTYPE)
    records["bestAxis"] = [0, 1, 2, 0]
    records["bestT"] = 0.5
    records["headroomPct"] = 5.0
    records["viewDepthHeadroomPct"] = [1.0, 9.0, 5.0, 12.0]
    records["viewDepthBestT"] = 0.4
    poses = np.zeros((4, model1.POSE_DIM), dtype=np.float32)
    costs = np.ones((4, 153), dtype=np.float32)
    t_grid = np.linspace(0.0, 1.0, 51, dtype=np.float32)
    soft = np.full((4, 153), 1.0 / 153, dtype=np.float32)

    ds = model1.NospSplitDataset(records, poses, costs, t_grid, [0, 1, 2, 3],
                                 soft_labels=soft)
    expected = model1.view_depth_mode_label(records)
    assert ds.modes.tolist() == expected.tolist()
    assert expected.tolist() == [0, model1.VIEW_DEPTH_MODE, 2,
                                 model1.VIEW_DEPTH_MODE]

    # The base item key set stays frozen; only the loader view adds "mode".
    assert set(ds[1]) == {"pose", "axis", "offset", "costs", "best_cost",
                          "soft", "depth", "sah_cost"}
    wrapped = model1.ModeLabelledDataset(ds)
    item = wrapped[1]
    assert set(item) == {"pose", "axis", "offset", "costs", "best_cost",
                         "soft", "depth", "sah_cost", "mode"}
    assert int(item["mode"]) == int(expected[1])


def test_compute_loss_mode_term_is_weighted_cross_entropy():
    torch.manual_seed(5)
    m = _split_model()
    b = _batch(n=8)
    logits, offset, depth_t, mode_logits = m.forward_with_mode(b["pose"])

    total, parts = model1.compute_loss("hard_ce", logits, offset, b, _T_GRID,
                                       depth=depth_t, mode_logits=mode_logits,
                                       lambda_mode=1.0)
    expected_ce = float(F.cross_entropy(mode_logits, b["mode"]))
    assert parts["mode"] == pytest.approx(expected_ce, rel=1e-5)

    # lambda_mode weights the term additively; absent mode logits -> exactly 0.
    without, parts_wo = model1.compute_loss("hard_ce", logits, offset, b,
                                            _T_GRID, depth=depth_t)
    assert parts_wo["mode"] == 0.0
    assert float(total) == pytest.approx(float(without) + expected_ce, rel=1e-5)

    half, parts_half = model1.compute_loss("hard_ce", logits, offset, b,
                                           _T_GRID, depth=depth_t,
                                           mode_logits=mode_logits,
                                           lambda_mode=0.5)
    assert float(half) == pytest.approx(float(without) + 0.5 * expected_ce,
                                        rel=1e-5)
    assert parts_half["mode"] == pytest.approx(expected_ce, rel=1e-5)

    # Every loss kind carries L_mode, not just hard_ce.
    for kind in model1.LOSS_KINDS:
        _, parts_kind = model1.compute_loss(kind, logits, offset, b, _T_GRID,
                                            depth=depth_t,
                                            mode_logits=mode_logits)
        assert parts_kind["mode"] == pytest.approx(expected_ce, rel=1e-5)


def test_compute_loss_mode_term_fails_fast_without_target():
    m = _split_model()
    b = _batch(n=4)
    logits, offset, depth_t, mode_logits = m.forward_with_mode(b["pose"])
    bare = {k: v for k, v in b.items() if k != "mode"}
    with pytest.raises(KeyError):
        model1.compute_loss("hard_ce", logits, offset, bare, _T_GRID,
                            mode_logits=mode_logits)


def test_compute_loss_mode_term_backprop_reaches_mode_head():
    m = _split_model()
    b = _batch(n=8)
    logits, offset, depth_t, mode_logits = m.forward_with_mode(b["pose"])
    total, _ = model1.compute_loss("hard_ce", logits, offset, b, _T_GRID,
                                   depth=depth_t, mode_logits=mode_logits)
    total.backward()
    assert m.mode_head.weight.grad is not None
    assert float(m.mode_head.weight.grad.abs().sum()) > 0.0


def test_hybrid_loss_mode_term_added_outside_alpha_blend():
    torch.manual_seed(9)
    axis_logits = torch.randn(4, 3, requires_grad=True)
    offset_pred = torch.tensor([[0.3], [0.4], [0.5], [0.6]],
                               requires_grad=True)
    target_axis = torch.tensor([0, 1, 2, 0])
    target_offset = torch.tensor([0.35, 0.42, 0.48, 0.61])
    candidate_costs = torch.rand(4, 153) * 10.0
    mode_logits = torch.randn(4, 4, requires_grad=True)
    target_mode = torch.tensor([0, 3, 2, 3])

    loss_fn = HybridMultiTaskLoss(lambda_offset=1.0, warmup_epochs=1,
                                  total_epochs=10, lambda_mode=0.5)
    # Epoch 6 is past warmup, so the cost-aware blend is active; L_mode must
    # still be added at its own weight, outside the alpha blend.
    total, metrics = loss_fn(axis_logits, offset_pred, target_axis,
                             target_offset, candidate_costs, current_epoch=6,
                             mode_logits=mode_logits, target_mode=target_mode)
    total_wo, metrics_wo = loss_fn(axis_logits, offset_pred, target_axis,
                                   target_offset, candidate_costs,
                                   current_epoch=6)
    expected_ce = float(F.cross_entropy(mode_logits, target_mode))
    assert metrics["loss_mode"] == pytest.approx(expected_ce, rel=1e-5)
    assert metrics_wo["loss_mode"] == 0.0
    assert 0.0 < metrics["alpha"] < 1.0
    assert float(total) == pytest.approx(
        float(total_wo) + 0.5 * expected_ce, rel=1e-5)

    total.backward()
    assert mode_logits.grad is not None
    assert float(mode_logits.grad.abs().sum()) > 0.0


# ---------------------------------------------------------------------------
# 3. ONNX export contract: exactly four outputs, axis_logits still [B, 3]
# ---------------------------------------------------------------------------

def test_exported_graph_outputs_are_exactly_the_contract(tmp_path):
    onnx = pytest.importorskip("onnx")
    torch.manual_seed(3)
    model = Model1ResMLP(input_dim=7, hidden_width=16, depth=1,
                         fourier_bands=2).eval()
    path = train_cli.export_model1_onnx(model, tmp_path / "model1_mode.onnx")

    graph = onnx.load(str(path)).graph
    names = [o.name for o in graph.output]
    assert names == ["axis_logits", "split_offset", "view_depth_distance",
                     "mode_logits"]
    assert set(names) == {"axis_logits", "split_offset", "view_depth_distance",
                          "mode_logits"}
    by_name = {o.name: o for o in graph.output}
    assert (by_name["axis_logits"].type.tensor_type.shape.dim[1].dim_value == 3)
    assert (by_name["mode_logits"].type.tensor_type.shape.dim[1].dim_value == 4)
    assert (by_name["split_offset"].type.tensor_type.shape.dim[1].dim_value == 1)
    assert (by_name["view_depth_distance"].type.tensor_type.shape.dim[1].dim_value
            == 1)
    # Exactly one runtime input; some exporter versions also list initializers
    # as graph inputs, so filter those out before pinning the name.
    initializer_names = {i.name for i in graph.initializer}
    input_names = [i.name for i in graph.input if i.name not in initializer_names]
    assert input_names == [train_cli.EXPORT_INPUT_NAME]

    # Behavioural check through ONNX Runtime: batch dim flows, widths hold.
    ort = pytest.importorskip("onnxruntime")
    sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    outputs = sess.run(None, {
        train_cli.EXPORT_INPUT_NAME: np.random.default_rng(0).normal(
            size=(2, 7)).astype(np.float32)})
    by_name_out = dict(zip([o.name for o in sess.get_outputs()], outputs))
    assert by_name_out["axis_logits"].shape == (2, 3)
    assert by_name_out["split_offset"].shape == (2, 1)
    assert by_name_out["view_depth_distance"].shape == (2, 1)
    assert by_name_out["mode_logits"].shape == (2, 4)


# ---------------------------------------------------------------------------
# 4. Held-out evaluation: accuracy + 4x4 confusion vs view_depth_mode_label
# ---------------------------------------------------------------------------

def _write_mode_dataset(path: Path, n: int = 400) -> Path:
    """
    Schema-v2 fixture whose derived `view_depth_mode_label` target is a
    learnable function of the pose.

    The label is never stored: as in production it is derived from the two
    headroom columns (viewDepthHeadroomPct > headroomPct promotes class 3,
    otherwise the label falls back to bestAxis). Rows cycle through the four
    classes so the held-out tail contains all of them.
    """
    records = np.zeros(n, dtype=DATASET_RECORD_DTYPE)
    cls = np.arange(n) % 4
    i = np.arange(n, dtype=np.float64)
    spread_a = 0.3 * np.sin(i)
    spread_b = 0.3 * np.cos(i)

    pos = np.stack([spread_a, spread_b, spread_a], axis=1)
    # Class encoding: dominant coordinate pattern per class.
    for c, (axis, value) in enumerate(((0, 5.0), (1, 5.0), (2, 5.0), (2, -5.0))):
        pos[cls == c, axis] = value

    records["pose"]["posX"] = pos[:, 0]
    records["pose"]["posY"] = pos[:, 1]
    records["pose"]["posZ"] = pos[:, 2]
    base = np.array([2.0, -0.5, 0.3, 0.1])
    signs = np.where(np.arange(n) % 2 == 0, 1.0, -1.0).reshape(-1, 1)
    quats = base * signs
    records["pose"]["rotW"] = quats[:, 0]
    records["pose"]["rotX"] = quats[:, 1]
    records["pose"]["rotY"] = quats[:, 2]
    records["pose"]["rotZ"] = quats[:, 3]
    records["pose"]["fov"] = 45.0
    records["pose"]["viewpointId"] = np.arange(n)

    records["bestAxis"] = np.where(cls < 3, cls, 0)
    records["bestT"] = (np.arange(n) % 51) / 50.0
    records["bestCost"] = 100.0 + np.arange(n)
    records["sahCost"] = 150.0
    records["nearTie"] = 0

    # Derived split-mode target: class 3 rows are won by the view-aligned
    # family (strictly higher headroom), every other row by the axis family.
    records["headroomPct"] = 5.0
    records["viewDepthHeadroomPct"] = np.where(cls == 3, 10.0, 1.0)
    records["viewDepthBestT"] = 0.3 + (np.arange(n) % 40) / 100.0
    records["viewDepthBestDistance"] = 2.0 + (np.arange(n) % 40) / 50.0

    # Finite deterministic cost grid (the mode evaluation never reads it, but
    # the trainer must not trip over non-finite candidates).
    k = np.arange(153, dtype=np.float64)
    winners = (np.arange(n) % 152) + 1
    records["costVector"] = np.abs(k[None, :] - winners[:, None]) * 0.5 + 1.0

    write_nosp_dataset(path, records)
    return path


def test_heldout_mode_evaluation_reports_accuracy_and_confusion(tmp_path):
    dataset = _write_mode_dataset(tmp_path / "mode_fixture.nospds")

    # Brief deterministic CPU run; warmup covers the whole schedule so only
    # the supervised terms (incl. L_mode) train the heads.
    model = train_cli.train(dataset_path=str(dataset), synthetic=False,
                            epochs=8, batch_size=32, lr=3e-3,
                            warmup_epochs=8, seed=1234)

    accuracy, confusion, n_heldout = train_cli.evaluate_mode_on_dataset(
        model, str(dataset))
    assert confusion.shape == (model1.MODE_CLASS_COUNT,
                               model1.MODE_CLASS_COUNT)
    assert int(confusion.sum()) == n_heldout
    assert n_heldout == 80  # last 20% of 400 records
    assert 0.0 <= accuracy <= 1.0
    assert accuracy == pytest.approx(np.trace(confusion) / n_heldout)

    # The fixture's mode label is a learnable function of the pose, so a brief
    # run must clearly beat the 0.25 chance rate (deterministic seed).
    assert accuracy > 0.5

    report = train_cli.format_mode_report(accuracy, confusion)
    assert "Confusion matrix" in report
    print(report)


def test_stratified_split_covers_every_class_and_is_seeded():
    """mode-head-eval-split-unbalanced: every class gets round(n_c * 0.2)
    held-out rows; same seed -> same indices; train/val partition the rows."""
    labels = np.array([0] * 300 + [1] * 60 + [2] * 5 + [3] * 1)
    tr, va = train_cli.stratified_split(labels, 0.2, seed=7)
    assert np.array_equal(np.sort(np.concatenate([tr, va])), np.arange(len(labels)))
    assert set(tr).isdisjoint(set(va))
    counts = {c: int((labels[va] == c).sum()) for c in range(4)}
    assert counts == {0: 60, 1: 12, 2: 1, 3: 0}
    tr2, va2 = train_cli.stratified_split(labels, 0.2, seed=7)
    assert np.array_equal(va, va2) and np.array_equal(tr, tr2)


def test_report_marks_small_classes_na_and_prints_baseline():
    """Classes under MIN_CLASS_SUPPORT are `n/a`, never 0 or 1; the majority
    baseline sits beside the accuracy; macro-F1 averages scored classes only."""
    conf = np.array([[90, 5, 0, 0],    # X: 95 rows
                     [3, 20, 0, 0],    # Y: 23 rows
                     [1, 0, 1, 0],     # Z: 2 rows  -> n/a
                     [0, 0, 0, 0]])    # VIEW: absent -> n/a
    acc = float(np.trace(conf)) / conf.sum()
    report = train_cli.format_mode_report(acc, conf)
    assert "majority-class baseline: 0.7917" in report  # 95 / 120
    assert report.count("n/a (support") == 2
    per_class, macro = train_cli.mode_class_metrics(conf)
    assert per_class[2][0] is None and per_class[3][0] is None
    f1_x, f1_y = per_class[0][2], per_class[1][2]
    assert macro == pytest.approx((f1_x + f1_y) / 2)


def test_mode_eval_uses_the_training_split_and_refuses_without_it(tmp_path):
    dataset = _write_mode_dataset(tmp_path / "mode_split.nospds")
    out_pt = tmp_path / "run" / "model1.pt"
    model = train_cli.train(dataset_path=str(dataset), synthetic=False, epochs=1,
                            batch_size=64, warmup_epochs=1, seed=99, out_pt=str(out_pt))
    split_file = out_pt.with_name("split_indices.npz")
    assert split_file.is_file()
    with np.load(split_file) as z:
        assert np.array_equal(z["val"], model.split_indices[1])  # persisted == in-process
    # The evaluation scores exactly the training run's validation rows.
    _, _, n_from_file = train_cli.evaluate_mode_on_dataset(model, str(dataset), split_path=str(split_file))
    _, _, n_in_proc = train_cli.evaluate_mode_on_dataset(model, str(dataset))
    assert n_from_file == n_in_proc == len(model.split_indices[1])
    # Without a split it refuses (no "last 20 %" guess that could hit training rows).
    model.split_indices = None
    with pytest.raises(ValueError, match="needs the training split"):
        train_cli.evaluate_mode_on_dataset(model, str(dataset))


def test_mode_confusion_matrix_layout_is_rows_ground_truth():
    pred = np.array([0, 1, 3, 3])
    target = np.array([0, 2, 3, 1])
    matrix = train_cli.mode_confusion_matrix(pred, target)
    assert matrix.shape == (4, 4)
    assert int(matrix.sum()) == 4
    assert matrix[0, 0] == 1    # (gt=0, pred=0)
    assert matrix[2, 1] == 1    # (gt=2, pred=1)
    assert matrix[3, 3] == 1    # (gt=3, pred=3)
    assert matrix[1, 3] == 1    # (gt=1, pred=3)
    accuracy = float(np.trace(matrix)) / float(matrix.sum())
    assert accuracy == 0.5
