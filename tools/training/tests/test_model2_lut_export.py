"""
Model 2 learned-LUT export + depth-loss coverage (backlog
`model2-lut-view-depth-output`, items `model2-depth-output` / `model2-depth-loss`).

Properties pinned here (each fails SILENTLY if it breaks):

  1. The exported Model 2 graph carries BOTH contract outputs — "axis_offset"
     (pre-existing; name and 4-wide shape unchanged) and "view_depth_distance"
     (the camera-relative view-aligned split position, added by this backlog
     entry, matching Model 1's depth head output name). The C++
     `OnnxRuntimeBridge::CreateModel2Bridge` validates exactly this output set.
  2. The Model 2 depth head is squashed into the slider band [0.05, 0.95] —
     the same band and semantics as Model 1's depth head.
  3. Model 2's objective trains the depth output with the SAME masked SmoothL1
     Model 1 uses (`nosp_train.losses.masked_smooth_l1`): unlabelled rows
     (non-finite depth target) contribute EXACTLY zero gradient to the depth
     head instead of teaching it to emit a constant.

The checked-in artifact assets/neural/nosp_model2_lut.onnx is itself a fixture:
`test_checked_in_artifact_pins_output_contract` asserts its output set, so a
stale regeneration is caught here rather than at C++ runtime.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("onnx")
pytest.importorskip("onnxruntime")

TRAINING_DIR = Path(__file__).resolve().parents[1]  # tools/training
REPO_ROOT = Path(__file__).resolve().parents[3]
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

import onnx  # noqa: E402

import export_model2_onnx as export_model2  # noqa: E402
from nosp_train import loss as loss_mod  # noqa: E402
from nosp_train import losses, model1  # noqa: E402

CHECKED_IN_MODEL = REPO_ROOT / "assets" / "neural" / "nosp_model2_lut.onnx"
CONTRACT_OUTPUTS = {"axis_offset", "view_depth_distance"}


def _export_dummy(tmp_path: Path, hidden: int = 32, depth: int = 2) -> Path:
    """Run the module's own dummy export flow against a temp output path."""
    out = tmp_path / "model2.onnx"
    exporter = export_model2.Model2LUTExporter("unused.pt", str(out))
    assert exporter.load_dummy(hidden_width=hidden, depth=depth)
    is_valid, error = exporter.validate_model_signature()
    assert is_valid, error
    assert exporter.export_to_onnx()
    return out


# ---------------------------------------------------------------------------
# 1. The ONNX export carries view_depth_distance beside the existing outputs
# ---------------------------------------------------------------------------

def test_dummy_export_graph_carries_view_depth_distance_and_axis_offset(tmp_path):
    graph = onnx.load(str(_export_dummy(tmp_path))).graph
    outputs = {o.name for o in graph.output}
    assert outputs == CONTRACT_OUTPUTS
    # The pre-existing output keeps its name and 4-wide shape; the new output
    # is 1 wide beside it (never folded into axis_offset).
    by_name = {o.name: o for o in graph.output}
    for name, width in (("axis_offset", 4), ("view_depth_distance", 1)):
        dims = by_name[name].type.tensor_type.shape.dim
        assert by_name[name].type.tensor_type.elem_type == onnx.TensorProto.FLOAT
        assert len(dims) == 2
        assert dims[1].dim_value == width


def test_cli_dummy_export_flow_carries_both_outputs(tmp_path):
    """The documented `--dummy` CLI flow must produce the same contract."""
    out = tmp_path / "model2_cli.onnx"
    script = TRAINING_DIR / "export_model2_onnx.py"
    proc = subprocess.run(
        [sys.executable, str(script), "--dummy", "unused.pt", str(out)],
        capture_output=True, text=True, cwd=str(REPO_ROOT))
    assert proc.returncode == 0, proc.stderr
    outputs = {o.name for o in onnx.load(str(out)).graph.output}
    assert outputs == CONTRACT_OUTPUTS


def test_checked_in_artifact_pins_output_contract():
    """DONE-WHEN guard: the checked-in Model 2 artifact must already carry the
    new output, otherwise the C++ runtime validation fails at load time."""
    assert CHECKED_IN_MODEL.is_file(), f"{CHECKED_IN_MODEL} is missing"
    graph = onnx.load(str(CHECKED_IN_MODEL)).graph
    outputs = {o.name for o in graph.output}
    assert outputs == CONTRACT_OUTPUTS
    inputs = {i.name: i for i in graph.input}
    assert set(inputs) == {"camera_pose"}
    pose_dims = inputs["camera_pose"].type.tensor_type.shape.dim
    assert pose_dims[1].dim_value == export_model2.INPUT_FEATURE_DIM
    by_name = {o.name: o for o in graph.output}
    assert (by_name["axis_offset"].type.tensor_type.shape.dim[1].dim_value
            == export_model2.OUTPUT_DIM)
    assert (by_name["view_depth_distance"].type.tensor_type.shape.dim[1].dim_value
            == export_model2.DEPTH_OUTPUT_DIM)


