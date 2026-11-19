"""INT8 ONNX dynamic/static quantizer with accuracy and latency verification.

Quantizes the FP32 ONNX models named by ``--models`` (found under ``assets/neural``) to INT8
using ``onnxruntime.quantization`` -- dynamic weight-only quantization by
default, optional static quantization driven by a small deterministic random
calibration set -- then validates every quantized model for (1) structural
parity and (2) numerical parity against the FP32 reference, times both on the
CPU execution provider, and writes a JSON report plus a compact table.

Exit-code contract
------------------
``0``  success. Every discovered model was quantized and validated, or skipped
      cleanly because it is missing. A continuous-regression model (model1 /
      general head) whose INT8 relative error exceeds ``--accuracy-tol`` is
      downgraded to ``WARN``, not failed, and still exits 0.
``1``  failure, and only for one of these reasons:
      * a learned-LUT model (model2) exceeds ``--accuracy-tol``,
      * structural parity is violated (io count/name/dtype mismatch, or a
        dynamic batch dim that is no longer dynamic), or
      * an unexpected exception (crash).

Usage
-----
    python tools/training/quantize_onnx.py --models nosp_model2_lut.onnx --quiet
    python tools/training/quantize_onnx.py --models nosp_model2_lut.onnx --accuracy-tol 0   # prove the gate
    python tools/training/quantize_onnx.py --models nosp_model2_lut.onnx --mode both
"""

from __future__ import annotations

import argparse
import glob
import json
import logging
import math
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import onnx
import onnxruntime as ort
from onnxruntime.quantization import (
    CalibrationDataReader,
    quantize_dynamic,
    quantize_static,
)
from onnxruntime.quantization.quant_utils import QuantType

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODELS_DIR = REPO_ROOT / "assets" / "neural"
DEFAULT_OUT_DIR = DEFAULT_MODELS_DIR / "int8"

# How many deterministic random inputs to feed each session for the numerical
# parity comparison. Kept modest because the models are tiny and the run must
# stay fast; a mean over 32*4 values is already stable to ~1e-4.
NUM_ACCURACY_SAMPLES = 32
# Batches fed to the static-quantization calibrator (min/max over activations).
CALIBRATION_BATCHES = 32

# Filename marker that identifies the learned-LUT head (model2). It is the only
# model whose error budget is guaranteed to survive INT8 weight quantization, so
# it is the only one that FAILs (rather than WARNs) on a tolerance breach.
LUT_MARKER = "lut"

_ELEM_TO_NUMPY: Dict[int, np.dtype] = {
    onnx.TensorProto.FLOAT: np.float32,
    onnx.TensorProto.DOUBLE: np.float64,
    onnx.TensorProto.FLOAT16: np.float16,
    onnx.TensorProto.UINT8: np.uint8,
    onnx.TensorProto.INT8: np.int8,
    onnx.TensorProto.UINT16: np.uint16,
    onnx.TensorProto.INT16: np.int16,
    onnx.TensorProto.UINT32: np.uint32,
    onnx.TensorProto.INT32: np.int32,
    onnx.TensorProto.UINT64: np.uint64,
    onnx.TensorProto.INT64: np.int64,
    onnx.TensorProto.BOOL: np.bool_,
    onnx.TensorProto.COMPLEX64: np.complex64,
    onnx.TensorProto.COMPLEX128: np.complex128,
}


@dataclass
class InputSpec:
    """A concrete feed descriptor for one graph input (dynamic dims -> 1)."""

    name: str
    elem_type: int
    shape: List[int]


@dataclass
class VariantResult:
    """Validation summary for one quantized variant (dynamic or static)."""

    mode: str = ""
    path: str = ""
    size_bytes_before: int = 0
    size_bytes_after: int = 0
    compression_ratio: float = 0.0
    structural_ok: bool = False
    structural_detail: str = ""
    scale: float = 0.0
    max_abs_err: float = 0.0
    mean_abs_err: float = 0.0
    rel_err: float = 0.0
    num_samples: int = 0
    latency: Dict[str, Any] = field(default_factory=dict)
    verdict: str = ""
    reason: str = ""


