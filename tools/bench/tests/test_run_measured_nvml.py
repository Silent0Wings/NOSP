"""
run_measured.py's GPU readings through NVML (ctypes) with the nvidia-smi fallback (owner request 2026-11-16).
A fake NVML library stands in for nvml.dll: the driver is never loaded and no GPU is read.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BENCH_DIR = Path(__file__).resolve().parents[1]
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

import run_measured  # noqa: E402


def _set(ref, value):
    ref._obj.value = value          # a ctypes.byref(...) argument: write through to the caller's variable
    return 0


class FakeNvml:
    """nvml.dll's entry points the reader calls; values and return codes are set per test."""

    def __init__(self, temp=71, sm=1695, bits=0x20, init_rc=0, fail=(), event_name=True):
        self.temp, self.sm, self.bits, self.init_rc, self.fail = temp, sm, bits, init_rc, set(fail)
        self.calls = []
        if event_name:
            self.nvmlDeviceGetCurrentClocksEventReasons = self._reasons
        else:
            self.nvmlDeviceGetCurrentClocksThrottleReasons = self._reasons

    def nvmlInit_v2(self):
        self.calls.append("init")
        return self.init_rc

    def nvmlDeviceGetHandleByIndex_v2(self, index, ref):
        assert index.value == 0
        return _set(ref, 1234)

    def nvmlDeviceGetTemperature(self, handle, sensor, ref):
        assert sensor.value == run_measured.NVML_TEMPERATURE_GPU
        return 999 if "temp" in self.fail else _set(ref, self.temp)

    def nvmlDeviceGetClockInfo(self, handle, kind, ref):
        assert kind.value == run_measured.NVML_CLOCK_SM
        return 999 if "sm" in self.fail else _set(ref, self.sm)

    def _reasons(self, handle, ref):
        return 999 if "bits" in self.fail else _set(ref, self.bits)

    def nvmlShutdown(self):
        self.calls.append("shutdown")
        return 0


def test_nvml_reading_has_the_nvidia_smi_shape():
    r = run_measured.Nvml(FakeNvml()).read()
    assert r["temp_c"] == 71.0 and r["sm_mhz"] == 1695.0 and r["reason_bits"] == 0x20
    assert r["reasons"] == "0x0000000000000020" and r["thermal_slowdown"]
    assert r["thermal_reasons"] == ["SW thermal slowdown"] and r["other_reasons"] == []
    assert r["source"] == "nvml" and r["fields"] == "nvml" and r["utc"]
    # same keys as a parsed nvidia-smi line, so the record and mark_samples read both alike
    smi = run_measured.thermal.parse_query("71, 0x20, 1695")
    assert set(smi) <= set(r)


def test_nvml_old_driver_name_and_partial_failures():
    r = run_measured.Nvml(FakeNvml(bits=0x4, event_name=False)).read()
    assert r["other_reasons"] == ["SW power cap"] and not r["thermal_slowdown"]
    r = run_measured.Nvml(FakeNvml(fail={"sm", "bits"})).read()
    assert r["temp_c"] == 71.0 and r["sm_mhz"] is None and r["reason_bits"] is None and r["reasons"] == "[N/A]"
    with pytest.raises(OSError):
        run_measured.Nvml(FakeNvml(fail={"temp", "sm", "bits"})).read()
    with pytest.raises(OSError, match="nvmlInit_v2"):
        run_measured.Nvml(FakeNvml(init_rc=9))


def test_reader_uses_nvml_and_records_the_source():
    lib = FakeNvml()
    smi = []
    rd = run_measured.GpuReader(loader=lambda: run_measured.Nvml(lib), fallback=lambda: smi.append(1))
    assert rd.describe()["source"] == "not read"
    assert rd()["source"] == "nvml" and rd()["temp_c"] == 71.0
    assert smi == [] and rd.describe() == {"source": "nvml", "readings": {"nvml": 2, "nvidia-smi": 0, "none": 0}}
    rd.close()
    assert lib.calls == ["init", "shutdown"]


def test_reader_falls_back_to_nvidia_smi():
    def no_nvml():
        raise OSError(r"C:\Windows\System32\nvml.dll: not found")

    rd = run_measured.GpuReader(loader=no_nvml, fallback=lambda: {"temp_c": 50.0, "thermal_slowdown": False})
    assert rd()["source"] == "nvidia-smi" and rd()["temp_c"] == 50.0
    d = rd.describe()
    assert d["source"] == "nvidia-smi" and d["readings"]["nvidia-smi"] == 2 and "not found" in d["nvml_error"]


def test_reader_falls_back_after_a_failed_nvml_reading():
    lib = FakeNvml()
    rd = run_measured.GpuReader(loader=lambda: run_measured.Nvml(lib), fallback=lambda: None)
    assert rd()["source"] == "nvml"
    lib.fail = {"temp", "sm", "bits"}
    assert rd() is None and rd() is None             # nvidia-smi gave nothing either: no reading, never a raise
    d = rd.describe()
    assert d["source"] == "nvml" and d["readings"] == {"nvml": 1, "nvidia-smi": 0, "none": 2}
    assert "reading failed" in d["nvml_error"] and lib.calls == ["init", "shutdown"]


def test_load_nvml_reports_every_attempt(tmp_path):
    with pytest.raises(OSError) as e:
        run_measured.load_nvml(paths=(str(tmp_path / "missing" / "nvml.dll"),))
    assert "not found" in str(e.value)


def test_record_lists_the_gpu_source(tmp_path):
    data = {"status": "VALID", "command": ["x"], "started_utc": "s", "ended_utc": "e", "duration_s": 1.0,
            "command_exit": 0, "record_only": True, "exit": 0, "facts_before": {}, "checks_before": [],
            "check_during": ("P4 load (during)", "PASS", "ok"),
            "samples": [{"label": "end", "utc": "u", "foreign_pct": 1.0, "processes": [],
                         "gpu": {"temp_c": 60.0, "sm_mhz": 1700.0, "reasons": "0x0", "source": "nvml"}}],
            "gpu_readings": {"source": "nvml", "readings": {"nvml": 1, "nvidia-smi": 0, "none": 0}}}
    orig = run_measured.preflight.markdown
    try:
        run_measured.preflight.markdown = lambda *a, **k: ""
        run_measured.write_record(tmp_path / "r.md", tmp_path / "r.json", data)
    finally:
        run_measured.preflight.markdown = orig
    assert "GPU readings from: nvml" in (tmp_path / "r.md").read_text(encoding="utf-8")
