"""Voronoi label maps of the condensed kNN prototypes (backlog `knn-proto-voronoi-plots`,
onion-knn-prototype-solver, playground idea 32).

Input: the prototypes CSV written by `nosp_knn_prototype condense --prototypes-csv C.csv`:

    proto,record_id,bin,axis,offset_index,ux,uy,uz,log_r,unremovable

(`ux,uy,uz` = unit direction object centre -> camera, `log_r` = log(camera distance / scene
radius), i.e. the first and last components of the PoseKey; `bin` = the plane-bin label,
`axis`/`offset_index` its decoded form; `unremovable` = 1 when the lossless invariant needs the
prototype.) A row with an invalid bin carries 4294967295 in `axis`/`offset_index`.

Output: one PNG per shell (a shell = a cluster of `log_r` values: consecutive sorted values closer
than `--shell-tol`). For each shell the equirectangular map (longitude = atan2(uz, ux), latitude =
asin(uy), y is up as in the replay camera) is coloured by the plane bin of the NEAREST prototype in
the full pose key (u_hat, log_r) at the shell's mean log_r -- exactly the k = 1 lookup, so the cells
are the Voronoi cells of the prototype set in pose space cut by the shell. Cell boundaries are drawn
as thin black lines, prototypes of the shell as dots, unremovable prototypes as red-edged stars.

    python tools/training/plot_knn_prototypes.py --prototypes-csv C.csv --out-dir DIR
           [--width 360] [--height 180] [--shell-tol 0.05] [--prefix knn_voronoi]

Exit codes: 0 ok, 2 CSV missing / malformed, 3 usage.
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

EXPECTED_COLUMNS = ["proto", "record_id", "bin", "axis", "offset_index", "ux", "uy", "uz", "log_r", "unremovable"]


@dataclass
class Prototypes:
    proto: np.ndarray        # (n,) int
    record_id: np.ndarray    # (n,) int
    bin: np.ndarray          # (n,) int
    key: np.ndarray          # (n, 4) float64: ux, uy, uz, log_r
    unremovable: np.ndarray  # (n,) bool


def read_prototypes_csv(path: Path) -> Prototypes:
    """Parse the producer's CSV. Raises ValueError on a wrong header, short row or non-finite number."""
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"prototypes CSV not found: {path}")
    with path.open(newline="") as fh:
        rows = list(csv.reader(fh))
    if not rows or [c.strip() for c in rows[0]] != EXPECTED_COLUMNS:
        raise ValueError(f"unexpected header (want {','.join(EXPECTED_COLUMNS)}): {rows[0] if rows else '<empty>'}")
    body = [r for r in rows[1:] if r]
    if not body:
        raise ValueError("prototypes CSV has no rows")
    proto, rec, bn, key, unr = [], [], [], [], []
    for lineno, r in enumerate(body, start=2):
        if len(r) != len(EXPECTED_COLUMNS):
            raise ValueError(f"line {lineno}: {len(r)} columns, expected {len(EXPECTED_COLUMNS)}")
        try:
            proto.append(int(r[0]))
            rec.append(int(r[1]))
            bn.append(int(r[2]))
            k = [float(r[5]), float(r[6]), float(r[7]), float(r[8])]
            unr.append(int(r[9]) != 0)
        except ValueError as exc:
            raise ValueError(f"line {lineno}: {exc}") from exc
        if not all(math.isfinite(v) for v in k):
            raise ValueError(f"line {lineno}: non-finite key component")
        key.append(k)
    return Prototypes(np.array(proto), np.array(rec), np.array(bn), np.array(key, dtype=np.float64),
                      np.array(unr, dtype=bool))


def group_shells(log_r: np.ndarray, tol: float) -> list[np.ndarray]:
    """Indices of the prototypes per shell: sorted log_r values split where the gap exceeds `tol`."""
    order = np.argsort(log_r, kind="stable")
    shells: list[list[int]] = []
    prev = None
    for idx in order:
        v = float(log_r[idx])
        if prev is None or v - prev > tol:
            shells.append([])
        shells[-1].append(int(idx))
        prev = v
    return [np.array(s, dtype=np.int64) for s in shells]