def test_forward_signature_rejects_missing_depth_output(tmp_path):
    exporter = export_model2.Model2LUTExporter("unused.pt", str(tmp_path / "x.onnx"))

    class SingleOutputStub(torch.nn.Module):
        def forward(self, camera_pose):  # pragma: no cover - never exported
            return torch.zeros(1, export_model2.OUTPUT_DIM)

    exporter.model = SingleOutputStub()
    is_valid, error = exporter.validate_model_signature()
    assert not is_valid
    assert "view_depth_distance" in error or "exactly" in error

    exporter.model = export_model2.Model2LUT(hidden_width=8, depth=1).eval()
    is_valid, error = exporter.validate_model_signature()
    assert is_valid, error


def test_state_dict_roundtrip_requires_depth_head(tmp_path):
    exporter = export_model2.Model2LUTExporter("unused.pt", str(tmp_path / "x.onnx"))
    reference = export_model2.Model2LUT(hidden_width=16, depth=1).eval()
    state = {k: v.clone() for k, v in reference.state_dict().items()}

    rebuilt = exporter._create_model_from_state_dict(state)
    pose = torch.randn(3, export_model2.INPUT_FEATURE_DIM)
    with torch.no_grad():
        want_axis, want_depth = reference(pose)
        got_axis, got_depth = rebuilt(pose)
    assert torch.allclose(got_axis, want_axis)
    assert torch.allclose(got_depth, want_depth)

    # A checkpoint that predates the depth head must be rejected, not silently
    # exported as a one-output graph that breaks the frozen contract.
    pre_depth = {k: v for k, v in state.items() if not k.startswith("depth_head.")}
    with pytest.raises(ValueError, match="view_depth_distance"):
        exporter._create_model_from_state_dict(pre_depth)


# ---------------------------------------------------------------------------
# 2. The depth head cannot leave the slider band (same as Model 1)
# ---------------------------------------------------------------------------

def test_view_depth_band_matches_model1():
    """One band, three owners: the exporter, Model 1's head, and (commented in
    the C++ bridge) ClampViewDepthT must agree on the squash range."""
    assert export_model2.VIEW_DEPTH_T_MIN == model1.VIEW_DEPTH_T_MIN
    assert export_model2.VIEW_DEPTH_T_MAX == model1.VIEW_DEPTH_T_MAX
    assert export_model2.VIEW_DEPTH_T_MIN == pytest.approx(0.05)
    assert export_model2.VIEW_DEPTH_T_MAX == pytest.approx(0.95)


def test_depth_head_stays_inside_slider_band():
    m = export_model2.Model2LUT(hidden_width=16, depth=1).eval()
    with torch.no_grad():
        for scale in (1.0, 1e3, 1e6):
            poses = torch.randn(64, export_model2.INPUT_FEATURE_DIM) * scale
            axis_offset, depth = m(poses)
            assert axis_offset.shape == (64, export_model2.OUTPUT_DIM)
            assert depth.shape == (64, export_model2.DEPTH_OUTPUT_DIM)
            assert bool(torch.isfinite(depth).all())
            assert float(depth.min()) >= export_model2.VIEW_DEPTH_T_MIN
            assert float(depth.max()) <= export_model2.VIEW_DEPTH_T_MAX


def test_depth_head_band_holds_for_saturated_logits():
    """Extreme weights, not just extreme inputs: the squash is what enforces it."""
    m = export_model2.Model2LUT(hidden_width=16, depth=1).eval()
    with torch.no_grad():
        m.depth_head.weight.fill_(1e6)
        m.depth_head.bias.fill_(1e6)
        _, hi = m(torch.zeros(8, export_model2.INPUT_FEATURE_DIM))
        m.depth_head.weight.fill_(-1e6)
        m.depth_head.bias.fill_(-1e6)
        _, lo = m(torch.zeros(8, export_model2.INPUT_FEATURE_DIM))

    assert float(hi.min()) >= export_model2.VIEW_DEPTH_T_MIN
    assert float(hi.max()) <= export_model2.VIEW_DEPTH_T_MAX
    assert float(lo.min()) >= export_model2.VIEW_DEPTH_T_MIN
    assert float(lo.max()) <= export_model2.VIEW_DEPTH_T_MAX
    # Saturating at the band ends, not clamped somewhere in the middle.
    assert float(hi.min()) > 0.5
    assert float(lo.max()) < 0.5


