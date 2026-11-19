# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\131_onion_anchor_gating\run_all.bat --quick`
- started 2026-11-18T17:58:28+00:00, ended 2026-11-18T17:59:00+00:00, 32 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-18T17:58:28+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 1.1 % (limit 8 %, provisional); top: claude 9.3 % of a core, claude 4.7 % of a core, claude 2.3 % of a core |
| P6 thermal | PASS | NVIDIA P0 33 C 1245 MHz of 2100 MHz, reasons 0x0000000000000000; CPU performance 110.9 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load end 1.4 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| end | 2026-11-18T17:58:59Z | 1.4 % | claude 7.8 % of a core, claude 7 % of a core, claude 2.3 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 1, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P8 36 C 210 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P8 36 C 210 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 1.0, quiet_s 190.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-18T17:58:19.804+00:00 | 2026-11-18T17:58:28.291+00:00 | 8.487 |
| command | 2026-11-18T17:58:28.297+00:00 | 2026-11-18T17:58:55.887+00:00 | 27.59 |
