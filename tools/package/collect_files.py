"""Stage the NOSP installer's files: copy every match of tools/package/package_manifest.json into the stage folder,
keeping the repo-relative layout, then add the app-local VC++ runtime, the install-root marker and a sha256 list.

Fails (exit 1, nothing half-reported) when a manifest entry matches no file, or when the VC++ runtime is not found.
The stage is synced: files no longer in the manifest are deleted from it, unchanged files are not copied again.

Usage: python -I tools/package/collect_files.py [--stage DIR] [--manifest FILE] [--list] [--clean]
  --list   print what would be staged (per group: files, MB) and check the globs; copies nothing
  --clean  delete the stage first
"""
from __future__ import annotations

import argparse
import fnmatch
import glob
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = REPO / "tools" / "package" / "package_manifest.json"
DEFAULT_STAGE = REPO / ".ignore" / "package" / "stage"
ROOT_MARKER = "nosp_root.txt"
SHA_LIST = "files.sha256"
REPORT = "stage_report.json"
GENERATED = {ROOT_MARKER, SHA_LIST, REPORT}


def excluded(rel: str, patterns: list[str]) -> bool:
    for p in patterns:
        if fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(rel, p.replace("**/", "", 1)):
            return True
    return False


def resolve(manifest: dict) -> tuple[dict[str, list[str]], list[str]]:
    """Every group's files (repo-relative, '/' separators) and the entries that matched nothing."""
    patterns = manifest.get("exclude", [])
    groups: dict[str, list[str]] = {}
    empty: list[str] = []
    seen: set[str] = set()
    for group, entries in manifest["groups"].items():
        files: list[str] = []
        for entry in entries:
            if os.path.isabs(entry) or ".." in Path(entry).parts:
                raise SystemExit(f"collect: manifest entry must be repo-relative: {entry}")
            hits = []
            for m in glob.glob(str(REPO / entry), recursive=True):
                p = Path(m)
                if not p.is_file():
                    continue
                rel = p.relative_to(REPO).as_posix()
                if excluded(rel, patterns):
                    continue
                hits.append(rel)
            if not hits:
                empty.append(f"{group}: {entry}")
            for rel in sorted(hits):
                if rel not in seen:
                    seen.add(rel)
                    files.append(rel)
        groups[group] = files
    return groups, empty


def vc_runtime(cfg: dict) -> tuple[Path, list[Path]]:
    dirs = sorted(glob.glob(cfg["redist_glob"]), key=lambda d: [int(x) if x.isdigit() else 0 for x in Path(d).parent.parent.name.split(".")])
    if not dirs:
        raise SystemExit(f"collect: no VC++ runtime folder matches {cfg['redist_glob']} (install the VS 2022 C++ workload)")
    src = Path(dirs[-1])
    files = [src / f for f in cfg["files"]]
    missing = [f.name for f in files if not f.is_file()]
    if missing:
        raise SystemExit(f"collect: the VC++ runtime folder {src} lacks {missing}")
    return src, files


def same(a: Path, b: Path) -> bool:
    try:
        sa, sb = a.stat(), b.stat()
    except OSError:
        return False
    return sa.st_size == sb.st_size and int(sa.st_mtime) == int(sb.st_mtime)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    ap.add_argument("--stage", type=Path, default=DEFAULT_STAGE)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--clean", action="store_true")
    a = ap.parse_args()
    manifest = json.loads(a.manifest.read_text(encoding="utf-8"))
    groups, empty = resolve(manifest)
    if empty:
        print("collect: these manifest entries match no file (nothing staged):", file=sys.stderr)
        for e in empty:
            print(f"  {e}", file=sys.stderr)
        return 1
    vc_src, vc_files = vc_runtime(manifest["vc_runtime"])
    sizes = {g: sum((REPO / r).stat().st_size for r in fs) for g, fs in groups.items()}
    for g, fs in groups.items():
        print(f"  {g:28s} {len(fs):6d} files {sizes[g] / 1e6:9.1f} MB")
    total_files = sum(len(fs) for fs in groups.values())
    print(f"  {'total':28s} {total_files:6d} files {sum(sizes.values()) / 1e6:9.1f} MB (+ VC++ runtime from {vc_src})")
    if a.list:
        return 0

    stage = a.stage.resolve()
    if REPO not in stage.parents or not str(stage.relative_to(REPO).as_posix()).startswith(".ignore/"):
        raise SystemExit(f"collect: the stage must be under {REPO / '.ignore'}: {stage}")
    if a.clean and stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    wanted: set[str] = set()
    copied = 0
    for fs in groups.values():
        for rel in fs:
            src, dst = REPO / rel, stage / rel
            wanted.add(rel)
            if not same(src, dst):
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                copied += 1
    for into in manifest["vc_runtime"]["into"]:
        d = stage / into
        if not d.is_dir():
            raise SystemExit(f"collect: vc_runtime 'into' folder is not in the stage: {into}")
        for f in vc_files:
            rel = f"{into}/{f.name}"
            wanted.add(rel)
            if not same(f, stage / rel):
                shutil.copy2(f, stage / rel)
                copied += 1
    product = manifest["product"]
    (stage / ROOT_MARKER).write_bytes((
        f"{product['name']} install root marker: the app finds its data next to this file.\n"
        f"version {product['version']}\nstaged {time.strftime('%Y-%m-%d %H:%M:%S')}\n").encode("utf-8"))
    wanted |= GENERATED
    removed = 0
    for p in sorted(stage.rglob("*"), reverse=True):
        rel = p.relative_to(stage).as_posix()
        if p.is_file() and rel not in wanted:
            p.unlink()
            removed += 1
        elif p.is_dir() and not any(p.iterdir()):
            p.rmdir()
    lines = []
    total = 0
    for rel in sorted(wanted - {SHA_LIST, REPORT}):
        p = stage / rel
        total += p.stat().st_size
        lines.append(f"{sha256(p)}  {rel}")
    (stage / SHA_LIST).write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    report = {"version": product["version"], "files": len(lines), "bytes": total, "vc_runtime": str(vc_src),
              "groups": {g: {"files": len(fs), "bytes": sizes[g]} for g, fs in groups.items()},
              "copied": copied, "removed": removed, "seconds": round(time.time() - t0, 1)}
    (stage / REPORT).write_bytes(json.dumps(report, indent=1).encode("utf-8"))
    print(f"collect: {stage}: {len(lines)} files, {total / 1e6:.1f} MB ({copied} copied, {removed} removed, "
          f"{time.time() - t0:.1f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
