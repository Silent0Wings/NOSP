"""
Playground caches must be keyed on the C++ binaries that produced them
(heuristic-cache-validity-audit, `playground-binary-in-key`; PLAYGROUND_RULES rule 9).

1. A resumed stage is only valid for the binaries it ran: rebuilding a tool the
   stage recorded in its BINARY_LEDGER must make the stage run again.
2. A cached dataset is only valid for the nosp_datagen build that generated it.

The engine under test is imported from NOSP_SHARED_DIR when set (used once to
red-prove these tests against a read-only `git show HEAD:` copy of the engine),
else from playground/_shared. Everything runs in a temp directory: fc.REPO,
fc.BIN and fc.OUTPUT are redirected, and no real binary is executed.
"""

import argparse
import importlib
import os
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SHARED_DIR = Path(os.environ.get("NOSP_SHARED_DIR", REPO_ROOT / "playground" / "_shared"))


def _load_engine():
    sys.path.insert(0, str(SHARED_DIR))
    for mod in ("flow_common", "pipeline"):
        sys.modules.pop(mod, None)
    fc = importlib.import_module("flow_common")
    pipeline = importlib.import_module("pipeline")
    return fc, pipeline


def _args(**kw):
    base = dict(quick=False, dataset=None, from_stage=None, only=None, force=False, list=False,
                describe_gate=False)
    base.update(kw)
    return argparse.Namespace(**base)


def test_rebuilt_binary_reruns_resumed_stage():
    fc, pipeline = _load_engine()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fc.REPO = root
        fc.OUTPUT = root / "_output"
        tool = root / "build" / "bin" / "nosp_fake_tool.exe"
        tool.parent.mkdir(parents=True)
        tool.write_bytes(b"build-1")
        idea = root / "playground" / "99_probe"
        (idea / "scripts").mkdir(parents=True)
        (idea / "scripts" / "run_flow.py").write_text("# probe flow\n")

        runs = []

        def measure(ctx):
            fc._record_binary(str(tool))  # what fc.run does before executing a tool
            runs.append(tool.read_bytes())
            return {"value": len(runs)}

        pipe = pipeline.Pipeline(idea, gate="probe", params=pipeline.Params(full={"n": 1}),
                                 stages=[pipeline.Stage("measure", measure)])
        pipe.run(_args())
        assert len(runs) == 1, runs
        pipe.run(_args())
        assert len(runs) == 1, "control: an unchanged binary must resume, not re-run"

        tool.write_bytes(b"build-2")   # the C++ tool was rebuilt
        fc._HASH_CACHE.clear()          # a new process would start with an empty cache
        pipe.run(_args())
        assert len(runs) == 2, "a stage whose recorded binary changed was resumed (stale output)"
        assert runs[-1] == b"build-2"


def test_dataset_cache_keyed_on_datagen_build():
    fc, _ = _load_engine()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fc.REPO = root
        fc.BIN = root / "build" / "bin"
        fc.BIN.mkdir(parents=True)
        exe = fc.BIN / "nosp_datagen.exe"
        exe.write_bytes(b"datagen-1")
        generated = []

        def fake_run(cmd, **_kw):
            out = Path(cmd[cmd.index("--out") + 1])
            out.write_bytes(b"dataset from " + exe.read_bytes())
            Path(str(out) + ".provenance.json").write_text('{"complete": true}')
            generated.append(exe.read_bytes())

        fc.run = fake_run
        out = root / "cache" / "bunny.nospds"
        kw = dict(views=1, radius_scales=None, rays=1, seed=1, log_dir=root)
        fc.ensure_dataset(out, **kw)
        fc.ensure_dataset(out, **kw)
        assert generated == [b"datagen-1"], "control: the same build must reuse the cache"

        exe.write_bytes(b"datagen-2")   # nosp_datagen was rebuilt
        fc.ensure_dataset(out, **kw)
        assert generated == [b"datagen-1", b"datagen-2"], \
            "a dataset made by an older nosp_datagen build was reused"
        assert out.read_bytes() == b"dataset from datagen-2"


if __name__ == "__main__":
    # Plain-Python runner so CTest (playground_binary_keys_lint) needs no pytest.
    failures = 0
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {name}: {exc}")
    print(f"playground_binary_keys: {len(tests)} tests, {failures} failures (engine: {SHARED_DIR})")
    sys.exit(1 if failures else 0)
