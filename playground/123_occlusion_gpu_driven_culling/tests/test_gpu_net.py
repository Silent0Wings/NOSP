"""Idea 123: the CUDA batch (scripts/gpu_net.py) answers what idea 100's ONNX path answers, on a sample of a tiny synthetic
network. ONNX Runtime is used in this test only; the flow never builds an ONNX Runtime session. The GPU check needs CUDA
(gpu_train.resolve_device raises without it); the refusal of a CPU device needs nothing.
Run: python -m pytest playground/123_occlusion_gpu_driven_culling/tests/test_gpu_net.py -q
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from collections import namedtuple
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import gpu_core as Q  # noqa: E402
import gpu_net as GN  # noqa: E402

Tiny = namedtuple("Tiny", ["left", "right", "group"])
TINY = Tiny(left=np.array([1, 3, -1, -1, -1]), right=np.array([2, 4, -1, -1, -1]), group=np.array([-1, -1, 2, 0, 1]))
NODES = 5


def _tiny_model(path: Path, rng: np.random.Generator, dims=(5, 16, 8, NODES), extra_relu: bool = False) -> None:
    """A Gemm (transB 1), Relu, ..., Gemm, Sigmoid graph in idea 100's export layout, written with onnx.helper. With
    extra_relu, one more Relu sits before the sigmoid (a graph the flow must refuse)."""
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    inits, nodes, prev = [], [], "camera"
    for i in range(len(dims) - 1):
        w = rng.normal(0.0, 1.0, size=(dims[i + 1], dims[i])).astype(np.float32)  # (out, in), transB = 1
        b = rng.normal(0.0, 0.5, size=(dims[i + 1],)).astype(np.float32)
        inits += [numpy_helper.from_array(w, f"W{i}"), numpy_helper.from_array(b, f"b{i}")]
        nodes.append(helper.make_node("Gemm", [prev, f"W{i}", f"b{i}"], [f"y{i}"], transB=1))
        prev = f"y{i}"
        if i < len(dims) - 2:
            nodes.append(helper.make_node("Relu", [prev], [f"r{i}"]))
            prev = f"r{i}"
    if extra_relu:
        nodes.append(helper.make_node("Relu", [prev], ["extra"]))
        prev = "extra"
    nodes.append(helper.make_node("Sigmoid", [prev], ["keep_prob"]))
    graph = helper.make_graph(
        nodes, "tiny_mlp",
        [helper.make_tensor_value_info("camera", TensorProto.FLOAT, ["batch", dims[0]])],
        [helper.make_tensor_value_info("keep_prob", TensorProto.FLOAT, ["batch", dims[-1]])],
        initializer=inits)
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    model.ir_version = 10  # the ONNX Runtime build of the venv loads IR 10 at most
    onnx.save(model, str(path))


class TestCudaBatch(unittest.TestCase):
    def test_batch_matches_onnxruntime_on_a_sample(self):
        import onnxruntime as ort  # the reference path, this test only

        rng = np.random.default_rng(20261118)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tiny_net.onnx"
            _tiny_model(path, rng)
            x = rng.uniform(-1.0, 1.0, size=(64, 5)).astype(np.float32)
            ref = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"]).run(["keep_prob"], {"camera": x})[0]
            got = GN.predict_keep_gpu(Q.onnx_layers(path), x, GN.device_info())
        self.assertEqual(got.shape, ref.shape)
        self.assertEqual(got.dtype, np.float32)
        self.assertLess(Q.max_abs_diff(got, ref), 1e-5)
        # The walk's decisions agree too (tau at the median, so both sides of the threshold occur).
        tau = float(np.median(ref))
        removable = [True, True, True]
        self.assertEqual(Q.mask_mismatches(Q.cell_mask_reference(got, TINY, tau, removable),
                                           Q.cell_mask_reference(ref, TINY, tau, removable)), 0)

    def test_weights_blob_is_the_layers_blob(self):
        rng = np.random.default_rng(7)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tiny_net.onnx"
            _tiny_model(path, rng)
            self.assertEqual(Q.export_weights(path), Q.pack_layers(Q.onnx_layers(path)))

    def test_a_graph_other_than_the_mlp_is_refused(self):
        rng = np.random.default_rng(8)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad_net.onnx"
            _tiny_model(path, rng, extra_relu=True)
            with self.assertRaises(ValueError):
                Q.onnx_layers(path)

    def test_cpu_device_is_refused(self):
        rng = np.random.default_rng(9)
        layers = [(rng.normal(size=(NODES, 5)).astype(np.float32), np.zeros(NODES, np.float32))]
        cpu = {"device": "cpu", "device_reason": "test", "device_name": "cpu", "torch_build": "test"}
        with self.assertRaises(RuntimeError):
            GN.predict_keep_gpu(layers, np.zeros((2, 5), np.float32), cpu)

    def test_features_shape_is_checked(self):
        layers = [(np.zeros((NODES, 5), np.float32), np.zeros(NODES, np.float32))]
        cuda = {"device": "cuda", "device_reason": "test", "device_name": "test", "torch_build": "test"}
        with self.assertRaises(ValueError):
            GN.predict_keep_gpu(layers, np.zeros((2, 4), np.float32), cuda)


if __name__ == "__main__":
    unittest.main()
