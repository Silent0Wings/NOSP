#!/usr/bin/env python3
"""
Invariant Geometry Descriptor Extractor (scripts/geometry_descriptors.py)

Extracts an 8-dimensional normalized geometry feature vector g in R^8 for 3D meshes:
  1. Extent aspect ratio: Delta y / Delta x
  2. Extent aspect ratio: Delta z / Delta x
  3. Compactness: AABB Volume / Bounding Sphere Volume
  4. Normalized PCA eigenvalue lambda_1 (major axis variance fraction)
  5. Normalized PCA eigenvalue lambda_2 (secondary axis variance fraction)
  6. Normalized PCA eigenvalue lambda_3 (minor axis variance fraction)
  7. Log triangle count: log10(|F| + 1) / 5.0
  8. Density factor: log10(|F| / Area_AABB + 1) / 4.0

Supports Wavefront OBJ and .obj.txt files.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import numpy as np


DESCRIPTOR_DIM = 8
FEATURE_NAMES = (
    "aspect_ratio_y",
    "aspect_ratio_z",
    "compactness",
    "pca_lambda_1",
    "pca_lambda_2",
    "pca_lambda_3",
    "log_triangles",
    "density_factor",
)


def load_obj_mesh(filepath: Union[str, Path]) -> Tuple[np.ndarray, int]:
    """
    Parse vertices and triangle count from an OBJ or .obj.txt file.
    Returns:
        vertices: np.ndarray of shape (N, 3), dtype float32
        triangle_count: int total number of triangular faces
    """
    path = Path(filepath)
    if not path.is_file():
        raise FileNotFoundError(f"Mesh file not found: {path}")

    vertices: List[List[float]] = []
    triangle_count = 0

    with path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("v "):
                parts = line.split()
                if len(parts) >= 4:
                    vertices.append([float(parts[1]), float(parts[2]), float(parts[3])])
            elif line.startswith("f "):
                parts = line.split()
                num_verts = len(parts) - 1
                if num_verts == 3:
                    triangle_count += 1
                elif num_verts == 4:
                    triangle_count += 2
                elif num_verts > 4:
                    triangle_count += (num_verts - 2)

    if not vertices:
        raise ValueError(f"Mesh at {path} contains no vertices.")

    return np.asarray(vertices, dtype=np.float32), triangle_count


def extract_geometry_descriptors(vertices: np.ndarray, triangle_count: int) -> np.ndarray:
    """
    Compute the 8-dimensional normalized geometry descriptor vector.
    Returns np.ndarray of shape (8,), dtype float32.
    """
    n_verts = len(vertices)
    if n_verts == 0:
        return np.zeros(DESCRIPTOR_DIM, dtype=np.float32)

    # 1. Extents
    lo = np.min(vertices, axis=0)
    hi = np.max(vertices, axis=0)
    delta = np.maximum(hi - lo, 1e-6)

    dx, dy, dz = float(delta[0]), float(delta[1]), float(delta[2])
    aspect_y = dy / dx
    aspect_z = dz / dx

    # 2. Compactness: AABB Volume / Bounding Sphere Volume
    aabb_vol = dx * dy * dz
    radius = 0.5 * math.sqrt(dx * dx + dy * dy + dz * dz)
    sphere_vol = (4.0 / 3.0) * math.pi * (radius ** 3)
    compactness = float(np.clip(aabb_vol / max(sphere_vol, 1e-9), 0.0, 1.0))

    # 3. Normalized PCA eigenvalues of vertex distribution
    center = np.mean(vertices, axis=0)
    centered = vertices - center
    cov = (centered.T @ centered) / float(max(n_verts, 1))

    # np.linalg.eigvalsh returns eigenvalues in ascending order for symmetric matrix
    eigvals = np.linalg.eigvalsh(cov)
    eigvals = np.maximum(eigvals[::-1], 0.0)  # descending order, non-negative
    eig_sum = float(np.sum(eigvals)) + 1e-9
    norm_eigvals = eigvals / eig_sum

    lambda1 = float(norm_eigvals[0])
    lambda2 = float(norm_eigvals[1])
    lambda3 = float(norm_eigvals[2])

    # 4. Log triangle count & density factor
    tri_count = max(int(triangle_count), 1)
    log_triangles = float(math.log10(tri_count + 1.0) / 5.0)

    # AABB surface area
    area_aabb = 2.0 * (dx * dy + dy * dz + dz * dx)
    density = float(tri_count) / max(area_aabb, 1e-6)
    density_factor = float(math.log10(density + 1.0) / 4.0)

    features = np.array([
        aspect_y,
        aspect_z,
        compactness,
        lambda1,
        lambda2,
        lambda3,
        log_triangles,
        density_factor,
    ], dtype=np.float32)

    return features


def extract_mesh_descriptors(filepath: Union[str, Path]) -> np.ndarray:
    """Convenience helper: parse mesh from file and extract descriptors."""
    verts, tri_count = load_obj_mesh(filepath)
    return extract_geometry_descriptors(verts, tri_count)


def descriptors_to_dict(features: np.ndarray) -> Dict[str, float]:
    """Convert 8D numpy features to a readable dict."""
    return {name: float(val) for name, val in zip(FEATURE_NAMES, features)}


def main() -> int:
    ap = argparse.ArgumentParser(description="Extract 8D geometry descriptors from 3D OBJ meshes.")
    ap.add_argument("--mesh", type=Path, help="path to .obj or .obj.txt mesh file")
    ap.add_argument("--all-canonical", action="store_true", help="extract descriptors for all 5 canonical meshes")
    ap.add_argument("--json", action="store_true", help="output results as JSON")
    args = ap.parse_args()

    repo_root = Path(__file__).resolve().parents[1]

    if args.all_canonical or not args.mesh:
        canonical_meshes = {
            "bunny": repo_root / "external" / "3d" / "bunny.obj.txt",
            "elongated_diagonal": repo_root / "assets" / "models" / "elongated_diagonal.obj.txt",
            "high_depth_complexity": repo_root / "assets" / "models" / "high_depth_complexity.obj.txt",
            "curved_torus": repo_root / "assets" / "models" / "curved_torus.obj.txt",
            "ellipsoid_cluster": repo_root / "assets" / "models" / "ellipsoid_cluster.obj.txt",
        }

        results = {}
        for name, path in canonical_meshes.items():
            if not path.is_file():
                print(f"Warning: {path} not found.", file=sys.stderr)
                continue
            feats = extract_mesh_descriptors(path)
            results[name] = descriptors_to_dict(feats)

        if args.json:
            print(json.dumps(results, indent=2))
        else:
            print(f"{'Mesh':<24} | " + " | ".join(f"{n[:8]:>8}" for n in FEATURE_NAMES))
            print("-" * 105)
            for name, d in results.items():
                vals = " | ".join(f"{d[n]:8.4f}" for n in FEATURE_NAMES)
                print(f"{name:<24} | {vals}")
        return 0

    feats = extract_mesh_descriptors(args.mesh)
    d = descriptors_to_dict(feats)
    if args.json:
        print(json.dumps(d, indent=2))
    else:
        print(f"Descriptors for {args.mesh}:")
        for k, v in d.items():
            print(f"  {k:20s}: {v:8.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
