"""pipeline_e2e: the end-to-end acceptance suite (backlog `pipeline-e2e-acceptance-suite`).

    tools/training/.venv/Scripts/python.exe tools/pipeline/tests/test_e2e.py

Plan: .ignore/implementation/plan_pipeline_e2e_acceptance_suite.md.

The suite drives tools/pipeline/run.py as a subprocess (so the exit codes are
the real ones) on the real Stanford Bunny at the smallest settings the stages
accept: 32 views, 16x16 rays, families axis + view_depth + camera_frame, seed
1337, 3 epochs. The negative cases use the real tools on real artifacts (an
absent mesh path, another run's checkpoint, a flipped byte, a seeded
placeholder). No mocks and no stubs.

Every assertion that proves a Done-when clause of an open backlog entry is
tagged with that entry id. The summary lists the passing assertions per entry.

Exit 0 = every assertion passed; 1 = at least one failed; 2 = a required tool
is missing (the suite never skips a check).
"""
from __future__ import annotations

import difflib
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
PIPE = HERE.parent
REPO = PIPE.parents[1]
RUN_PY = PIPE / "run.py"
TODO_MD = REPO / ".ignore" / "todo" / "todo.md"
sys.path.insert(0, str(PIPE))
sys.path.insert(0, str(REPO / "tools" / "training"))

import manifest as M  # noqa: E402
import stages as S  # noqa: E402

BIN = REPO / "build" / "bin"
REQUIRED_TOOLS = ("nosp_datagen", "nosp_headroom_audit", "nosp_family_compare", "nosp_eval",
                  "nosp_runtime_replay", "nosp_collection_viewer")
# The smallest settings the stages accept (plan section 1.2).
TINY = ["--views", "32", "--rays", "16", "--seed", "1337", "--epochs", "3",
        "--families", "view_depth,camera_frame", "--replay-frames", "12"]
EXPECTED_FAMILIES = {"axis", "view_depth", "camera_frame"}
EXPECTED_RECORDS = 32
DEFAULT_RELAX_STEPS = 50        # OrbitParams::relaxSteps default (include/nosp/camera/OrbitRig.hpp)
# Declared before the first run (plan section 9): the training comparison is exact.
# CPU torch with deterministic algorithms must reproduce the metrics bit for bit.
# A non-zero tolerance would need its reason written here before it is used.
TRAIN_TOLERANCE = 0.0
FLOAT_TOL = 1e-4                # float32 provenance values against float64 stage metrics
# assertion -> owning open entry id. Must stay empty for the suite to be complete.
SKIPS: Dict[str, str] = {}
ANTI_GAMING_TOKENS = ("offset_correction", "additive_offset", "offset_shift", "offset_bias")
ANTI_GAMING_FILES = ("tools/training/export_predictions.py", "tools/training/model1_generalizer.py",
                     "tools/training/train_model1.py", "src/tools/HeadroomEvaluator.cpp",
                     "src/spatial/PredictionEvaluator.cpp")
DETERMINISTIC_STAGES = ("verify-mesh", "orbit", "collect")   # byte-stable outputs; md reports checked separately
MOCK_IMPORT = re.compile(r"^\s*(import|from)\s+(unittest\.mock|mock|pytest_mock)\b", re.M)

FAILURES: List[str] = []
COVERAGE: Dict[str, List[str]] = {}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def check(cond: bool, what: str, entry: Optional[str] = None) -> bool:
    print(("  ok   " if cond else "  FAIL ") + what)
    if not cond:
        FAILURES.append(what)
    elif entry:
        COVERAGE.setdefault(entry, []).append(what)
    return bool(cond)


def exe(name: str) -> Path:
    return BIN / (name + (".exe" if sys.platform == "win32" else ""))


