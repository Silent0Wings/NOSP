"""
Camera Pose Feature Encoder (tools/training/feature_encoder.py)

Normalizes raw camera pose vectors into spherical coordinates (theta, phi, r),
normalized direction vectors, and trigonometric sine/cosine / Fourier encodings
for PyTorch Model 1 & Model 2 ingestion and C++ runtime ONNX parity.

Canonical Feature Dimensions:
- BASE_DIM = 12
- FOURIER_BANDS = 4 (adds 16 harmonic features)
- TOTAL_FOURIER_DIM = 28
"""

from __future__ import annotations

import math
from typing import Optional, Tuple, Union

import numpy as np

BASE_FEATURE_DIM = 12
FOURIER_BANDS = 4
FOURIER_FEATURE_DIM = 28  # 12 base + 4 * 4 harmonics

try:
    import torch
    import torch.nn as nn
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False


def encode_pose_numpy(
    pos_x: Union[float, np.ndarray],
    pos_y: Union[float, np.ndarray],
    pos_z: Union[float, np.ndarray],
    target_x: float = 0.0,
    target_y: float = 0.0,
    target_z: float = 0.0,
    bounding_radius: float = 1.0,
    fov_degrees: Union[float, np.ndarray] = 45.0,
    include_fourier: bool = True,
    fourier_bands: int = FOURIER_BANDS,
) -> np.ndarray:
    """
    Encode camera pose using NumPy.
    Supports scalars or 1D arrays of poses.
    Returns:
        np.ndarray with shape (12,) or (N, 12) if include_fourier is False,
        or (28,) or (N, 28) if include_fourier is True (with fourier_bands=4).
    """
    px = np.asarray(pos_x, dtype=np.float64)
    py = np.asarray(pos_y, dtype=np.float64)
    pz = np.asarray(pos_z, dtype=np.float64)
    fov = np.asarray(fov_degrees, dtype=np.float64)

    is_scalar = (px.ndim == 0)
    if is_scalar:
        px = px.reshape(1)
        py = py.reshape(1)
        pz = pz.reshape(1)
        fov = fov.reshape(1)
    elif fov.shape != px.shape:
        fov = np.broadcast_to(fov, px.shape)

    r_bound = max(float(bounding_radius), 1e-6)

    # 1. Relative position & radius
    dx = px - target_x
    dy = py - target_y
    dz = pz - target_z
    r = np.sqrt(dx * dx + dy * dy + dz * dz)
    safe_r = np.where(r > 1e-7, r, 1.0)

    # 2. Normalized unit direction vector u
    ux = np.where(r > 1e-7, dx / safe_r, 0.0)
    uy = np.where(r > 1e-7, dy / safe_r, 0.0)
    uz = np.where(r > 1e-7, dz / safe_r, 1.0)

    # 3. Position normalized by bounding sphere radius
    p_hat_x = dx / r_bound
    p_hat_y = dy / r_bound
    p_hat_z = dz / r_bound
    r_norm = r / r_bound

    # 4. Spherical angles: azimuth theta, elevation phi
    theta = np.arctan2(uz, ux)  # [-pi, pi]
    phi = np.arcsin(np.clip(uy, -1.0, 1.0))  # [-pi/2, pi/2]

    # 5. Trigonometric encodings
    sin_theta = np.sin(theta)
    cos_theta = np.cos(theta)
    sin_phi = np.sin(phi)
    cos_phi = np.cos(phi)

    # 6. FOV in radians
    fov_rad = fov * (math.pi / 180.0)

    base_features = [
        p_hat_x, p_hat_y, p_hat_z,
        ux, uy, uz,
        r_norm,
        sin_theta, cos_theta,
        sin_phi, cos_phi,
        fov_rad,
    ]

    feature_list = list(base_features)

    # 7. Fourier positional harmonics
    if include_fourier and fourier_bands > 0:
        alpha_theta = theta / math.pi       # [-1, 1]
        alpha_phi = (2.0 * phi) / math.pi   # [-1, 1]

        for k in range(fourier_bands):
            freq = float(1 << k)  # 2^k
            feature_list.append(np.sin(freq * math.pi * alpha_theta))
            feature_list.append(np.cos(freq * math.pi * alpha_theta))
            feature_list.append(np.sin(freq * math.pi * alpha_phi))
            feature_list.append(np.cos(freq * math.pi * alpha_phi))

    result = np.column_stack(feature_list).astype(np.float32)
    return result[0] if is_scalar else result


if TORCH_AVAILABLE:
    class CameraPoseFeatureEncoder(nn.Module):
        """
        Differentiable PyTorch module converting camera pose tensors into canonical feature representations.
        Input tensor shape: (B, 4) [pos_x, pos_y, pos_z, fov] or (B, 3) [pos_x, pos_y, pos_z]
        Output tensor shape: (B, 12) or (B, 28)
        """
        def __init__(
            self,
            target: Tuple[float, float, float] = (0.0, 0.0, 0.0),
            bounding_radius: float = 1.0,
            include_fourier: bool = True,
            fourier_bands: int = FOURIER_BANDS,
        ):
            super().__init__()
            self.target = target
            self.bounding_radius = max(float(bounding_radius), 1e-6)
            self.include_fourier = include_fourier
            self.fourier_bands = fourier_bands

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            px = x[:, 0]
            py = x[:, 1]
            pz = x[:, 2]
            fov = x[:, 3] if x.shape[1] > 3 else torch.full_like(px, 45.0)

            dx = px - self.target[0]
            dy = py - self.target[1]
            dz = pz - self.target[2]
            r = torch.sqrt(dx * dx + dy * dy + dz * dz + 1e-12)

            ux = dx / r
            uy = dy / r
            uz = dz / r

            p_hat_x = dx / self.bounding_radius
            p_hat_y = dy / self.bounding_radius
            p_hat_z = dz / self.bounding_radius
            r_norm = r / self.bounding_radius

            theta = torch.atan2(uz, ux)
            phi = torch.asin(torch.clamp(uy, -1.0, 1.0))

            sin_theta = torch.sin(theta)
            cos_theta = torch.cos(theta)
            sin_phi = torch.sin(phi)
            cos_phi = torch.cos(phi)
            fov_rad = fov * (math.pi / 180.0)

            features = [
                p_hat_x, p_hat_y, p_hat_z,
                ux, uy, uz,
                r_norm,
                sin_theta, cos_theta,
                sin_phi, cos_phi,
                fov_rad,
            ]

            if self.include_fourier and self.fourier_bands > 0:
                alpha_theta = theta / math.pi
                alpha_phi = (2.0 * phi) / math.pi
                for k in range(self.fourier_bands):
                    freq = float(1 << k)
                    features.append(torch.sin(freq * math.pi * alpha_theta))
                    features.append(torch.cos(freq * math.pi * alpha_theta))
                    features.append(torch.sin(freq * math.pi * alpha_phi))
                    features.append(torch.cos(freq * math.pi * alpha_phi))

            return torch.stack(features, dim=-1)
