# Measured run: PREFLIGHT FAIL (P3 power), ran anyway

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\132_bucket_answer_table\run_all.bat --quick`
- started 2026-11-17T07:56:44+00:00, ended 2026-11-17T08:09:36+00:00, 772 s; command exit code 3
- mode: record-only; wrapper exit code 3

**THERMAL SLOWDOWN seen** at load samples during #6, end (throttle bits 0x20 / 0x40): timings taken then may be slowed; the run is marked, not INVALID.

### Before the run
- collected: 2026-11-17T07:56:44+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 1; plan Silent

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | FAIL | on battery (BatteryStatus 1): plug in, battery runs throttle |
| P4 load | PASS | foreign CPU load 0.3 % (limit 8 %, provisional); top: claude 2.3 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P3 46 C 1245 MHz of 2100 MHz, reasons 0x0000000000000024 (pstate P3, idle: SW power cap not judged); CPU performance 64.5 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load end 0.5 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 (paused, not counted) | 2026-11-17T07:58:49Z | 4.2 % | claude 35.8 % of a core, claude 12.2 % of a core, claude 8.4 % of a core | 43.0 | 1245.0 | 0x0000000000000001 |
| during #2 (paused, not counted) | 2026-11-17T08:00:55Z | 0.7 % | claude 2.3 % of a core, claude 2.3 % of a core, CrossDeviceService 1.5 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |
| during #3 (paused, not counted) | 2026-11-17T08:03:01Z | 0.5 % | claude 2.3 % of a core, explorer 1.6 % of a core, claude 1.6 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |
| during #4 (paused, not counted) | 2026-11-17T08:05:06Z | 0.4 % | claude 3.1 % of a core, OVRServer_x64 1.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |
| during #5 (paused, not counted) | 2026-11-17T08:07:12Z | 0.2 % | OneDrive.Sync.Service 1.5 % of a core, RuntimeBroker 0.8 % of a core, OVRServer_x64 0.8 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |
| during #6 (paused, not counted) | 2026-11-17T08:09:17Z | 0.1 % | RemoteDesktopCompanion 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 38.0 | 1245.0 | 0x0000000000000024 (SW thermal slowdown, SW power cap) |
| end | 2026-11-17T08:09:35Z | 0.5 % | claude 2.3 % of a core, OVRServer_x64 1.5 % of a core, explorer 1.5 % of a core | 38.0 | 1245.0 | 0x0000000000000024 (SW thermal slowdown, SW power cap) |

GPU readings from: nvml ({'nvml': 7, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P3 42 C 1245 MHz of 2100 MHz, reasons 0x0000000000000024 -- slowdown: SW power cap

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P3 42 C 1245 MHz of 2100 MHz, reasons 0x0000000000000024 (pstate P3, idle: SW power cap not judged) |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 6 pause(s), 739.5 s paused (never timed; a paused run is not INVALID by itself).

| Where | Start | End | Seconds | C start | C end | Reasons start | Reasons end | Timed out |
|---|---|---|---|---|---|---|---|---|
| before stage source | 2026-11-17T07:56:48+00:00 | 2026-11-17T07:58:50+00:00 | 122.0 | 47.0 | 43.0 | 0x0000000000000024 | 0x0000000000000001 | False |
| before stage tables | 2026-11-17T07:58:52+00:00 | 2026-11-17T07:59:54+00:00 | 61.7 | 44.0 | 45.0 | 0x0000000000000024 | 0x0000000000000001 | False |
| before stage keys | 2026-11-17T07:59:55+00:00 | 2026-11-17T08:00:57+00:00 | 61.7 | 46.0 | 44.0 | 0x0000000000000024 | 0x0000000000000001 | False |
| before stage guard | 2026-11-17T08:00:57+00:00 | 2026-11-17T08:03:01+00:00 | 123.5 | 44.0 | 42.0 | 0x0000000000000024 | 0x0000000000000001 | False |
| before stage measure | 2026-11-17T08:03:04+00:00 | 2026-11-17T08:07:11+00:00 | 247.1 | 43.0 | 41.0 | 0x0000000000000024 | 0x0000000000000001 | False |
| before stage summary | 2026-11-17T08:07:12+00:00 | 2026-11-17T08:09:15+00:00 | 123.5 | 41.0 | 40.0 | 0x0000000000000024 | 0x0000000000000001 | False |

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 1.0, quiet_s 192.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-17T07:56:32.708+00:00 | 2026-11-17T07:56:44.454+00:00 | 11.746 |
| command | 2026-11-17T07:56:44.468+00:00 | 2026-11-17T08:09:29.810+00:00 | 765.341 |