def grid_directions(width: int, height: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Pixel-centre directions of the equirect grid. Returns (dirs (h*w, 3), lon (w,), lat (h,)) in radians;
    row 0 is the north pole side (lat = +pi/2)."""
    lon = (np.arange(width) + 0.5) / width * 2.0 * math.pi - math.pi
    lat = math.pi / 2.0 - (np.arange(height) + 0.5) / height * math.pi
    lon_g, lat_g = np.meshgrid(lon, lat)
    ux = np.cos(lat_g) * np.cos(lon_g)
    uy = np.sin(lat_g)
    uz = np.cos(lat_g) * np.sin(lon_g)
    return np.stack([ux, uy, uz], axis=-1).reshape(-1, 3), lon, lat


def voronoi_owner_map(protos: Prototypes, log_r: float, width: int, height: int, chunk: int = 8192) -> np.ndarray:
    """(height, width) int array: index of the nearest prototype (squared Euclidean distance in the
    4-D key, ties to the lowest index) for every pixel at the shell value `log_r`."""
    dirs, _, _ = grid_directions(width, height)
    q = np.concatenate([dirs, np.full((dirs.shape[0], 1), log_r)], axis=1)
    keys = protos.key
    owner = np.empty(q.shape[0], dtype=np.int64)
    k2 = np.sum(keys * keys, axis=1)
    for s in range(0, q.shape[0], chunk):
        qc = q[s:s + chunk]
        d2 = np.sum(qc * qc, axis=1)[:, None] - 2.0 * qc @ keys.T + k2[None, :]
        owner[s:s + chunk] = np.argmin(d2, axis=1)  # first minimum: lowest index on ties
    return owner.reshape(height, width)


def boundary_mask(owner: np.ndarray) -> np.ndarray:
    """True where the pixel's owner differs from its right or lower neighbour (longitude wraps)."""
    b = np.zeros(owner.shape, dtype=bool)
    b |= owner != np.roll(owner, -1, axis=1)
    b[:-1, :] |= owner[:-1, :] != owner[1:, :]
    return b


def label_colors(labels: np.ndarray) -> dict[int, tuple[float, float, float, float]]:
    """A stable colour per distinct bin value (sorted order), cycling a qualitative map."""
    uniq = sorted({int(v) for v in labels})
    cmap = plt.get_cmap("tab20")
    return {b: cmap(i % cmap.N) for i, b in enumerate(uniq)}


def plot_shell(protos: Prototypes, members: np.ndarray, shell_index: int, out_path: Path, width: int = 360,
               height: int = 180) -> dict:
    """Render one shell. Returns a small summary dict (also used by the tests)."""
    log_r = float(np.mean(protos.key[members, 3]))
    owner = voronoi_owner_map(protos, log_r, width, height)
    colors = label_colors(protos.bin)
    lut = np.array([colors[int(b)] for b in protos.bin], dtype=np.float64)  # (n, 4)
    img = lut[owner]
    edges = boundary_mask(owner)
    img[edges] = (0.0, 0.0, 0.0, 1.0)

    fig, ax = plt.subplots(figsize=(10, 5.4), dpi=100)
    ax.imshow(img, extent=(-180, 180, -90, 90), origin="upper", interpolation="nearest", aspect="auto")
    lon = np.degrees(np.arctan2(protos.key[members, 2], protos.key[members, 0]))
    lat = np.degrees(np.arcsin(np.clip(protos.key[members, 1], -1.0, 1.0)))
    unr = protos.unremovable[members]
    ax.scatter(lon[~unr], lat[~unr], s=14, c="white", edgecolors="black", linewidths=0.6, zorder=3,
               label=f"prototype ({int((~unr).sum())})")
    if unr.any():
        ax.scatter(lon[unr], lat[unr], s=70, marker="*", c="white", edgecolors="red", linewidths=1.4, zorder=4,
                   label=f"unremovable ({int(unr.sum())})")
    ax.set_xlim(-180, 180)
    ax.set_ylim(-90, 90)
    ax.set_xlabel("longitude atan2(uz, ux) [deg]")
    ax.set_ylabel("latitude asin(uy) [deg]")
    n_bins = len({int(b) for b in protos.bin[owner.ravel()]})
    ax.set_title(f"kNN prototype Voronoi cells, shell {shell_index}  log(r/R) = {log_r:.3f}  "
                 f"({len(members)} prototypes on the shell, {len(protos.proto)} total, {n_bins} bins visible)")
    handles, _ = ax.get_legend_handles_labels()
    bin_patches = [matplotlib.patches.Patch(color=colors[b], label=f"bin {b}") for b in sorted(colors)][:20]
    ax.legend(handles=handles + bin_patches, loc="upper right", fontsize=6, ncol=2, framealpha=0.85)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    return {"path": str(out_path), "log_r": log_r, "members": int(len(members)),
            "bins_visible": n_bins, "unremovable": int(unr.sum())}


def run(prototypes_csv: Path, out_dir: Path, width: int = 360, height: int = 180, shell_tol: float = 0.05,
        prefix: str = "knn_voronoi") -> list[dict]:
    protos = read_prototypes_csv(prototypes_csv)
    out: list[dict] = []
    for i, members in enumerate(group_shells(protos.key[:, 3], shell_tol)):
        log_r = float(np.mean(protos.key[members, 3]))
        out.append(plot_shell(protos, members, i, Path(out_dir) / f"{prefix}_shell{i}_logr{log_r:+.3f}.png",
                              width, height))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Equirect Voronoi label map per shell from the condense prototypes CSV")
    ap.add_argument("--prototypes-csv", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--width", type=int, default=360)
    ap.add_argument("--height", type=int, default=180)
    ap.add_argument("--shell-tol", type=float, default=0.05, help="log_r gap that starts a new shell")
    ap.add_argument("--prefix", default="knn_voronoi")
    try:
        args = ap.parse_args(argv)
    except SystemExit as exc:  # argparse exits 2; this tool's usage code is 3
        return 3 if exc.code not in (0, None) else 0
    if args.width < 8 or args.height < 4 or not args.shell_tol >= 0.0:
        print("plot_knn_prototypes: width >= 8, height >= 4 and shell-tol >= 0 are required", file=sys.stderr)
        return 3
    try:
        results = run(args.prototypes_csv, args.out_dir, args.width, args.height, args.shell_tol, args.prefix)
    except ValueError as exc:
        print(f"plot_knn_prototypes: {exc}", file=sys.stderr)
        return 2
    for r in results:
        print(f"{r['path']}  log_r {r['log_r']:+.3f}  prototypes {r['members']}  bins {r['bins_visible']}  "
              f"unremovable {r['unremovable']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
