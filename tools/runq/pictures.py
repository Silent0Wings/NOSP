#!/usr/bin/env python3
"""Screenshots of every run (owner rule 2026-11-21, PLAYGROUND_RULES.md section 17, owner_decisions 226-227).

Every run that draws anything gets pictures; the main session LOOKS at them and confirms; a result whose pictures
were not checked is not accepted (record_verdict.py and graduate_if_clean.py --apply refuse).

  python tools/runq/pictures.py grab (--pid N | --title T | --exe PATH [--args-json '["--mode","x"]']) [--out DIR]
                                     [--count 3] [--interval 1] [--run-dir RUN]
  python tools/runq/pictures.py grab-renderdoc --exe PATH [--args-json ...] --out DIR [--after-s 4] [--run-dir RUN]
  python tools/runq/pictures.py run <idea> [--mode quick|full]       (what lanes.py does after a measured window)
  python tools/runq/pictures.py list <run_dir>
  python tools/runq/pictures.py confirm <run_dir> --note "what was seen" [--bad]
  python tools/runq/pictures.py status <run_dir>   exit 0 checked and ok, 4 checked and bad, 3 unchecked, 2 none
  python tools/runq/pictures.py gate <idea> [--mode full] [--no-pictures-reason WHY]   exit 0 pass, 4 refused

pictures.json (schema 1) sits in the run folder; the PNGs in <run>/pictures/. Timing: nothing here runs inside a
measured window. The pictures are taken in an untimed pass right after it (lanes.py), never during.
Standard library only; PowerShell + Win32 (user32) and RenderDoc's qrenderdoc.exe --python are called by subprocess.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

REPO = Path(__file__).resolve().parents[2]
FILE_NAME = "pictures.json"
PICS_DIR = "pictures"
SCHEMA = 1
# The one place of the cut-over: a run that ENDED before this instant is never blocked by the pictures rule.
CUTOVER_UTC = "2026-11-21T11:00:00+00:00"
RENDERDOC_DIR = Path(r"C:\Program Files\RenderDoc")
HOW_WINDOW, HOW_RENDERDOC, HOW_OWN = "window grab", "renderdoc back buffer", "tool's own"
HOWS = (HOW_WINDOW, HOW_RENDERDOC, HOW_OWN)
SRC_EXT = (".cpp", ".cc", ".c", ".h", ".hpp", ".inc", ".inl")
RENDER_RE = re.compile(r"glfwCreateWindow|\bInitWindow\s*\(|glutCreateWindow|SDL_GL_CreateContext|wglCreateContext"
                       r"|eglCreateContext|SDL_CreateWindow")


# ----------------------------------------------------------------------------------------------------------------
# the file

def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def parse_utc(text) -> Optional[dt.datetime]:
    if not isinstance(text, str) or not text.strip():
        return None
    t = text.strip().replace("Z", "+00:00")
    try:
        d = dt.datetime.fromisoformat(t)
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def png_size(path: Path) -> Optional[Tuple[int, int]]:
    """(width, height) from the PNG header; None when the file is not a PNG."""
    try:
        with open(path, "rb") as f:
            head = f.read(24)
    except OSError:
        return None
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def new_record(renders: bool, rule: str, reason: Optional[str] = None) -> dict:
    return {"schema": SCHEMA, "renders": bool(renders), "renders_rule": rule, "created_utc": utc_now(),
            "reason": reason, "pictures": [], "checked": None, "override": None}


def path_of(run_dir: Path) -> Path:
    return Path(run_dir) / FILE_NAME


def load(run_dir: Path) -> Optional[dict]:
    """The parsed pictures.json of a run folder; None when there is none; ValueError when it is not valid."""
    p = path_of(run_dir)
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ValueError(f"{p} does not parse: {e}")
    problems = validate(data)
    if problems:
        raise ValueError(f"{p} is invalid: " + "; ".join(problems))
    return data


def save(run_dir: Path, rec: dict) -> Path:
    p = path_of(run_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def validate(rec) -> List[str]:
    if not isinstance(rec, dict):
        return ["not a JSON object"]
    out = []
    if rec.get("schema") != SCHEMA:
        out.append(f"schema is {rec.get('schema')!r}, not {SCHEMA}")
    if not isinstance(rec.get("renders"), bool):
        out.append("renders is not true/false")
    if not isinstance(rec.get("pictures"), list):
        out.append("pictures is not a list")
        return out
    for i, p in enumerate(rec["pictures"]):
        if not isinstance(p, dict):
            out.append(f"pictures[{i}] is not an object")
            continue
        for k in ("path", "sha256", "how"):
            if not isinstance(p.get(k), str) or not p[k]:
                out.append(f"pictures[{i}].{k} missing")
        if p.get("how") not in HOWS:
            out.append(f"pictures[{i}].how {p.get('how')!r} is not one of {list(HOWS)}")
    chk = rec.get("checked")
    if chk is not None and not (isinstance(chk, dict) and isinstance(chk.get("ok"), bool)):
        out.append("checked is neither null nor {by, when, ok, note}")
    return out


def picture_entry(run_dir: Path, png: Path, how: str, at: str, blank: Optional[bool] = None,
                  detail: Optional[str] = None) -> dict:
    """One list row for a PNG that lies inside the run folder."""
    run_dir, png = Path(run_dir), Path(png)
    size = png_size(png)
    e = {"path": png.resolve().relative_to(run_dir.resolve()).as_posix(), "sha256": sha256_file(png), "how": how,
         "at": at, "width": size[0] if size else None, "height": size[1] if size else None,
         "bytes": png.stat().st_size}
    if blank is not None:
        e["blank"] = bool(blank)
    if detail:
        e["detail"] = detail
    return e


def write_pictures(run_dir: Path, renders: bool, rule: str, entries: List[dict], reason: Optional[str] = None) -> dict:
    """Writes a fresh pictures.json (a new run: unchecked, no override)."""
    rec = new_record(renders, rule, reason)
    rec["pictures"] = entries
    save(run_dir, rec)
    return rec


def add_pictures(run_dir: Path, entries: List[dict], renders: bool = True, rule: str = "added by hand") -> dict:
    rec = load(run_dir) or new_record(renders, rule)
    have = {p["path"] for p in rec["pictures"]}
    rec["pictures"] += [e for e in entries if e["path"] not in have]
    rec["checked"] = None                 # a changed picture set is not the one that was looked at
    save(run_dir, rec)
    return rec


def confirm(run_dir: Path, note: str, ok: bool = True, by: str = "main session") -> dict:
    """The main session's check: it has opened the PNGs and says what it saw. ok False = the picture is wrong."""
    rec = load(run_dir)
    if rec is None or not rec["pictures"]:
        raise ValueError(f"no pictures in {run_dir}: nothing to confirm")
    if not str(note).strip():
        raise ValueError("a confirmation needs a note saying what was seen")
    missing = [p["path"] for p in rec["pictures"] if not (Path(run_dir) / p["path"]).is_file()]
    if missing:
        raise ValueError(f"picture file(s) missing from {run_dir}: {', '.join(missing)}")
    changed = [p["path"] for p in rec["pictures"] if sha256_file(Path(run_dir) / p["path"]) != p["sha256"]]
    if changed:
        raise ValueError(f"picture file(s) changed since they were taken: {', '.join(changed)}")
    rec["checked"] = {"by": by, "when": utc_now(), "ok": bool(ok), "note": str(note).strip()}
    save(run_dir, rec)
    return rec


