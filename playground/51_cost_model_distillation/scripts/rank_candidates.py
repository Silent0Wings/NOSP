"""
Idea 51: the deployed models, as picks and nothing else (rule 9, plan Stage 1 Item 2).

A surrogate's predicted cost is not a measurement, so it stays behind this module. pick() returns a
candidate id, and nosp_pred_eval then builds and traces that candidate. The scorers from
open_surrogate() and open_classifier() exist to be handed to pick() and pick_direct();
tests/test_surrogate_flow.py checks that run_flow.py uses them in no other way, and that no predicted
value reaches a row.

A candidate is a cell of the .nospds cost vector: axis * 51 + step, t = step / 50, family 0's params.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Sequence, Tuple

import numpy as np

__all__ = ("CANDIDATE_COUNT", "POSE_INPUT", "CANDIDATE_INPUT", "OUTPUT", "open_surrogate", "open_classifier",
           "pick", "pick_direct", "candidate_params", "root_row")

CANDIDATE_COUNT = 153
_OFFSETS_PER_AXIS = 51
_AXIS_FAMILY = 0
POSE_INPUT = "pose_enc"
CANDIDATE_INPUT = "candidate_id"
OUTPUT = "score"


def _session(onnx_path: Path):
    """One thread, as nosp_pred_eval's trace runs on one, so the two sides of the speedup compare."""
    import onnxruntime as ort  # imported here so a missing runtime is the caller's Incomplete

    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(onnx_path), options, providers=["CPUExecutionProvider"])


def open_surrogate(onnx_path: Path) -> Callable[[np.ndarray, np.ndarray], np.ndarray]:
    session = _session(onnx_path)

    def score(poses: np.ndarray, candidates: np.ndarray) -> np.ndarray:
        return session.run([OUTPUT], {POSE_INPUT: poses, CANDIDATE_INPUT: candidates})[0]
    return score


def open_classifier(onnx_path: Path) -> Callable[[np.ndarray], np.ndarray]:
    session = _session(onnx_path)

    def score(poses: np.ndarray) -> np.ndarray:
        return session.run([OUTPUT], {POSE_INPUT: poses})[0]
    return score


def pick(pose: np.ndarray, surrogate: Callable[[np.ndarray, np.ndarray], np.ndarray], candidates: Sequence[int]) -> int:
    """The candidate the surrogate ranks cheapest for one encoded pose. A tie goes to the first listed."""
    ids = np.asarray(candidates, np.int64)
    poses = np.repeat(np.asarray(pose, np.float32)[None, :], len(ids), axis=0)
    return int(ids[int(np.argmin(surrogate(poses, ids)))])


def pick_direct(pose: np.ndarray, classifier: Callable[[np.ndarray], np.ndarray]) -> int:
    """The control's choice for one encoded pose: its largest logit."""
    return int(np.argmax(classifier(np.asarray(pose, np.float32)[None, :])[0]))


def candidate_params(candidate: int) -> Tuple[int, float]:
    """(axis, t) of a candidate id."""
    if not 0 <= int(candidate) < CANDIDATE_COUNT:
        raise ValueError(f"candidate {candidate} is outside 0..{CANDIDATE_COUNT - 1}")
    axis, step = divmod(int(candidate), _OFFSETS_PER_AXIS)
    return axis, step / (_OFFSETS_PER_AXIS - 1)


def root_row(view: int, candidate: int) -> List[float]:
    """A nosp_predictions root row: viewId, familyId, axis, t, 0, 0."""
    axis, t = candidate_params(candidate)
    return [int(view), _AXIS_FAMILY, axis, t, 0.0, 0.0]
