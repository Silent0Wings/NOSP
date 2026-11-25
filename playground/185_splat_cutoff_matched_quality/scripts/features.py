"""Pose features for idea 185 (pole-safe, numpy only).

The 33 encoder (tools/training/feature_encoder.py) uses atan2 for the azimuth and arcsin for the elevation.
At the pole (camera direction parallel to the up vector) the azimuth is undefined, so 33's inputs had a
singular point. Here the direction enters only through real spherical harmonics written as polynomials in
x, y, z (no angles), so every column is finite and smooth on the whole sphere.

Columns (FEATURE_DIM = 30):
  0..23   real spherical harmonics of the unit direction (camera position minus target), degrees l = 1..4
          (3 + 5 + 7 + 9). Degree 0 is a constant and is left out. Degree 1 is the direction itself.
  24      log(distance / median train distance)
  25..26  camera right vector, x and z parts. With up = (0, 1, 0) the y part is always 0, so it is dropped.
          The right vector is in effect the azimuth direction, so this input is still singular at the pole.
  27..29  camera up vector

Caveat: the camera right and up vectors are not defined when the view looks along the up vector. In that
case the code falls back to a fixed reference axis, so those 6 columns jump at the pole. Only the
harmonics are smooth through the pole. The tests check finiteness at the pole, not continuity of the
camera frame.
"""
from __future__ import annotations

import math
from typing import Tuple

import numpy as np
from numpy.polynomial import legendre as npl

MAX_DEGREE = 4
SH_COLUMNS = (MAX_DEGREE + 1) ** 2 - 1          # 24: degrees 1..4 (degree 0 dropped)
FEATURE_DIM = SH_COLUMNS + 1 + 2 + 3            # 30
_EPS = 1e-6


def unit_direction(pos: np.ndarray, tgt: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Unit vector from the target to the camera, and the distance. Refuses a view on its target."""
    d = np.asarray(pos, np.float64) - np.asarray(tgt, np.float64)
    dist = np.linalg.norm(d, axis=1)
    if np.any(dist <= 1e-12):
        raise ValueError("a view sits on its target; the direction is undefined")
    return d / dist[:, None], dist


def _norm(l: int, m: int) -> float:
    n = (2 * l + 1) / (4.0 * math.pi) * math.factorial(l - m) / math.factorial(l + m)
    return math.sqrt(n) * (math.sqrt(2.0) if m > 0 else 1.0)


def spherical_harmonics(u: np.ndarray) -> np.ndarray:
    """(N, 24) real spherical harmonics, degrees 1..4, of unit vectors u (N, 3).

    Y_lm = N_lm * Re or Im of (x + i y)^m times d^m P_l / dz^m (evaluated at z). For a unit vector this equals
    rho^m P_l^m(z) cos or sin(m phi) up to a sign, because (1 - z^2)^(m/2) = rho^m. So no angle is computed."""
    u = np.asarray(u, np.float64)
    x, y, z = u[:, 0], u[:, 1], u[:, 2]
    re = [np.ones_like(x)]
    im = [np.zeros_like(x)]
    for _ in range(MAX_DEGREE):
        a, b = re[-1], im[-1]
        re.append(a * x - b * y)
        im.append(a * y + b * x)
    cols = []
    for l in range(1, MAX_DEGREE + 1):
        for m in range(-l, l + 1):
            am = abs(m)
            q = _norm(l, am) * npl.Legendre.basis(l).deriv(am)(z)
            if m == 0:
                cols.append(q)
            elif m > 0:
                cols.append(q * re[am])
            else:
                cols.append(q * im[am])
    out = np.stack(cols, axis=1)
    if out.shape[1] != SH_COLUMNS:
        raise AssertionError("spherical harmonic count changed")
    return out


def camera_frame(fwd: np.ndarray, up: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Right and up vectors of a camera looking along fwd, with the row's up vector as the reference.
    Degenerate rows (fwd parallel to up) use a fixed fallback axis, see the module docstring."""
    up_n = up / np.linalg.norm(up, axis=1, keepdims=True)
    right = np.cross(fwd, up_n)
    n = np.linalg.norm(right, axis=1)
    bad = n < _EPS
    if np.any(bad):
        right[bad] = np.cross(fwd[bad], np.array([0.0, 0.0, 1.0]))
        n = np.linalg.norm(right, axis=1)
        still = n < _EPS
        if np.any(still):
            right[still] = np.cross(fwd[still], np.array([1.0, 0.0, 0.0]))
            n = np.linalg.norm(right, axis=1)
    if np.any(n < _EPS):
        raise ValueError("camera frame is undefined for a view")
    right = right / n[:, None]
    up_cam = np.cross(right, fwd)
    return right, up_cam


def pose_features(pos: np.ndarray, tgt: np.ndarray, up: np.ndarray, median_distance: float) -> np.ndarray:
    """(N, FEATURE_DIM) float32 network input. median_distance comes from the TRAIN views only."""
    if not median_distance > 0.0:
        raise ValueError("median_distance must be positive")
    up = np.asarray(up, np.float64)
    if np.any(np.linalg.norm(up, axis=1) < 1e-9):
        raise ValueError("a view has a zero up vector")
    u, dist = unit_direction(pos, tgt)
    right, up_cam = camera_frame(-u, up)
    sh = spherical_harmonics(u)
    log_d = np.log(dist / float(median_distance))[:, None]
    # right[:, 1] is constant (0) for every dataset row, so only its x and z parts are kept.
    feats = np.concatenate([sh, log_d, right[:, [0, 2]], up_cam], axis=1).astype(np.float32)
    if feats.shape[1] != FEATURE_DIM:
        raise AssertionError("feature width changed")
    return feats
