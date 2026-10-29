"""
Model 2 (Learned LUT) ONNX exporter (tools/training/export_model2_onnx.py).

    python tools/training/export_model2_onnx.py CHECKPOINT [OUTPUT.onnx]
    python tools/training/export_model2_onnx.py --dummy assets/neural/nosp_model2_lut.onnx
    python tools/training/export_model2_onnx.py CHECKPOINT --info
    python tools/training/export_model2_onnx.py --validate-only assets/neural/nosp_model2_lut.onnx

Exports the PyTorch Model 2 to ONNX so the C++ `OnnxRuntimeBridge`
(`CreateModel2Bridge`, src/neural/OnnxRuntimeBridge.cpp) can execute it. The
frozen contract the C++ side validates is:

    input  "camera_pose"        : float32 [batch, 28]  (Fourier features from
                                                        PoseTensorEncoder,
                                                        L=4 bands)
    output "axis_offset"        : float32 [batch, 4]   (axis_x, axis_y, axis_z
                                                        softmax-like in [0, 1],
                                                        plus the normalized
                                                        split offset)
    output "view_depth_distance": float32 [batch, 1]   (camera-relative
                                                        view-aligned split
                                                        position, squashed into
                                                        [VIEW_DEPTH_T_MIN,
                                                        VIEW_DEPTH_T_MAX] —
                                                        the same band and name
                                                        as Model 1's depth
                                                        head output)

`view_depth_distance` is added by backlog entry `model2-lut-view-depth-output`
(`model2-depth-output`); the two pre-existing contract values above are
unchanged. Model 1's graph carries the same output name so the C++ runtime
reads both models' depth predictions through one binding. Model 2's training
objective — including the masked SmoothL1 depth term that trains
`view_depth_distance` (`model2-depth-loss`) — is `nosp_train.loss.Model2LUTLoss`.

Until `model2_learned_lut.py` (tracker `model2-learned-lut`) lands, this module
carries a reference `Model2LUT` architecture that matches the contract, so the
export/validation infrastructure can be exercised end-to-end with `--dummy`.
When a real checkpoint is supplied the exporter reconstructs the model from the
state dict where possible and refuses to export a graph whose signature does
not match the contract.

Provenance (`model2-onnx-provenance`, `dataset-fingerprint-chain`): a real
checkpoint is exported only with `--dataset PATH` (the .nospds the trajectory was
collected into); the ONNX then carries nosp.dataset_sha256 / nosp.mesh_sha256 /
nosp.checkpoint_sha256 / nosp.scene_source (onnx_provenance.py). When the
checkpoint's run directory has a manifest.json that records a dataset sha256, it
must equal --dataset's (else exit 2). `--allow-unbound` exports without the
stamps and says so (UNBOUND: never gate-grade); `--dummy` carries only the build-identity keys (no dataset binding).

Exit codes: 0 success, 1 export/validation failure, 2 usage/config error,
3 missing dependency.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]  # tools/training/export_model2_onnx.py
TRAINING_DIR = REPO_ROOT / "tools" / "training"
for extra in (str(TRAINING_DIR), str(REPO_ROOT)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

try:
    import torch
    import torch.nn as nn

    TORCH_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only in torch-free envs
    TORCH_AVAILABLE = False

try:
    import onnx

    ONNX_AVAILABLE = True
except ImportError:  # pragma: no cover
    ONNX_AVAILABLE = False

try:
    import onnxruntime as ort

    ORT_AVAILABLE = True
except ImportError:  # pragma: no cover
    ORT_AVAILABLE = False

LOG = "[export_model2]"

DEFAULT_OUTPUT = REPO_ROOT / "assets" / "neural" / "nosp_model2_lut.onnx"

# Frozen model contract (see module docstring and
# src/neural/OnnxRuntimeBridge.cpp::CreateModel2Bridge).
INPUT_NAME = "camera_pose"
INPUT_FEATURE_DIM = 28   # 12 base + 4 * 4 Fourier harmonics (PoseTensorEncoder)
OUTPUT_NAME = "axis_offset"
OUTPUT_DIM = 4           # axis_x, axis_y, axis_z, normalized split offset
DEPTH_OUTPUT_NAME = "view_depth_distance"
DEPTH_OUTPUT_DIM = 1     # camera-relative view-aligned split position
# Depth band: the view-aligned split collapses to one side at both ends, so the
# head predicts the interior of the slider band only. MUST stay in lockstep with
# model1.VIEW_DEPTH_T_MIN / VIEW_DEPTH_T_MAX (the C++ ClampViewDepthT band);
# test_model2_lut_export.py pins the three values together.
VIEW_DEPTH_T_MIN = 0.05
VIEW_DEPTH_T_MAX = 0.95
OPSET_VERSION = 17
DUMMY_SEED = 20261003  # deterministic weights for the --dummy reference export


# ---------------------------------------------------------------------------
# Reference architecture (placeholder until model2_learned_lut.py lands)
# ---------------------------------------------------------------------------

if TORCH_AVAILABLE:

    class Model2LUT(nn.Module):
        """
        Reference Model 2 "learned LUT" head matching the frozen ONNX contract.

        The trained Model 2 memorizes per-orbit split decisions; architecturally
        that is a high-capacity table lookup with a small interpolation trunk.
        This reference net keeps the same *signature* — 28 Fourier features in,
        a concatenated [axis softmax (3) | sigmoid offset (1)] vector plus the
        squashed view-depth position beside it — so the exported graph is a
        drop-in stand-in for the real checkpoint.

        forward returns a 2-tuple ([batch, 4], [batch, 1]) so the ONNX graph
        has exactly the two outputs `CreateModel2Bridge` requires:
        "axis_offset" and "view_depth_distance".

        The depth head mirrors Model 1's depth head (nosp_train.model1
        SplitResMLP): the raw logit is squashed through a sigmoid scaled into
        [VIEW_DEPTH_T_MIN, VIEW_DEPTH_T_MAX], so the head can never leave the
        admissible slider band. It is a SEPARATE output rather than a fifth
        axis_offset column because the 4-wide "axis_offset" shape is an
        existing contract other code reads.
        """

        def __init__(self,
                     in_dim: int = INPUT_FEATURE_DIM,
                     hidden_width: int = 128,
                     depth: int = 2):
            super().__init__()
            self.in_dim = in_dim
            self.hidden_width = hidden_width
            self.depth = depth
            self.stem = nn.Linear(in_dim, hidden_width)
            self.blocks = nn.ModuleList(
                nn.Sequential(nn.Linear(hidden_width, hidden_width), nn.GELU())
                for _ in range(depth))
            self.head = nn.Linear(hidden_width, OUTPUT_DIM)
            self.depth_head = nn.Linear(hidden_width, DEPTH_OUTPUT_DIM)

        def forward(self, camera_pose: "torch.Tensor"
                    ) -> Tuple["torch.Tensor", "torch.Tensor"]:
            h = self.stem(camera_pose)
            for block in self.blocks:
                h = h + block(h)
            raw = self.head(h)
            axis = torch.softmax(raw[:, :3], dim=1)
            offset = torch.sigmoid(raw[:, 3:4])
            span = float(VIEW_DEPTH_T_MAX - VIEW_DEPTH_T_MIN)
            depth = (float(VIEW_DEPTH_T_MIN)
                     + span * torch.sigmoid(self.depth_head(h)))
            return torch.cat([axis, offset], dim=1), depth

    Model2LearnedLUT = Model2LUT


def _require_torch() -> None:
    if not TORCH_AVAILABLE:
        raise ImportError(
            "export_model2_onnx requires torch (pip install torch); see "
            "tools/training/.venv for the repository training environment")


def _require_onnx() -> None:
    if not ONNX_AVAILABLE:
        raise ImportError(
            "export_model2_onnx requires the onnx package "
            "(pip install onnx) to validate exported graphs")


def _require_ort() -> None:
    if not ORT_AVAILABLE:
        raise ImportError(
            "export_model2_onnx requires onnxruntime (pip install "
            "onnxruntime) for the post-export inference smoke test")


# ---------------------------------------------------------------------------
# Exporter
# ---------------------------------------------------------------------------

class Model2LUTExporter:
    """Exports PyTorch Model 2 (Learned LUT) to ONNX and validates the graph."""

    EXPECTED_INPUT_NAME = INPUT_NAME
    EXPECTED_INPUT_SHAPE = [1, INPUT_FEATURE_DIM]   # batch dim may be dynamic
    EXPECTED_OUTPUT_NAME = OUTPUT_NAME
    EXPECTED_OUTPUT_SHAPE = [1, OUTPUT_DIM]
    EXPECTED_DEPTH_OUTPUT_NAME = DEPTH_OUTPUT_NAME
    EXPECTED_DEPTH_OUTPUT_SHAPE = [1, DEPTH_OUTPUT_DIM]
    # Every contract output, in export order (== ONNX graph output order).
    EXPECTED_OUTPUTS: Tuple[Tuple[str, List[int]], ...] = (
        (OUTPUT_NAME, [1, OUTPUT_DIM]),
        (DEPTH_OUTPUT_NAME, [1, DEPTH_OUTPUT_DIM]),
    )

    def __init__(self, model_path: str, output_path: str):
        self.model_path = Path(model_path)
        self.output_path = Path(output_path)
        self.model: Optional["nn.Module"] = None

    # -- loading -------------------------------------------------------------

    def load_model(self) -> bool:
        """Load the PyTorch checkpoint onto the CPU (CUDA checkpoints handled
        via map_location; CPU export keeps the graph device-agnostic)."""
        _require_torch()
        try:
            checkpoint = torch.load(self.model_path, map_location="cpu",
                                    weights_only=False)
        except Exception as exc:
            print(f"{LOG} failed to load '{self.model_path}': {exc}",
                  file=sys.stderr)
            return False

        try:
            self.model = self._unwrap_checkpoint(checkpoint)
        except (ValueError, RuntimeError) as exc:
            print(f"{LOG} could not reconstruct model from "
                  f"'{self.model_path}': {exc}", file=sys.stderr)
            return False

        self.model.eval()
        return True

    def load_dummy(self, hidden_width: int = 128, depth: int = 2) -> bool:
        """Build a deterministically-seeded reference Model2LUT (no checkpoint)."""
        _require_torch()
        torch.manual_seed(DUMMY_SEED)
        self.model = Model2LUT(hidden_width=hidden_width, depth=depth)
        self.model.eval()
        print(f"{LOG} using reference Model2LUT with seeded random weights "
              f"(seed={DUMMY_SEED}, hidden={hidden_width}, depth={depth}); "
              f"re-export with a trained checkpoint once model2_learned_lut "
              f"lands")
        return True

    def _unwrap_checkpoint(self, checkpoint: Any) -> "nn.Module":
        """Accept a bare nn.Module, a bare state dict, or a checkpoint dict
        wrapping one under a conventional key."""
        if isinstance(checkpoint, nn.Module):
            return checkpoint
        if not isinstance(checkpoint, dict):
            raise ValueError(f"unsupported checkpoint type {type(checkpoint)!r}")

        for key in ("model_state_dict", "state_dict", "model"):
            entry = checkpoint.get(key)
            if isinstance(entry, nn.Module):
                return entry
            if isinstance(entry, dict):
                return self._create_model_from_state_dict(entry)
        # Bare state dict: every value is a tensor.
        if checkpoint and all(isinstance(v, torch.Tensor)
                              for v in checkpoint.values()):
            return self._create_model_from_state_dict(checkpoint)
        raise ValueError("no recognizable model or state dict in checkpoint "
                         f"(keys: {[str(k) for k in checkpoint.keys()]!r})")

    def _create_model_from_state_dict(self, state_dict: Dict[str, Any]) -> "nn.Module":
        """Reconstruct the reference architecture from state-dict shapes.

        Infers hidden width and depth from `stem`/`blocks`/`head` parameter
        shapes so checkpoints produced by the reference Model2LUT round-trip
        without a sidecar config. Raises ValueError when the keys do not match
        the reference architecture — the real model2_learned_lut trainer should
        then be imported here instead. A checkpoint without `depth_head`
        predates the `view_depth_distance` output and must be retrained: an
        exporter that silently dropped the depth output would break the frozen
        two-output contract.
        """
        if "stem.weight" not in state_dict or "head.weight" not in state_dict:
            raise ValueError("state dict does not match the reference Model2LUT "
                             "layout (missing stem.weight/head.weight)")
        if "depth_head.weight" not in state_dict:
            raise ValueError("state dict predates the view_depth_distance "
                             "depth head (missing depth_head.weight); retrain "
                             "and re-export against the current contract")
        hidden = int(state_dict["stem.weight"].shape[0])
        in_dim = int(state_dict["stem.weight"].shape[1])
        depth = 0
        while f"blocks.{depth}.0.weight" in state_dict:
            depth += 1
        if in_dim != INPUT_FEATURE_DIM:
            raise ValueError(f"state dict expects {in_dim} input features, "
                             f"contract requires {INPUT_FEATURE_DIM}")
        model = Model2LUT(in_dim=in_dim, hidden_width=hidden, depth=depth)
        model.load_state_dict(state_dict)
        print(f"{LOG} reconstructed Model2LUT from state dict "
              f"(hidden={hidden}, depth={depth})")
        return model

    # -- pre-export signature check -------------------------------------------

    def validate_model_signature(self) -> Tuple[bool, str]:
        """Dry-run the model against the frozen input/output contract."""
        if self.model is None:
            return False, "model not loaded"
        try:
            dummy = torch.randn(self.EXPECTED_INPUT_SHAPE, dtype=torch.float32)
            with torch.no_grad():
                output = self.model(dummy)
        except Exception as exc:
            return False, f"forward pass failed: {exc}"

        outputs = output if isinstance(output, (list, tuple)) else (output,)
        expected = self.EXPECTED_OUTPUTS
        if len(outputs) != len(expected):
            return False, (f"expected exactly {len(expected)} outputs "
                           f"({', '.join(name for name, _ in expected)}), "
                           f"got {len(outputs)}")
        for (name, shape), tensor in zip(expected, outputs):
            if not isinstance(tensor, torch.Tensor):
                return False, (f"output '{name}' has unexpected type "
                               f"{type(tensor)!r}")
            if list(tensor.shape) != shape:
                return False, (f"output '{name}' shape mismatch: expected "
                               f"{shape}, got {list(tensor.shape)}")
            if tensor.dtype != torch.float32:
                return False, (f"output '{name}' dtype mismatch: expected "
                               f"float32, got {tensor.dtype}")
        return True, ""

    # -- export ----------------------------------------------------------------

    def export_to_onnx(self, dynamic_batch: bool = True,
                       optimize: bool = True,
                       opset_version: int = OPSET_VERSION) -> bool:
        """Trace the model to ONNX, then validate the written graph."""
        _require_torch()
        if self.model is None:
            print(f"{LOG} model not loaded", file=sys.stderr)
            return False

        try:
            self.output_path.parent.mkdir(parents=True, exist_ok=True)
            dummy = torch.randn(self.EXPECTED_INPUT_SHAPE, dtype=torch.float32)
            output_names = [name for name, _ in self.EXPECTED_OUTPUTS]
            dynamic_axes = ({name: {0: "batch_size"} for name in output_names}
                            if dynamic_batch else None)
            if dynamic_axes is not None:
                dynamic_axes[self.EXPECTED_INPUT_NAME] = {0: "batch_size"}

            with torch.no_grad():
                torch.onnx.export(
                    self.model,
                    dummy,
                    str(self.output_path),
                    input_names=[self.EXPECTED_INPUT_NAME],
                    output_names=output_names,
                    dynamic_axes=dynamic_axes,
                    opset_version=opset_version,
                    do_constant_folding=optimize,
                    export_params=True,
                    keep_initializers_as_inputs=False,
                    # torch >= 2.9 defaults to the dynamo exporter, which
                    # deprecates `dynamic_axes`/`do_constant_folding` and saves
                    # external-data sidecars. This module's contract checks are
                    # written against the TorchScript exporter's semantics
                    # (stable output_names order, inlined weights, opset 17),
                    # so pin that path explicitly.
                    dynamo=False,
                )
            print(f"{LOG} exported {self.output_path} "
                  f"(opset={opset_version}, "
                  f"batch={'dynamic' if dynamic_batch else 'static 1'}, "
                  f"constant_folding={optimize})")
            # Build identity (feature contract version, build git commit), read
            # at export time. Dataset provenance is stamped by main() when given.
            from onnx_provenance import identity_props, stamp_onnx
            stamp_onnx(self.output_path, identity_props())
        except Exception as exc:
            print(f"{LOG} ONNX export failed: {exc}", file=sys.stderr)
            return False

        if not self.validate_onnx_graph(str(self.output_path)):
            print(f"{LOG} exported graph failed validation", file=sys.stderr)
            return False
        return True

    # -- post-export graph validation -------------------------------------------

    def validate_onnx_graph(self, onnx_path: str) -> bool:
        """Structural validation of an exported graph against the contract."""
        _require_onnx()
        from onnx_validation import check_ops_supported
        try:
            onnx_model = onnx.load(onnx_path)
            onnx.checker.check_model(onnx_model)
        except Exception as exc:
            print(f"{LOG} onnx.checker rejected '{onnx_path}': {exc}",
                  file=sys.stderr)
            return False
        try:
            check_ops_supported(onnx_model)
        except ValueError as exc:
            print(f"{LOG} '{onnx_path}': {exc}", file=sys.stderr)
            return False

        graph = onnx_model.graph
        opset = (onnx_model.opset_import[0].version
                 if onnx_model.opset_import else "unknown")
        print(f"{LOG} ir_version={onnx_model.ir_version} opset={opset} "
              f"nodes={len(graph.node)}")

        inputs = {i.name: i for i in graph.input}
        outputs = {o.name: o for o in graph.output}
        print(f"{LOG} inputs={sorted(inputs)} outputs={sorted(outputs)}")

        if self.EXPECTED_INPUT_NAME not in inputs:
            print(f"{LOG} missing input '{self.EXPECTED_INPUT_NAME}'",
                  file=sys.stderr)
            return False
        for name, _ in self.EXPECTED_OUTPUTS:
            if name not in outputs:
                print(f"{LOG} missing output '{name}'", file=sys.stderr)
                return False

        specs = [("input", inputs[self.EXPECTED_INPUT_NAME], INPUT_FEATURE_DIM)]
        specs += [("output", outputs[name], shape[1])
                  for name, shape in self.EXPECTED_OUTPUTS]
        for label, value_info, feature_dim in specs:
            tensor_type = value_info.type.tensor_type
            if tensor_type.elem_type != onnx.TensorProto.FLOAT:
                print(f"{LOG} {label} '{value_info.name}' is not float32",
                      file=sys.stderr)
                return False
            dims = [(dim.dim_value if dim.HasField("dim_value") else None)
                    for dim in tensor_type.shape.dim]
            print(f"{LOG} {label} '{value_info.name}' shape={dims}")
            if len(dims) != 2:
                print(f"{LOG} {label} rank mismatch: expected 2, got {len(dims)}",
                      file=sys.stderr)
                return False
            if dims[1] is not None and dims[1] != feature_dim:
                print(f"{LOG} {label} feature dim mismatch: expected "
                      f"{feature_dim}, got {dims[1]}", file=sys.stderr)
                return False

        # Only probe non-unit batches when the exported batch axis is dynamic;
        # a static-batch export must not be failed for rejecting batch=4.
        input_dims = inputs[self.EXPECTED_INPUT_NAME].type.tensor_type.shape.dim
        dynamic = bool(input_dims) and input_dims[0].HasField("dim_param")
        batches = (1, 4) if dynamic else (1,)
        return self.test_onnx_inference(onnx_path, batches=batches)

    def test_onnx_inference(self, onnx_path: str,
                            batches: Tuple[int, ...] = (1, 4)) -> bool:
        """ONNX Runtime smoke test over the given batch sizes (batch 4 proves
        a dynamic batch axis round-trips through the runtime). Both contract
        outputs are executed and range-checked."""
        _require_ort()
        try:
            session_options = ort.SessionOptions()
            session_options.graph_optimization_level = (
                ort.GraphOptimizationLevel.ORT_ENABLE_ALL)
            session = ort.InferenceSession(onnx_path, session_options,
                                           providers=["CPUExecutionProvider"])
            input_name = session.get_inputs()[0].name
            output_names = [o.name for o in session.get_outputs()]

            rng = np.random.default_rng(DUMMY_SEED)
            for batch in batches:
                sample = rng.standard_normal(
                    (batch, INPUT_FEATURE_DIM), dtype=np.float32)
                results = session.run(output_names, {input_name: sample})
                by_name = dict(zip(output_names, results))

                axis_offset = by_name[OUTPUT_NAME]
                expected = (batch, OUTPUT_DIM)
                if axis_offset.shape != expected:
                    print(f"{LOG} inference shape mismatch at batch={batch}: "
                          f"expected {expected}, got {axis_offset.shape}",
                          file=sys.stderr)
                    return False
                if axis_offset.dtype != np.float32:
                    print(f"{LOG} inference dtype mismatch: {axis_offset.dtype}",
                          file=sys.stderr)
                    return False
                if not np.all(np.isfinite(axis_offset)):
                    print(f"{LOG} non-finite values in '{OUTPUT_NAME}' at "
                          f"batch={batch}", file=sys.stderr)
                    return False
                # Contract spot-check: axis components softmax-like in [0, 1],
                # offset in [0, 1].
                if axis_offset.min() < -1e-5 or axis_offset.max() > 1.0 + 1e-5:
                    print(f"{LOG} '{OUTPUT_NAME}' outside [0, 1] contract at "
                          f"batch={batch}: min={axis_offset.min():.6f} "
                          f"max={axis_offset.max():.6f}", file=sys.stderr)
                    return False

                depth = by_name[DEPTH_OUTPUT_NAME]
                expected_depth = (batch, DEPTH_OUTPUT_DIM)
                if depth.shape != expected_depth:
                    print(f"{LOG} inference shape mismatch for "
                          f"'{DEPTH_OUTPUT_NAME}' at batch={batch}: expected "
                          f"{expected_depth}, got {depth.shape}", file=sys.stderr)
                    return False
                if depth.dtype != np.float32:
                    print(f"{LOG} inference dtype mismatch for "
                          f"'{DEPTH_OUTPUT_NAME}': {depth.dtype}",
                          file=sys.stderr)
                    return False
                if not np.all(np.isfinite(depth)):
                    print(f"{LOG} non-finite values in '{DEPTH_OUTPUT_NAME}' "
                          f"at batch={batch}", file=sys.stderr)
                    return False
                # Contract spot-check: the depth head is squashed into the
                # slider band and must never leave it.
                if (depth.min() < VIEW_DEPTH_T_MIN - 1e-5
                        or depth.max() > VIEW_DEPTH_T_MAX + 1e-5):
                    print(f"{LOG} '{DEPTH_OUTPUT_NAME}' outside "
                          f"[{VIEW_DEPTH_T_MIN}, {VIEW_DEPTH_T_MAX}] contract "
                          f"at batch={batch}: min={depth.min():.6f} "
                          f"max={depth.max():.6f}", file=sys.stderr)
                    return False

                axis_sum = float(axis_offset[:, :3].sum(axis=1).mean())
                print(f"{LOG} inference batch={batch} ok "
                      f"(axis softmax sum={axis_sum:.4f}, "
                      f"row0={np.round(axis_offset[0], 4).tolist()}, "
                      f"depth0={float(depth.reshape(-1)[0]):.4f})")
            return True
        except Exception as exc:
            print(f"{LOG} ONNX Runtime inference failed: {exc}", file=sys.stderr)
            return False

    # -- introspection -----------------------------------------------------------

    def get_model_info(self) -> Dict[str, Any]:
        """Architecture and parameter summary for `--info`."""
        info: Dict[str, Any] = {
            "model_type": "Model2LUT",
            "input_name": self.EXPECTED_INPUT_NAME,
            "input_shape": self.EXPECTED_INPUT_SHAPE,
            "output_name": self.EXPECTED_OUTPUT_NAME,
            "output_shape": self.EXPECTED_OUTPUT_SHAPE,
            "depth_output_name": self.EXPECTED_DEPTH_OUTPUT_NAME,
            "depth_output_shape": self.EXPECTED_DEPTH_OUTPUT_SHAPE,
        }
        if self.model is None:
            info["error"] = "model not loaded"
            return info
        params = list(self.model.parameters())
        info["total_parameters"] = int(sum(p.numel() for p in params))
        info["trainable_parameters"] = int(
            sum(p.numel() for p in params if p.requires_grad))
        if isinstance(self.model, Model2LUT):
            info["hidden_width"] = self.model.hidden_width
            info["depth"] = self.model.depth
        info["modules"] = [name for name, _ in self.model.named_children()]
        return info


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="export_model2_onnx",
        description="Export PyTorch Model 2 (Learned LUT) to ONNX with graph "
                    "validation and dynamic batch support.")
    p.add_argument("model_path",
                   help="PyTorch checkpoint (.pt/.pth), or the path of an "
                        "existing ONNX graph with --validate-only")
    p.add_argument("output_path", nargs="?", default=str(DEFAULT_OUTPUT),
                   help=f"ONNX output path (default: {DEFAULT_OUTPUT})")
    p.add_argument("--static-batch", action="store_true",
                   help="freeze the batch dimension at 1 instead of exporting "
                        "a dynamic batch axis")
    p.add_argument("--no-optimize", action="store_true",
                   help="disable constant folding during export")
    p.add_argument("--opset", type=int, default=OPSET_VERSION,
                   help=f"ONNX opset version (default: {OPSET_VERSION})")
    p.add_argument("--dummy", action="store_true",
                   help="ignore model_path and export the seeded reference "
                        "Model2LUT (infrastructure bring-up)")
    p.add_argument("--validate-only", action="store_true",
                   help="skip export; validate the existing ONNX graph at "
                        "model_path")
    p.add_argument("--info", action="store_true",
                   help="print model information and exit")
    p.add_argument("--dataset", default=None,
                   help="the .nospds the model was trained on: its fingerprints are stamped "
                        "into the ONNX metadata_props (required for a real checkpoint)")
    p.add_argument("--allow-unbound", action="store_true",
                   help="export a real checkpoint WITHOUT provenance (reported as UNBOUND; "
                        "never gate-grade)")
    return p


def _manifest_dataset_sha(checkpoint: Path) -> Optional[str]:
    """The dataset sha256 a run manifest next to (or above) the checkpoint records."""
    import json
    for d in (checkpoint.parent, checkpoint.parent.parent):
        man = d / "manifest.json"
        if man.is_file():
            try:
                ds = (json.loads(man.read_text(encoding="utf-8")).get("dataset") or {})
            except (OSError, ValueError):
                return None
            sha = ds.get("sha256")
            return sha if isinstance(sha, str) and len(sha) == 64 else None
    return None


def main(argv: Optional[List[str]] = None) -> int:
    # Windows consoles default to a legacy code page; a library print of a
    # non-ASCII character (torch's ONNX export report uses emoji) would
    # otherwise abort the run with UnicodeEncodeError. Replace, never crash.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):  # pragma: no cover - closed streams
                pass

    args = build_parser().parse_args(argv)

    # --validate-only needs neither torch nor a checkpoint.
    if args.validate_only:
        try:
            _require_onnx()
            _require_ort()
        except ImportError as exc:
            print(f"{LOG} {exc}", file=sys.stderr)
            return 3
        exporter = Model2LUTExporter(args.model_path, args.output_path)
        if not Path(args.model_path).is_file():
            print(f"{LOG} ONNX model not found at {args.model_path}",
                  file=sys.stderr)
            return 2
        ok = exporter.validate_onnx_graph(args.model_path)
        print(f"{LOG} validation {'passed' if ok else 'FAILED'} for "
              f"{args.model_path}")
        return 0 if ok else 1

    try:
        _require_torch()
        _require_onnx()
        _require_ort()
    except ImportError as exc:
        print(f"{LOG} {exc}", file=sys.stderr)
        return 3

    if not args.dummy and not args.validate_only and not args.info:
        if args.dataset is None and not args.allow_unbound:
            print(f"{LOG} a real checkpoint needs --dataset PATH (provenance stamps, "
                  f"dataset-fingerprint-chain) or an explicit --allow-unbound", file=sys.stderr)
            return 2
        if args.dataset is not None:
            if not Path(args.dataset).is_file():
                print(f"{LOG} --dataset not found: {args.dataset}", file=sys.stderr)
                return 2
            from onnx_provenance import provenance_for_dataset
            want = provenance_for_dataset(args.dataset)["nosp.dataset_sha256"]
            recorded = _manifest_dataset_sha(Path(args.model_path))
            if recorded is not None and recorded != want:
                print(f"{LOG} the checkpoint's run manifest records dataset {recorded}, but --dataset "
                      f"is {want}: refusing to stamp a model with another dataset", file=sys.stderr)
                return 2

    exporter = Model2LUTExporter(args.model_path, args.output_path)
    if args.dummy:
        if not exporter.load_dummy():
            return 1
    else:
        if not Path(args.model_path).is_file():
            print(f"{LOG} checkpoint not found at {args.model_path} "
                  f"(use --dummy to export the reference architecture)",
                  file=sys.stderr)
            return 2
        if not exporter.load_model():
            return 1

    if args.info:
        for key, value in exporter.get_model_info().items():
            print(f"  {key}: {value}")
        return 0

    is_valid, error = exporter.validate_model_signature()
    if not is_valid:
        print(f"{LOG} signature validation failed: {error}", file=sys.stderr)
        return 1
    print(f"{LOG} signature validated: "
          f"{INPUT_NAME} [batch, {INPUT_FEATURE_DIM}] -> "
          f"{', '.join(f'{name} [batch, {dims[1]}]' for name, dims in Model2LUTExporter.EXPECTED_OUTPUTS)}")

    ok = exporter.export_to_onnx(dynamic_batch=not args.static_batch,
                                 optimize=not args.no_optimize,
                                 opset_version=args.opset)
    if not ok:
        return 1
    if not args.dummy and args.dataset is not None:
        from onnx_provenance import provenance_for_dataset, read_onnx_provenance, stamp_onnx
        props = provenance_for_dataset(args.dataset, args.model_path)
        stamp_onnx(exporter.output_path, props)
        back = read_onnx_provenance(exporter.output_path)
        if any(back.get(k) != v for k, v in props.items()):
            print(f"{LOG} provenance stamp did not round-trip on {exporter.output_path}", file=sys.stderr)
            return 1
        print(f"{LOG} binding: BOUND (dataset {props['nosp.dataset_sha256'][:16]}..., "
              f"checkpoint {props['nosp.checkpoint_sha256'][:16]}...)")
    elif not args.dummy:
        print(f"{LOG} binding: UNBOUND (--allow-unbound): no Model 2 number from this file is gate-grade")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())