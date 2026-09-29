"""Plotting and visualization for Plane Validity Radius Heat Maps.

Parses .nospvrm binary maps, anchors.csv, retention_samples.csv, and provenance.json.
Generates:
- heatmap_radius.png: Equirectangular valid radius map with noise_limited hatching
- heatmap_look.png: Equirectangular look tolerance map with noise_limited hatching
- retention_vs_distance.png: Rho retention curves vs displacement with noise floor band
- polar_<anchor>.png: Polar direction breakdown for extreme anchors
"""

import argparse
import csv
import json
from pathlib import Path
import struct
import sys
import zlib

import matplotlib
matplotlib.use("Agg")  # Headless backend
import matplotlib.pyplot as plt
import numpy as np


VRPM_MAGIC = b"NOSPVRM\x00"
SUPPORTED_VERSIONS = (1, 2)


def read_nospvrm(filepath: Path) -> dict:
    """Parse .nospvrm binary file and validate CRC32 checksum."""
    data = filepath.read_bytes()
    if len(data) < 48:
        raise ValueError(f"File too small for .nospvrm: {len(data)} bytes")

    # Verify CRC32 over all bytes except trailing 4
    payload = data[:-4]
    expected_crc = struct.unpack("<I", data[-4:])[0]
    actual_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if actual_crc != expected_crc:
        raise ValueError(f"CRC32 mismatch: expected 0x{expected_crc:08X}, got 0x{actual_crc:08X}")

    magic = payload[:8]
    if magic != VRPM_MAGIC:
        raise ValueError(f"Invalid magic: {magic} (expected {VRPM_MAGIC})")

    version = struct.unpack("<I", payload[8:12])[0]
    if version not in SUPPORTED_VERSIONS:
        raise ValueError(f"Unsupported version: {version}")

    mesh_hash, prov_hash = struct.unpack("<QQ", payload[12:28])
    cx, cy, cz, scene_radius = struct.unpack("<ffff", payload[28:44])

    offset = 44
    if version >= 2:
        sampled_delta_r = struct.unpack("<f", payload[44:48])[0]
        offset = 48
    else:
        sampled_delta_r = 0.4

    count = struct.unpack("<I", payload[offset : offset + 4])[0]
    offset += 4

    entry_size = 28  # 6 floats (24 bytes) + 1 byte flags + 3 pad bytes
    if len(payload) != offset + count * entry_size:
        raise ValueError(f"Payload size mismatch: {len(payload)} != {offset + count * entry_size}")

    entries = []
    for i in range(count):
        dx, dy, dz, orbit_rad, valid_rad, look_tol = struct.unpack(
            "<ffffff", payload[offset : offset + 24]
        )
        flags = payload[offset + 24]
        entries.append({
            "index": i,
            "dir": (dx, dy, dz),
            "orbit_radius": orbit_rad,
            "valid_radius": valid_rad,
            "look_tolerance_deg": look_tol,
            "flags": flags,
        })
        offset += entry_size

    return {
        "magic": magic.decode("latin1", errors="replace"),
        "version": version,
        "mesh_hash": f"{mesh_hash:016x}",
        "provenance_hash": f"{prov_hash:016x}",
        "center": (cx, cy, cz),
        "scene_radius": scene_radius,
        "sampled_delta_r": sampled_delta_r,
        "count": count,
        "entries": entries,
    }


