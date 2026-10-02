"""
Model 2 (Learned LUT) ONNX exporter (tools/training/export_model2_onnx.py).

    python tools/training/export_model2_onnx.py CHECKPOINT [OUTPUT.onnx]
    python tools/training/export_model2_onnx.py --dummy assets/neural/nosp_model2_lut.onnx
    python tools/training/export_model2_onnx.py CHECKPOINT --info
    python tools/training/export_model2_onnx.py --validate-only assets/neural/nosp_model2_lut.onnx

Exports the PyTorch Model 2 to ONNX so the C++ `OnnxRuntimeBridge`
(`CreateModel2Bridge`, src/neural/OnnxRuntimeBridge.cpp) can execute it. The
frozen contract the C++ side validates is:

    input  "camera_pose" : float32 [batch, 28]  (Fourier features from
                                                 PoseTensorEncoder, L=4 bands)
    output "axis_offset" : float32 [batch, 4]   (axis_x, axis_y, axis_z
                                                 softmax-like in [0, 1], plus
                                                 the normalized split offset)

Until `model2_learned_lut.py` (tracker `model2-learned-lut`) lands, this module
carries a reference `Model2LUT` architecture that matches the contract, so the
export/validation infrastructure can be exercised end-to-end with `--dummy`.
When a real checkpoint is supplied the exporter reconstructs the model from the
state dict where possible and refuses to export a graph whose signature does
not match the contract.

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
OPSET_VERSION = 14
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
        a concatenated [axis softmax (3) | sigmoid offset (1)] vector out — so
        the exported graph is a drop-in stand-in for the real checkpoint.

        forward returns a single [batch, 4] tensor so the ONNX graph has exactly
        one output named "axis_offset", as `CreateModel2Bridge` requires.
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

        def forward(self, camera_pose: "torch.Tensor") -> "torch.Tensor":
            h = self.stem(camera_pose)
            for block in self.blocks:
                h = h + block(h)
            raw = self.head(h)
            axis = torch.softmax(raw[:, :3], dim=1)
            offset = torch.sigmoid(raw[:, 3:4])
            return torch.cat([axis, offset], dim=1)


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
        then be imported here instead.
        """
        if "stem.weight" not in state_dict or "head.weight" not in state_dict:
            raise ValueError("state dict does not match the reference Model2LUT "
                             "layout (missing stem.weight/head.weight)")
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

        if isinstance(output, (list, tuple)):
            if len(output) != 1:
                return False, (f"expected exactly 1 output "
                               f"('{self.EXPECTED_OUTPUT_NAME}'), got {len(output)}")
            output = output[0]
        if not isinstance(output, torch.Tensor):
            return False, f"unexpected output type {type(output)!r}"
        if list(output.shape) != self.EXPECTED_OUTPUT_SHAPE:
            return False, (f"output shape mismatch: expected "
                           f"{self.EXPECTED_OUTPUT_SHAPE}, got {list(output.shape)}")
        if output.dtype != torch.float32:
            return False, f"output dtype mismatch: expected float32, got {output.dtype}"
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
            dynamic_axes = ({
                self.EXPECTED_INPUT_NAME: {0: "batch_size"},
                self.EXPECTED_OUTPUT_NAME: {0: "batch_size"},
            } if dynamic_batch else None)

            with torch.no_grad():
                torch.onnx.export(
                    self.model,
                    dummy,
                    str(self.output_path),
                    input_names=[self.EXPECTED_INPUT_NAME],
                    output_names=[self.EXPECTED_OUTPUT_NAME],
                    dynamic_axes=dynamic_axes,
                    opset_version=opset_version,
                    do_constant_folding=optimize,
                    export_params=True,
                    keep_initializers_as_inputs=False,
                )
            print(f"{LOG} exported {self.output_path} "
                  f"(opset={opset_version}, "
                  f"batch={'dynamic' if dynamic_batch else 'static 1'}, "
                  f"constant_folding={optimize})")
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
        try:
            onnx_model = onnx.load(onnx_path)
            onnx.checker.check_model(onnx_model)
        except Exception as exc:
            print(f"{LOG} onnx.checker rejected '{onnx_path}': {exc}",
                  file=sys.stderr)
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
        if self.EXPECTED_OUTPUT_NAME not in outputs:
            print(f"{LOG} missing output '{self.EXPECTED_OUTPUT_NAME}'",
                  file=sys.stderr)
            return False

        for label, value_info, feature_dim in (
                ("input", inputs[self.EXPECTED_INPUT_NAME], INPUT_FEATURE_DIM),
                ("output", outputs[self.EXPECTED_OUTPUT_NAME], OUTPUT_DIM)):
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
        a dynamic batch axis round-trips through the runtime)."""
        _require_ort()
        try:
            session_options = ort.SessionOptions()
            session_options.graph_optimization_level = (
                ort.GraphOptimizationLevel.ORT_ENABLE_ALL)
            session = ort.InferenceSession(onnx_path, session_options,
                                           providers=["CPUExecutionProvider"])
            input_name = session.get_inputs()[0].name
            output_name = session.get_outputs()[0].name

            rng = np.random.default_rng(DUMMY_SEED)
            for batch in batches:
                sample = rng.standard_normal(
                    (batch, INPUT_FEATURE_DIM), dtype=np.float32)
                result = session.run([output_name], {input_name: sample})[0]
                expected = (batch, OUTPUT_DIM)
                if result.shape != expected:
                    print(f"{LOG} inference shape mismatch at batch={batch}: "
                          f"expected {expected}, got {result.shape}",
                          file=sys.stderr)
                    return False
                if result.dtype != np.float32:
                    print(f"{LOG} inference dtype mismatch: {result.dtype}",
                          file=sys.stderr)
                    return False
                if not np.all(np.isfinite(result)):
                    print(f"{LOG} non-finite values in output at batch={batch}",
                          file=sys.stderr)
                    return False
                # Contract spot-check: axis components softmax-like in [0, 1],
                # offset in [0, 1].
                if result.min() < -1e-5 or result.max() > 1.0 + 1e-5:
                    print(f"{LOG} output outside [0, 1] contract at "
                          f"batch={batch}: min={result.min():.6f} "
                          f"max={result.max():.6f}", file=sys.stderr)
                    return False
                axis_sum = float(result[:, :3].sum(axis=1).mean())
                print(f"{LOG} inference batch={batch} ok "
                      f"(axis softmax sum={axis_sum:.4f}, "
                      f"row0={np.round(result[0], 4).tolist()})")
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
    return p


def main(argv: Optional[List[str]] = None) -> int:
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
          f"{OUTPUT_NAME} [batch, {OUTPUT_DIM}]")

    ok = exporter.export_to_onnx(dynamic_batch=not args.static_batch,
                                 optimize=not args.no_optimize,
                                 opset_version=args.opset)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