@dataclass
class ModelResult:
    """Aggregate result for one source model (all requested variants)."""

    name: str = ""
    spec: str = ""
    path: str = ""
    status: str = ""  # processed | skipped | error
    reason: str = ""
    is_lut: bool = False
    variants: List[VariantResult] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Model helpers
# ---------------------------------------------------------------------------


def _strip_duplicate_value_info(model: onnx.ModelProto) -> onnx.ModelProto:
    """Remove ``value_info`` entries that also name an initializer or graph io.

    onnxruntime's dynamic quantizer rewrites Gemm -> MatMul by transposing the
    weight initializer *in place*. This repo's exporter also lists the weights
    (``linear.weight``/``linear.bias``) and the slice-index constants in
    ``value_info``, so after the in-place transpose that duplicate annotation is
    stale and onnx shape inference aborts with an "(28) vs (4)" conflict.
    ``value_info`` is redundant here -- shape inference recomputes it -- so the
    safe fix is to drop the duplicates and let the quantizer re-infer shapes.
    """
    graph = model.graph
    reserved = {t.name for t in graph.initializer}
    reserved.update(v.name for v in graph.input)
    reserved.update(v.name for v in graph.output)
    kept = [vi for vi in graph.value_info if vi.name not in reserved]
    if len(kept) != len(graph.value_info):
        del graph.value_info[:]
        graph.value_info.extend(kept)
    return model


def _concrete_shape(value_info: onnx.ValueInfoProto) -> List[int]:
    """Resolve an io shape to concrete ints, mapping a dynamic batch dim to 1."""
    shape: List[int] = []
    for dim in value_info.type.tensor_type.shape.dim:
        if dim.HasField("dim_value") and dim.dim_value > 0:
            shape.append(int(dim.dim_value))
        else:
            shape.append(1)
    return shape


def _input_specs(model: onnx.ModelProto) -> List[InputSpec]:
    """Return the real (non-initializer) graph inputs as concrete feed specs."""
    initializers = {t.name for t in model.graph.initializer}
    specs: List[InputSpec] = []
    for vi in model.graph.input:
        if vi.name in initializers:
            continue
        specs.append(
            InputSpec(
                name=vi.name,
                elem_type=vi.type.tensor_type.elem_type,
                shape=_concrete_shape(vi),
            )
        )
    return specs


def _make_random_input(
    rng: np.random.Generator, elem_type: int, shape: Sequence[int]
) -> np.ndarray:
    """Build one deterministic input array for the given ONNX element type."""
    dtype = _ELEM_TO_NUMPY.get(elem_type)
    if dtype is None:
        raise ValueError(f"unsupported ONNX element type {elem_type}")
    if dtype in (np.float32, np.float64, np.float16):
        return rng.standard_normal(tuple(shape)).astype(dtype)
    if dtype in (np.complex64, np.complex128):
        return (
            rng.standard_normal(tuple(shape))
            + 1j * rng.standard_normal(tuple(shape))
        ).astype(dtype)
    if dtype == np.bool_:
        return rng.integers(0, 2, size=tuple(shape)).astype(dtype)
    info = np.iinfo(dtype)
    lo = max(int(info.min), -128)
    hi = min(int(info.max), 128)
    return rng.integers(lo, hi + 1, size=tuple(shape)).astype(dtype)


def _model_size_bytes(path: Path) -> int:
    """Total on-disk size of a model, including the conventional ``.data`` sidecar.

    External-data initializers are stored in a sibling file named after the model
    (``<name>.onnx.data``); the size ratio is meaningless without it.
    """
    total = path.stat().st_size if path.is_file() else 0
    sidecar = Path(str(path) + ".data")
    if sidecar.is_file():
        total += sidecar.stat().st_size
    return total


def _is_lut(path: Path) -> bool:
    """True when the filename marks the learned-LUT head (model2)."""
    return LUT_MARKER in path.stem.lower()


# ---------------------------------------------------------------------------
# Structural parity
# ---------------------------------------------------------------------------


_IoEntry = Tuple[str, int, List[Tuple[str, Any]]]
_IoSignature = Tuple[List[_IoEntry], List[_IoEntry]]