def status(run_dir: Path) -> Tuple[int, str]:
    """(code, text): 0 checked and ok, 4 checked and bad, 3 pictures exist but are unchecked, 2 no pictures."""
    rec = load(run_dir)
    if rec is None:
        return 2, f"no {FILE_NAME} in {run_dir}"
    if not rec["pictures"]:
        why = rec.get("reason") or "no reason written"
        return 2, f"no pictures ({why})" + ("; the idea does not render" if rec["renders"] is False else "")
    chk = rec.get("checked")
    if not chk:
        return 3, f"{len(rec['pictures'])} picture(s), unchecked"
    if chk["ok"]:
        return 0, f"{len(rec['pictures'])} picture(s), checked ok: {chk.get('note', '')}"
    return 4, f"{len(rec['pictures'])} picture(s), checked BAD: {chk.get('note', '')}"


# ----------------------------------------------------------------------------------------------------------------
# does the idea render?

def configs_renders(idea_dir: Path) -> Tuple[Optional[bool], str]:
    """The optional key "renders" (true/false) at the top of the idea's configs/*.json."""
    found: List[Tuple[str, bool]] = []
    for c in sorted((idea_dir / "configs").glob("*.json")):
        try:
            d = json.loads(c.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and isinstance(d.get("renders"), bool):
            found.append((c.name, d["renders"]))
    if not found:
        return None, ""
    yes = [n for n, v in found if v]
    if yes:
        return True, f'configs/{yes[0]} says "renders": true'
    return False, f'configs/{found[0][0]} says "renders": false'


def renders_decision(idea_dir: Path) -> Tuple[bool, str]:
    """(renders, the rule that decided): the config key first; else the heuristic: the idea's cpp/ sources call
    glfwCreateWindow / InitWindow / an OpenGL context creation."""
    v, rule = configs_renders(Path(idea_dir))
    if v is not None:
        return v, rule
    cpp = Path(idea_dir) / "cpp"
    if cpp.is_dir():
        for f in sorted(cpp.rglob("*")):
            if f.suffix.lower() in SRC_EXT and f.is_file():
                try:
                    m = RENDER_RE.search(f.read_text(encoding="utf-8", errors="replace"))
                except OSError:
                    continue
                if m:
                    return True, f"heuristic: {f.relative_to(idea_dir).as_posix()} calls {m.group(0).strip('( ')}"
    return False, "heuristic: no window or OpenGL context call in cpp/ (or no cpp/ folder)"


# ----------------------------------------------------------------------------------------------------------------
# the gate (record_verdict.py and graduate_if_clean.py)

def run_end(run_dir: Path) -> Optional[dt.datetime]:
    """When the run ended: verdict.json finished_utc, else that file's modification time."""
    v = Path(run_dir) / "verdict.json"
    if not v.is_file():
        return None
    try:
        d = parse_utc(json.loads(v.read_text(encoding="utf-8")).get("finished_utc"))
    except (OSError, ValueError, AttributeError):
        d = None
    if d is not None:
        return d
    return dt.datetime.fromtimestamp(v.stat().st_mtime, dt.timezone.utc)


@dataclass
class Gate:
    ok: bool
    text: str
    override_used: bool = False


def gate(repo: Path, idea: str, mode: str = "full", override_reason: Optional[str] = None) -> Gate:
    """Pass or refuse for the run folder playground/_output/<idea>/<mode>. Old runs (ended before CUTOVER_UTC) pass."""
    run_dir = Path(repo) / "playground" / "_output" / idea / mode
    end = run_end(run_dir)
    if end is not None and end < parse_utc(CUTOVER_UTC):
        return Gate(True, f"pictures: {idea} {mode} ended before the cut-over {CUTOVER_UTC}: not required")
    try:
        rec = load(run_dir)
    except ValueError as e:
        rec, bad = None, str(e)
    else:
        bad = ""
    if rec is not None and rec["renders"] is False:
        return Gate(True, f"pictures: {idea} {mode}: the idea does not render ({rec.get('renders_rule')})")
    if rec is None and not bad:
        renders, rule = renders_decision(Path(repo) / "playground" / idea)
        if not renders:
            return Gate(True, f"pictures: {idea} {mode}: the idea does not render ({rule})")
    code, text = status(run_dir) if not bad else (2, bad)
    if code == 0:
        return Gate(True, f"pictures: {idea} {mode}: {text}")
    todo = {3: f"open the PNGs in {run_dir / PICS_DIR} and run: python tools/runq/pictures.py confirm {run_dir} "
               f'--note "what was seen"  (add --bad when the picture is wrong)',
            4: f"the pictures were found BAD: fix the cause and take new pictures (python tools/runq/pictures.py run "
               f"{idea} --mode {mode}), or look again and confirm",
            2: f"no pictures: take them with python tools/runq/pictures.py run {idea} --mode {mode} "
               f"or grab ...; the main session can pass --no-pictures-reason WHY"}[code]
    if override_reason and override_reason.strip():
        return Gate(True, f"pictures: {idea} {mode} not accepted ({text}); OVERRIDE by --no-pictures-reason: "
                          f"{override_reason.strip()}", True)
    return Gate(False, f"pictures: REFUSED {idea} {mode}, run folder {run_dir}: {text}. To do: {todo}")


def record_override(repo: Path, idea: str, mode: str, reason: str) -> Path:
    """Writes the --no-pictures-reason into the run's pictures.json (made when absent)."""
    run_dir = Path(repo) / "playground" / "_output" / idea / mode
    rec = load(run_dir)
    if rec is None:
        renders, rule = renders_decision(Path(repo) / "playground" / idea)
        rec = new_record(renders, rule, "no pictures taken")
    rec["override"] = {"by": "main session", "when": utc_now(), "reason": reason.strip()}
    return save(run_dir, rec)


# ----------------------------------------------------------------------------------------------------------------
# window grab (PowerShell + user32)

PS_GRAB = r'''
param([string]$Out, [int]$Count, [double]$Interval, [int]$ProcId, [string]$Title, [double]$WaitS, [string]$Prefix)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition @"
using System; using System.Runtime.InteropServices; using System.Text; using System.Collections.Generic;
public class NospWin {
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc p, IntPtr l);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  public static List<IntPtr> All() {
    List<IntPtr> l = new List<IntPtr>();
    EnumWindows(delegate(IntPtr h, IntPtr p) { l.Add(h); return true; }, IntPtr.Zero);
    return l;
  }
  public static string TitleOf(IntPtr h) { StringBuilder s = new StringBuilder(512); GetWindowText(h, s, 512); return s.ToString(); }
  public static uint PidOf(IntPtr h) { uint p; GetWindowThreadProcessId(h, out p); return p; }
}
"@
[void][NospWin]::SetProcessDPIAware()
function Find-Win {
  $best = [IntPtr]::Zero; $area = 0
  foreach ($h in [NospWin]::All()) {
    if (-not [NospWin]::IsWindowVisible($h)) { continue }
    if ($ProcId -gt 0 -and [NospWin]::PidOf($h) -ne $ProcId) { continue }
    if ($Title -ne "" -and ([NospWin]::TitleOf($h)).ToLower().IndexOf($Title.ToLower()) -lt 0) { continue }
    $r = New-Object NospWin+RECT
    [void][NospWin]::GetWindowRect($h, [ref]$r)
    $a = ($r.R - $r.L) * ($r.B - $r.T)
    if ($a -gt 10000 -and $a -gt $area) { $best = $h; $area = $a }
  }
  return $best
}
function Is-Blank([System.Drawing.Bitmap]$b) {
  $min = 999; $max = -1
  for ($i = 0; $i -lt 24; $i++) { for ($j = 0; $j -lt 24; $j++) {
    $x = [int](($b.Width - 1) * $i / 23); $y = [int](($b.Height - 1) * $j / 23)
    $c = $b.GetPixel($x, $y); $l = ($c.R + $c.G + $c.B) / 3
    if ($l -lt $min) { $min = $l }; if ($l -gt $max) { $max = $l } } }
  return (($max - $min) -lt 3)
}
$h = [IntPtr]::Zero
$end = (Get-Date).AddSeconds($WaitS)
while ((Get-Date) -lt $end) { $h = Find-Win; if ($h -ne [IntPtr]::Zero) { break }; Start-Sleep -Milliseconds 250 }
if ($h -eq [IntPtr]::Zero) { Write-Output "ERR|no visible window found within $WaitS s"; exit 3 }
New-Item -ItemType Directory -Force -Path $Out | Out-Null
for ($n = 1; $n -le $Count; $n++) {
  $h = Find-Win
  if ($h -eq [IntPtr]::Zero) { Write-Output "ERR|the window went away before picture $n"; exit 3 }
  if ([NospWin]::IsIconic($h)) { [void][NospWin]::ShowWindow($h, 9) }
  $r = New-Object NospWin+RECT
  [void][NospWin]::GetWindowRect($h, [ref]$r)
  $w = $r.R - $r.L; $hh = $r.B - $r.T
  $method = "PrintWindow"
  $bmp = New-Object System.Drawing.Bitmap $w, $hh
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $dc = $g.GetHdc()
  [void][NospWin]::PrintWindow($h, $dc, 2)
  $g.ReleaseHdc($dc); $g.Dispose()
  if (Is-Blank $bmp) {
    $bmp.Dispose()
    [void][NospWin]::SetForegroundWindow($h); Start-Sleep -Milliseconds 300
    [void][NospWin]::GetWindowRect($h, [ref]$r)
    $w = $r.R - $r.L; $hh = $r.B - $r.T
    $bmp = New-Object System.Drawing.Bitmap $w, $hh
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($r.L, $r.T, 0, 0, (New-Object System.Drawing.Size $w, $hh))
    $g.Dispose()
    $method = "screen region"
  }
  $blank = Is-Blank $bmp
  $file = Join-Path $Out ("{0}{1:00}.png" -f $Prefix, $n)
  $bmp.Save($file, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
  Write-Output ("PIC|{0}|{1}|{2}|{3}|{4}" -f $file, $method, $w, $hh, $blank)
  if ($n -lt $Count) { Start-Sleep -Milliseconds ([int]($Interval * 1000)) }
}
'''


def run_powershell_script(script: str, args: List[str], timeout: float) -> Tuple[int, str]:
    d = Path(tempfile.mkdtemp(prefix="nosp_pics_"))
    f = d / "grab.ps1"
    f.write_text(script, encoding="utf-8-sig")
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(f)] + args,
                           capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "powershell timed out"
    finally:
        try:
            f.unlink()
            d.rmdir()
        except OSError:
            pass