# ---------------------------------------------------------------------------
# 3. The depth loss masks instead of defaulting (model2-depth-loss)
# ---------------------------------------------------------------------------

def _loss_inputs(n: int = 3, depth_labels=None):
    g = torch.Generator().manual_seed(23)
    # Constant "probability" row (sums to 0.75; the loss only needs finite
    # positive probs) and a mid-band offset so every gradient path is live.
    axis_offset = torch.zeros(n, 4) + torch.tensor([[0.25, 0.25, 0.25, 0.5]] * n)
    axis_offset.requires_grad_(True)
    depth_pred = torch.full((n, 1), 0.5, requires_grad=True)
    target_axis = torch.zeros(n, dtype=torch.long)
    target_offset = torch.rand(n, generator=g)
    target_depth = (torch.rand(n, generator=g) if depth_labels is None
                    else torch.tensor(depth_labels, dtype=torch.float32))
    return axis_offset, depth_pred, target_axis, target_offset, target_depth


def test_model2_depth_loss_matches_model1_masked_smooth_l1():
    """The Model 2 depth term must be the SAME primitive Model 1 uses — its
    value is the masked SmoothL1 over the labelled rows and nothing else."""
    axis_offset, depth_pred, target_axis, target_offset, target_depth = _loss_inputs(
        depth_labels=[0.30, float("nan"), 0.70])
    _, parts = loss_mod.Model2LUTLoss()(
        axis_offset, depth_pred, target_axis, target_offset, target_depth)

    expected = losses.masked_smooth_l1_numpy(
        depth_pred.detach().reshape(-1).numpy(),
        np.array([0.30, np.nan, 0.70], dtype=np.float32))
    assert parts["loss_depth"] == pytest.approx(expected, rel=1e-5)


def test_model2_depth_loss_gives_masked_rows_exactly_zero_gradient():
    """Row-level proof: an unlabelled viewpoint (NaN depth target) contributes
    EXACTLY zero gradient to the depth output — not a small one, not a default
    regression — while its labelled neighbours still train."""
    axis_offset, depth_pred, target_axis, target_offset, target_depth = _loss_inputs(
        depth_labels=[0.30, float("nan"), 0.70])
    loss, _ = loss_mod.Model2LUTLoss()(
        axis_offset, depth_pred, target_axis, target_offset, target_depth)
    loss.backward()

    grad = depth_pred.grad
    assert grad is not None
    assert float(grad[1]) == 0.0  # masked row: exactly zero
    assert float(grad[0]) != 0.0  # labelled rows: real signal
    assert float(grad[2]) != 0.0


def test_model2_depth_loss_all_masked_leaves_depth_head_untouched():
    """Batch-level proof against the real Model2LUT: an unlabelled batch trains
    the axis/offset pair but leaves the depth head bit-for-bit unchanged
    (zero gradient -> zero SGD step), so the head cannot learn to emit the
    field's zero default as a constant."""
    torch.manual_seed(5)
    m = export_model2.Model2LUT(hidden_width=8, depth=1)
    pose = torch.randn(4, export_model2.INPUT_FEATURE_DIM)
    target_axis = torch.zeros(4, dtype=torch.long)
    target_offset = torch.tensor([0.2, 0.4, 0.6, 0.8])
    unlabelled = torch.full((4,), float("nan"))

    before_weight = m.depth_head.weight.detach().clone()
    before_bias = m.depth_head.bias.detach().clone()
    optimizer = torch.optim.SGD(m.parameters(), lr=0.1)

    axis_offset, depth = m(pose)
    loss, parts = loss_mod.Model2LUTLoss()(
        axis_offset, depth, target_axis, target_offset, unlabelled)
    assert parts["loss_depth"] == 0.0
    assert loss.item() > 0.0  # the batch was not skipped: axis/offset still train
    loss.backward()

    assert m.depth_head.weight.grad is not None
    assert bool((m.depth_head.weight.grad == 0).all())
    assert bool((m.depth_head.bias.grad == 0).all())
    # The rest of the net receives gradient from the axis/offset terms.
    assert bool((m.head.weight.grad != 0).any())

    optimizer.step()
    assert torch.equal(m.depth_head.weight.detach(), before_weight)
    assert torch.equal(m.depth_head.bias.detach(), before_bias)


