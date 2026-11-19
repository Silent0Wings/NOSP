# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\148_tiled_lights_binned_baseline\run_all.bat`
- started 2026-11-18T22:09:28+00:00, ended 2026-11-18T22:32:31+00:00, 1383 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-18T22:09:28+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.3 % (limit 8 %, provisional); top: claude 2.3 % of a core, RadeonSoftware 0.8 % of a core, OVRServer_x64 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 32 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 107.9 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.2 % / during #2 0.8 % / during #3 1.8 % / during #4 1.1 % / during #5 0.2 % / during #6 0.2 % / during #7 0.1 % / during #8 0.1 % / during #9 0.4 % / during #10 0.3 % / during #11 0.1 % / end 0.3 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-18T22:11:31Z | 0.2 % | RadeonSoftware 0.8 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 34.0 | 210.0 | 0x0000000000000001 |
| during #2 | 2026-11-18T22:13:35Z | 0.8 % | CrossDeviceService 3.9 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, syncthing 1.5 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| during #3 | 2026-11-18T22:15:38Z | 1.8 % | claude 19.5 % of a core, claude 6.2 % of a core, claude 1.6 % of a core | 34.0 | 210.0 | 0x0000000000000001 |
| during #4 | 2026-11-18T22:17:41Z | 1.1 % | claude 8.6 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, claude 0.8 % of a core | 38.0 | 1365.0 | 0x0000000000000001 |
| during #5 | 2026-11-18T22:19:45Z | 0.2 % | claude 3.1 % of a core | 37.0 | 210.0 | 0x0000000000000001 |
| during #6 | 2026-11-18T22:21:48Z | 0.2 % | claude 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, PowerToys.ColorPickerUI 0.8 % of a core | 33.0 | 210.0 | 0x0000000000000001 |
| during #7 | 2026-11-18T22:23:52Z | 0.1 % | RadeonSoftware 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 34.0 | 1170.0 | 0x0000000000000004 (SW power cap) |
| during #8 | 2026-11-18T22:25:57Z | 0.1 % | explorer 0.8 % of a core, claude 0.8 % of a core, AcPowerNotification 0.8 % of a core | 37.0 | 210.0 | 0x0000000000000001 |
| during #9 | 2026-11-18T22:28:00Z | 0.4 % | claude 2.3 % of a core, chrome 1.6 % of a core, OVRServer_x64 0.8 % of a core | 33.0 | 210.0 | 0x0000000000000001 |
| during #10 | 2026-11-18T22:30:03Z | 0.3 % | OVRServer_x64 0.8 % of a core, PhoneExperienceHost 0.8 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #11 | 2026-11-18T22:32:07Z | 0.1 % | OVRServer_x64 0.8 % of a core, chrome 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| end | 2026-11-18T22:32:30Z | 0.3 % | OVRServer_x64 1.6 % of a core, claude 1.6 % of a core, SpotifyLauncher 0.8 % of a core | 35.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 12, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 38 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 38 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 1.0, quiet_s 190.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-18T22:09:19.941+00:00 | 2026-11-18T22:09:28.391+00:00 | 8.45 |
| command | 2026-11-18T22:09:28.397+00:00 | 2026-11-18T22:32:26.257+00:00 | 1377.86 |
