# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\140_tiled_light_lists_counted\run_all.bat`
- started 2026-11-17T18:59:11+00:00, ended 2026-11-17T19:23:44+00:00, 1472 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-17T18:59:11+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.2 % (limit 8 %, provisional); top: OVRServer_x64 0.8 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P8 33 C 210 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 107.6 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.8 % / during #2 0.1 % / during #3 0.1 % / during #4 0.3 % / during #5 0.4 % / during #6 0.2 % / during #7 0.2 % / during #8 0.3 % / during #9 0.3 % / during #10 0.2 % / during #11 0.1 % / end 0.6 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-17T19:01:15Z | 0.8 % | claude 3.1 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core, claude 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #2 | 2026-11-17T19:03:18Z | 0.1 % | CrossDeviceService 0.8 % of a core, ChatGPT 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #3 | 2026-11-17T19:05:22Z | 0.1 % | claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, AcPowerNotification 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #4 | 2026-11-17T19:07:25Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 0.8 % of a core, MSPCManagerService 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #5 | 2026-11-17T19:09:28Z | 0.4 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, ArmouryCrate.DenoiseAI 2.3 % of a core, RadeonSoftware 0.8 % of a core | 37.0 | 210.0 | 0x0000000000000001 |
| during #6 | 2026-11-17T19:11:32Z | 0.2 % | FortiTray 0.8 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 37.0 | 210.0 | 0x0000000000000001 |
| during #7 | 2026-11-17T19:13:35Z | 0.2 % | OVRServer_x64 0.8 % of a core, RadeonSoftware 0.8 % of a core, explorer 0.8 % of a core | 37.0 | 210.0 | 0x0000000000000001 |
| during #8 | 2026-11-17T19:15:39Z | 0.3 % | syncthing 1.6 % of a core, OVRServer_x64 0.8 % of a core, asus_framework 0.8 % of a core | 37.0 | 210.0 | 0x0000000000000001 |
| during #9 | 2026-11-17T19:17:42Z | 0.3 % | OVRServer_x64 1.5 % of a core, syncthing 0.8 % of a core, claude 0.8 % of a core | 37.0 | 210.0 | 0x0000000000000001 |
| during #10 | 2026-11-17T19:19:46Z | 0.2 % | AcPowerNotification 1.5 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 37.0 | 210.0 | 0x0000000000000001 |
| during #11 | 2026-11-17T19:21:49Z | 0.1 % | OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 37.0 | 210.0 | 0x0000000000000001 |
| end | 2026-11-17T19:23:43Z | 0.6 % | claude 4.7 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 12, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P8 36 C 210 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P8 36 C 210 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 0.0, quiet_s 182.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-17T18:59:03.914+00:00 | 2026-11-17T18:59:11.543+00:00 | 7.63 |
| command | 2026-11-17T18:59:11.550+00:00 | 2026-11-17T19:23:40.657+00:00 | 1469.11 |
