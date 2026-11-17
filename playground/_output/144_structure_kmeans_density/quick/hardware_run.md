# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\144_structure_kmeans_density\run_all.bat --quick`
- started 2026-11-17T07:09:43+00:00, ended 2026-11-17T07:12:13+00:00, 150 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-17T07:09:43+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 1.4 % (limit 8 %, provisional); top: claude 10.8 % of a core, claude 5.4 % of a core, PowerToys.MouseWithoutBorders 1.5 % of a core |
| P6 thermal | PASS | NVIDIA P0 37 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 128.7 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load end 2.7 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 (paused, not counted) | 2026-11-17T07:11:46Z | 3.2 % | claude 17.8 % of a core, claude 10.1 % of a core, claude 8.5 % of a core | 35.0 | 1245.0 | 0x0000000000000001 |
| end | 2026-11-17T07:12:12Z | 2.7 % | claude 19.4 % of a core, claude 9.3 % of a core, claude 5.4 % of a core | 36.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 2, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 38 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 38 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 2 pause(s), 121.8 s paused (never timed; a paused run is not INVALID by itself).

| Where | Start | End | Seconds | C start | C end | Reasons start | Reasons end | Timed out |
|---|---|---|---|---|---|---|---|---|
| before stage headroom | 2026-11-17T07:09:51+00:00 | 2026-11-17T07:10:52+00:00 | 61.0 | 38.0 | 36.0 | 0x0000000000000024 | 0x0000000000000001 | False |
| before stage density | 2026-11-17T07:10:52+00:00 | 2026-11-17T07:11:53+00:00 | 60.8 | 36.0 | 36.0 | 0x0000000000000024 | 0x0000000000000001 | False |

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 2.0, quiet_s 189.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-17T07:09:34.648+00:00 | 2026-11-17T07:09:43.435+00:00 | 8.787 |
| command | 2026-11-17T07:09:43.441+00:00 | 2026-11-17T07:12:08.403+00:00 | 144.963 |
