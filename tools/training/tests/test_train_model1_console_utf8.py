"""
Model 1 ONNX export survives a legacy (cp1252) console.

Backlog `train-model1-export-console-utf8`
(plan_train_model1_export_console_utf8.md): torch's ONNX exporter prints
non-cp1252 glyphs (U+2705) and used to abort `train_model1.py --out-onnx` with
UnicodeEncodeError unless PYTHONIOENCODING=utf-8 was set. `_harden_console()`
reconfigures stdout/stderr in `main()` only.

The subprocess legs run in parallel from one module fixture:
  cli_cp1252        real CLI, legacy encoding, hardened      -> exit 0
  wrap_utf8_hard    utf-8 mode, hardened                     -> ONNX hash H1
  wrap_utf8_plain   utf-8 mode, hardening disabled           -> ONNX hash H2 == H1
  wrap_cp1252_plain legacy encoding, hardening disabled      -> UnicodeEncodeError
  wrap_cp1252_hard  legacy encoding, real guard, probe      -> exit 0, probe in log
wrap_cp1252_plain is the negative control: without it a green cli_cp1252 would not
prove the hardening is what keeps the export alive. wrap_cp1252_hard shows, in a
subprocess, the real guard rescuing a non-cp1252 glyph on a legacy console, independent
of the torch version. The wrapper legs print their own U+2705 probe right where main()
calls the guard, so the controls hold whatever glyphs the installed torch exporter
prints (torch 2.8 prints none, 2.14 prints U+2705).
"""
from __future__ import annotations

import hashlib
import io
import os
import subprocess
import sys
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
TRAINING_DIR = TESTS_DIR.parent
REPO_ROOT = TRAINING_DIR.parent.parent

for p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

CLI = TRAINING_DIR / "train_model1.py"
SMOKE_ARGS = ("--synthetic", "--epochs", "1")

# Imports the module (so `_harden_console` can be swapped) and runs main().
# Every hashed leg goes through this wrapper so the exporter's node namespace
# metadata (`train_model1._ExportWrapper` vs `__main__._ExportWrapper`) is equal.
# `probe` runs in the guard's slot inside main(): it applies the real guard in
# 'hard' mode, then prints a non-cp1252 glyph the test itself controls.
_WRAPPER = (
    "import sys; sys.path.insert(0, sys.argv[1]); import train_model1 as t\n"
    "hard = sys.argv[2] == 'hard'; guard = t._harden_console\n"
    "def probe():\n"
    "    if hard: guard()\n"
    "    print('\\u2705 control')\n"
    "t._harden_console = probe\n"
    "sys.argv = ['train_model1.py'] + sys.argv[3:]; t.main()\n"
)


def _env(utf8: bool) -> dict:
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONIOENCODING", "PYTHONUTF8", "PYTHONLEGACYWINDOWSSTDIO")}
    if utf8:
        env["PYTHONIOENCODING"] = "utf-8"
    return env


def _utf8_flag(utf8: bool) -> list:
    return ["-X", "utf8=1" if utf8 else "utf8=0"]


@pytest.fixture(scope="module")
def legs(tmp_path_factory):
    out = tmp_path_factory.mktemp("console_utf8")
    specs = {
        "cli_cp1252": (False, [str(CLI)]),
        "wrap_utf8_hard": (True, ["-c", _WRAPPER, str(TRAINING_DIR), "hard"]),
        "wrap_utf8_plain": (True, ["-c", _WRAPPER, str(TRAINING_DIR), "plain"]),
        "wrap_cp1252_plain": (False, ["-c", _WRAPPER, str(TRAINING_DIR), "plain"]),
        "wrap_cp1252_hard": (False, ["-c", _WRAPPER, str(TRAINING_DIR), "hard"]),
    }
    procs = {}
    for name, (utf8, cmd) in specs.items():
        onnx = out / f"{name}.onnx"
        procs[name] = (subprocess.Popen(
            [sys.executable, *_utf8_flag(utf8), *cmd, *SMOKE_ARGS, "--out-onnx", str(onnx)],
            cwd=str(TRAINING_DIR), env=_env(utf8),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT), onnx)
    results = {}
    for name, (proc, onnx) in procs.items():
        stdout, _ = proc.communicate(timeout=900)
        results[name] = (proc.returncode, stdout.decode("utf-8", errors="replace"), onnx)
    return results


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_harden_console_makes_legacy_stream_utf8(monkeypatch):
    from train_model1 import _harden_console

    buf = io.BytesIO()
    legacy = io.TextIOWrapper(buf, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", legacy)
    monkeypatch.setattr(sys, "stderr", legacy)
    with pytest.raises(UnicodeEncodeError):
        legacy.write("✅")
    _harden_console()
    legacy.write("✅")
    legacy.flush()
    assert sys.stdout.encoding.lower().replace("-", "") == "utf8"
    assert buf.getvalue() == "✅".encode("utf-8")


def test_import_leaves_stdout_encoding_unchanged():
    code = ("import sys; before = sys.stdout.encoding; import train_model1; "
            "print(before, sys.stdout.encoding)")
    proc = subprocess.run([sys.executable, *_utf8_flag(False), "-c", code],
                          cwd=str(TRAINING_DIR), env=_env(False),
                          capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, proc.stderr
    before, after = proc.stdout.split()[-2:]
    assert before == after, f"import changed stdout encoding {before} -> {after}"
    assert before.lower() != "utf-8", "control: the subprocess must start on a legacy encoding"


def test_cli_exports_on_legacy_console(legs):
    rc, log, onnx = legs["cli_cp1252"]
    assert rc == 0, log[-2000:]
    assert "UnicodeEncodeError" not in log
    assert "Exported ONNX model to:" in log, "control: the CLI must reach the export step"
    assert onnx.is_file()


def test_negative_control_unhardened_legacy_console_crashes(legs):
    rc, log, _ = legs["wrap_cp1252_plain"]
    assert rc != 0
    assert "UnicodeEncodeError" in log


def test_hard_guard_rescues_glyph_on_legacy_console(legs):
    rc, log, _ = legs["wrap_cp1252_hard"]
    assert rc == 0, log[-2000:]
    assert "UnicodeEncodeError" not in log
    assert "✅ control" in log, "control: the probe glyph must reach the log"


def test_export_bit_identical_with_and_without_hardening(legs):
    for name in ("wrap_utf8_hard", "wrap_utf8_plain"):
        rc, log, onnx = legs[name]
        assert rc == 0, f"{name}: {log[-2000:]}"
    assert _sha256(legs["wrap_utf8_hard"][2]) == _sha256(legs["wrap_utf8_plain"][2])
