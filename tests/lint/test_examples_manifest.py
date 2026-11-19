#!/usr/bin/env python3
"""Lint the generated examples manifest against the build tree and the dashboard.

plan_examples_category_folders.md, stage 3 item 1 ("Verification, Parity &
Benchmarking"). The build system already guarantees that every example is
declared once, in nosp_add_example() (cmake/NospExamples.cmake): that single
declaration picks the category folder, the smoke/verify CTests and the manifest
row. This lint is the independent half of that contract -- it reads the
*artifacts* back and refuses to trust the build system's word for it:

    manifest (build/examples/examples_manifest.json)
        <-> executables on disk (build/examples/**)
        <-> CTests actually registered (build/CTestTestfile.cmake)
        <-> scripts/dashboard/dashboard.html (the manifest-driven dashboard)
        <-> build/examples/README.txt (the old-flat-path -> new-path map)

Usage:
    python tests/lint/test_examples_manifest.py [binary_dir] [source_dir]
        [--ort | --no-ort]
        [--write-determinism-snapshot PATH]
        [--compare-determinism-snapshot PATH]

Exit code 0 = every check passed (a SKIP is not a failure); 1 = at least one
check failed, with one clear message per failure.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# The frozen contract, copied from the interface comment at the top of
# cmake/NospExamples.cmake and from plan_examples_category_folders.md section 4.
# The plan documents the row keys {target, exe, category, folder, title,
# summary, keys, smoke, moved_from}; the frozen writer additionally emits
# rel_path, order, example_id and verify, and the writer is the interface, so
# the lint requires the full emitted set -- a key the writer stops emitting is a
# break of the dashboard/launcher contract just as much as a missing one.
# ---------------------------------------------------------------------------
ROW_KEYS = (
    "target",
    "exe",
    "rel_path",
    "category",
    "folder",
    "title",
    "summary",
    "keys",
    "order",
    "example_id",
    "moved_from",
    "smoke",
    "verify",
)
TOP_LEVEL_KEYS = (
    "version",
    "generated_by",
    "schema",
    "categories",
    "category_folders",
    "count",
    "examples",
)

# Names an example executable can have: every legacy demo, the mesh viewer and
# every pipeline-stage example fragment (plan_pipeline_stage_examples.md).
EXAMPLE_NAME_RE = re.compile(r"^nosp_(?:\w+_demo|mesh_viewer)$|^nosp_ex_\w+$")

# dashboard.html structural markers. The old, hand-maintained dashboard carried
# one `data-category="<label>"` literal per card and hand-typed filter counts;
# both are the failure mode this feature exists to remove.
DATA_CATEGORY_RE = re.compile(r'data-category\s*=\s*"([^"]*)"')
DATA_TITLE_RE = re.compile(r'data-title\s*=\s*"([^"]*)"')
STALE_HARD_CODED_COUNTS = (
    "All (13)",
    "Benchmark (1)",
    "Spatial (3)",
    "Render (4)",
    "Camera (4)",
    "Neural (1)",
)

CMAKE_COMMENT_RE = re.compile(r"#[^\n]*")
# CTest writes the name bare, quoted, or (newer CMake) as a bracket argument [=[name]=].
SMOKE_TEST_RE = re.compile(r'add_test\(\s*(?:"|\[=*\[)?smoke_([A-Za-z0-9_.\-]+)')
CACHE_TEST_OPTION_RE = re.compile(r"^NOSP_BUILD_TESTS:BOOL=(ON|OFF)$", re.MULTILINE)


class Lint:
    """Collects PASS / FAIL / SKIP lines and the failure list."""

    def __init__(self) -> None:
        self.failures: list[tuple[str, str]] = []
        self.checks = 0
        self.skips = 0

    @staticmethod
    def _emit(status: str, name: str, detail: str) -> None:
        print(f"{status}  {name}: {detail}")

    def ok(self, name: str, detail: str = "") -> None:
        self.checks += 1
        self._emit("PASS", name, detail)

    def fail(self, name: str, detail: str) -> None:
        self.checks += 1
        self.failures.append((name, detail))
        self._emit("FAIL", name, detail)

    def skip(self, name: str, detail: str) -> None:
        self.skips += 1
        self._emit("SKIP", name, detail)


def is_runtime_binary(path: Path) -> bool:
    """True when *path* is an executable the build could have produced."""
    if not path.is_file():
        return False
    if path.suffix.lower() == ".exe":
        return True
    # Non-Windows builds have no suffix; executable bit is the only signal.
    return os.name != "nt" and os.access(path, os.X_OK)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------
def check_manifest(lint: Lint, manifest_path: Path) -> dict | None:
    if not manifest_path.is_file():
        lint.fail(
            "manifest_exists",
            f"{manifest_path} does not exist -- configure the build "
            "(cmake -B build -S .) so nosp_write_examples_manifest() runs",
        )
        return None
    lint.ok("manifest_exists", str(manifest_path))

    try:
        data = json.loads(read_text(manifest_path))
    except (OSError, ValueError) as exc:
        lint.fail("manifest_parses", f"{manifest_path} is not valid JSON: {exc}")
        return None
    lint.ok("manifest_parses", f"valid JSON, {len(data.get('examples', []))} row(s)")

    missing_top = [k for k in TOP_LEVEL_KEYS if k not in data]
    if missing_top:
        lint.fail("manifest_top_level_keys", f"missing top-level key(s): {', '.join(missing_top)}")
    else:
        lint.ok("manifest_top_level_keys", ", ".join(TOP_LEVEL_KEYS))

    if data.get("version") != 1:
        lint.fail("manifest_version", f"version == {data.get('version')!r}, expected 1")
    else:
        lint.ok("manifest_version", "version == 1")

    if not isinstance(data.get("examples"), list):
        lint.fail("manifest_examples_is_list", f"examples is {type(data.get('examples')).__name__}, expected list")
        return None
    return data


def check_rows(lint: Lint, data: dict) -> list[dict]:
    rows = [r for r in data["examples"] if isinstance(r, dict)]
    bad_type = len(data["examples"]) - len(rows)
    if bad_type:
        lint.fail("manifest_rows_are_objects", f"{bad_type} row(s) are not JSON objects")

    bad_keys = [(r.get("target", "?"), sorted(set(ROW_KEYS) - set(r))) for r in rows if set(ROW_KEYS) - set(r)]
    if bad_keys:
        detail = "; ".join(f"{t} missing {keys}" for t, keys in bad_keys[:5])
        lint.fail("manifest_row_keys", f"{len(bad_keys)} row(s) lack documented keys: {detail}")
    else:
        lint.ok("manifest_row_keys", f"all {len(rows)} row(s) carry {', '.join(ROW_KEYS)}")

    if data.get("count") != len(data["examples"]):
        lint.fail(
            "manifest_count_matches_rows",
            f"count == {data.get('count')!r} but examples has {len(data['examples'])} row(s)",
        )
    else:
        lint.ok("manifest_count_matches_rows", f"count == {len(rows)}")

    # target / exe / folder / rel_path must describe the same file.
    inconsistent = []
    for r in rows:
        expected_rel = f"examples/{r.get('folder', '')}/{r.get('exe', '')}"
        if not str(r.get("exe", "")).startswith(str(r.get("target", "\0"))):
            inconsistent.append(f"{r.get('target')}: exe '{r.get('exe')}' does not start with the target")
        if r.get("rel_path") != expected_rel:
            inconsistent.append(f"{r.get('target')}: rel_path '{r.get('rel_path')}' != '{expected_rel}'")
    if inconsistent:
        lint.fail("manifest_row_paths_consistent", "; ".join(inconsistent[:5]))
    else:
        lint.ok("manifest_row_paths_consistent", "rel_path == examples/<folder>/<exe> for every row")

    # The manifest's own category table must agree with the rows.
    table = {c.get("label"): c.get("folder") for c in data.get("categories", []) if isinstance(c, dict)}
    mismatched = [
        f"{r.get('target')}: category '{r.get('category')}' -> folder '{r.get('folder')}' "
        f"but the table says '{table.get(r.get('category'))}'"
        for r in rows
        if table.get(r.get("category")) != r.get("folder")
    ]
    if mismatched:
        lint.fail("manifest_category_table", "; ".join(mismatched[:5]))
    else:
        lint.ok("manifest_category_table", f"{len(table)} category label(s) agree with every row")

    folders_listed = set(data.get("category_folders", []))
    folders_from_table = set(table.values())
    if folders_listed != folders_from_table:
        lint.fail(
            "manifest_category_folders",
            f"category_folders {sorted(folders_listed)} != folders in the table {sorted(folders_from_table)}",
        )
    else:
        lint.ok("manifest_category_folders", f"{len(folders_listed)} folder(s)")
    return rows


def check_binaries(lint: Lint, binary: Path, rows: list[dict]) -> None:
    examples_dir = binary / "examples"

    missing = [r["rel_path"] for r in rows if not (binary / r["rel_path"]).is_file()]
    if missing:
        lint.fail(
            "every_manifest_exe_exists",
            f"{len(missing)} manifest executable(s) missing (build first): " + ", ".join(missing[:5]),
        )
    else:
        lint.ok("every_manifest_exe_exists", f"all {len(rows)} manifest executable(s) present")

    # 1. Nothing may stay in the flat build/examples/ root.
    flat = sorted(p.name for p in examples_dir.iterdir() if is_runtime_binary(p)) if examples_dir.is_dir() else []
    if flat:
        lint.fail(
            "no_exe_in_flat_root",
            f"executable(s) still in {examples_dir} (must live in a category folder): " + ", ".join(flat),
        )
    else:
        lint.ok("no_exe_in_flat_root", f"no executable directly under {examples_dir}")

    # 2. Both directions: every on-disk executable is in the manifest and every
    #    manifest row is on disk. This is what makes "a demo created without
    #    nosp_add_example cannot hide" true, whatever the target is named.
    on_disk = (
        {p.relative_to(binary).as_posix() for p in examples_dir.rglob("*") if is_runtime_binary(p)}
        if examples_dir.is_dir()
        else set()
    )
    in_manifest = {r["rel_path"] for r in rows}
    orphans = sorted(on_disk - in_manifest)
    if orphans:
        lint.fail(
            "no_orphan_example_exe",
            f"{len(orphans)} example executable(s) on disk but not in the manifest (declared "
            "without nosp_add_example?): " + ", ".join(orphans[:5]),
        )
    elif on_disk:
        lint.ok("no_orphan_example_exe", f"{len(on_disk)} executable(s) on disk, all in the manifest")
    else:
        lint.fail("no_orphan_example_exe", f"no example executable found under {examples_dir}")

    # 3. The allowed output directories for examples are build/examples/**; an
    #    example-shaped executable in build/bin means a target escaped the
    #    helper's per-target RUNTIME_OUTPUT_DIRECTORY.
    bin_dir = binary / "bin"
    escaped = sorted(
        p.name
        for p in bin_dir.iterdir()
        if is_runtime_binary(p) and EXAMPLE_NAME_RE.match(p.stem)
    ) if bin_dir.is_dir() else []
    if escaped:
        lint.fail("no_example_exe_outside_examples", f"example executable(s) in {bin_dir}: " + ", ".join(escaped))
    else:
        lint.ok("no_example_exe_outside_examples", f"no example-shaped executable in {bin_dir}")


def check_onnxruntime(lint: Lint, binary: Path, rows: list[dict], require_ort: bool | None) -> None:
    examples_dir = binary / "examples"
    # "the manifest declares ONNX Runtime is configured" is detected exactly as
    # the plan says: an onnxruntime.dll already sitting in a category folder (or
    # the caller states it explicitly).
    detected = any(examples_dir.glob("*/onnxruntime.dll")) if examples_dir.is_dir() else False
    configured = detected if require_ort is None else require_ort

    if not configured:
        reason = (
            "--no-ort given: ONNX Runtime is declared not configured, so no DLL is expected"
            if require_ort is False
            else f"ONNX Runtime not detected under {examples_dir} and not enforced with --ort"
        )
        lint.skip("onnxruntime_beside_examples", reason)
        return

    folders_with_exe = sorted({r["folder"] for r in rows if (binary / r["rel_path"]).is_file()})
    missing = [f for f in folders_with_exe if not (examples_dir / f / "onnxruntime.dll").is_file()]
    if missing:
        lint.fail(
            "onnxruntime_beside_examples",
            "category folder(s) hold an executable but no onnxruntime.dll, so the example "
            "would load C:\\Windows\\System32\\onnxruntime.dll instead: " + ", ".join(missing),
        )
    else:
        lint.ok("onnxruntime_beside_examples", f"onnxruntime.dll present in all {len(folders_with_exe)} folder(s) that hold an executable")


def check_smoke_registration(lint: Lint, binary: Path, rows: list[dict]) -> None:
    cache = binary / "CMakeCache.txt"
    if cache.is_file():
        match = CACHE_TEST_OPTION_RE.search(read_text(cache))
        if match and match.group(1) == "OFF":
            lint.skip("every_example_smoked", "NOSP_BUILD_TESTS=OFF, so no smoke_* CTest is registered")
            return

    ctest_file = binary / "CTestTestfile.cmake"
    if not ctest_file.is_file():
        lint.skip("every_example_smoked", f"{ctest_file} not found; run cmake to generate the test file")
        return

    registered = set(SMOKE_TEST_RE.findall(read_text(ctest_file)))
    expected = {r["target"] for r in rows if r.get("smoke") is True}
    not_smoked = sorted(expected - registered)
    unknown = sorted(registered - expected)
    if not_smoked:
        lint.fail(
            "every_example_smoked",
            f"{len(not_smoked)} manifest row(s) declare smoke:true but have no smoke_* CTest "
            "(declared outside nosp_add_example?): " + ", ".join(not_smoked[:5]),
        )
    elif unknown:
        lint.fail(
            "every_example_smoked",
            "smoke_* CTest(s) exist for targets that are not manifest examples: " + ", ".join(unknown[:5]),
        )
    else:
        lint.ok("every_example_smoked", f"{len(expected)} smoke_* CTest(s) == {len(expected)} manifest smoke row(s)")


def check_readme(lint: Lint, binary: Path, rows: list[dict]) -> None:
    readme = binary / "examples" / "README.txt"
    if not readme.is_file():
        lint.fail("readme_exists", f"{readme} does not exist (nosp_write_examples_manifest should write it)")
        return
    text = read_text(readme)
    lint.ok("readme_exists", f"{readme} ({len(text)} bytes)")

    unnamed = [r["target"] for r in rows if r["target"] not in text]
    if unnamed:
        lint.fail("readme_names_every_example", f"README.txt does not mention: " + ", ".join(unnamed[:5]))
    else:
        lint.ok("readme_names_every_example", f"all {len(rows)} example(s) named")

    unmapped = []
    for r in rows:
        old = f"build/examples/{r['exe']}"
        new = f"build/examples/{r['folder']}/{r['exe']}"
        if old not in text or new not in text:
            unmapped.append(f"{r['target']} ({old} -> {new})")
    if unmapped:
        lint.fail("readme_maps_old_to_new_path", "; ".join(unmapped[:5]))
    else:
        lint.ok("readme_maps_old_to_new_path", "every row has its old flat path -> category path line")


def check_dashboard(lint: Lint, source: Path, rows: list[dict]) -> None:
    """Structural (browser-free) checks on the manifest-driven dashboard.

    Honesty note: this lint cannot execute JavaScript, so it cannot count the
    cards the page would actually render and compare them with the manifest.
    What it *can* do -- and does -- is assert the structural property that makes
    a hand-maintained count impossible: the page must fetch /manifest, must not
    carry a per-card `data-category`/`data-title` literal, and must not contain a
    hand-typed count for a category label or the old stale numbers. A page that
    fetches /manifest and has no per-card literals necessarily derives its cards
    and counts from the manifest, because there is nowhere else for them to come
    from.
    """
    dashboard = source / "scripts" / "dashboard" / "dashboard.html"
    if not dashboard.is_file():
        lint.skip("dashboard_is_manifest_driven", f"{dashboard} not found")
        return
    html = read_text(dashboard)
    labels = {r["category"] for r in rows}
    targets = {r["target"] for r in rows}

    if "/manifest" in html:
        lint.ok("dashboard_fetches_manifest", f"{dashboard} references /manifest")
    else:
        lint.fail(
            "dashboard_fetches_manifest",
            f"{dashboard} never references /manifest, so its cards and category counts are still "
            "hand-maintained and will drift from the build (plan_examples_category_folders.md "
            "section 4, stage 2 item 4)",
        )

    hard_categories = sorted({v for v in DATA_CATEGORY_RE.findall(html) if v in labels})
    if hard_categories:
        lint.fail(
            "dashboard_has_no_hardcoded_cards",
            f"{dashboard} still carries per-card data-category literal(s): " + ", ".join(hard_categories),
        )
    else:
        lint.ok("dashboard_has_no_hardcoded_cards", "no per-card data-category literal for any manifest category")

    hard_titles = sorted({v for v in DATA_TITLE_RE.findall(html) if v.split() and v.split()[-1] in targets})
    if hard_titles:
        lint.fail(
            "dashboard_has_no_hardcoded_card_titles",
            f"{dashboard} still carries per-card data-title literal(s) naming a manifest target: "
            + ", ".join(hard_titles[:5]),
        )
    else:
        lint.ok("dashboard_has_no_hardcoded_card_titles", "no per-card data-title literal naming a manifest target")

    stale = [s for s in STALE_HARD_CODED_COUNTS if s in html]
    counted = sorted({f"{label} ({n})" for label in labels for n in re.findall(re.escape(label) + r"\s*\(\s*(\d+)\s*\)", html)})
    hard_counts = sorted(set(stale) | set(counted))
    if hard_counts:
        lint.fail(
            "dashboard_counts_are_computed",
            f"{dashboard} contains hand-typed filter count(s): " + ", ".join(hard_counts),
        )
    else:
        lint.ok("dashboard_counts_are_computed", "no hand-typed category filter count")


def check_no_demo_without_helper(lint: Lint, source: Path) -> None:
    cmake = source / "CMakeLists.txt"
    if not cmake.is_file():
        lint.skip("no_demo_without_helper", f"{cmake} not found")
        return
    # Comments are stripped first: the migration comments name the removed
    # add_executable() calls, and they must not be read as live declarations.
    code = CMAKE_COMMENT_RE.sub("", read_text(cmake))
    offenders = [
        m.group(1)
        for m in re.finditer(r"add_executable\(\s*([A-Za-z0-9_.\-]+)", code)
        if EXAMPLE_NAME_RE.match(m.group(1))
    ]
    if offenders:
        lint.fail(
            "no_demo_without_helper",
            "add_executable() used directly for example target(s) in CMakeLists.txt, so they get no "
            "category, no manifest row and no smoke test: " + ", ".join(sorted(set(offenders))),
        )
    else:
        lint.ok("no_demo_without_helper", "every example target goes through nosp_add_example()")


def check_determinism(lint: Lint, manifest_path: Path, compare_path: str | None) -> None:
    if compare_path is None:
        lint.skip(
            "manifest_deterministic",
            "caller did not ask for it; to check, run "
            "'python tests/lint/test_examples_manifest.py --write-determinism-snapshot <copy>' before "
            "reconfiguring and '--compare-determinism-snapshot <copy>' after",
        )
        return
    snapshot = Path(compare_path)
    if not snapshot.is_file():
        lint.fail("manifest_deterministic", f"snapshot {snapshot} does not exist")
        return
    if not manifest_path.is_file():
        lint.fail("manifest_deterministic", f"{manifest_path} does not exist")
        return
    before = snapshot.read_bytes()
    after = manifest_path.read_bytes()
    if before == after:
        lint.ok("manifest_deterministic", f"byte-identical to {snapshot} ({len(after)} bytes)")
        return
    first_diff = next((i for i, (a, b) in enumerate(zip(before, after)) if a != b), min(len(before), len(after)))
    lint.fail(
        "manifest_deterministic",
        f"{manifest_path} changed across a reconfigure: first difference at byte {first_diff} "
        f"({len(before)} vs {len(after)} bytes)",
    )


# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("binary_dir", nargs="?", default="build", help="CMake binary directory (default: build)")
    parser.add_argument("source_dir", nargs="?", default=".", help="repository root (default: .)")
    ort = parser.add_mutually_exclusive_group()
    ort.add_argument("--ort", dest="require_ort", action="store_true", help="ONNX Runtime is configured; require the DLL beside every example")
    ort.add_argument("--no-ort", dest="require_ort", action="store_false", help="ONNX Runtime is not configured; skip the DLL check")
    parser.set_defaults(require_ort=None)
    parser.add_argument("--write-determinism-snapshot", metavar="PATH", help="copy the manifest to PATH and exit (run this before a reconfigure)")
    parser.add_argument("--compare-determinism-snapshot", metavar="PATH", help="compare the manifest against the copy at PATH")
    args = parser.parse_args(argv)

    binary = Path(args.binary_dir).resolve()
    source = Path(args.source_dir).resolve()
    examples_dir = binary / "examples"
    manifest_path = examples_dir / "examples_manifest.json"

    if args.write_determinism_snapshot:
        if not manifest_path.is_file():
            print(f"FAIL  write_determinism_snapshot: {manifest_path} does not exist")
            return 1
        target = Path(args.write_determinism_snapshot)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(manifest_path, target)
        print(f"PASS  write_determinism_snapshot: {manifest_path} -> {target}")
        return 0

    print(f"examples manifest lint: binary_dir={binary} source_dir={source}")
    lint = Lint()

    if not binary.is_dir():
        lint.fail("binary_dir_exists", f"{binary} is not a directory")
    else:
        data = check_manifest(lint, manifest_path)
        rows = check_rows(lint, data) if data else []
        if data is not None and not examples_dir.is_dir():
            lint.fail("examples_dir_exists", f"{examples_dir} is not a directory")
        if data is not None:
            check_binaries(lint, binary, rows)
            check_onnxruntime(lint, binary, rows, args.require_ort)
            check_smoke_registration(lint, binary, rows)
            check_readme(lint, binary, rows)
            check_dashboard(lint, source, rows)
            check_no_demo_without_helper(lint, source)
            check_determinism(lint, manifest_path, args.compare_determinism_snapshot)

    if lint.failures:
        print(f"\nexamples_manifest_lint: {len(lint.failures)} FAILURE(S) "
              f"({lint.checks - len(lint.failures)} passed, {lint.skips} skipped)")
        for name, detail in lint.failures:
            print(f"  - {name}: {detail}")
        return 1
    print(f"\nexamples_manifest_lint: OK ({lint.checks} checks passed, {lint.skips} skipped)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