def run_pipeline(run_dir: Path, *extra: str) -> Tuple[int, str]:
    """One orchestrator invocation with the tiny settings. Returns (exit code, output)."""
    cmd = [sys.executable, str(RUN_PY), *TINY, "--run-dir", str(run_dir), "--python", sys.executable, *extra]
    p = subprocess.run(cmd, cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def run_tool(cmd: List[str]) -> Tuple[int, str]:
    p = subprocess.run([str(c) for c in cmd], cwd=str(REPO), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def load_json(p: Path) -> Any:
    return json.loads(Path(p).read_text(encoding="utf-8"))


def load_manifest(run_dir: Path) -> Dict[str, Any]:
    return load_json(Path(run_dir) / M.MANIFEST_NAME)


def stage(man: Dict[str, Any], name: str) -> Dict[str, Any]:
    return man.get("stages", {}).get(name, {}) or {}


def art(man: Dict[str, Any], name: str, key: str) -> Optional[Path]:
    v = stage(man, name).get("artifacts", {}).get(key)
    return Path(v) if v else None


def sha(p: Path) -> str:
    return M.sha256_file(p)


def find_values(obj: Any, key: str) -> Iterator[Any]:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                yield v
            yield from find_values(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from find_values(v, key)


def chain_links(man: Dict[str, Any]) -> Tuple[int, List[str]]:
    """Every stage input that an upstream stage produced must carry that stage's recorded sha."""
    produced: Dict[str, str] = {}
    checked, bad = 0, []
    for name in S.STAGE_NAMES:
        rec = stage(man, name)
        for path, h in (rec.get("inputs") or {}).items():
            if path in produced:
                checked += 1
                if produced[path] != h:
                    bad.append(f"{name} input {Path(path).name}")
        produced.update(rec.get("outputs") or {})
    return checked, bad


def close(a: Any, b: Any, tol: float) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(close(a[k], b[k], tol) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(float(a) - float(b)) <= tol
    return a == b


def onnx_props(path: Path) -> Dict[str, str]:
    import onnx  # the venv carries it; the export stage needs it too
    m = onnx.load(str(path), load_external_data=False)
    return {p.key: p.value for p in m.metadata_props}


# ---------------------------------------------------------------------------
# harness-level checks (U, G)
# ---------------------------------------------------------------------------
def skip_list_names_owners() -> None:
    """U / N: every skipped assertion names an entry that exists and is still open."""
    text = TODO_MD.read_text(encoding="utf-8")
    for assertion, owner in SKIPS.items():
        m = re.search(r"^- \[( |x)\] \*\*" + re.escape(owner) + r"\*\*", text, re.M)
        check(m is not None and m.group(1) == " ", f"U skip '{assertion}' names an open entry ({owner})")
    check(not SKIPS, "U no assertion is skipped (the skip list is empty)")


def no_mocks() -> None:
    src = Path(__file__).read_text(encoding="utf-8")
    check(MOCK_IMPORT.search(src) is None, "G this file imports no unittest.mock / pytest-mock")


# ---------------------------------------------------------------------------
# positive chain (run A, the reference run)
# ---------------------------------------------------------------------------
def harness(man: Dict[str, Any], code: int, out: str) -> None:
    print("harness: stages, exit code, manifest")
    names = S.STAGE_NAMES
    check(man.get("order") == names, "the manifest records the 10 stages in pipeline order")
    statuses = {n: stage(man, n).get("status") for n in names}
    check(all(statuses[n] in ("ran", "gate_fail") for n in names),
          f"every stage ran or gated, none failed or not_run {statuses}")
    gate_failed = any(s == "gate_fail" for s in statuses.values())
    check(code in (0, 4), f"exit {code} is PASS (0) or a recorded gate FAIL (4)")
    check(code == (4 if gate_failed else 0), "exit 4 exactly when a gate failed (nothing silent)")
    check(man.get("exit_code") == code and man.get("verdict") == ("FAIL" if code == 4 else "PASS"),
          "manifest exit_code and verdict match the process exit")
    print("  tool versions: " + json.dumps(man.get("tool_versions", {}), sort_keys=True))
    if code not in (0, 4):
        print("  --- run output tail ---\n" + "\n".join(out.splitlines()[-25:]))


def chain(man: Dict[str, Any]) -> None:
    links, bad = chain_links(man)
    check(links >= 8 and not bad,
          f"chain: {links} upstream->downstream input links carry the upstream sha {bad or ''}",
          entry="dataset-fingerprint-chain")


def mesh_sha_everywhere(man: Dict[str, Any]) -> None:
    want = S.bunny_sha(REPO)
    check(stage(man, "verify-mesh").get("metrics", {}).get("sha256") == want,
          "mesh: verify-mesh sha equals kBunnyAssetSha256")
    prov = load_json(Path(str(art(man, "collect", "dataset")) + ".provenance.json"))
    check(prov.get("mesh_sha256") == want, "mesh: dataset provenance names the bunny sha",
          entry="bunny-ground-truth-dataset")
    train_mesh: List[Any] = []
    for key in ("run_interleaved", "run_cap_holdout"):
        rd = art(man, "train", key)
        if rd and (rd / "manifest.json").is_file():
            train_mesh += list(find_values(load_json(rd / "manifest.json"), "mesh_sha256"))
    check(bool(train_mesh) and all(v == want for v in train_mesh),
          f"mesh: both training manifests carry the bunny sha ({len(train_mesh)} value(s))",
          entry="dataset-fingerprint-chain")
    onnx = art(man, "export", "onnx")
    if onnx and onnx.is_file():
        props = onnx_props(onnx)
        ds_sha = sha(art(man, "collect", "dataset"))
        check(props.get("nosp.mesh_sha256") == want and props.get("nosp.dataset_sha256") == ds_sha,
              "mesh+dataset: ONNX metadata binds the bunny sha and the dataset sha",
              entry="dataset-fingerprint-chain")
    else:
        check(False, "mesh: model1.onnx exists")


def dataset_contract(man: Dict[str, Any]) -> None:
    import nosp_schema as NS  # tools/training (on sys.path)
    ds = art(man, "collect", "dataset")
    prov = load_json(Path(str(ds) + ".provenance.json"))
    _, recs, _ = NS.load_nosp_dataset_with_provenance(ds)   # CRC cross-check of the sidecar
    check(len(recs) == EXPECTED_RECORDS and prov.get("record_count") == EXPECTED_RECORDS,
          f"dataset: {len(recs)} records, provenance record_count {prov.get('record_count')} == {EXPECTED_RECORDS}",
          entry="bunny-ground-truth-dataset")
    check(prov.get("scene_source") == "file", f"dataset: scene_source is a mesh file ({prov.get('scene_source')})",
          entry="bunny-ground-truth-dataset")
    fams = set(str(prov.get("split_families", "")).split(","))
    check(fams == EXPECTED_FAMILIES, f"families: provenance lists {sorted(fams)}")
    fam_md = art(man, "compare-families", "families_md")
    text = fam_md.read_text(encoding="utf-8") if fam_md and fam_md.is_file() else ""
    check(bool(text) and all(f in text for f in EXPECTED_FAMILIES),
          "families: the family table names every requested family")
    cp_code, cp_out = run_tool([exe("nosp_collection_viewer"), "--dataset", ds, "--verify-all"])
    m = re.search(r"(\d+) records, (\d+) MATCH, (\d+) MISMATCH", cp_out)
    check(cp_code == 0 and bool(m) and int(m[1]) == EXPECTED_RECORDS and int(m[2]) == EXPECTED_RECORDS
          and int(m[3]) == 0,
          f"viewer --verify-all: every record MATCH (exit {cp_code}, {m.group(0) if m else 'no summary'})",
          entry="dataset-fingerprint-chain")


def eval_reports(man: Dict[str, Any]) -> None:
    for st in S.STRATEGIES:
        p = art(man, "eval", f"gate_{st}")
        if not (p and p.is_file()):
            check(False, f"eval/{st}: report written")
            continue
        text = p.read_text(encoding="utf-8")
        check("## Provenance (dataset-fingerprint-chain)" in text and "| **fingerprint** | **MATCH** |" in text,
              f"eval/{st}: the Provenance table ends in MATCH", entry="dataset-fingerprint-chain")
        check("## Baselines on the same views" in text and "| SAH |" in text and "| random finite cell" in text,
              f"eval/{st}: baseline rows (random, SAH) present", entry="headroom-ceiling-precheck")
        check("FORENSIC" not in text, f"eval/{st}: no FORENSIC verdict (anti-gaming)")
        print(f"  info eval/{st} verdict: {stage(man, 'eval').get('metrics', {}).get('verdicts', {}).get(st)}"
              " (recorded as data, not gated)")


def headroom(man: Dict[str, Any]) -> None:
    aud = stage(man, "audit-headroom")
    check(aud.get("verdict") in ("LEARNABLE", "NOTHING TO LEARN") and aud.get("status") in ("ran", "gate_fail"),
          f"headroom: audit verdict recorded ({aud.get('verdict')})", entry="headroom-ceiling-precheck")
    csv_p, md_p = art(man, "audit-headroom", "audit_csv"), art(man, "audit-headroom", "audit_md")
    check(bool(csv_p and csv_p.is_file() and md_p and md_p.is_file()),
          "headroom: audit md and csv written", entry="headroom-ceiling-precheck")


def orbit_relaxation(man: Dict[str, Any]) -> None:
    orb = stage(man, "orbit").get("metrics", {})
    raw, rel = orb.get("min_nn_raw_deg"), orb.get("min_nn_relaxed_deg")
    check(raw is not None and rel is not None and raw > 0 and rel >= raw,
          f"orbit: relaxed min NN {rel} deg >= raw {raw} deg (spacing must not decrease)",
          entry="orbit-repulsion-relaxation")
    prov = load_json(Path(str(art(man, "collect", "dataset")) + ".provenance.json"))
    check(prov.get("orbit_relax_steps") == DEFAULT_RELAX_STEPS,
          f"orbit: provenance records the relaxed sampler at the default {DEFAULT_RELAX_STEPS} steps "
          f"(got {prov.get('orbit_relax_steps')})", entry="orbit-repulsion-relaxation")
    ok = (raw is not None and rel is not None
          and abs(float(prov.get("orbit_min_nn_deg_raw", -1)) - raw) <= FLOAT_TOL
          and abs(float(prov.get("orbit_min_nn_deg_relaxed", -1)) - rel) <= FLOAT_TOL)
    check(ok, "orbit: provenance carries orbit_min_nn_deg_raw / _relaxed equal to the stage metrics",
          entry="orbit-repulsion-relaxation")


def replay_static(man: Dict[str, Any]) -> None:
    rep = stage(man, "runtime-replay").get("metrics", {})
    check(rep.get("static_inferences") == 1,
          f"replay: the static path runs 1 inference in total (got {rep.get('static_inferences')})")


# ---------------------------------------------------------------------------
# stage 11: the section-I examples verify THIS run's artifacts
# (backlog `section-i-examples-closure-gate`, sub-task e2e-stage-11)
# ---------------------------------------------------------------------------
EXAMPLES_MANIFEST = REPO / "build" / "examples" / "examples_manifest.json"
VERIFY_OK = re.compile(r"VERIFY OK \((\d+) steps, (\d+) checks")
EXIT_BAD_ARTIFACT = 2           # ExampleShell::kExitMeshUnavailable: an override that cannot be loaded


def example_exe(target: str) -> Optional[Path]:
    """The built example binary, found through the examples manifest (category folders)."""
    if not EXAMPLES_MANIFEST.is_file():
        return None
    for ex in load_json(EXAMPLES_MANIFEST).get("examples", []):
        if ex.get("target") == target:
            p = REPO / "build" / ex["rel_path"]
            return p if p.is_file() else None
    return None


def verify_example(label: str, exe_path: Optional[Path], *flags: Any) -> None:
    if exe_path is None:
        check(False, f"stage 11: {label} binary is not built (examples_manifest.json / build/examples)")
        return
    code, out = run_tool([exe_path, "--verify-all-levels", *flags])
    m = VERIFY_OK.search(out)
    check(code == 0 and bool(m) and int(m[1]) > 0 and int(m[2]) > 0,
          f"stage 11: {label} --verify-all-levels on the run's artifact exits 0 "
          f"({m.group(0) if m else 'exit ' + str(code)})", entry="section-i-examples-closure-gate")
    if code != 0:
        print("  --- " + label + " output tail ---\n" + "\n".join(out.splitlines()[-8:]))


def flip(src: Path, dst: Path, index: int) -> None:
    """Copy `src` to `dst` with exactly one byte (at `index`, negative from the end) inverted."""
    b = bytearray(src.read_bytes())
    b[index] ^= 0xFF
    dst.write_bytes(bytes(b))


def stage11_examples(tmp: Path, man: Dict[str, Any]) -> None:
    print("stage 11: E06 / E08 / E09 verify this run's own artifacts")
    ds, csv_p = art(man, "collect", "dataset"), art(man, "audit-headroom", "audit_csv")
    train = art(man, "train", "run_interleaved")
    e06 = example_exe("nosp_ex_collection_loop")
    e08 = example_exe("nosp_ex_headroom_audit")
    e09 = example_exe("nosp_ex_training_replay")
    if not (ds and ds.is_file() and csv_p and csv_p.is_file() and train and train.is_dir()):
        check(False, "stage 11: the run has its dataset, audit csv and interleaved training run")
        return
    # Positive: each example loads the run's artifact (an override never falls back) and walks all levels.
    verify_example("E06 collection_loop", e06, "--dataset", ds)
    verify_example("E08 headroom_audit", e08, "--dataset", ds, "--audit-csv", csv_p)
    # The manifest records the resolved run directory (it holds manifest.json); an
    # older manifest that records the strategy folder is resolved one level down.
    run_dir = train if (Path(train) / "manifest.json").is_file() else S.run_dir_of(Path(train))
    verify_example("E09 training_replay", e09, "--run-dir", run_dir)
    # Negative: ONE flipped byte must turn E06 red. Two places, as a byte outside the CRC-covered payload
    # would stay green (plan section 9): a payload byte (CRC check) and the first magic byte (format
    # check). Exit 2 = the artifact cannot be loaded.
    if e06 is not None:
        for what, index in (("a payload byte", -5), ("the header magic byte", 0)):
            bad = tmp / ("e11_tamper_%d.nospds" % (index & 0xFF))
            flip(ds, bad, index)
            code, out = run_tool([e06, "--verify-all-levels", "--dataset", bad])
            check(code == EXIT_BAD_ARTIFACT and "VERIFY OK" not in out and "--dataset" in out,
                  f"stage 11 N: E06 on a dataset with {what} flipped exits {EXIT_BAD_ARTIFACT} "
                  f"naming the file (got {code}: {out.strip().splitlines()[0] if out.strip() else 'no output'})",
                  entry="section-i-examples-closure-gate")
        code, _ = run_tool([e06, "--verify-all-levels", "--dataset", tmp / "absent.nospds"])
        check(code == EXIT_BAD_ARTIFACT, f"stage 11 N: E06 --dataset of a missing file exits {EXIT_BAD_ARTIFACT} "
                                         f"(got {code}), no fallback to the default dataset",
              entry="section-i-examples-closure-gate")
    # Negative: one flipped digit in the audit csv must turn E08 red (exit 1: the invariant, or 2: unparseable).
    if e08 is not None:
        txt = csv_p.read_bytes()
        # Flip a digit inside the ORACLE summary row: the trailing `cell,` rows (the
        # fixed-cell surface) are not part of E08's comparison, so a digit there
        # would leave E08 green on a healthy run.
        row_at = txt.find(b"\noracle,")
        row_end = txt.find(b"\n", row_at + 1)
        digit = max(txt.rfind(c, row_at + 1, row_end) for c in b"0123456789")
        check(row_at >= 0 and digit > row_at, "stage 11 N: the audit csv has an oracle row to tamper with",
              entry="section-i-examples-closure-gate")
        bad_csv = tmp / "e11_tamper_audit.csv"
        b = bytearray(txt)
        b[digit] ^= 0x01                      # a digit toggles to another digit: parses, but differs
        bad_csv.write_bytes(bytes(b))
        code, out = run_tool([e08, "--verify-all-levels", "--dataset", ds, "--audit-csv", bad_csv])
        check(code in (1, EXIT_BAD_ARTIFACT) and "VERIFY OK" not in out,
              f"stage 11 N: E08 on an audit csv with one digit flipped is red (got {code})",
              entry="section-i-examples-closure-gate")


# ---------------------------------------------------------------------------
# determinism (run B, same seed, same settings)
# ---------------------------------------------------------------------------
def determinism(man_a: Dict[str, Any], man_b: Dict[str, Any], code_a: int, code_b: int) -> None:
    print("determinism: run A against run B (same seed)")
    check(code_a == code_b, f"determinism: both runs exit the same ({code_a} / {code_b})")
    for st in DETERMINISTIC_STAGES:
        oa, ob = sorted(stage(man_a, st).get("outputs", {}).values()), sorted(stage(man_b, st).get("outputs", {}).values())
        check(bool(oa) and oa == ob, f"determinism: {st} output shas identical")
    for label, st, key in (("dataset", "collect", "dataset"), ("provenance", "collect", "provenance"),
                           ("nospfam", "collect", "nospfam"), ("audit csv", "audit-headroom", "audit_csv")):
        pa, pb = art(man_a, st, key), art(man_b, st, key)
        check(bool(pa and pb and pa.is_file() and pb.is_file()) and sha(pa) == sha(pb),
              f"determinism: {label} byte-identical across runs")
    # The markdown reports embed their own input paths (dataset, --out prefix), and each run has
    # its own run dir. Compare raw first; if they differ, compare with the run-dir path replaced
    # and print the raw differing lines so the varying field is named, not assumed.
    for label, st, key in (("audit md", "audit-headroom", "audit_md"),
                           ("family table", "compare-families", "families_md")):
        pa, pb = art(man_a, st, key), art(man_b, st, key)
        if not (pa and pb and pa.is_file() and pb.is_file()):
            check(False, f"determinism: {label} written in both runs")
            continue
        ta, tb = pa.read_text(encoding="utf-8"), pb.read_text(encoding="utf-8")
        if ta == tb:
            check(True, f"determinism: {label} byte-identical across runs")
            continue
        raw = [l for l in difflib.unified_diff(ta.splitlines(), tb.splitlines(), lineterm="", n=0)
               if l[:1] in "+-" and l[:3] not in ("+++", "---")]
        print(f"  raw diff of {label} ({len(raw)} differing line(s)):")
        for l in raw[:8]:
            print("    " + l)
        na = ta.replace(str(pa.parent), "<RUN>").replace(pa.parent.as_posix(), "<RUN>")
        nb = tb.replace(str(pb.parent), "<RUN>").replace(pb.parent.as_posix(), "<RUN>")
        check(na == nb, f"determinism: {label} identical once the run-dir path is normalised "
                        f"({len(raw)} raw line(s) differ)")
    for st in S.STRATEGIES:
        ra, rb = art(man_a, "train", f"run_{st}"), art(man_b, "train", f"run_{st}")
        ea = ra / "acceptance.json" if ra else None
        eb = rb / "acceptance.json" if rb else None
        if not (ea and eb and ea.is_file() and eb.is_file()):
            check(False, f"determinism: train/{st} acceptance.json present in both runs")
            continue
        a, b = load_json(ea), load_json(eb)
        check(close(a.get("test"), b.get("test"), TRAIN_TOLERANCE) and close(a.get("gates"), b.get("gates"), TRAIN_TOLERANCE),
              f"determinism: train/{st} metrics equal within the declared tolerance {TRAIN_TOLERANCE}")


# ---------------------------------------------------------------------------
# negatives (each asserts the designed exit code and a message substring)
# ---------------------------------------------------------------------------
def neg_missing_tool(tmp: Path) -> None:
    empty = tmp / "empty_bin"
    empty.mkdir()
    run = tmp / "no_tool"
    code, _ = run_pipeline(run, "--stages", "verify-mesh", "--bin-dir", str(empty))
    reason = stage(load_manifest(run), "verify-mesh").get("reason", "")
    check(code == 2 and "nosp_datagen" in reason, f"N missing tool: exit 2 naming nosp_datagen (got {code})")


def neg_missing_mesh(tmp: Path) -> None:
    out = tmp / "never.nospds"
    code, text = run_tool([exe("nosp_datagen"), "--mesh", tmp / "absent_bunny.obj", "--out", out,
                           "--views", "1", "--rays", "1"])
    check(code == 2 and "mesh not found" in text and not out.exists(),
          f"N missing mesh: nosp_datagen refuses, exit 2, writes no dataset (got {code})",
          entry="bunny-ground-truth-dataset")


def neg_cross_run(tmp: Path, man_a: Dict[str, Any]) -> None:
    run_c = tmp / "run_c"
    # --seed does not change the data (datagen-seed-is-provenance-only), so run C differs by --views.
    code_c, _ = run_pipeline(run_c, "--stages", "verify-mesh,orbit,collect", "--views", "24")
    check(code_c == 0, f"N cross-run: run C (24 views, collect only) exits 0 (got {code_c})")
    ds_c = art(load_manifest(run_c), "collect", "dataset")
    ds_a = art(man_a, "collect", "dataset")
    check(bool(ds_c and ds_a and ds_c.is_file() and sha(ds_c) != sha(ds_a)),
          "N cross-run precondition: run C's dataset differs from run A's (otherwise the negative is void)")
    ri, rc = art(man_a, "train", "run_interleaved"), art(man_a, "train", "run_cap_holdout")
    code_x, out_x = run_tool([sys.executable, REPO / "tools" / "training" / "export_predictions.py",
                              "--dataset", ds_c, "--run-interleaved", ri, "--run-cap", rc,
                              "--outdir", tmp / "x_export"])
    check(code_x == 4 and "refusing to export" in out_x,
          f"N cross-run: run A checkpoints + run C dataset -> export exits 4 (got {code_x})",
          entry="dataset-fingerprint-chain")
    pred = art(man_a, "predict", "pred_interleaved")
    md = tmp / "x_eval.md"
    code_e, out_e = run_tool([exe("nosp_eval"), "--dataset", ds_c, "--predictions", pred, "--out", md,
                              "--split-name", "interleaved"])
    report = md.read_text(encoding="utf-8") if md.is_file() else ""
    check(code_e == 4 and "FINGERPRINT MISMATCH" in (out_e + report),
          f"N cross-run: nosp_eval of run A predictions on run C dataset -> exit 4 (got {code_e})",
          entry="dataset-fingerprint-chain")


def neg_nothing_to_learn(tmp: Path) -> None:
    stop_stages = "verify-mesh,orbit,collect,audit-headroom,train"
    run_d = tmp / "run_d"
    code_d, _ = run_pipeline(run_d, "--stages", stop_stages, "--min-headroom-pct", "99")
    md = load_manifest(run_d)
    aud, tr = stage(md, "audit-headroom"), stage(md, "train")
    check(code_d == 4 and aud.get("verdict") == "NOTHING TO LEARN" and tr.get("status") == "not_run",
          f"N NOTHING TO LEARN: exit 4, audit verdict recorded, train not run (got {code_d}, "
          f"train {tr.get('status')})", entry="headroom-ceiling-precheck")
    run_e = tmp / "run_e"
    code_f, _ = run_pipeline(run_e, "--stages", stop_stages, "--min-headroom-pct", "99", "--force-train")
    me = load_manifest(run_e)
    check(code_f == 0 and stage(me, "audit-headroom").get("metrics", {}).get("force_train_override") is True
          and stage(me, "train").get("status") == "ran",
          f"N NOTHING TO LEARN + --force-train: train runs and the override is recorded (exit {code_f})",
          entry="headroom-ceiling-precheck")


def neg_wrong_onnx_contract(tmp: Path, man_a: Dict[str, Any]) -> None:
    import onnx
    from onnx import TensorProto, helper
    replay = exe("nosp_runtime_replay")
    # (a) A well-formed ONNX with no nosp.dataset_sha256 stamp. The header of
    #     src/tools/RuntimeReplayMain.cpp documents this as exit 4 (unbound model).
    node = helper.make_node("Identity", ["x"], ["y"])
    graph = helper.make_graph([node], "unstamped",
                              [helper.make_tensor_value_info("x", TensorProto.FLOAT, [1])],
                              [helper.make_tensor_value_info("y", TensorProto.FLOAT, [1])])
    unstamped = tmp / "unstamped.onnx"
    onnx.save(helper.make_model(graph), str(unstamped))
    code_u, out_u = run_tool([replay, "--model", unstamped, "--out", tmp / "unbound", "--frames", "2", "--rays", "4"])
    check(code_u == 4 and "UNBOUND" in out_u,
          f"N unstamped ONNX: runtime replay exits 4 naming UNBOUND, as documented (got {code_u})")
    # (b) A file that is not ONNX at all (the dataset). The same header documents exit 2 for
    #     "not loadable". FINDING: src/neural/RuntimeReplay.cpp:60-61 treats an unreadable stamp
    #     as "unbound" and returns 4, so this assertion is expected to FAIL until that is fixed.
    not_onnx = art(man_a, "collect", "dataset")
    code, out = run_tool([replay, "--model", not_onnx, "--out", tmp / "bad_contract", "--frames", "2", "--rays", "4"])
    check(code == 2,
          f"FINDING (src/neural/RuntimeReplay.cpp:60-61): a non-ONNX file must exit 2 'not loadable' "
          f"as documented; got {code} ({'UNBOUND' if 'UNBOUND' in out else 'other message'})")


def neg_placeholder_lint(tmp: Path) -> None:
    root = tmp / "lint_repo"
    (root / "src").mkdir(parents=True)
    (root / "tests" / "lint").mkdir(parents=True)
    (root / "src" / "Injected.cpp").write_text("// seeded violation: StubPredictor\nint main() { return 0; }\n",
                                               encoding="utf-8")
    (root / "tests" / "lint" / "placeholder_allowlist.txt").write_text("", encoding="utf-8")
    code, out = run_tool([sys.executable, REPO / "tests" / "lint" / "test_no_placeholders.py", root])
    check(code == 1 and "StubPredictor" in out,
          f"N placeholder lint: an injected StubPredictor fails the guard (exit {code})")


def neg_tamper_between_stages(run_a: Path) -> None:
    ds = art(load_manifest(run_a), "collect", "dataset")
    b = bytearray(ds.read_bytes())
    b[-5] ^= 0xFF                                  # one byte inside the payload
    ds.write_bytes(bytes(b))
    code, out = run_pipeline(run_a, "--resume", "--stages", "train")
    check(code == 1 and "recorded output changed since it ran" in out,
          f"N tampered dataset between collect and train: exit 1 naming the break (got {code})")


def anti_gaming() -> None:
    for rel in ANTI_GAMING_FILES:
        p = REPO / rel
        if not p.is_file():
            check(False, f"anti-gaming: {rel} exists")
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        hits = [t for t in ANTI_GAMING_TOKENS if t in text]
        check(not hits, f"anti-gaming: no additive offset correction token in {rel} {hits or ''}")


# ---------------------------------------------------------------------------
def finish(started: float) -> int:
    print("\ncoverage (passing assertions per open entry):")
    for entry, whats in sorted(COVERAGE.items()):
        print(f"  {entry}: {len(whats)}")
    print(f"elapsed {time.monotonic() - started:.0f} s")
    if FAILURES:
        print(f"FAILED: {len(FAILURES)}")
        for f in FAILURES:
            print("  - " + f)
        return 1
    print("pipeline_e2e: all assertions passed")
    return 0


def main() -> int:
    started = time.monotonic()
    print("pipeline_e2e: bunny, " + " ".join(TINY))
    missing = [t for t in REQUIRED_TOOLS if not exe(t).is_file()]
    if missing:
        print(f"pipeline_e2e: required tools missing in {BIN}: {missing}; build them (this suite never skips)",
              file=sys.stderr)
        return 2
    skip_list_names_owners()
    no_mocks()
    with tempfile.TemporaryDirectory(prefix="nosp_e2e_") as t:
        tmp = Path(t)

        print("run A (reference)")
        t0 = time.monotonic()
        run_a = tmp / "run_a"
        code_a, out_a = run_pipeline(run_a)
        print(f"  exit {code_a} in {time.monotonic() - t0:.0f} s")
        if not (run_a / M.MANIFEST_NAME).is_file():
            check(False, "run A wrote its manifest")
            return finish(started)
        man_a = load_manifest(run_a)
        harness(man_a, code_a, out_a)
        chain(man_a)
        mesh_sha_everywhere(man_a)
        dataset_contract(man_a)
        eval_reports(man_a)
        headroom(man_a)
        orbit_relaxation(man_a)
        replay_static(man_a)
        stage11_examples(tmp, man_a)        # before neg_tamper_between_stages mutates run A

        print("run B (same seed, determinism)")
        t0 = time.monotonic()
        run_b = tmp / "run_b"
        code_b, _ = run_pipeline(run_b)
        print(f"  exit {code_b} in {time.monotonic() - t0:.0f} s")
        if (run_b / M.MANIFEST_NAME).is_file():
            determinism(man_a, load_manifest(run_b), code_a, code_b)
        else:
            check(False, "run B wrote its manifest")

        print("negatives")
        neg_missing_tool(tmp)
        neg_missing_mesh(tmp)
        neg_cross_run(tmp, man_a)
        neg_nothing_to_learn(tmp)
        neg_wrong_onnx_contract(tmp, man_a)
        neg_placeholder_lint(tmp)
        anti_gaming()
        neg_tamper_between_stages(run_a)   # last: it mutates run A's dataset
    return finish(started)


if __name__ == "__main__":
    raise SystemExit(main())
