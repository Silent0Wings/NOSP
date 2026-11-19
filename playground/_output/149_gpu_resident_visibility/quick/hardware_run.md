# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\149_gpu_resident_visibility\run_all.bat --quick`
- started 2026-11-19T01:52:57+00:00, ended 2026-11-19T01:56:39+00:00, 222 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-19T01:52:57+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.8 % (limit 8 %, provisional); top: claude 3.9 % of a core, claude 3.1 % of a core, claude 2.3 % of a core |
| P6 thermal | PASS | NVIDIA P0 32 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 131.4 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.1 % / end 0.2 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-19T01:55:00Z | 0.1 % | SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 50.0 | 1800.0 | 0x0000000000000000 |
| end | 2026-11-19T01:56:38Z | 0.2 % | OVRServer_x64 2.3 % of a core, claude 0.8 % of a core | 32.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 2, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P8 43 C 210 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P8 43 C 210 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 1.0, quiet_s 190.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-19T01:52:48.553+00:00 | 2026-11-19T01:52:57.216+00:00 | 8.662 |
| command | 2026-11-19T01:52:57.222+00:00 | 2026-11-19T01:56:35.376+00:00 | 218.154 |