def _dim_descriptor(dim: onnx.TensorShapeProto.Dimension) -> Tuple[str, Any]:
    if dim.HasField("dim_param"):
        return ("dynamic", dim.dim_param)
    return ("static", dim.dim_value)


def _io_signature(model: onnx.ModelProto) -> _IoSignature:
    """(inputs, outputs) where each entry is (name, elem_type, [dim descriptor...])."""
    initializers = {t.name for t in model.graph.initializer}

    def describe(vi: onnx.ValueInfoProto) -> Tuple[str, int, List[Tuple[str, Any]]]:
        tt = vi.type.tensor_type
        dims = [_dim_descriptor(d) for d in tt.shape.dim]
        return (vi.name, tt.elem_type, dims)

    inputs = [describe(vi) for vi in model.graph.input if vi.name not in initializers]
    outputs = [describe(vi) for vi in model.graph.output]
    return inputs, outputs


def _check_structural(
    fp32_model: onnx.ModelProto, quantized_model: onnx.ModelProto
) -> Optional[str]:
    """Return a problem description when structural parity fails, else None.

    The critical invariant is that a dimension declared dynamic in the source
    model stays dynamic after quantization; a static quantizer that silently
    freezes the batch axis would break the C++ bridge, which feeds variable
    batch sizes.
    """
    fp32_in, fp32_out = _io_signature(fp32_model)
    q_in, q_out = _io_signature(quantized_model)

    if len(fp32_in) != len(q_in):
        return f"input count changed: {len(fp32_in)} -> {len(q_in)}"
    if len(fp32_out) != len(q_out):
        return f"output count changed: {len(fp32_out)} -> {len(q_out)}"

    for label, fp32_io, q_io in (
        ("input", fp32_in, q_in),
        ("output", fp32_out, q_out),
    ):
        for (fp32_name, fp32_etype, fp32_dims), (q_name, q_etype, q_dims) in zip(
            fp32_io, q_io
        ):
            if fp32_name != q_name:
                return f"{label} name changed: {fp32_name!r} -> {q_name!r}"
            if fp32_etype != q_etype:
                return f"{label} {fp32_name!r} dtype changed: {fp32_etype} -> {q_etype}"
            if len(fp32_dims) != len(q_dims):
                return (
                    f"{label} {fp32_name!r} rank changed: "
                    f"{len(fp32_dims)} -> {len(q_dims)}"
                )
            for (fp32_kind, fp32_val), (q_kind, q_val) in zip(fp32_dims, q_dims):
                if fp32_kind == "dynamic":
                    if q_kind != "dynamic":
                        return (
                            f"{label} {fp32_name!r}: dynamic batch dim "
                            f"{fp32_val!r} became static ({q_val})"
                        )
                elif q_kind != "static":
                    return (
                        f"{label} {fp32_name!r}: static dim {fp32_val} "
                        f"became dynamic ({q_val!r})"
                    )
                elif fp32_val != q_val:
                    return (
                        f"{label} {fp32_name!r}: static dim changed "
                        f"{fp32_val} -> {q_val}"
                    )
    return None


# ---------------------------------------------------------------------------
# Numerical parity + latency
# ---------------------------------------------------------------------------


def _numerical_parity(
    fp32_session: ort.InferenceSession,
    quantized_session: ort.InferenceSession,
    input_specs: Sequence[InputSpec],
    rng: np.random.Generator,
    num_samples: int,
) -> Dict[str, Any]:
    """Compare every output element over ``num_samples`` deterministic inputs.

    The relative error is normalised by ``scale = max(1, max|fp32|)`` rather than
    by each element's own magnitude. model2's outputs are softmax/sigmoid
    probabilities (and, for a LUT, near one-hot indices) that legitimately sit
    near 0, so a per-element denominator would be tiny there and report a
    spurious failure even though the absolute error is negligible.
    """
    fp32_flat: List[np.ndarray] = []
    err_flat: List[np.ndarray] = []
    for _ in range(num_samples):
        feed = {
            spec.name: _make_random_input(rng, spec.elem_type, spec.shape)
            for spec in input_specs
        }
        fp32_outputs = fp32_session.run(None, feed)
        quantized_outputs = quantized_session.run(None, feed)
        for fp32_arr, q_arr in zip(fp32_outputs, quantized_outputs):
            # Outputs are numeric for these neural models; float64 keeps the
            # comparison independent of the original dtype.
            fp32_flat.append(np.asarray(fp32_arr).astype(np.float64).ravel())
            err_flat.append(
                np.abs(
                    np.asarray(fp32_arr).astype(np.float64)
                    - np.asarray(q_arr).astype(np.float64)
                ).ravel()
            )

    fp32_all = np.concatenate(fp32_flat)
    err_all = np.concatenate(err_flat)
    scale = max(1.0, float(np.max(np.abs(fp32_all)))) if fp32_all.size else 1.0
    max_abs_err = float(err_all.max()) if err_all.size else 0.0
    mean_abs_err = float(err_all.mean()) if err_all.size else 0.0
    return {
        "num_samples": num_samples,
        "scale": scale,
        "max_abs_err": max_abs_err,
        "mean_abs_err": mean_abs_err,
        # Gating metric: typical deviation, not worst-case, so a single outlier
        # element does not fail a model whose mean error is within budget.
        "rel_err": mean_abs_err / scale,
    }


