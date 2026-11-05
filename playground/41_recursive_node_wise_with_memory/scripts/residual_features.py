"""
Idea 41: the explicit memory a node reads, all of it about its parent's applied split.

    parent prediction    the parent's axis (one-hot) and t, and whether a parent exists
    geometric residual   count imbalance and SAH proxy of the split the parent applied, from the
                         walked records' triangle counts and box extents; no ray is traced
    measured residual    applied cost / labeler's cost - 1 on the parent's own rays: rays traced
                         per node, so never available at inference, only the upper bound

One function, memory_lanes, serves training and inference, so a tree's lanes cannot differ
between them. A root has no parent, and all its lanes are zero.
"""
from __future__ import annotations

from typing import Mapping, Tuple

import numpy as np

import memory_tool as T

AXIS_LANES = 3
PARENT_PREDICTION_LANES = AXIS_LANES + 2  # axis one-hot, t, has a parent
GEOMETRIC_LANES = 2                       # count imbalance, SAH proxy
MEASURED_LANES = 1


def _box_area(features: np.ndarray) -> float:
    """Surface area of a node's box from lanes 3-5 (extents / R), so in units of R squared."""
    x, y, z = (float(v) for v in features[3:6])
    return 2.0 * (x * y + y * z + z * x)


def geometric_residual(parent_node, left_tris, right_tris) -> np.ndarray:
    """[count imbalance, SAH proxy] of the split that made these two children. The arguments are
    node records of x41_memory_tree, whose triangle counts and boxes the walk already computes
    for the model's own lanes. Imbalance is (left - right) / (left + right), left the h >= 0
    side. The proxy is (A_l n_l + A_r n_r) / (A_p n_p): what the split left to trace, relative to
    not splitting."""
    n_left, n_right = float(left_tris["triCount"]), float(right_tris["triCount"])
    n_parent = float(parent_node["triCount"])
    if n_left + n_right <= 0.0 or n_parent <= 0.0:
        raise T.TreeMismatch(f"view {int(parent_node['view'])} node {int(parent_node['slot'])}: a split of no triangles")
    area = _box_area(parent_node["features"])
    proxy = 0.0
    if area > 0.0:
        proxy = (_box_area(left_tris["features"]) * n_left + _box_area(right_tris["features"]) * n_right) / (area * n_parent)
    return np.array([(n_left - n_right) / (n_left + n_right), proxy], np.float32)


def measured_residual(record) -> float:
    """Applied cost / labeler's cost - 1 for a node whose split was measured. A node no ray
    reaches costs nothing either way, so it has no residual."""
    applied, reference = float(record["appliedCost"]), float(record["referenceCost"])
    if applied < 0.0 or reference < 0.0:
        raise T.TreeMismatch(f"view {int(record['view'])} node {int(record['slot'])}: its split was not measured")
    return (applied - reference) / reference if reference > 0.0 else 0.0


def lane_count(arm: T.Arm) -> int:
    return (PARENT_PREDICTION_LANES if arm.has("parent_prediction") else 0) + (GEOMETRIC_LANES if arm.has("geometric_residual") else 0) \
        + (MEASURED_LANES if arm.has("measured_residual") else 0)


def memory_lanes(records: np.ndarray, applied: Mapping[int, T.TreeNode], measured: Mapping[int, float],
                 arm: T.Arm) -> Tuple[np.ndarray, np.ndarray]:
    """(parent_prediction [N, 0 or 5], residual [N, 0 to 3]) for one view's walked records.
    `applied` holds each split the tree applied by slot; `measured` the measured residual by slot,
    read only by an arm that has that input. Imbalance is signed toward the child reading it."""
    n = len(records)
    has_prediction = arm.has("parent_prediction")
    has_geometry = arm.has("geometric_residual")
    has_measure = arm.has("measured_residual")
    prediction = np.zeros((n, PARENT_PREDICTION_LANES if has_prediction else 0), np.float32)
    residual = np.zeros((n, (GEOMETRIC_LANES if has_geometry else 0) + (MEASURED_LANES if has_measure else 0)), np.float32)
    children = {}
    for i, rec in enumerate(records):
        if int(rec["parentRow"]) >= 0:
            children.setdefault(int(rec["parentRow"]), {})[int(rec["slot"])] = i
    for parent_row, kids in children.items():
        parent = records[parent_row]
        slot = int(parent["slot"])
        left, right = 2 * slot + 1, 2 * slot + 2
        if set(kids) != {left, right}:
            raise T.TreeMismatch(f"view {int(parent['view'])} node {slot}: children {sorted(kids)}")
        if slot not in applied:
            raise T.TreeMismatch(f"view {int(parent['view'])} node {slot} has children but no applied split")
        node = applied[slot]
        for child_slot, row in kids.items():
            if has_prediction:
                prediction[row, node.axis] = 1.0
                prediction[row, AXIS_LANES] = node.t
                prediction[row, AXIS_LANES + 1] = 1.0
            at = 0
            if has_geometry:
                geometric = geometric_residual(parent, records[kids[left]], records[kids[right]])
                residual[row, 0] = geometric[0] if child_slot == left else -geometric[0]
                residual[row, 1] = geometric[1]
                at = GEOMETRIC_LANES
            if has_measure:
                residual[row, at] = measured[slot]
    return prediction, residual
