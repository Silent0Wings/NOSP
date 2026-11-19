# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\145_table_vs_live_occlusion\run_all.bat`
- started 2026-11-17T16:44:45+00:00, ended 2026-11-17T18:17:04+00:00, 5540 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-17T16:44:45+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0 % (limit 8 %, provisional); top: claude 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P8 33 C 210 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 124.9 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0 % / during #2 0.5 % / during #3 0.2 % / during #4 0.9 % / during #5 0.1 % / during #6 0.2 % / during #7 0.5 % / during #8 0.3 % / during #9 0.3 % / during #10 0.5 % / during #11 0.1 % / during #12 0.3 % / during #13 0.3 % / during #14 0.2 % / during #15 0.1 % / during #16 0.3 % / during #17 0.1 % / during #18 0.1 % / during #19 0.4 % / during #20 0.1 % / during #21 2.3 % / during #22 1.9 % / during #23 0.6 % / during #24 0.5 % / during #25 0.3 % / during #26 0.3 % / during #27 0.2 % / during #28 0.5 % / during #29 0.2 % / during #30 0.2 % / during #31 0.5 % / during #32 0 % / during #33 0.4 % / during #34 0.4 % / during #35 0.2 % / during #36 0.5 % / during #37 0 % / during #38 0.4 % / during #39 0.2 % / during #40 0.1 % / during #41 0.1 % / during #42 0.2 % / during #43 0 % / during #44 0.3 % / end 0.4 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-17T16:46:48Z | 0 % | RadeonSoftware 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #2 | 2026-11-17T16:48:51Z | 0.5 % | ChatGPT 1.5 % of a core, claude 1.5 % of a core, CrossDeviceService 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #3 | 2026-11-17T16:50:55Z | 0.2 % | claude 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #4 | 2026-11-17T16:52:59Z | 0.9 % | ArmouryCrate.UserSessionHelper 3.1 % of a core, ArmouryCrate.DenoiseAI 2.3 % of a core, AcPowerNotification 2.3 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #5 | 2026-11-17T16:55:02Z | 0.1 % | explorer 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #6 | 2026-11-17T16:57:06Z | 0.2 % | claude 0.8 % of a core, RadeonSoftware 0.8 % of a core, AcPowerNotification 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #7 | 2026-11-17T16:59:09Z | 0.5 % | syncthing 2.3 % of a core, RuntimeBroker 1.5 % of a core, claude 1.5 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #8 | 2026-11-17T17:01:13Z | 0.3 % | claude 1.6 % of a core, RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #9 | 2026-11-17T17:03:16Z | 0.3 % | explorer 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core, RuntimeBroker 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #10 | 2026-11-17T17:05:20Z | 0.5 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, nvcontainer 0.8 % of a core, explorer 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #11 | 2026-11-17T17:07:23Z | 0.1 % | SpotifyLauncher 0.8 % of a core, RuntimeBroker 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #12 | 2026-11-17T17:09:26Z | 0.3 % | claude 2.3 % of a core, OVRServer_x64 0.8 % of a core, MSPCManagerService 0.8 % of a core | 59.0 | 1815.0 | 0x0000000000000000 |
| during #13 | 2026-11-17T17:11:30Z | 0.3 % | claude 1.6 % of a core, FortiTray 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #14 | 2026-11-17T17:13:33Z | 0.2 % | claude 0.8 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #15 | 2026-11-17T17:15:37Z | 0.1 % | claude 0.8 % of a core, claude 0.8 % of a core, ChatGPT 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #16 | 2026-11-17T17:17:41Z | 0.3 % | syncthing 3.9 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #17 | 2026-11-17T17:19:44Z | 0.1 % | PowerToys.MouseWithoutBorders 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #18 | 2026-11-17T17:21:48Z | 0.1 % | SpotifyLauncher 0.8 % of a core, CrossDeviceService 0.8 % of a core, claude 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #19 | 2026-11-17T17:23:51Z | 0.4 % | claude 0.8 % of a core, claude 0.8 % of a core, CrossDeviceService 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #20 | 2026-11-17T17:25:55Z | 0.1 % | AcPowerNotification 2.3 % of a core | 61.0 | 1740.0 | 0x0000000000000004 (SW power cap) |
| during #21 | 2026-11-17T17:27:58Z | 2.3 % | BackgroundDownload 28 % of a core, claude 3.9 % of a core, ChatGPT 1.6 % of a core | 61.0 | 1710.0 | 0x0000000000000004 (SW power cap) |
| during #22 | 2026-11-17T17:30:02Z | 1.9 % | BackgroundDownload 29.5 % of a core, syncthing 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #23 | 2026-11-17T17:32:05Z | 0.6 % | claude 8.6 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 62.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #24 | 2026-11-17T17:34:09Z | 0.5 % | syncthing 3.9 % of a core, OVRServer_x64 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #25 | 2026-11-17T17:36:12Z | 0.3 % | OneDrive.Sync.Service 0.8 % of a core, PhoneExperienceHost 0.8 % of a core, tailscale-ipn 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #26 | 2026-11-17T17:38:16Z | 0.3 % | claude 1.5 % of a core, OVRServer_x64 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #27 | 2026-11-17T17:40:19Z | 0.2 % | claude 1.5 % of a core, RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #28 | 2026-11-17T17:42:23Z | 0.5 % | claude 6.2 % of a core, CrossDeviceService 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #29 | 2026-11-17T17:44:26Z | 0.2 % | claude 1.5 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #30 | 2026-11-17T17:46:30Z | 0.2 % | claude 2.3 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 62.0 | 1830.0 | 0x0000000000000000 |
| during #31 | 2026-11-17T17:48:33Z | 0.5 % | claude 3.1 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #32 | 2026-11-17T17:50:37Z | 0 % | claude 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #33 | 2026-11-17T17:52:40Z | 0.4 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, explorer 0.8 % of a core, svchost 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #34 | 2026-11-17T17:54:44Z | 0.4 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, claude 0.8 % of a core, RadeonSoftware 0.8 % of a core | 62.0 | 1785.0 | 0x0000000000000000 |
| during #35 | 2026-11-17T17:56:47Z | 0.2 % | CrossDeviceService 1.6 % of a core, RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #36 | 2026-11-17T17:58:51Z | 0.5 % | claude 3.9 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core | 61.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #37 | 2026-11-17T18:00:54Z | 0 % | SpotifyLauncher 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #38 | 2026-11-17T18:02:58Z | 0.4 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 0.8 % of a core, CrossDeviceService 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #39 | 2026-11-17T18:05:01Z | 0.2 % | CrossDeviceService 0.8 % of a core, explorer 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #40 | 2026-11-17T18:07:05Z | 0.1 % | SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core, bash 0.8 % of a core | 58.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #41 | 2026-11-17T18:09:08Z | 0.1 % | OVRServer_x64 0.8 % of a core, claude 0.8 % of a core, AMDRSSrcExt 0.8 % of a core | 61.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #42 | 2026-11-17T18:11:11Z | 0.2 % | OVRServer_x64 0.8 % of a core, SpotifyLauncher 0.8 % of a core, FortiTray 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #43 | 2026-11-17T18:13:15Z | 0 % | AcPowerNotification 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #44 | 2026-11-17T18:15:18Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, CrossDeviceService 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 60.0 | 1815.0 | 0x0000000000000000 |
| end | 2026-11-17T18:17:04Z | 0.4 % | claude 2.3 % of a core, OVRServer_x64 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 48.0 | 210.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 45, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P8 49 C 210 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P8 49 C 210 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 0.0, quiet_s 182.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-17T16:44:37.425+00:00 | 2026-11-17T16:44:45.024+00:00 | 7.599 |
| command | 2026-11-17T16:44:45.031+00:00 | 2026-11-17T18:17:01.554+00:00 | 5536.52 |
