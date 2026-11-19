# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\157_grid_classifier_offset_bins\run_all.bat`
- started 2026-11-19T09:05:20+00:00, ended 2026-11-19T09:05:42+00:00, 22 s; command exit code 1
- mode: record-only; wrapper exit code 1

### Before the run
- collected: 2026-11-19T09:05:20+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 2.4 % (limit 8 %, provisional); top: claude 12.4 % of a core, claude 8.6 % of a core, claude 6.2 % of a core |
| P6 thermal | PASS | NVIDIA P0 40 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 115.7 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load end 0.1 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| end | 2026-11-19T09:05:41Z | 0.1 % | OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 41.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 1, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 41 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 41 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 65.0, quiet_s 191.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-19T09:05:11.709+00:00 | 2026-11-19T09:05:20.423+00:00 | 8.714 |
| command | 2026-11-19T09:05:20.430+00:00 | 2026-11-19T09:05:37.415+00:00 | 16.986 |