def parse_grab_output(text: str) -> Tuple[List[dict], str]:
    pics, err = [], ""
    for line in text.splitlines():
        parts = line.strip().split("|")
        if parts[0] == "PIC" and len(parts) == 6:
            pics.append({"path": Path(parts[1]), "method": parts[2], "width": int(parts[3]), "height": int(parts[4]),
                         "blank": parts[5].strip().lower() == "true"})
        elif parts[0] == "ERR":
            err = "|".join(parts[1:])
    return pics, err


def grab(out_dir: Path, count: int = 3, interval: float = 1.0, pid: Optional[int] = None, title: str = "",
         wait_s: float = 15.0, prefix: str = "window_",
         runner: Callable[[str, List[str], float], Tuple[int, str]] = run_powershell_script) -> Tuple[List[dict], str]:
    """Pictures of the window of a running process (PID) or window title: PrintWindow, and when that comes out
    uniform (OpenGL windows often do) a screen-region copy. Returns ([{path, method, width, height, blank}], error)."""
    if not pid and not title:
        raise ValueError("grab needs a pid or a window title")
    args = ["-Out", str(out_dir), "-Count", str(count), "-Interval", str(interval), "-ProcId", str(pid or 0),
            "-Title", title or "", "-WaitS", str(wait_s), "-Prefix", prefix]
    rc, out = runner(PS_GRAB, args, wait_s + count * (interval + 5) + 60)
    pics, err = parse_grab_output(out)
    if not pics and not err:
        err = f"grab script exit {rc}: {out.strip()[-300:] or 'no output'}"
    return pics, err


