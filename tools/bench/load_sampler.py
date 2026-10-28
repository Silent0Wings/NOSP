#!/usr/bin/env python3
"""Foreign CPU load sampler through ctypes (Windows): a drop-in alternative to
sample_load() / LoadMonitor() of preflight.py, which spawn PowerShell (~2.5 s of
one core per sample). Here one sample costs a few milliseconds of CPU.

Same sample format as the PowerShell sampler:
    {"utc": "...Z", "foreign_pct": float, "top": [{"name", "pid", "core_pct", "cmd"}, ...]}

Method, over a 2 s window (two readings, same as the PowerShell sampler):
- System busy time: GetSystemTimes (kernel + user - idle), all logical CPUs.
- Own time: GetProcessTimes summed over the process trees of the excluded roots.
- foreign_pct = (system busy - own) / (window * logical CPUs) * 100.
- top: per-process CPU-time deltas (Toolhelp snapshot + GetProcessTimes) of the
  processes outside the own trees, largest first. Command lines (NtQueryInformationProcess)
  are read for the top rows only.

Difference from the PowerShell sampler: foreign_pct is taken from the system-wide
busy time, so it also counts kernel work no readable process owns (DPC and interrupt
time, processes that cannot be opened). It reads a little higher there. The top list
is per process, as before. The deferred measurement run compares the two.

Python 3, STDLIB ONLY (ctypes). Windows.
"""

import ctypes
import ctypes.wintypes as wt
import os
import threading
import time
from datetime import datetime, timezone

WINDOW_S = 2.0
TOP_N = 5
CMD_MAX = 160  # characters, as in the PowerShell sampler

TH32CS_SNAPPROCESS = 0x2
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
ProcessCommandLineInformation = 60
MAX_PATH = 260
CMD_BUF_BYTES = 70000  # 32767 characters of UTF-16 plus the UNICODE_STRING header
_INVALID_HANDLE = ctypes.c_void_p(-1).value


class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wt.DWORD), ("dwHighDateTime", wt.DWORD)]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wt.DWORD),
                ("cntThreads", wt.DWORD), ("th32ParentProcessID", wt.DWORD),
                ("pcPriClassBase", wt.LONG), ("dwFlags", wt.DWORD), ("szExeFile", wt.WCHAR * MAX_PATH)]


class UNICODE_STRING(ctypes.Structure):
    _fields_ = [("Length", wt.USHORT), ("MaximumLength", wt.USHORT), ("Buffer", ctypes.c_void_p)]


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
ntdll = ctypes.WinDLL("ntdll")

kernel32.GetSystemTimes.argtypes = [ctypes.POINTER(FILETIME)] * 3
kernel32.GetSystemTimes.restype = wt.BOOL
kernel32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
kernel32.CreateToolhelp32Snapshot.restype = wt.HANDLE
kernel32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32FirstW.restype = wt.BOOL
kernel32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.restype = wt.BOOL
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.GetProcessTimes.argtypes = [wt.HANDLE] + [ctypes.POINTER(FILETIME)] * 4
kernel32.GetProcessTimes.restype = wt.BOOL
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.CloseHandle.restype = wt.BOOL
ntdll.NtQueryInformationProcess.argtypes = [wt.HANDLE, wt.ULONG, ctypes.c_void_p, wt.ULONG,
                                            ctypes.POINTER(wt.ULONG)]
ntdll.NtQueryInformationProcess.restype = wt.LONG  # NTSTATUS


def _ft(ft):
    """FILETIME as an integer in 100 ns units."""
    return (ft.dwHighDateTime << 32) | ft.dwLowDateTime


def _system_busy_100ns():
    """Busy time of all logical CPUs since boot (kernel time includes idle time)."""
    idle, kern, user = FILETIME(), FILETIME(), FILETIME()
    if not kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user)):
        raise ctypes.WinError(ctypes.get_last_error())
    return _ft(kern) + _ft(user) - _ft(idle)


def _processes():
    """{pid: (parent pid, executable name)} of every process, from one Toolhelp snapshot."""
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == _INVALID_HANDLE:
        raise ctypes.WinError(ctypes.get_last_error())
    procs = {}
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            procs[entry.th32ProcessID] = (entry.th32ParentProcessID, entry.szExeFile)
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return procs


def _process_cpu_100ns(pid):
    """Kernel + user CPU time of `pid` in 100 ns units, or None if it cannot be read."""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return None
    try:
        create, exit_, kern, user = FILETIME(), FILETIME(), FILETIME(), FILETIME()
        if not kernel32.GetProcessTimes(h, ctypes.byref(create), ctypes.byref(exit_),
                                        ctypes.byref(kern), ctypes.byref(user)):
            return None
        return _ft(kern) + _ft(user)
    finally:
        kernel32.CloseHandle(h)


