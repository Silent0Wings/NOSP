"""Fast pose features for ONE pose, for idea 193's breakdown. Same 30 columns, formulas and conventions as idea 185's
features.py (pose_features); only the cost differs.

Why 185's version is slow for one row: for each of the 24 harmonics it builds a numpy Legendre object, differentiates
it and evaluates it on arrays, and recomputes the factorial constants on every call.

What is different here:
  * everything that does not depend on the pose is computed once at import: the normalisation constants and, for
    each harmonic (l, |m|), the power-basis coefficients of d^|m| P_l / dz^|m| (taken from numpy.polynomial.legendre
    once, stored as plain Python float tuples, normalisation folded in);
  * the per-pose part uses only the math module and Python floats: Horner evaluation, no numpy arrays.

Columns (FEATURE_DIM = 30), as in 185's features.py:
  0..23   real spherical harmonics of the unit direction (camera position minus target), degrees 1..4, in the order
          l = 1..4, m = -l..l
  24      log(distance / median train distance)
  25, 26  camera right vector, x and z parts (the y part is always 0 and is dropped)
  27..29  camera up vector
"""
from __future__ import annotations

import math
from typing import List, Sequence, Tuple

from numpy.polynomial import legendre as npl

MAX_DEGREE = 4
SH_COLUMNS = (MAX_DEGREE + 1) ** 2 - 1          # 24
FEATURE_DIM = SH_COLUMNS + 1 + 2 + 3            # 30
_EPS = 1e-6


def _norm(l: int, m: int) -> float:
    """Same normalisation as 185's features.py."""
    n = (2 * l + 1) / (4.0 * math.pi) * math.factorial(l - m) / math.factorial(l + m)
    return math.sqrt(n) * (math.sqrt(2.0) if m > 0 else 1.0)


def _power_coefs(l: int, m: int) -> Tuple[float, ...]:
    """Ascending power-basis coefficients in z of _norm(l, m) * d^m P_l / dz^m. Computed once, at import."""
    series = npl.Legendre.basis(l).deriv(m)
    poly = npl.leg2poly(series.coef)
    k = _norm(l, m)
    return tuple(float(k * c) for c in poly)


# (kind, |m|, coefficients) per column. kind 0: m == 0 (plain), 1: m > 0 (times Re part), 2: m < 0 (times Im part).
_SH_TERMS: List[Tuple[int, int, Tuple[float, ...]]] = []
for _l in range(1, MAX_DEGREE + 1):
    for _m in range(-_l, _l + 1):
        _am = abs(_m)
        _kind = 0 if _m == 0 else (1 if _m > 0 else 2)
        _SH_TERMS.append((_kind, _am, _power_coefs(_l, _am)))
if len(_SH_TERMS) != SH_COLUMNS:
    raise AssertionError("spherical harmonic count changed")


def _cross(a: Sequence[float], b: Sequence[float]) -> Tuple[float, float, float]:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _len(v: Sequence[float]) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def pose_features_one(pos: Sequence[float], tgt: Sequence[float], up: Sequence[float],
                      median_distance: float) -> List[float]:
    """The 30 features of one pose as Python floats. Refuses a view on its target, a zero up vector and a
    non-positive median, as 185's pose_features does."""
    if not median_distance > 0.0:
        raise ValueError("median_distance must be positive")
    dx = float(pos[0]) - float(tgt[0])
    dy = float(pos[1]) - float(tgt[1])
    dz = float(pos[2]) - float(tgt[2])
    dist = math.sqrt(dx * dx + dy * dy + dz * dz)
    if dist <= 1e-12:
        raise ValueError("a view sits on its target; the direction is undefined")
    x, y, z = dx / dist, dy / dist, dz / dist

    upv = (float(up[0]), float(up[1]), float(up[2]))
    un = _len(upv)
    if un < 1e-9:
        raise ValueError("a view has a zero up vector")
    up_n = (upv[0] / un, upv[1] / un, upv[2] / un)

    # Camera frame looking along fwd = -u, with the same fallbacks as 185's camera_frame.
    fwd = (-x, -y, -z)
    right = _cross(fwd, up_n)
    n = _len(right)
    if n < _EPS:
        right = _cross(fwd, (0.0, 0.0, 1.0))
        n = _len(right)
        if n < _EPS:
            right = _cross(fwd, (1.0, 0.0, 0.0))
            n = _len(right)
    if n < _EPS:
        raise ValueError("camera frame is undefined for a view")
    right = (right[0] / n, right[1] / n, right[2] / n)
    up_cam = _cross(right, fwd)

    # Re and Im of (x + i y)^k, k = 0..4 (same recurrence as 185).
    re = [1.0]
    im = [0.0]
    for _ in range(MAX_DEGREE):
        a = re[-1]
        b = im[-1]
        re.append(a * x - b * y)
        im.append(a * y + b * x)

    out: List[float] = []
    for kind, am, coefs in _SH_TERMS:
        v = 0.0
        for c in reversed(coefs):  # Horner in z
            v = v * z + c
        if kind == 0:
            out.append(v)
        elif kind == 1:
            out.append(v * re[am])
        else:
            out.append(v * im[am])
    out.append(math.log(dist / float(median_distance)))
    out.append(right[0])
    out.append(right[2])
    out.extend(up_cam)
    if len(out) != FEATURE_DIM:
        raise AssertionError("feature width changed")
    return out
