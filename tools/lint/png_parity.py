"""Pixel-parity evidence tool for pairs of PNG screenshots.

For every PNG basename present in both input directories, this script compares the
two screenshots as decoded RGB images and emits one JSON record per demo with the
keys: demo, base_bytes, new_bytes, identical, diff_pixels, max_delta, bbox, mask.

* ``identical`` is true only when the two files are byte-for-byte equal.  In that
  case ``diff_pixels`` and ``max_delta`` are 0 and ``bbox`` is null.
* Otherwise a pixel counts as differing when any RGB channel differs, ``max_delta``
  is the largest absolute channel difference over the whole image, and ``bbox`` is
  the inclusive ``[x0, y0, x1, y1]`` bounding box of the differing pixels (null when
  no pixel differs).
* ``--mask x0,y0,x1,y1`` (repeatable) forces a rectangle to compare equal: pixels
  inside any masked rectangle are excluded from ``diff_pixels`` and from the
  ``bbox``.  This is how a residual difference is proven confined to regions of
  live text.  ``max_delta`` is always measured over the whole image.

Output is JSON Lines on stdout (one object per demo, sorted by demo name), or a
single JSON array when ``--json`` is given.  Files present in only one directory
are ignored.  Exit status is 0 on success and non-zero with a message on error.

Uses only the Python standard library and Pillow; output is deterministic with a
stable key order.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Sequence

from PIL import Image, ImageChops

PROGRAM = "png_parity"

# Stable output key order, one entry per JSON record.
RECORD_KEYS = (
    "demo",
    "base_bytes",
    "new_bytes",
    "identical",
    "diff_pixels",
    "max_delta",
    "bbox",
    "mask",
)


class ParityError(Exception):
    """Fatal problem during a comparison; reported to the user with a non-zero exit."""


def parse_mask_rect(value: str) -> tuple[int, int, int, int]:
    """Parse one --mask argument given as 'x0,y0,x1,y1' with inclusive bounds."""
    parts = value.split(",")
    if len(parts) != 4:
        raise argparse.ArgumentTypeError(f"mask must be 'x0,y0,x1,y1', got {value!r}")
    try:
        x0, y0, x1, y1 = (int(part.strip()) for part in parts)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"mask coordinates must be integers, got {value!r}"
        ) from exc
    if x0 > x1 or y0 > y1:
        raise argparse.ArgumentTypeError(
            f"mask must satisfy x0<=x1 and y0<=y1, got {value!r}"
        )
    return x0, y0, x1, y1


def list_pngs(directory: str) -> dict[str, str]:
    """Map PNG basenames to their full paths for one directory."""
    pngs: dict[str, str] = {}
    for name in os.listdir(directory):
        path = os.path.join(directory, name)
        if name.lower().endswith(".png") and os.path.isfile(path):
            pngs[name] = path
    return pngs


def to_flag(value: int) -> int:
    """Map a non-zero channel difference to 255 and zero to 0."""
    return 255 if value else 0


def compare_pair(
    demo: str,
    base_path: str,
    new_path: str,
    masks: Sequence[tuple[int, int, int, int]],
) -> dict:
    """Compare one base/new PNG pair and return its JSON record."""
    with open(base_path, "rb") as handle:
        base_raw = handle.read()
    with open(new_path, "rb") as handle:
        new_raw = handle.read()

    record = {
        "demo": demo,
        "base_bytes": len(base_raw),
        "new_bytes": len(new_raw),
        "identical": base_raw == new_raw,
        "diff_pixels": 0,
        "max_delta": 0,
        "bbox": None,
        "mask": [list(rect) for rect in masks],
    }
    if record["identical"]:
        return record

    with Image.open(base_path) as base_img, Image.open(new_path) as new_img:
        base_rgb = base_img.convert("RGB")
        new_rgb = new_img.convert("RGB")

    if base_rgb.size != new_rgb.size:
        raise ParityError(
            f"{demo}: size mismatch, base {base_rgb.size} vs new {new_rgb.size}"
        )

    diff = ImageChops.difference(base_rgb, new_rgb)
    record["max_delta"] = max(high for _low, high in diff.getextrema())

    # Per-pixel flag image: 255 where any channel differs, 0 where all channels match.
    pixel_diff = Image.new("L", base_rgb.size, 0)
    for channel in diff.split():
        pixel_diff = ImageChops.lighter(pixel_diff, channel.point(to_flag))

    # Masked rectangles compare equal: clear their flags before measuring.
    for x0, y0, x1, y1 in masks:
        pixel_diff.paste(0, (x0, y0, x1 + 1, y1 + 1))

    width, height = base_rgb.size
    histogram = pixel_diff.histogram()
    record["diff_pixels"] = width * height - histogram[0]

    # Image.getbbox() returns exclusive upper bounds; the report uses inclusive ones.
    box = pixel_diff.getbbox()
    if box is not None:
        x0, y0, x1, y1 = box
        record["bbox"] = [x0, y0, x1 - 1, y1 - 1]

    # Enforce the documented key order even though the dict was built in that order.
    return {key: record[key] for key in RECORD_KEYS}


def build_parser() -> argparse.ArgumentParser:
    """Build the command line parser."""
    parser = argparse.ArgumentParser(
        prog=PROGRAM,
        description="Measure pixel parity between base/ and new/ PNG screenshots.",
    )
    parser.add_argument("base_dir", help="directory with screenshots taken before the migration")
    parser.add_argument("new_dir", help="directory with screenshots taken after the migration")
    parser.add_argument(
        "--mask",
        dest="masks",
        action="append",
        type=parse_mask_rect,
        default=[],
        metavar="X0,Y0,X1,Y1",
        help="inclusive rectangle forced to compare equal (repeatable)",
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="print a single JSON array instead of JSON Lines",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point: parse arguments, compare all pairs, print the JSON report."""
    args = build_parser().parse_args(argv)

    for label, path in (("base", args.base_dir), ("new", args.new_dir)):
        if not os.path.isdir(path):
            print(f"{PROGRAM}: error: {label} directory not found: {path}", file=sys.stderr)
            return 2

    base_files = list_pngs(args.base_dir)
    new_files = list_pngs(args.new_dir)
    common = sorted(set(base_files) & set(new_files), key=lambda name: os.path.splitext(name)[0])

    records = []
    try:
        for name in common:
            demo = os.path.splitext(name)[0]
            records.append(compare_pair(demo, base_files[name], new_files[name], args.masks))
    except (ParityError, OSError, ValueError) as exc:
        print(f"{PROGRAM}: error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(records, indent=2))
    else:
        for record in records:
            print(json.dumps(record))
    return 0


if __name__ == "__main__":
    sys.exit(main())