def _cpu_times(procs):
    """{pid: CPU time in 100 ns} of every readable process in `procs` (System Idle skipped)."""
    out = {}
    for pid in procs:
        if pid == 0:
            continue
        t = _process_cpu_100ns(pid)
        if t is not None:
            out[pid] = t
    return out


def _command_line(pid):
    """Command line of `pid` (ProcessCommandLineInformation, Windows 8.1 and later), or None."""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return None
    try:
        buf = ctypes.create_string_buffer(CMD_BUF_BYTES)
        ret = wt.ULONG()
        status = ntdll.NtQueryInformationProcess(h, ProcessCommandLineInformation, buf, len(buf),
                                                 ctypes.byref(ret))
        if status != 0:
            return None
        # The buffer starts with a UNICODE_STRING whose Buffer points at the text inside buf.
        us = UNICODE_STRING.from_buffer(buf)
        if us.Length == 0 or not us.Buffer:
            return None
        return ctypes.wstring_at(us.Buffer, us.Length // 2)
    finally:
        kernel32.CloseHandle(h)


def _own_tree(roots, *snaps):
    """PIDs of the roots and all their descendants, parent edges taken from every snapshot."""
    kids = {}
    for snap in snaps:
        for pid, (ppid, _) in snap.items():
            kids.setdefault(ppid, set()).add(pid)
    own, stack = set(), list(roots)
    while stack:
        x = stack.pop()
        if x in own:
            continue
        own.add(x)
        stack.extend(kids.get(x, ()))
    return own


def _proc_name(exe):
    """Executable name without '.exe', as Get-Process ProcessName shows it."""
    return exe[:-4] if exe.lower().endswith(".exe") else exe


def sample_load(exclude_pids=None):
    """Foreign CPU load (% of all logical CPUs) over 2 s, plus the top foreign processes.
    Excludes the trees of `exclude_pids` (default: this process). Raises OSError."""
    roots = [int(p) for p in (exclude_pids or [os.getpid()])]
    before = _processes()
    busy0 = _system_busy_100ns()
    cpu0 = _cpu_times(before)
    t0 = time.monotonic()
    time.sleep(WINDOW_S)
    elapsed_ns = (time.monotonic() - t0) * 1e7
    busy1 = _system_busy_100ns()
    after = _processes()
    cpu1 = _cpu_times(after)
    own = _own_tree(roots, before, after)
    # A process that was not in the first snapshot was created inside the window, so its
    # whole CPU time counts (baseline 0).
    own_ns = sum(t - cpu0.get(pid, 0) for pid, t in cpu1.items() if pid in own)
    foreign_ns = max(0.0, (busy1 - busy0) - own_ns)
    foreign_pct = round(foreign_ns / (elapsed_ns * (os.cpu_count() or 1)) * 100, 1)

    rows = []
    for pid, t in cpu1.items():
        if pid in own or pid not in cpu0 or t <= cpu0[pid]:
            continue
        rows.append((t - cpu0[pid], pid))
    rows.sort(reverse=True)
    top = []
    for d, pid in rows[:TOP_N]:
        cmd = _command_line(pid)
        if cmd and len(cmd) > CMD_MAX:
            cmd = cmd[:CMD_MAX]
        top.append({"name": _proc_name(after[pid][1]), "pid": pid,
                    "core_pct": round(d / elapsed_ns * 100, 1), "cmd": cmd})
    return {"utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "foreign_pct": foreign_pct, "top": top}


class LoadMonitor:
    """Same contract as preflight.LoadMonitor (start / stop / samples / errors / duration_s),
    with the sampler injected. Samples every `interval` s, and once more at stop()."""

    def __init__(self, exclude_pids=None, interval=120.0, sampler=None):
        self.exclude = exclude_pids
        self.interval = interval
        self.sampler = sampler or sample_load
        self.samples, self.errors = [], []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _take(self, label):
        try:
            s = self.sampler(self.exclude)
            s["label"] = label
            self.samples.append(s)
        except (RuntimeError, ValueError, OSError) as e:
            self.errors.append(f"{label}: {e}")

    def _run(self):
        n = 0
        while not self._stop.wait(self.interval):
            n += 1
            self._take(f"during #{n}")

    def start(self):
        self._t0 = time.monotonic()
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        self._thread.join()
        self._take("end")
        self.duration_s = time.monotonic() - self._t0
        return self.samples