# ----------------------------------------------------------------------------------------------------------------
# RenderDoc: qrenderdoc.exe --python <script> (the module `renderdoc` exists only inside qrenderdoc)

RD_SCRIPT = r'''
# Run by: qrenderdoc.exe --python this_file. Environment: RDG_EXE, RDG_ARGS (json list), RDG_CWD, RDG_AFTER_S,
# RDG_PNG, RDG_RDC, RDG_RESULT, RDG_WORK, RDG_WAIT_S.
import os, sys, time, json, traceback
import renderdoc as rd
E = os.environ
res = {"ok": False}

class Stop(BaseException):
    pass

def done():
    raise Stop()

def finish():
    # write the result, then leave qrenderdoc cleanly (it saves its settings on a normal close; never killed here)
    with open(E["RDG_RESULT"], "w") as f:
        json.dump(res, f)
    try:
        from PySide2 import QtWidgets
        QtWidgets.QApplication.closeAllWindows()
        QtWidgets.QApplication.quit()
    except Exception:
        pass

def drain(tc, secs, want):
    end = time.time() + secs
    got = None
    while time.time() < end:
        m = tc.ReceiveMessage(None)
        if m.type == want:
            return m
        if m.type == rd.TargetControlMessageType.Disconnected:
            return None
        if m.type == rd.TargetControlMessageType.Noop:
            time.sleep(0.05)
    return got

def last_draw(acts):
    best = None
    for a in acts:
        if a.flags & rd.ActionFlags.Drawcall:
            best = a
        c = last_draw(a.children)
        if c is not None:
            best = c
    return best

try:
    os.makedirs(E["RDG_WORK"], exist_ok=True)
    args = json.loads(E.get("RDG_ARGS", "[]"))
    cmdline = " ".join('"%s"' % a if " " in a else a for a in args)
    r = rd.ExecuteAndInject(E["RDG_EXE"], E["RDG_CWD"], cmdline, [], os.path.join(E["RDG_WORK"], "inject"),
                            rd.CaptureOptions(), False)
    res["inject"] = str(r.result)
    if r.ident == 0:
        res["error"] = "RenderDoc could not inject into the tool (%s, ident %s)" % (r.result, r.ident); done()
    time.sleep(float(E.get("RDG_AFTER_S", "4")))
    tc = rd.CreateTargetControl("", r.ident, "nosp_pictures", True)
    if tc is None:
        res["error"] = "no target control connection (the tool may have exited already)"; done()
    res["target_pid"] = tc.GetPID()
    tc.TriggerCapture(1)
    m = drain(tc, float(E.get("RDG_WAIT_S", "15")), rd.TargetControlMessageType.NewCapture)
    if m is None:
        res["error"] = "no frame was presented (no swap-buffers call) within the wait: the tool draws offscreen or exited"
        tc.Shutdown(); done()
    cap = m.newCapture
    res["frame"] = cap.frameNumber
    tc.CopyCapture(cap.captureId, E["RDG_RDC"])
    if drain(tc, 20, rd.TargetControlMessageType.CaptureCopied) is None:
        res["error"] = "the capture was not copied"; tc.Shutdown(); done()
    tc.Shutdown()
    cf = rd.OpenCaptureFile()
    if cf.OpenFile(E["RDG_RDC"], "", None) != rd.ResultCode.Succeeded:
        res["error"] = "cannot open the capture"; done()
    st, ctl = cf.OpenCapture(rd.ReplayOptions(), None)
    if st != rd.ResultCode.Succeeded:
        res["error"] = "cannot replay the capture"; done()
    la = last_draw(ctl.GetRootActions())
    if la is None:
        res["error"] = "the captured frame has no draw call"; done()
    texs = {t.resourceId: t for t in ctl.GetTextures()}
    swap = [t for t in texs.values() if t.creationFlags & rd.TextureCategory.SwapBuffer]
    ctl.SetFrameEvent(la.eventId, True)
    rid, how = None, ""
    if swap:
        rid, how = swap[0].resourceId, "swap chain texture"
    else:
        cts = ctl.GetPipelineState().GetOutputTargets()
        if cts:
            rid, how = cts[0].resource, "colour target 0 of the last draw"
    if rid is None:
        res["error"] = "no colour target found"; done()
    ts = rd.TextureSave()
    ts.resourceId = rid
    ts.destType = rd.FileType.PNG
    ts.alpha = rd.AlphaMapping.Discard
    ts.mip = 0
    ts.slice.sliceIndex = 0
    ctl.SaveTexture(ts, E["RDG_PNG"])
    res.update(ok=os.path.isfile(E["RDG_PNG"]), source=how, draws="last draw event %d" % la.eventId)
    ctl.Shutdown(); cf.Shutdown()
except Stop:
    pass
except Exception:
    res["error"] = traceback.format_exc()[-800:]
finish()
'''


