# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\167_scene_visibility_caches\run_all.bat`
- started 2026-11-19T23:34:46+00:00, ended 2026-11-19T23:47:00+00:00, 734 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-19T23:34:46+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.2 % (limit 8 %, provisional); top: syncthing 1.5 % of a core, claude 1.5 % of a core, OVRServer_x64 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 34 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 110.5 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 1 % / during #2 0.1 % / during #3 0.2 % / during #4 0.2 % / during #5 0.3 % / end 0.9 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-19T23:36:49Z | 1 % | explorer 2.3 % of a core, ArmouryCrate.DenoiseAI 2.3 % of a core, AcPowerNotification 2.3 % of a core | 48.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #2 | 2026-11-19T23:38:52Z | 0.1 % | explorer 0.8 % of a core, claude 0.8 % of a core | 44.0 | 270.0 | 0x0000000000000001 |
| during #3 | 2026-11-19T23:40:56Z | 0.2 % | claude 1.5 % of a core, RadeonSoftware 0.8 % of a core, OVRServer_x64 0.8 % of a core | 39.0 | 210.0 | 0x0000000000000001 |
| during #4 | 2026-11-19T23:42:59Z | 0.2 % | AcPowerNotification 1.6 % of a core, msedgewebview2 0.8 % of a core, explorer 0.8 % of a core | 48.0 | 1815.0 | 0x0000000000000000 |
| during #5 | 2026-11-19T23:45:03Z | 0.3 % | explorer 1.6 % of a core, claude 1.6 % of a core, syncthing 0.8 % of a core | 45.0 | 1245.0 | 0x0000000000000001 |
| end | 2026-11-19T23:46:59Z | 0.9 % | CrossDeviceService 3.1 % of a core, claude 2.3 % of a core, OVRServer_x64 1.5 % of a core | 45.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 6, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 42 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 42 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 1.0, quiet_s 189.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-19T23:34:37.692+00:00 | 2026-11-19T23:34:46.139+00:00 | 8.446 |
| command | 2026-11-19T23:34:46.146+00:00 | 2026-11-19T23:46:56.167+00:00 | 730.022 |
