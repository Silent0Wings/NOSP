# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\157_grid_classifier_offset_bins\run_all.bat --quick`
- started 2026-11-18T17:53:30+00:00, ended 2026-11-18T17:54:55+00:00, 85 s; command exit code 4
- mode: record-only; wrapper exit code 4

**THERMAL SLOWDOWN seen** at load samples end (throttle bits 0x20 / 0x40): timings taken then may be slowed; the run is marked, not INVALID.

### Before the run
- collected: 2026-11-18T17:53:30+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 2.9 % (limit 8 %, provisional); top: claude 13.2 % of a core, claude 11.6 % of a core, claude 6.2 % of a core |
| P6 thermal | PASS | NVIDIA P0 34 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 112.9 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load end 2.5 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| end | 2026-11-18T17:54:54Z | 2.5 % | claude 17.7 % of a core, claude 8.4 % of a core, claude 3.8 % of a core | 37.0 | 1245.0 | 0x0000000000000024 (SW thermal slowdown, SW power cap) |

GPU readings from: nvml ({'nvml': 1, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P8 34 C 210 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P8 34 C 210 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 1 pause(s), 60.1 s paused (never timed; a paused run is not INVALID by itself).

| Where | Start | End | Seconds | C start | C end | Reasons start | Reasons end | Timed out |
|---|---|---|---|---|---|---|---|---|
| before stage export_onnx | 2026-11-18T17:53:39+00:00 | 2026-11-18T17:54:39+00:00 | 60.1 | 35.0 | 33.0 | 0x0000000000000024 | 0x0000000000000001 | False |

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 1.0, quiet_s 189.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-18T17:53:22.148+00:00 | 2026-11-18T17:53:30.806+00:00 | 8.658 |
| command | 2026-11-18T17:53:30.813+00:00 | 2026-11-18T17:54:50.714+00:00 | 79.901 |
