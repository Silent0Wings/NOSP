# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\155_pooled_mask_vs_whole_mesh\run_all.bat`
- started 2026-11-19T16:46:46+00:00, ended 2026-11-19T18:22:00+00:00, 5714 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-19T16:46:46+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.2 % (limit 8 %, provisional); top: claude 1.5 % of a core, syncthing 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 32 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 126.1 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.4 % / during #2 0.1 % / during #3 0.3 % / during #4 0.3 % / during #5 0.2 % / during #6 0.1 % / during #7 0.3 % / during #8 0.5 % / during #9 0.7 % / during #10 0.3 % / during #11 0 % / during #12 0 % / during #13 0.1 % / during #14 0.2 % / during #15 0.2 % / during #16 0.1 % / during #17 0.6 % / during #18 0 % / during #19 0 % / during #20 2 % / during #21 3.4 % / during #22 1.5 % / during #23 0.9 % / during #24 1 % / during #25 0.1 % / during #26 0 % / during #27 0 % / during #28 0.1 % / during #29 0.1 % / during #30 0.4 % / during #31 0.4 % / during #32 0.2 % / during #33 0 % / during #34 1.9 % / during #35 0.4 % / during #36 0.4 % / during #37 0.1 % / during #38 0.2 % / during #39 0.2 % / during #40 0.5 % / during #41 0.4 % / during #42 0.2 % / during #43 0.2 % / during #44 0 % / during #45 1 % / during #46 0.2 % / end 0.2 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-19T16:48:49Z | 0.4 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, explorer 0.8 % of a core, RadeonSoftware 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #2 | 2026-11-19T16:50:52Z | 0.1 % | SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #3 | 2026-11-19T16:52:56Z | 0.3 % | claude 4.6 % of a core, AMDRSSrcExt 0.8 % of a core | 62.0 | 1830.0 | 0x0000000000000000 |
| during #4 | 2026-11-19T16:54:59Z | 0.3 % | claude 1.6 % of a core, RadeonSoftware 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #5 | 2026-11-19T16:57:03Z | 0.2 % | syncthing 1.6 % of a core, claude 0.8 % of a core, RadeonSoftware 0.8 % of a core | 62.0 | 1830.0 | 0x0000000000000000 |
| during #6 | 2026-11-19T16:59:06Z | 0.1 % | asus_framework 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #7 | 2026-11-19T17:01:10Z | 0.3 % | claude 0.8 % of a core, CrossDeviceService 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #8 | 2026-11-19T17:03:13Z | 0.5 % | claude 1.5 % of a core, AcPowerNotification 1.5 % of a core, CrossDeviceService 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #9 | 2026-11-19T17:05:17Z | 0.7 % | CrossDeviceService 2.3 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, claude 1.6 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #10 | 2026-11-19T17:07:20Z | 0.3 % | claude 2.3 % of a core, SpotifyLauncher 0.8 % of a core, syncthing 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #11 | 2026-11-19T17:09:23Z | 0 % | ArmouryCrate.UserSessionHelper 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #12 | 2026-11-19T17:11:27Z | 0 % | explorer 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #13 | 2026-11-19T17:13:30Z | 0.1 % | OVRServer_x64 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #14 | 2026-11-19T17:15:34Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, syncthing 0.8 % of a core, claude 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #15 | 2026-11-19T17:17:37Z | 0.2 % | OVRServer_x64 1.5 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #16 | 2026-11-19T17:19:41Z | 0.1 % | CrossDeviceService 0.8 % of a core, claude 0.8 % of a core, AUEPMaster 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #17 | 2026-11-19T17:21:44Z | 0.6 % | PhoneExperienceHost 3.1 % of a core, AcPowerNotification 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #18 | 2026-11-19T17:23:48Z | 0 % | none | 67.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #19 | 2026-11-19T17:25:51Z | 0 % | ArmouryCrate.DenoiseAI 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #20 | 2026-11-19T17:27:55Z | 2 % | BackgroundDownload 30.2 % of a core, SpotifyLauncher 0.8 % of a core, MSPCManagerService 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #21 | 2026-11-19T17:29:59Z | 3.4 % | BackgroundDownload 29.5 % of a core, claude 17.1 % of a core, claude 5.4 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #22 | 2026-11-19T17:32:02Z | 1.5 % | claude 6.2 % of a core, claude 4.6 % of a core, claude 4.6 % of a core | 68.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #23 | 2026-11-19T17:34:06Z | 0.9 % | claude 7.7 % of a core, claude 3.1 % of a core, OneDrive.Sync.Service 0.8 % of a core | 65.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #24 | 2026-11-19T17:36:10Z | 1 % | claude 7 % of a core, claude 4.7 % of a core, OVRServer_x64 1.6 % of a core | 69.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #25 | 2026-11-19T17:38:13Z | 0.1 % | CrossDeviceService 0.8 % of a core, claude 0.8 % of a core | 65.0 | 1815.0 | 0x0000000000000000 |
| during #26 | 2026-11-19T17:40:17Z | 0 % | claude 0.8 % of a core | 68.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #27 | 2026-11-19T17:42:20Z | 0 % | none | 65.0 | 1830.0 | 0x0000000000000000 |
| during #28 | 2026-11-19T17:44:24Z | 0.1 % | nvcontainer 0.8 % of a core, claude 0.8 % of a core | 68.0 | 1830.0 | 0x0000000000000000 |
| during #29 | 2026-11-19T17:46:27Z | 0.1 % | OVRServer_x64 1.5 % of a core | 65.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #30 | 2026-11-19T17:48:31Z | 0.4 % | claude 2.3 % of a core, PhoneExperienceHost 0.8 % of a core, claude 0.8 % of a core | 69.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #31 | 2026-11-19T17:50:35Z | 0.4 % | claude 1.6 % of a core, RadeonSoftware 0.8 % of a core, TextInputHost 0.8 % of a core | 66.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #32 | 2026-11-19T17:52:38Z | 0.2 % | OVRServer_x64 0.8 % of a core, RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 69.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #33 | 2026-11-19T17:54:42Z | 0 % | claude 0.8 % of a core | 66.0 | 1815.0 | 0x0000000000000000 |
| during #34 | 2026-11-19T17:56:46Z | 1.9 % | claude 3.9 % of a core, MSPCManagerService 3.9 % of a core, claude 3.9 % of a core | 66.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #35 | 2026-11-19T17:58:49Z | 0.4 % | CrossDeviceService 1.6 % of a core, OVRServer_x64 1.6 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 66.0 | 1815.0 | 0x0000000000000000 |
| during #36 | 2026-11-19T18:00:53Z | 0.4 % | CrossDeviceService 1.5 % of a core, PhoneExperienceHost 1.5 % of a core, RadeonSoftware 0.8 % of a core | 66.0 | 1815.0 | 0x0000000000000000 |
| during #37 | 2026-11-19T18:02:56Z | 0.1 % | ArmouryCrate.UserSessionHelper 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #38 | 2026-11-19T18:05:00Z | 0.2 % | claude 0.8 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 66.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #39 | 2026-11-19T18:07:04Z | 0.2 % | syncthing 1.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, PhoneExperienceHost 0.8 % of a core | 68.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #40 | 2026-11-19T18:09:07Z | 0.5 % | AcPowerNotification 2.3 % of a core, claude 1.6 % of a core, PowerToys.MouseWithoutBorders 1.6 % of a core | 66.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #41 | 2026-11-19T18:11:11Z | 0.4 % | AcPowerNotification 2.3 % of a core, claude 1.6 % of a core, explorer 0.8 % of a core | 68.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #42 | 2026-11-19T18:13:14Z | 0.2 % | claude 1.6 % of a core, explorer 0.8 % of a core, claude 0.8 % of a core | 65.0 | 1815.0 | 0x0000000000000000 |
| during #43 | 2026-11-19T18:15:18Z | 0.2 % | PhoneExperienceHost 2.3 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, claude 0.8 % of a core | 67.0 | 1815.0 | 0x0000000000000000 |
| during #44 | 2026-11-19T18:17:21Z | 0 % | RadeonSoftware 0.8 % of a core | 64.0 | 1815.0 | 0x0000000000000000 |
| during #45 | 2026-11-19T18:19:25Z | 1 % | ArmouryCrate.UserSessionHelper 3.9 % of a core, ArmouryCrate.DenoiseAI 2.3 % of a core, CrossDeviceService 1.5 % of a core | 68.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #46 | 2026-11-19T18:21:28Z | 0.2 % | claude 1.5 % of a core, explorer 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 64.0 | 1815.0 | 0x0000000000000000 |
| end | 2026-11-19T18:21:59Z | 0.2 % | claude 3.1 % of a core | 68.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 47, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P8 50 C 210 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P8 50 C 210 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 2.0, quiet_s 189.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-19T16:46:37.635+00:00 | 2026-11-19T16:46:46.069+00:00 | 8.433 |
| command | 2026-11-19T16:46:46.076+00:00 | 2026-11-19T18:21:56.316+00:00 | 5710.24 |
