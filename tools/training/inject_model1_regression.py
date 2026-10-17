"""Inject a deliberate cost regression into a Model 1 ONNX (online-retraining-trigger,
plan Stage 3 Item 3).

The output graph is the input graph with its `axis_logits` output cyclically
permuted (X <- Y <- Z <- X): every prediction picks a different axis than the
trained model would, while shapes, names and every `nosp.*` metadata key stay
identical, so the runtime still accepts it (ConfigureModel1) and the regression
is visible only through measured traversal cost.

    python tools/training/inject_model1_regression.py IN.onnx OUT.onnx
"""
import argparse
import sys

import numpy as np
import onnx
from onnx import helper, numpy_helper

AXIS_OUTPUT = "axis_logits"
PERMUTATION = (1, 2, 0)  # new logit i = old logit PERMUTATION[i]


def inject(src: str, dst: str) -> None:
    model = onnx.load(src)
    g = model.graph
    names = [o.name for o in g.output]
    if AXIS_OUTPUT not in names:
        raise SystemExit(f"{src}: no '{AXIS_OUTPUT}' output (outputs: {names})")
    raw = AXIS_OUTPUT + "_unpermuted"
    for node in g.node:
        node.output[:] = [raw if o == AXIS_OUTPUT else o for o in node.output]
        node.input[:] = [raw if i == AXIS_OUTPUT else i for i in node.input]
    idx_name = "nosp_injected_axis_permutation"
    g.initializer.append(numpy_helper.from_array(np.asarray(PERMUTATION, dtype=np.int64), idx_name))
    g.node.append(helper.make_node("Gather", [raw, idx_name], [AXIS_OUTPUT], axis=1,
                                   name="nosp_injected_axis_regression"))
    meta = {p.key: p for p in model.metadata_props}
    note = "axis_logits cyclically permuted (1,2,0) by inject_model1_regression.py"
    if "nosp.injected_regression" in meta:
        meta["nosp.injected_regression"].value = note
    else:
        model.metadata_props.append(onnx.StringStringEntryProto(key="nosp.injected_regression", value=note))
    onnx.checker.check_model(model)
    onnx.save(model, dst)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("src")
    ap.add_argument("dst")
    a = ap.parse_args(argv)
    inject(a.src, a.dst)
    print(f"injected axis permutation {PERMUTATION}: {a.src} -> {a.dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