def analytics_warning() -> Optional[str]:
    """Warns (never changes the file) when RenderDoc's analytics opt-out is not set: its dialog would pop up."""
    cfg = Path(os.environ.get("APPDATA", "")) / "qrenderdoc" / "UI.config"
    try:
        # read through cmd, not open(): a Microsoft Store Python sees a private copy of AppData\Roaming
        r = subprocess.run(["cmd", "/c", "type", str(cfg)], capture_output=True, text=True, timeout=20)
        data = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if isinstance(data, dict) and data.get("Analytics_TotalOptOut") is False:
        msg = f"WARNING: {cfg} has Analytics_TotalOptOut false: RenderDoc may show its analytics dialog (owner's setting, not changed here; a Microsoft Store Python may see a private copy of AppData)"
        print(msg, file=sys.stderr)
        return msg
    return None


def kill_tree(pid: int) -> None:
    if pid and pid > 0:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)


def grab_renderdoc(exe: Path, out_png: Path, args: Optional[List[str]] = None, cwd: Optional[Path] = None,
                   after_s: float = 4.0, wait_s: float = 15.0, timeout: float = 120.0,
                   qrenderdoc: Optional[Path] = None, keep_rdc: bool = False) -> Tuple[Optional[dict], str]:
    """Starts exe under RenderDoc, triggers a capture of the next presented frame after `after_s` seconds, opens it and
    saves the back buffer of its last present as a PNG. Returns ({frame, source, rdc?}, error). Needs a tool that
    presents (swap buffers); a tool that draws offscreen only gives the error text."""
    qr = Path(qrenderdoc) if qrenderdoc else RENDERDOC_DIR / "qrenderdoc.exe"
    if not qr.is_file():
        return None, f"RenderDoc not found at {qr}"
    exe = Path(exe).resolve()
    if not exe.is_file():
        return None, f"tool not found: {exe}"
    out_png = Path(out_png).resolve()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    analytics_warning()
    work = Path(tempfile.mkdtemp(prefix="nosp_rd_"))
    script = work / "rd_grab.py"
    script.write_text(RD_SCRIPT, encoding="utf-8")
    result = work / "result.json"
    rdc = out_png.with_suffix(".rdc") if keep_rdc else work / "frame.rdc"
    env = {**os.environ, "RDG_EXE": str(exe), "RDG_ARGS": json.dumps(list(args or [])),
           "RDG_CWD": str(cwd or exe.parent), "RDG_AFTER_S": str(after_s), "RDG_WAIT_S": str(wait_s),
           "RDG_PNG": str(out_png), "RDG_RDC": str(rdc), "RDG_RESULT": str(result), "RDG_WORK": str(work)}
    kw = {}
    if hasattr(subprocess, "STARTUPINFO"):   # minimized, no focus (SW_SHOWMINNOACTIVE): never in front of the owner
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 7
        kw["startupinfo"] = si
    p = subprocess.Popen([str(qr), "--python", str(script)], env=env, cwd=str(work),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
    res: Optional[dict] = None
    t0 = time.time()
    try:
        while time.time() - t0 < timeout:
            if result.is_file():
                try:
                    res = json.loads(result.read_text(encoding="utf-8"))
                    break
                except ValueError:
                    pass                      # half written
            if p.poll() is not None and not result.is_file():
                break
            time.sleep(0.5)
    finally:
        pid = (res or {}).get("target_pid")
        if isinstance(pid, int):
            kill_tree(pid)
        try:
            p.wait(timeout=45)            # qrenderdoc closes itself (clean exit, saves its settings)
        except subprocess.TimeoutExpired:
            kill_tree(p.pid)              # last resort only
    for f in (script, result, work / "frame.rdc"):
        try:
            f.unlink()
        except OSError:
            pass
    try:
        for f in work.glob("*"):
            if f.is_file():
                f.unlink()
        work.rmdir()
    except OSError:
        pass
    if res is None:
        return None, f"RenderDoc gave no result within {timeout:g} s"
    if not res.get("ok") or not out_png.is_file():
        return None, str(res.get("error") or "no picture written")
    info = {"frame": res.get("frame"), "source": res.get("source", ""), "detail": res.get("draws", "")}
    if keep_rdc:
        info["rdc"] = str(rdc)
    return info, ""


# ----------------------------------------------------------------------------------------------------------------
# one tool, one run folder

@dataclass
class Outcome:
    renders: bool
    rule: str
    mode: str = ""                       # "window grab" / "renderdoc back buffer" / ""
    files: List[Path] = field(default_factory=list)
    reason: str = ""


def tool_of(repo: Path, idea_dir: Path) -> Tuple[Optional[Path], List[str], str, str]:
    """(exe, args, preferred mode, why): the idea's tool and the arguments that make it draw. An idea can declare
    "pictures": {"exe": ..., "args": [...], "mode": "window"|"renderdoc"|"none", "reason": ...} in a config;
    else its config "tool" and, when its sources have a selfcheck mode, ["--mode", "selfcheck"]."""
    for c in sorted((idea_dir / "configs").glob("*.json")):
        try:
            d = json.loads(c.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict):
            continue
        decl = d.get("pictures")
        if isinstance(decl, dict):
            if decl.get("mode") == "none":
                return None, [], "none", str(decl.get("reason") or "the idea declares no pictures possible")
            exe = decl.get("exe") or d.get("tool")
            if exe:
                return Path(repo) / exe, [str(a) for a in decl.get("args", [])], str(decl.get("mode") or ""), ""
        if isinstance(d.get("tool"), str):
            args: List[str] = []
            for f in (idea_dir / "cpp").rglob("*.cpp") if (idea_dir / "cpp").is_dir() else []:
                try:
                    if "selfcheck" in f.read_text(encoding="utf-8", errors="replace"):
                        args = ["--mode", "selfcheck"]
                        break
                except OSError:
                    continue
            return Path(repo) / d["tool"], args, "", ""
    return None, [], "", "no tool path in the idea's configs and no \"pictures\" declaration"


def _start(exe: Path, args: List[str]) -> subprocess.Popen:
    return subprocess.Popen([str(exe)] + args, cwd=str(exe.parent), stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)


def capture_for_run(repo: Path, idea: str, mode: str, count: int = 3, interval: float = 1.0) -> Outcome:
    """The untimed pictures pass of one finished run (called by lanes.py AFTER the measured window): decides whether
    the idea renders, takes pictures (a: window grab of the tool, b: RenderDoc back buffer, c: none with a reason),
    and writes pictures.json. Never writes into a run folder that does not exist."""
    repo = Path(repo)
    idea_dir = repo / "playground" / idea
    run_dir = repo / "playground" / "_output" / idea / mode
    renders, rule = renders_decision(idea_dir)
    out = Outcome(renders, rule)
    if not renders:
        if run_dir.is_dir():
            write_pictures(run_dir, False, rule, [])
        return out
    if not run_dir.is_dir():
        out.reason = f"no run folder {run_dir}"
        return out
    pics_dir = run_dir / PICS_DIR
    exe, args, prefer, why = tool_of(repo, idea_dir)

    def finish(entries: List[dict], how: str, reason: str) -> Outcome:
        write_pictures(run_dir, True, rule, entries, reason or None)
        out.mode, out.files, out.reason = how if entries else "", [run_dir / e["path"] for e in entries], reason
        return out

    if exe is None or not exe.is_file():
        return finish([], "", why or f"the idea's tool is not built: {exe}")
    if prefer == "none":
        return finish([], "", why)
    notes: List[str] = []
    blank_entries: List[dict] = []
    if prefer in ("", "window"):
        proc = _start(exe, args)
        try:
            pics, err = grab(pics_dir, count, interval, pid=proc.pid, wait_s=10.0, prefix="window_")
        finally:
            kill_tree(proc.pid)
        good = [p for p in pics if not p["blank"]]
        if good:
            ents = [picture_entry(run_dir, p["path"], HOW_WINDOW, f"t={i * interval:g} s after the first picture",
                                  p["blank"], p["method"]) for i, p in enumerate(good)]
            return finish(ents, HOW_WINDOW, "")
        notes.append("window grab: " + (err or "every picture was one flat colour"))
        blank_entries = [picture_entry(run_dir, p["path"], HOW_WINDOW, "blank", True, p["method"]) for p in pics]
    if prefer in ("", "renderdoc", "window"):
        png = pics_dir / "renderdoc_01.png"
        info, err = grab_renderdoc(exe, png, args, exe.parent)
        if info:
            e = picture_entry(run_dir, png, HOW_RENDERDOC, f"frame {info.get('frame')}", False, info.get("source"))
            return finish([e], HOW_RENDERDOC, "")
        notes.append("renderdoc: " + err)
    return finish(blank_entries, HOW_WINDOW if blank_entries else "", "; ".join(notes))


# ----------------------------------------------------------------------------------------------------------------
# command line

def _args_json(text: Optional[str]) -> List[str]:
    return [str(x) for x in json.loads(text)] if text else []


def cmd_grab(a) -> int:
    run_dir = Path(a.run_dir) if a.run_dir else None
    out = Path(a.out) if a.out else (run_dir / PICS_DIR if run_dir else Path.cwd() / "pictures_out")
    proc = None
    try:
        pid = a.pid
        if a.exe:
            proc = _start(Path(a.exe), _args_json(a.args_json))
            pid = proc.pid
        pics, err = grab(out, a.count, a.interval, pid=pid, title=a.title or "", wait_s=a.wait, prefix=a.prefix)
    finally:
        if proc is not None:
            kill_tree(proc.pid)
    for p in pics:
        print(f"{p['path']}  {p['width']}x{p['height']}  {p['method']}" + ("  BLANK (one flat colour)" if p["blank"] else ""))
    if err:
        print(f"grab: {err}")
    if run_dir is not None and pics:
        ents = [picture_entry(run_dir, p["path"], HOW_WINDOW, f"picture {i + 1}", p["blank"], p["method"])
                for i, p in enumerate(pics)]
        add_pictures(run_dir, ents)
    return 0 if pics and not err else 3


def cmd_grab_renderdoc(a) -> int:
    run_dir = Path(a.run_dir) if a.run_dir else None
    out = Path(a.out) if a.out else (run_dir / PICS_DIR if run_dir else Path.cwd() / "pictures_out")
    png = out / a.name
    info, err = grab_renderdoc(Path(a.exe), png, _args_json(a.args_json), after_s=a.after_s, keep_rdc=a.keep_rdc)
    if not info:
        print(f"grab-renderdoc: {err}")
        return 3
    print(f"{png}  frame {info.get('frame')}  ({info.get('source')})")
    if run_dir is not None:
        add_pictures(run_dir, [picture_entry(run_dir, png, HOW_RENDERDOC, f"frame {info.get('frame')}", None,
                                             info.get("source"))])
    return 0


def main(argv: Optional[List[str]] = None, repo: Path = REPO) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("grab", help="window pictures of a process")
    g.add_argument("--pid", type=int)
    g.add_argument("--title")
    g.add_argument("--exe", help="start this exe, grab it, stop it")
    g.add_argument("--args-json", help='arguments of --exe as a JSON list, e.g. \'["--mode","selfcheck"]\'')
    g.add_argument("--out")
    g.add_argument("--count", type=int, default=3)
    g.add_argument("--interval", type=float, default=1.0)
    g.add_argument("--wait", type=float, default=15.0, help="seconds to wait for the window")
    g.add_argument("--prefix", default="window_")
    g.add_argument("--run-dir", help="also register the pictures in <run-dir>/pictures.json")
    r = sub.add_parser("grab-renderdoc", help="one back-buffer picture through RenderDoc")
    r.add_argument("--exe", required=True)
    r.add_argument("--args-json")
    r.add_argument("--out")
    r.add_argument("--name", default="renderdoc_01.png")
    r.add_argument("--after-s", type=float, default=4.0)
    r.add_argument("--keep-rdc", action="store_true")
    r.add_argument("--run-dir")
    n = sub.add_parser("run", help="the lanes.py pictures pass for one idea's finished run")
    n.add_argument("idea")
    n.add_argument("--mode", default="full", choices=["quick", "full"])
    n.add_argument("--repo", type=Path, default=repo)
    for name, hlp in (("list", "print the pictures of a run folder"), ("status", "exit 0/4/3/2, see the header")):
        s = sub.add_parser(name, help=hlp)
        s.add_argument("run_dir", type=Path)
    c = sub.add_parser("confirm", help="the main session looked at the PNGs")
    c.add_argument("run_dir", type=Path)
    c.add_argument("--note", required=True, help="what was seen")
    c.add_argument("--bad", action="store_true", help="the picture is wrong (black, missing, miscoloured)")
    t = sub.add_parser("gate", help="the check record_verdict.py and graduate_if_clean.py make")
    t.add_argument("idea")
    t.add_argument("--mode", default="full", choices=["quick", "full"])
    t.add_argument("--no-pictures-reason")
    t.add_argument("--repo", type=Path, default=repo)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "grab":
            if not (a.pid or a.title or a.exe):
                ap.error("grab needs --pid, --title or --exe")
            return cmd_grab(a)
        if a.cmd == "grab-renderdoc":
            return cmd_grab_renderdoc(a)
        if a.cmd == "run":
            o = capture_for_run(a.repo, a.idea, a.mode)
            print(f"renders={o.renders} ({o.rule}); mode={o.mode or 'none'}; reason={o.reason or '-'}")
            for f in o.files:
                print(f)
            return 0
        if a.cmd == "list":
            rec = load(a.run_dir)
            if rec is None:
                print(f"no {FILE_NAME} in {a.run_dir}")
                return 2
            print(f"renders {rec['renders']} ({rec.get('renders_rule')}); reason: {rec.get('reason') or '-'}")
            for p in rec["pictures"]:
                print(f"{a.run_dir / p['path']}  {p['how']}  {p.get('at')}  {p.get('width')}x{p.get('height')}"
                      + ("  BLANK" if p.get("blank") else ""))
            print(f"checked: {json.dumps(rec['checked'])}; override: {json.dumps(rec.get('override'))}")
            return 0
        if a.cmd == "confirm":
            confirm(a.run_dir, a.note, ok=not a.bad)
            print(f"{'BAD' if a.bad else 'ok'}: {a.run_dir} confirmed with note: {a.note}")
            return 0
        if a.cmd == "status":
            code, text = status(a.run_dir)
            print(text)
            return code
        if a.cmd == "gate":
            gt = gate(a.repo, a.idea, a.mode, a.no_pictures_reason)
            print(gt.text)
            return 0 if gt.ok else 4
    except (ValueError, OSError) as e:
        print(f"pictures: {e}")
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