def _benchmark(
    session: ort.InferenceSession,
    feed: Dict[str, np.ndarray],
    warmup: int,
    runs: int,
) -> Dict[str, float]:
    """Time ``runs`` inferences after ``warmup`` warmups; ms stats from sorted sample."""
    for _ in range(warmup):
        session.run(None, feed)
    samples: List[float] = []
    for _ in range(runs):
        start = time.perf_counter()
        session.run(None, feed)
        samples.append((time.perf_counter() - start) * 1000.0)

    ordered = sorted(samples)
    n = len(ordered)
    mean = sum(ordered) / n if n else 0.0
    median = (
        ordered[n // 2]
        if n % 2
        else (ordered[n // 2 - 1] + ordered[n // 2]) / 2.0
    )
    # Nearest-rank p95 from the sorted sample.
    p95 = ordered[int(math.ceil(0.95 * n)) - 1] if n else 0.0
    return {"mean_ms": mean, "median_ms": median, "p95_ms": p95}


def _make_session(path: Path) -> ort.InferenceSession:
    opts = ort.SessionOptions()
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    # Single-threaded so the latency comparison isolates the INT8 kernel
    # speedup instead of drowning it in thread-pool scheduling noise.
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])


# ---------------------------------------------------------------------------
# Calibration data reader
# ---------------------------------------------------------------------------


class _DeterministicCalibrationDataReader(CalibrationDataReader):
    """Yields a small deterministic sequence of random feeds for static calibration."""

    def __init__(
        self, input_specs: Sequence[InputSpec], num_batches: int, seed: int
    ) -> None:
        self._specs = list(input_specs)
        self._num_batches = num_batches
        self._rng = np.random.default_rng(seed)
        self._index = 0

    def get_next(self) -> Optional[Dict[str, np.ndarray]]:
        if self._index >= self._num_batches:
            return None
        feed = {
            spec.name: _make_random_input(self._rng, spec.elem_type, spec.shape)
            for spec in self._specs
        }
        self._index += 1
        return feed

    def __len__(self) -> int:
        return self._num_batches


# ---------------------------------------------------------------------------
# Model processing
# ---------------------------------------------------------------------------


def _discover_models(
    models_dir: Path, specs: Sequence[str]
) -> List[Tuple[str, Optional[Path], str]]:
    """Expand each ``--models`` glob into (spec, path-or-None, skip-reason) triples."""
    entries: List[Tuple[str, Optional[Path], str]] = []
    for spec in specs:
        base = Path(spec)
        pattern = str(base if base.is_absolute() else models_dir / base)
        pattern = pattern.replace("\\", "/")
        matches = [Path(m) for m in glob.glob(pattern) if Path(m).is_file()]
        if not matches:
            # The training layout is still settling: a model may sit at the top
            # of --models-dir or inside a per-model subdirectory. Fall back to a
            # recursive basename match so "model2/x.onnx" still finds "x.onnx"
            # when only the flat layout exists yet.
            fallback = str(models_dir / "**" / base.name).replace("\\", "/")
            matches = [
                Path(m) for m in glob.glob(fallback, recursive=True) if Path(m).is_file()
            ]
        matches = sorted(dict.fromkeys(m.resolve() for m in matches))
        if not matches:
            entries.append(
                (spec, None, f"no model matched {spec!r} under {models_dir}")
            )
        else:
            for match in matches:
                entries.append((spec, match, ""))
    return entries


def _process_model(
    path: Path,
    spec: str,
    out_dir: Path,
    modes: Sequence[str],
    per_channel: bool,
    accuracy_tol: float,
    latency_runs: int,
    warmup: int,
    seed: int,
) -> ModelResult:
    result = ModelResult(
        name=path.name,
        spec=spec,
        path=str(path),
        status="processed",
        is_lut=_is_lut(path),
    )
    stem = path.stem

    try:
        # Load with external data materialised so the quantizer never reads a
        # half-loaded model (the sidecar is what makes this possible).
        fp32_model = onnx.load(str(path), load_external_data=True)
        fp32_model = _strip_duplicate_value_info(fp32_model)
        input_specs = _input_specs(fp32_model)
        size_before = _model_size_bytes(path)
    except Exception as exc:  # noqa: BLE001 - report any load failure as an error
        result.status = "error"
        result.reason = f"failed to load {path.name}: {exc}"
        return result

    try:
        fp32_session = _make_session(path)
    except Exception as exc:  # noqa: BLE001
        result.status = "error"
        result.reason = f"failed to open FP32 session for {path.name}: {exc}"
        return result

    accuracy_rng = np.random.default_rng(seed)
    bench_rng = np.random.default_rng(seed)
    bench_feed = {
        spec.name: _make_random_input(bench_rng, spec.elem_type, spec.shape)
        for spec in input_specs
    }

    for mode in modes:
        suffix = "int8" if mode == "dynamic" else "int8_static"
        out_path = out_dir / f"{stem}_{suffix}.onnx"
        variant = VariantResult(mode=mode, path=str(out_path))
        result.variants.append(variant)

        # Never overwrite the source model, whatever --out-dir says.
        if out_path.resolve() == path.resolve():
            variant.verdict = "FAIL"
            variant.reason = "output path collides with the input model"
            continue

        try:
            if mode == "dynamic":
                quantize_dynamic(
                    fp32_model,
                    str(out_path),
                    weight_type=QuantType.QInt8,
                    per_channel=per_channel,
                )
            else:
                reader = _DeterministicCalibrationDataReader(
                    input_specs, CALIBRATION_BATCHES, seed + 1
                )
                quantize_static(
                    fp32_model,
                    str(out_path),
                    reader,
                    weight_type=QuantType.QInt8,
                    activation_type=QuantType.QInt8,
                    per_channel=per_channel,
                )
        except Exception as exc:  # noqa: BLE001
            result.status = "error"
            result.reason = f"{mode} quantization of {path.name} failed: {exc}"
            variant.verdict = "FAIL"
            variant.reason = f"quantization failed: {exc}"
            return result

        variant.size_bytes_before = size_before
        variant.size_bytes_after = _model_size_bytes(out_path)
        variant.compression_ratio = (
            size_before / variant.size_bytes_after
            if variant.size_bytes_after
            else 0.0
        )

        try:
            quantized_model = onnx.load(str(out_path), load_external_data=False)
            problem = _check_structural(fp32_model, quantized_model)
        except Exception as exc:  # noqa: BLE001
            problem = f"could not inspect quantized graph: {exc}"

        if problem is not None:
            variant.structural_ok = False
            variant.structural_detail = problem
            variant.verdict = "FAIL"
            variant.reason = f"structural parity: {problem}"
            continue

        variant.structural_ok = True
        variant.structural_detail = "ok"

        try:
            quantized_session = _make_session(out_path)
        except Exception as exc:  # noqa: BLE001
            result.status = "error"
            result.reason = f"failed to open INT8 session for {out_path.name}: {exc}"
            variant.verdict = "FAIL"
            variant.reason = f"session failed: {exc}"
            return result

        accuracy = _numerical_parity(
            fp32_session, quantized_session, input_specs, accuracy_rng, NUM_ACCURACY_SAMPLES
        )
        variant.num_samples = int(accuracy["num_samples"])
        variant.scale = float(accuracy["scale"])
        variant.max_abs_err = float(accuracy["max_abs_err"])
        variant.mean_abs_err = float(accuracy["mean_abs_err"])
        variant.rel_err = float(accuracy["rel_err"])

        fp32_latency = _benchmark(fp32_session, bench_feed, warmup, latency_runs)
        int8_latency = _benchmark(quantized_session, bench_feed, warmup, latency_runs)
        speedup_mean = (
            fp32_latency["mean_ms"] / int8_latency["mean_ms"]
            if int8_latency["mean_ms"] > 0
            else 0.0
        )
        speedup_median = (
            fp32_latency["median_ms"] / int8_latency["median_ms"]
            if int8_latency["median_ms"] > 0
            else 0.0
        )
        variant.latency = {
            "warmup": warmup,
            "runs": latency_runs,
            "fp32_ms": fp32_latency,
            "int8_ms": int8_latency,
            "speedup_mean": speedup_mean,
            "speedup_median": speedup_median,
        }

        if variant.rel_err > accuracy_tol:
            if result.is_lut:
                variant.verdict = "FAIL"
                variant.reason = (
                    f"LUT model relative error {variant.rel_err:.4%} exceeds "
                    f"--accuracy-tol {accuracy_tol:.4%}"
                )
            else:
                # Continuous regression heads are not guaranteed to hold 1%
                # under weight-only INT8, so their breach is a warning, not a
                # failure (see the exit-code contract in the module docstring).
                variant.verdict = "WARN"
                variant.reason = (
                    f"continuous-regression output error {variant.rel_err:.4%} "
                    f"exceeds --accuracy-tol {accuracy_tol:.4%} (not guaranteed "
                    f"under weight-only INT8)"
                )
        else:
            variant.verdict = "PASS"
            variant.reason = ""

    return result


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def _print_table(results: Sequence[ModelResult]) -> None:
    header = (
        "model", "mode", "size (B)", "ratio", "rel_err", "max_abs",
        "mean_abs", "fp32_ms", "int8_ms", "speedup", "verdict",
    )
    rows: List[Tuple[str, ...]] = []
    for res in results:
        if res.status == "skipped":
            rows.append(
                (res.name, "-", "-", "-", "-", "-", "-", "-", "-", "-", "SKIPPED")
            )
            continue
        if res.status == "error":
            rows.append(
                (res.name, "-", "-", "-", "-", "-", "-", "-", "-", "-", "ERROR")
            )
            continue
        for var in res.variants:
            if var.verdict == "FAIL" and not var.structural_ok:
                rows.append(
                    (
                        res.name, var.mode, "-", "-", "-", "-", "-", "-", "-",
                        "-", "FAIL",
                    )
                )
                continue
            lat = var.latency
            rows.append(
                (
                    res.name,
                    var.mode,
                    f"{var.size_bytes_before}->{var.size_bytes_after}",
                    f"{var.compression_ratio:.2f}x",
                    f"{var.rel_err:.3%}",
                    f"{var.max_abs_err:.4g}",
                    f"{var.mean_abs_err:.4g}",
                    f"{lat.get('fp32_ms', {}).get('mean_ms', 0.0):.4f}"
                    if lat else "-",
                    f"{lat.get('int8_ms', {}).get('mean_ms', 0.0):.4f}"
                    if lat else "-",
                    f"{lat.get('speedup_mean', 0.0):.2f}x" if lat else "-",
                    var.verdict,
                )
            )

    widths = [
        max(len(str(header[i])), *(len(row[i]) for row in rows))
        for i in range(len(header))
    ]
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*header))
    for row in rows:
        print(fmt.format(*row))


