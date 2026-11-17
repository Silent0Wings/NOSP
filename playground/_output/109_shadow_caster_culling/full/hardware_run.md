# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\109_shadow_caster_culling\run_all.bat`
- started 2026-11-17T23:09:34+00:00, ended 2026-11-17T23:22:46+00:00, 792 s; command exit code 1
- mode: record-only; wrapper exit code 1

### Before the run
- collected: 2026-11-17T23:09:34+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.9 % (limit 8 %, provisional); top: OVRServer_x64 3.9 % of a core, claude 3.1 % of a core, CrossDeviceService 1.5 % of a core |
| P6 thermal | PASS | NVIDIA P8 32 C 210 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 124.5 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.6 % / during #2 0.6 % / during #3 0 % / during #4 0.2 % / during #5 0.3 % / during #6 0.2 % / end 0.1 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-17T23:11:38Z | 0.6 % | syncthing 2.3 % of a core, claude 1.6 % of a core, ChatGPT 1.6 % of a core | 40.0 | 1080.0 | 0x0000000000000001 |
| during #2 | 2026-11-17T23:13:41Z | 0.6 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, CrossDeviceService 0.8 % of a core, claude 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #3 | 2026-11-17T23:15:45Z | 0 % | RadeonSoftware 0.8 % of a core | 67.0 | 1605.0 | 0x0000000000000004 (SW power cap) |
| during #4 | 2026-11-17T23:17:48Z | 0.2 % | claude 1.6 % of a core, AcPowerNotification 1.6 % of a core, ChatGPT 0.8 % of a core | 68.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #5 | 2026-11-17T23:19:52Z | 0.3 % | CrossDeviceService 1.6 % of a core, RadeonSoftware 0.8 % of a core, FortiTray 0.8 % of a core | 69.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #6 | 2026-11-17T23:21:55Z | 0.2 % | claude 1.5 % of a core, SpotifyLauncher 0.8 % of a core, RadeonSoftware 0.8 % of a core | 69.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| end | 2026-11-17T23:22:46Z | 0.1 % | OVRServer_x64 1.5 % of a core, RadeonSoftware 0.8 % of a core | 59.0 | 270.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 7, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 63 C 1830 MHz of 2100 MHz, reasons 0x0000000000000000

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 63 C 1830 MHz of 2100 MHz, reasons 0x0000000000000000 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 0.0, quiet_s 182.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-17T23:09:26.953+00:00 | 2026-11-17T23:09:34.764+00:00 | 7.811 |
| command | 2026-11-17T23:09:34.770+00:00 | 2026-11-17T23:22:43.357+00:00 | 788.587 |