def test_model2_depth_loss_all_masked_still_backprops_safely():
    axis_offset, depth_pred, target_axis, target_offset, _ = _loss_inputs(
        depth_labels=[float("nan")] * 3)
    loss, parts = loss_mod.Model2LUTLoss()(
        axis_offset, depth_pred, target_axis, target_offset,
        torch.full((3,), float("nan")))
    assert parts["loss_depth"] == 0.0
    loss.backward()  # must not raise on an all-masked batch
    assert bool(torch.isfinite(depth_pred.grad).all())
    assert bool((depth_pred.grad == 0).all())


def test_model2_depth_loss_lambda_depth_zero_matches_depth_free_total():
    axis_offset, depth_pred, target_axis, target_offset, target_depth = _loss_inputs()
    crit = loss_mod.Model2LUTLoss(lambda_depth=0.0)
    total_zeroed, _ = crit(axis_offset, depth_pred, target_axis, target_offset,
                           target_depth)
    total_no_depth, parts = crit(axis_offset, depth_pred, target_axis,
                                 target_offset, None)
    assert torch.allclose(total_zeroed, total_no_depth)
    assert parts["loss_depth"] == 0.0

    # A positive weight must actually move the total (the term is live).
    weighted, parts_live = loss_mod.Model2LUTLoss(lambda_depth=1.0)(
        axis_offset, depth_pred, target_axis, target_offset, target_depth)
    assert parts_live["loss_depth"] > 0.0
    assert float(weighted) > float(total_no_depth)


# ---------------------------------------------------------------------------
# model2-onnx-provenance: a real checkpoint is exported bound to its dataset
# ---------------------------------------------------------------------------
def _checkpoint_and_dataset(tmp_path: Path):
    run = tmp_path / "run"
    run.mkdir()
    ckpt = run / "model2.pt"
    reference = export_model2.Model2LUT(hidden_width=16, depth=1).eval()
    torch.save(reference.state_dict(), ckpt)
    # Only the stamping mechanics are under test: any file has a sha256, and the
    # sidecar is what provenance_for_dataset reads the mesh fields from.
    ds = tmp_path / "trajectory.nospds"
    ds.write_bytes(b"NOSP-model2-provenance-test")
    (tmp_path / "trajectory.nospds.provenance.json").write_text(
        '{"mesh_sha256": "' + "a" * 64 + '", "scene_source": "file"}', encoding="utf-8")
    return ckpt, ds


def test_real_checkpoint_export_is_stamped_with_its_dataset(tmp_path):
    from onnx_provenance import provenance_for_dataset, read_onnx_provenance, is_bound
    ckpt, ds = _checkpoint_and_dataset(tmp_path)
    out = tmp_path / "bound.onnx"
    assert export_model2.main([str(ckpt), str(out), "--dataset", str(ds)]) == 0
    props = read_onnx_provenance(out)
    # Build identity keys (feature contract version, build commit) ride along on
    # every export; the dataset binding itself is what must match.
    from onnx_provenance import IDENTITY_KEYS
    binding = {k: v for k, v in props.items() if k not in IDENTITY_KEYS}
    assert binding == provenance_for_dataset(ds, ckpt)
    assert is_bound(props) and props["nosp.mesh_sha256"] == "a" * 64


def test_real_checkpoint_without_dataset_is_refused_unless_unbound_is_explicit(tmp_path):
    from onnx_provenance import read_onnx_provenance, is_bound
    ckpt, _ = _checkpoint_and_dataset(tmp_path)
    out = tmp_path / "x.onnx"
    assert export_model2.main([str(ckpt), str(out)]) == 2
    assert not out.exists()
    assert export_model2.main([str(ckpt), str(out), "--allow-unbound"]) == 0
    assert not is_bound(read_onnx_provenance(out))


def test_manifest_naming_another_dataset_is_refused(tmp_path):
    ckpt, ds = _checkpoint_and_dataset(tmp_path)
    (ckpt.parent / "manifest.json").write_text('{"dataset": {"exists": true, "sha256": "' + "b" * 64 + '"}}',
                                               encoding="utf-8")
    out = tmp_path / "y.onnx"
    assert export_model2.main([str(ckpt), str(out), "--dataset", str(ds)]) == 2
    assert not out.exists()


def test_dummy_export_stays_unstamped(tmp_path):
    from onnx_provenance import IDENTITY_KEYS, is_bound, read_onnx_provenance
    out = tmp_path / "dummy.onnx"
    assert export_model2.main(["unused.pt", str(out), "--dummy"]) == 0
    props = read_onnx_provenance(out)
    # No dataset binding on the dummy; only the build identity keys are present.
    assert set(props) <= set(IDENTITY_KEYS)
    assert not is_bound(props)