def _write_report(report_path: Path, payload: Dict[str, Any]) -> None:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="quantize_onnx",
        description="Quantize FP32 ONNX models to INT8 (dynamic/static) and verify "
        "accuracy, structural parity, and latency.",
        epilog=(
            "Exit codes: 0 = success (including skipped/missing models and WARN "
            "verdicts); 1 = a LUT model exceeded --accuracy-tol, structural parity "
            "failed, or an unexpected error (crash) occurred."
        ),
    )
    parser.add_argument(
        "--models-dir",
        type=Path,
        default=DEFAULT_MODELS_DIR,
        help=f"directory holding the FP32 models (default: {DEFAULT_MODELS_DIR})",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help=f"directory for quantized outputs and the report (default: {DEFAULT_OUT_DIR})",
    )
    parser.add_argument(
        "--models",
        nargs="+",
        required=True,
        help="glob patterns (relative to --models-dir) of models to quantize, "
        "e.g. nosp_model2_lut.onnx; a pattern with no match is reported as "
        "skipped, not fatal (required: there is no default input model)",
    )
    parser.add_argument(
        "--mode",
        choices=("dynamic", "static", "both"),
        default="dynamic",
        help="quantization mode (default: dynamic)",
    )
    parser.add_argument(
        "--per-channel",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="quantize weights per-channel (default: on); use --no-per-channel "
        "for per-tensor weights",
    )
    parser.add_argument(
        "--accuracy-tol",
        type=float,
        default=0.01,
        help="relative-error budget for LUT models (default: 0.01 = 1%%)",
    )
    parser.add_argument(
        "--latency-runs",
        type=int,
        default=50,
        help="timed inference iterations per model (default: 50)",
    )
    parser.add_argument(
        "--warmup",
        type=int,
        default=10,
        help="untimed warmup iterations per model (default: 10)",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=None,
        help="JSON report path (default: <out-dir>/quantization_report.json)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="suppress progress messages and library warnings (the table still prints)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=0,
        help="random seed for deterministic inputs (default: 0)",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    # Determinism: same seed -> same inputs -> comparable runs.
    np.random.seed(args.seed)
    logging.getLogger().setLevel(logging.ERROR if args.quiet else logging.WARNING)

    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.report if args.report is not None else out_dir / "quantization_report.json"

    modes = ["dynamic"] if args.mode == "dynamic" else (
        ["static"] if args.mode == "static" else ["dynamic", "static"]
    )

    results: List[ModelResult] = []
    for spec, path, skip_reason in _discover_models(args.models_dir, args.models):
        if path is None:
            results.append(
                ModelResult(
                    name=Path(spec).name,
                    spec=spec,
                    status="skipped",
                    reason=skip_reason,
                )
            )
            if not args.quiet:
                print(f"SKIP {spec}: {skip_reason}")
            continue

        if not args.quiet:
            kind = "LUT" if _is_lut(path) else "continuous"
            print(f"quantizing {path.name} ({kind}) mode={args.mode} "
                  f"per_channel={args.per_channel}")
        results.append(
            _process_model(
                path,
                spec,
                out_dir,
                modes,
                args.per_channel,
                args.accuracy_tol,
                args.latency_runs,
                args.warmup,
                args.seed,
            )
        )

    # Exit code: non-zero only for LUT tolerance breach, structural parity
    # failure, or a crash (see the module docstring).
    exit_code = 0
    for res in results:
        if res.status == "error":
            exit_code = 1
            if not args.quiet:
                print(f"ERROR {res.name}: {res.reason}")
        for var in res.variants:
            if var.verdict == "FAIL":
                exit_code = 1
                if not args.quiet:
                    print(f"FAIL {res.name} ({var.mode}): {var.reason}")
            elif var.verdict == "WARN" and not args.quiet:
                print(f"WARN {res.name} ({var.mode}): {var.reason}")

    _print_table(results)
    # Run count makes the latency numbers interpretable: the ms columns above are
    # means; per-model mean/median/p95 (from the sorted sample) and both speedup
    # ratios are in the JSON report.
    print(
        f"latency: warmup={args.warmup} runs={args.latency_runs} per model; "
        f"mean/median/p95 ms and speedup in {report_path}"
    )

    payload = {
        "tool": "quantize_onnx",
        "models_dir": str(args.models_dir),
        "out_dir": str(out_dir),
        "mode": args.mode,
        "per_channel": args.per_channel,
        "accuracy_tol": args.accuracy_tol,
        "seed": args.seed,
        "exit_code": exit_code,
        "models": [asdict(res) for res in results],
    }
    _write_report(report_path, payload)
    if not args.quiet:
        print(f"report written to {report_path}")

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
