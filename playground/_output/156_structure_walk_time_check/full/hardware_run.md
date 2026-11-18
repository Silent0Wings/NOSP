# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\156_structure_walk_time_check\run_all.bat`
- started 2026-11-18T21:58:30+00:00, ended 2026-11-18T22:06:04+00:00, 454 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-18T21:58:30+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.1 % (limit 8 %, provisional); top: claude 1.6 % of a core, OVRServer_x64 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 31 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 123.9 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.2 % / during #2 0.3 % / during #3 0.5 % / end 0.2 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-18T22:00:33Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 34.0 | 1245.0 | 0x0000000000000001 |
| during #2 | 2026-11-18T22:02:38Z | 0.3 % | claude 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, AcPowerNotification 1.5 % of a core | 32.0 | 1170.0 | 0x0000000000000004 (SW power cap) |
| during #3 | 2026-11-18T22:04:43Z | 0.5 % | AcPowerNotification 2.3 % of a core, python3.9 0.8 % of a core, explorer 0.8 % of a core | 32.0 | 1170.0 | 0x0000000000000004 (SW power cap) |
| end | 2026-11-18T22:06:03Z | 0.2 % | claude 3.1 % of a core, claude 0.8 % of a core | 32.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 4, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 35 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 35 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 2.0, quiet_s 191.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-18T21:58:21.685+00:00 | 2026-11-18T21:58:30.108+00:00 | 8.423 |
| command | 2026-11-18T21:58:30.114+00:00 | 2026-11-18T22:05:59.684+00:00 | 449.57 |