def read_anchors(filepath: Path) -> list:
    """Parse anchors.csv."""
    anchors = []
    with open(filepath, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            anchors.append({
                "anchor_id": int(row["anchor_id"]),
                "az_deg": float(row["az_deg"]),
                "el_deg": float(row["el_deg"]),
                "orbit_radius_R": float(row["orbit_radius_R"]),
                "valid_radius_R": float(row["valid_radius_R"]),
                "look_tolerance_deg": float(row["look_tolerance_deg"]),
                "noise_floor_rho": float(row["noise_floor_rho"]),
                "noise_limited": int(row["noise_limited"]),
                "flat_count": int(row["flat_count"]),
                "out_of_view_count": int(row["out_of_view_count"]),
            })
    return anchors


def read_retention_samples(filepath: Path) -> list:
    """Parse retention_samples.csv."""
    samples = []
    with open(filepath, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            samples.append({
                "anchor_id": int(row["anchor_id"]),
                "neighbor_index": int(row.get("neighbor_index", row.get("index", 0))),
                "kind": row["kind"],
                "shell": float(row.get("shell", row.get("param", 0.0))),
                "c_held": float(row["c_held"]),
                "c_opt": float(row["c_opt"]),
                "c_sah": float(row["c_sah"]),
                "rho": float(row["rho"]),
                "flat": int(row.get("flat", 0)),
                "pass": int(row.get("pass", row.get("retained", 0))),
            })
    return samples


def read_provenance(filepath: Path) -> dict:
    """Parse provenance.json."""
    with open(filepath, mode="r", encoding="utf-8") as f:
        return json.load(f)


def plot_heatmap(anchors: list, field: str, title: str, cbar_label: str, out_path: Path):
    """Plot equirectangular map of given field across az/el."""
    az = [float(a["az_deg"]) % 360.0 for a in anchors]
    el = [float(a["el_deg"]) for a in anchors]
    val = [float(a[field]) for a in anchors]
    noise_limited = [a["noise_limited"] for a in anchors]

    fig, ax = plt.subplots(figsize=(10, 5), dpi=150)
    ax.set_facecolor("#1e1e24")
    fig.patch.set_facecolor("#121216")

    sc = ax.scatter(
        az, el, c=val, cmap="viridis", s=120, edgecolors="#ffffff", linewidths=0.5, alpha=0.9
    )
    cbar = fig.colorbar(sc, ax=ax, pad=0.02)
    cbar.set_label(cbar_label, color="#e0e0e0", fontsize=11)
    cbar.ax.yaxis.set_tick_params(color="#e0e0e0", labelcolor="#e0e0e0")

    # Mark noise limited anchors with distinct hatching / marker
    nl_az = [az[i] for i in range(len(anchors)) if noise_limited[i]]
    nl_el = [el[i] for i in range(len(anchors)) if noise_limited[i]]
    if nl_az:
        ax.scatter(
            nl_az, nl_el, s=180, facecolors="none", edgecolors="#ff5555",
            linewidths=2.0, linestyle="--", label="Noise Limited"
        )
        ax.legend(facecolor="#2a2a32", edgecolor="#444450", labelcolor="#ffffff")

    ax.set_xlim(-5, 365)
    ax.set_ylim(-95, 95)
    ax.set_xlabel("Azimuth (deg)", color="#e0e0e0", fontsize=11)
    ax.set_ylabel("Elevation (deg)", color="#e0e0e0", fontsize=11)
    ax.set_title(title, color="#ffffff", fontsize=13, pad=12)
    ax.tick_params(colors="#a0a0a0")
    ax.grid(color="#333340", linestyle=":", linewidth=0.8)

    plt.tight_layout()
    fig.savefig(out_path, facecolor=fig.get_facecolor(), edgecolor="none")
    plt.close(fig)


def plot_retention_vs_distance(samples: list, anchors: list, out_path: Path):
    """Plot retention rho vs position displacement, showing noise floor band."""
    pos_samples = [s for s in samples if s["kind"] in ("pos", "position")]
    if not pos_samples:
        return

    fig, ax = plt.subplots(figsize=(8, 5), dpi=150)
    ax.set_facecolor("#1e1e24")
    fig.patch.set_facecolor("#121216")

    # Shell index to fraction of R mapping
    pos_shell_deltas = [0.01, 0.02, 0.05, 0.10, 0.15, 0.20, 0.30, 0.40]

    # Plot sample scatter
    params = []
    rhos = []
    for s in pos_samples:
        shell_idx = int(s["shell"])
        if 0 <= shell_idx < len(pos_shell_deltas):
            params.append(pos_shell_deltas[shell_idx])
        else:
            params.append(s["shell"])
        # Clamp nan/inf rhos for scatter
        rho_val = s["rho"]
        if np.isnan(rho_val):
            rho_val = -1.0
        rhos.append(rho_val)

    ax.scatter(params, rhos, color="#4ecdc4", alpha=0.6, s=25, label="Position Neighbors")
    ax.axhline(0.97, color="#ff6b6b", linestyle="--", linewidth=1.5, label="Retention Threshold (0.97)")

    # If anchor noise floors exist, plot mean noise floor
    floors = [a["noise_floor_rho"] for a in anchors if a["noise_floor_rho"] > -1.0]
    if floors:
        mean_floor = np.mean(floors)
        ax.axhline(
            mean_floor, color="#feca57", linestyle=":", linewidth=1.5,
            label=f"Mean Noise Floor ({mean_floor:.2f})"
        )

    ax.set_xlabel("Displacement Distance (fraction of R)", color="#e0e0e0", fontsize=11)
    ax.set_ylabel(r"Retention Ratio $\rho$", color="#e0e0e0", fontsize=11)
    ax.set_title(r"Plane Retention $\rho$ vs Spatial Displacement", color="#ffffff", fontsize=13, pad=12)
    ax.tick_params(colors="#a0a0a0")
    ax.grid(color="#333340", linestyle=":", linewidth=0.8)
    ax.legend(facecolor="#2a2a32", edgecolor="#444450", labelcolor="#ffffff")

    plt.tight_layout()
    fig.savefig(out_path, facecolor=fig.get_facecolor(), edgecolor="none")
    plt.close(fig)


def plot_polar_anchor(anchor_id: int, samples: list, anchor_info: dict, out_path: Path):
    """Polar plot of retention rho across look bearing angles or displacement directions."""
    look_samples = [s for s in samples if s["anchor_id"] == anchor_id and s["kind"] == "look"]
    if not look_samples:
        return

    # Look neighbors are sampled across bearing angles
    # Shell is tilt angle beta in degrees
    fig, ax = plt.subplots(subplot_kw={"projection": "polar"}, figsize=(6, 6), dpi=150)
    ax.set_facecolor("#1e1e24")
    fig.patch.set_facecolor("#121216")

    look_shell_betas = [1.0, 2.5, 5.0, 10.0, 15.0]

    # Map sample index to 8 bearings (0, 45, 90, ..., 315 deg)
    theta = []
    r = []
    c = []
    for s in look_samples:
        bearing_idx = s["neighbor_index"] % 8
        bearing_rad = np.deg2rad(bearing_idx * 45.0)
        theta.append(bearing_rad)
        shell_idx = int(s["shell"])
        if 0 <= shell_idx < len(look_shell_betas):
            r.append(look_shell_betas[shell_idx])
        else:
            r.append(s["shell"])
        rho_val = s["rho"]
        if np.isnan(rho_val):
            rho_val = -1.0
        c.append(rho_val)

    sc = ax.scatter(theta, r, c=c, cmap="plasma", s=80, edgecolors="#ffffff", linewidths=0.5)
    cbar = fig.colorbar(sc, ax=ax, pad=0.1)
    cbar.set_label(r"Retention $\rho$", color="#e0e0e0")
    cbar.ax.yaxis.set_tick_params(color="#e0e0e0", labelcolor="#e0e0e0")

    ax.set_title(
        f"Anchor {anchor_id}: Look Tolerance (r*={anchor_info['valid_radius_R']:.2f}R, beta*={anchor_info['look_tolerance_deg']:.1f}°)",
        color="#ffffff", fontsize=11, pad=15
    )
    ax.tick_params(colors="#a0a0a0")
    ax.grid(color="#333340", linestyle=":", linewidth=0.8)

    plt.tight_layout()
    fig.savefig(out_path, facecolor=fig.get_facecolor(), edgecolor="none")
    plt.close(fig)


def generate_all_plots(input_dir: Path, output_dir: Path):
    """Generate all visualization plots from input heatmap directory."""
    output_dir.mkdir(parents=True, exist_ok=True)

    anchors_file = input_dir / "anchors.csv"
    samples_file = input_dir / "retention_samples.csv"
    map_file = input_dir / "map.nospvrm"

    if not anchors_file.exists():
        raise FileNotFoundError(f"Missing {anchors_file}")

    anchors = read_anchors(anchors_file)
    samples = read_retention_samples(samples_file) if samples_file.exists() else []

    # 1. heatmap_radius.png
    plot_heatmap(
        anchors, "valid_radius_R",
        r"Plane Validity Radius $r^*$ Across Viewpoints",
        r"Valid Radius $r^* / R$",
        output_dir / "heatmap_radius.png",
    )

    # 2. heatmap_look.png
    plot_heatmap(
        anchors, "look_tolerance_deg",
        r"Look Angle Tolerance $\beta^*$ Across Viewpoints",
        r"Look Tolerance $\beta^*$ (deg)",
        output_dir / "heatmap_look.png",
    )

    # 3. retention_vs_distance.png
    if samples:
        plot_retention_vs_distance(samples, anchors, output_dir / "retention_vs_distance.png")

    # 4. polar plots for extreme anchors
    if samples and len(anchors) > 0:
        sorted_by_r = sorted(anchors, key=lambda a: a["valid_radius_R"])
        # Pick up to 4 smallest and 4 largest
        picked_anchors = []
        if len(sorted_by_r) <= 8:
            picked_anchors = sorted_by_r
        else:
            picked_anchors = sorted_by_r[:4] + sorted_by_r[-4:]

        for a in picked_anchors:
            plot_polar_anchor(
                a["anchor_id"], samples, a,
                output_dir / f"polar_{a['anchor_id']}.png"
            )


def main():
    parser = argparse.ArgumentParser(description="Plot Plane Validity Radius Heat Map outputs.")
    parser.add_argument("pos_dir", nargs="?", default=None, help="Directory containing CSVs and map.nospvrm")
    parser.add_argument("--dir", "-d", type=str, default=".", help="Directory containing CSVs and map.nospvrm")
    parser.add_argument("--out", "-o", type=str, default=None, help="Output directory for generated plots")
    args = parser.parse_args()

    input_path_str = args.pos_dir if args.pos_dir else args.dir
    input_dir = Path(input_path_str)
    output_dir = Path(args.out) if args.out else input_dir
    generate_all_plots(input_dir, output_dir)
    print(f"Generated validity heatmap plots in {output_dir}")


if __name__ == "__main__":
    main()
