# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\132_bucket_answer_table\run_all.bat`
- started 2026-11-17T12:57:44+00:00, ended 2026-11-17T15:56:02+00:00, 10698 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-17T12:57:44+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.4 % (limit 8 %, provisional); top: claude 3.9 % of a core, claude 1.6 % of a core, SpotifyLauncher 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P8 35 C 210 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 125.1 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 2.7 % / during #2 0.8 % / during #3 0.1 % / during #4 0.2 % / during #5 0.5 % / during #6 0.3 % / during #7 0.4 % / during #8 0.2 % / during #9 0.2 % / during #10 0.2 % / during #11 0.1 % / during #12 0.4 % / during #13 0.3 % / during #14 0.1 % / during #15 2.6 % / during #16 0.5 % / during #17 0.3 % / during #18 0.3 % / during #19 0.5 % / during #20 0.8 % / during #21 0.4 % / during #22 0.5 % / during #23 0.2 % / during #24 0.5 % / during #25 0.5 % / during #26 0.1 % / during #27 0.1 % / during #28 0.3 % / during #29 0.1 % / during #30 0.1 % / during #31 0.4 % / during #32 0.3 % / during #33 0.5 % / during #34 0.5 % / during #35 0.4 % / during #36 0.2 % / during #37 0.4 % / during #38 0.2 % / during #39 0.3 % / during #40 0.5 % / during #41 0.3 % / during #42 0.3 % / during #43 0.1 % / during #44 1.7 % / during #45 1.9 % / during #46 0.5 % / during #47 0.2 % / during #48 0.5 % / during #49 0.4 % / during #50 0.4 % / during #51 0.2 % / during #52 0.3 % / during #53 0.3 % / during #54 0.2 % / during #55 0.4 % / during #56 0.2 % / during #57 0.5 % / during #58 0.1 % / during #59 0 % / during #60 0.1 % / during #61 0.1 % / during #62 0.2 % / during #63 0.7 % / during #64 0.3 % / during #65 1.1 % / during #66 0.1 % / during #67 0.2 % / during #68 0.1 % / during #69 0.4 % / during #70 0.7 % / during #71 0.2 % / during #72 0.1 % / during #73 0.6 % / during #74 0.1 % / during #75 0.2 % / during #76 0.1 % / during #77 0.3 % / during #78 0 % / during #79 0.2 % / during #80 0.1 % / during #81 0.2 % / during #82 0.1 % / during #83 0.3 % / during #84 0.3 % / during #85 0.3 % / during #86 0 % / end 0.4 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-17T12:59:47Z | 2.7 % | claude 17.8 % of a core, claude 11.6 % of a core, AMDRSServ 7.7 % of a core | 65.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #2 | 2026-11-17T13:01:51Z | 0.8 % | claude 5.4 % of a core, claude 3.1 % of a core, claude 2.3 % of a core | 68.0 | 1740.0 | 0x0000000000000004 (SW power cap) |
| during #3 | 2026-11-17T13:03:54Z | 0.1 % | XboxService 0.8 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 69.0 | 1680.0 | 0x0000000000000004 (SW power cap) |
| during #4 | 2026-11-17T13:05:58Z | 0.2 % | claude 1.5 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 70.0 | 1710.0 | 0x0000000000000004 (SW power cap) |
| during #5 | 2026-11-17T13:08:01Z | 0.5 % | claude 3.1 % of a core, claude 0.8 % of a core, explorer 0.8 % of a core | 71.0 | 1755.0 | 0x0000000000000004 (SW power cap) |
| during #6 | 2026-11-17T13:10:05Z | 0.3 % | claude 3.1 % of a core, SpotifyLauncher 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 70.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #7 | 2026-11-17T13:12:08Z | 0.4 % | claude 1.6 % of a core, explorer 0.8 % of a core, OVRServer_x64 0.8 % of a core | 70.0 | 1725.0 | 0x0000000000000004 (SW power cap) |
| during #8 | 2026-11-17T13:14:12Z | 0.2 % | claude 0.8 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 68.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #9 | 2026-11-17T13:16:15Z | 0.2 % | FortiTray 1.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, explorer 0.8 % of a core | 71.0 | 1755.0 | 0x0000000000000004 (SW power cap) |
| during #10 | 2026-11-17T13:18:19Z | 0.2 % | claude 1.6 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 70.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #11 | 2026-11-17T13:20:22Z | 0.1 % | SpotifyLauncher 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 70.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #12 | 2026-11-17T13:22:26Z | 0.4 % | AcPowerNotification 2.3 % of a core, claude 1.5 % of a core, OVRServer_x64 0.8 % of a core | 69.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #13 | 2026-11-17T13:24:29Z | 0.3 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, claude 0.8 % of a core, OneDrive.Sync.Service 0.8 % of a core | 70.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| during #14 | 2026-11-17T13:26:33Z | 0.1 % | SpotifyLauncher 0.8 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 70.0 | 1680.0 | 0x0000000000000004 (SW power cap) |
| during #15 | 2026-11-17T13:28:36Z | 2.6 % | claude 20.2 % of a core, claude 10.9 % of a core, claude 7 % of a core | 69.0 | 1575.0 | 0x0000000000000004 (SW power cap) |
| during #16 | 2026-11-17T13:30:40Z | 0.5 % | syncthing 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 1.6 % of a core | 70.0 | 1680.0 | 0x0000000000000004 (SW power cap) |
| during #17 | 2026-11-17T13:32:44Z | 0.3 % | syncthing 2.3 % of a core, OneDrive 1.5 % of a core, claude 0.8 % of a core | 70.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #18 | 2026-11-17T13:34:47Z | 0.3 % | claude 1.5 % of a core, bash 1.5 % of a core, explorer 0.8 % of a core | 70.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #19 | 2026-11-17T13:36:51Z | 0.5 % | claude 1.5 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 70.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #20 | 2026-11-17T13:38:54Z | 0.8 % | claude 6.2 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, CrossDeviceService 1.5 % of a core | 70.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| during #21 | 2026-11-17T13:40:58Z | 0.4 % | ArmouryCrate.DenoiseAI 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, MSPCManagerService 0.8 % of a core | 70.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| during #22 | 2026-11-17T13:43:01Z | 0.5 % | claude 2.3 % of a core, explorer 1.5 % of a core, claude 1.5 % of a core | 69.0 | 1560.0 | 0x0000000000000004 (SW power cap) |
| during #23 | 2026-11-17T13:45:05Z | 0.2 % | msedgewebview2 1.5 % of a core, claude 0.8 % of a core, CrossDeviceService 0.8 % of a core | 69.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #24 | 2026-11-17T13:47:08Z | 0.5 % | FortiTray 2.3 % of a core, SpotifyLauncher 0.8 % of a core, OneDrive.Sync.Service 0.8 % of a core | 69.0 | 1605.0 | 0x0000000000000004 (SW power cap) |
| during #25 | 2026-11-17T13:49:12Z | 0.5 % | OVRServer_x64 1.6 % of a core, CrossDeviceService 1.6 % of a core, claude 1.6 % of a core | 69.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #26 | 2026-11-17T13:51:15Z | 0.1 % | claude 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 70.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| during #27 | 2026-11-17T13:53:19Z | 0.1 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, claude 0.8 % of a core | 69.0 | 1680.0 | 0x0000000000000004 (SW power cap) |
| during #28 | 2026-11-17T13:55:22Z | 0.3 % | FortiTray 0.8 % of a core, OVRServer_x64 0.8 % of a core, RadeonSoftware 0.8 % of a core | 70.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #29 | 2026-11-17T13:57:26Z | 0.1 % | claude 2.3 % of a core | 69.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #30 | 2026-11-17T13:59:29Z | 0.1 % | SpotifyLauncher 0.8 % of a core, OneDrive.Sync.Service 0.8 % of a core | 69.0 | 1605.0 | 0x0000000000000004 (SW power cap) |
| during #31 | 2026-11-17T14:01:33Z | 0.4 % | MSPCManagerService 2.3 % of a core, claude 1.6 % of a core, SearchHost 0.8 % of a core | 69.0 | 1605.0 | 0x0000000000000004 (SW power cap) |
| during #32 | 2026-11-17T14:03:36Z | 0.3 % | claude 0.8 % of a core, OVRServer_x64 0.8 % of a core, RuntimeBroker 0.8 % of a core | 69.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| during #33 | 2026-11-17T14:05:40Z | 0.5 % | syncthing 2.3 % of a core, claude 2.3 % of a core, CrossDeviceService 1.6 % of a core | 69.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #34 | 2026-11-17T14:07:43Z | 0.5 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, AcPowerNotification 2.3 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core | 69.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #35 | 2026-11-17T14:09:47Z | 0.4 % | AcPowerNotification 2.3 % of a core, OVRServer_x64 1.6 % of a core, SpotifyLauncher 0.8 % of a core | 69.0 | 1605.0 | 0x0000000000000004 (SW power cap) |
| during #36 | 2026-11-17T14:11:51Z | 0.2 % | OVRServer_x64 0.8 % of a core, RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 69.0 | 1560.0 | 0x0000000000000004 (SW power cap) |
| during #37 | 2026-11-17T14:13:54Z | 0.4 % | claude 1.5 % of a core, ChatGPT 1.5 % of a core, claude 1.5 % of a core | 69.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #38 | 2026-11-17T14:15:58Z | 0.2 % | ChatGPT 0.8 % of a core, claude 0.8 % of a core, AMDRSSrcExt 0.8 % of a core | 68.0 | 1680.0 | 0x0000000000000004 (SW power cap) |
| during #39 | 2026-11-17T14:18:01Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, codex 0.8 % of a core, explorer 0.8 % of a core | 70.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| during #40 | 2026-11-17T14:20:05Z | 0.5 % | OVRServer_x64 3.9 % of a core, claude 1.6 % of a core, RadeonSoftware 0.8 % of a core | 69.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #41 | 2026-11-17T14:22:08Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, RadeonSoftware 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 69.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #42 | 2026-11-17T14:24:12Z | 0.3 % | claude 1.5 % of a core, nvcontainer 1.5 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 69.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| during #43 | 2026-11-17T14:26:15Z | 0.1 % | SpotifyLauncher 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 69.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| during #44 | 2026-11-17T14:28:19Z | 1.7 % | BackgroundDownload 24 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, RadeonSoftware 0.8 % of a core | 69.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #45 | 2026-11-17T14:30:23Z | 1.9 % | BackgroundDownload 27.2 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core, OVRServer_x64 0.8 % of a core | 69.0 | 1605.0 | 0x0000000000000004 (SW power cap) |
| during #46 | 2026-11-17T14:32:26Z | 0.5 % | claude 1.5 % of a core, MSPCManagerService 1.5 % of a core, claude 1.5 % of a core | 69.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #47 | 2026-11-17T14:34:30Z | 0.2 % | claude 0.8 % of a core, OneDrive.Sync.Service 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 69.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #48 | 2026-11-17T14:36:33Z | 0.5 % | claude 7 % of a core, OVRServer_x64 1.6 % of a core | 69.0 | 1590.0 | 0x0000000000000004 (SW power cap) |
| during #49 | 2026-11-17T14:38:37Z | 0.4 % | claude 4.7 % of a core, claude 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 69.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #50 | 2026-11-17T14:40:40Z | 0.4 % | claude 2.3 % of a core, syncthing 2.3 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 69.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #51 | 2026-11-17T14:42:44Z | 0.2 % | claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, claude 0.8 % of a core | 69.0 | 1575.0 | 0x0000000000000004 (SW power cap) |
| during #52 | 2026-11-17T14:44:47Z | 0.3 % | RadeonSoftware 1.6 % of a core, explorer 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 70.0 | 1680.0 | 0x0000000000000004 (SW power cap) |
| during #53 | 2026-11-17T14:46:51Z | 0.3 % | CrossDeviceService 1.5 % of a core, claude 0.8 % of a core, AcPowerNotification 0.8 % of a core | 69.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #54 | 2026-11-17T14:48:55Z | 0.2 % | OVRServer_x64 0.8 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 69.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #55 | 2026-11-17T14:50:58Z | 0.4 % | ArmouryCrate.DenoiseAI 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 0.8 % of a core | 69.0 | 1605.0 | 0x0000000000000004 (SW power cap) |
| during #56 | 2026-11-17T14:53:02Z | 0.2 % | claude 2.3 % of a core, explorer 0.8 % of a core, claude 0.8 % of a core | 70.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #57 | 2026-11-17T14:55:05Z | 0.5 % | bash 2.3 % of a core, claude 1.5 % of a core, RadeonSoftware 0.8 % of a core | 69.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #58 | 2026-11-17T14:57:09Z | 0.1 % | RadeonSoftware 0.8 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 69.0 | 1605.0 | 0x0000000000000004 (SW power cap) |
| during #59 | 2026-11-17T14:59:12Z | 0 % | ArmouryCrate.UserSessionHelper 0.8 % of a core | 69.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #60 | 2026-11-17T15:01:16Z | 0.1 % | PowerToys.MouseWithoutBorders 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 70.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #61 | 2026-11-17T15:03:19Z | 0.1 % | claude 1.6 % of a core, explorer 0.8 % of a core | 69.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| during #62 | 2026-11-17T15:05:23Z | 0.2 % | OVRServer_x64 1.6 % of a core, RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 70.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| during #63 | 2026-11-17T15:07:27Z | 0.7 % | ArmouryCrate.DenoiseAI 2.3 % of a core, AcPowerNotification 1.6 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 69.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #64 | 2026-11-17T15:09:30Z | 0.3 % | ArmouryCrate.DenoiseAI 1.6 % of a core, OneDrive.Sync.Service 0.8 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 70.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #65 | 2026-11-17T15:11:34Z | 1.1 % | claude 6.2 % of a core, claude 1.6 % of a core, CrossDeviceService 1.6 % of a core | 70.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #66 | 2026-11-17T15:13:37Z | 0.1 % | asus_framework 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 69.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #67 | 2026-11-17T15:15:41Z | 0.2 % | syncthing 1.5 % of a core, bash 0.8 % of a core, claude 0.8 % of a core | 69.0 | 1590.0 | 0x0000000000000004 (SW power cap) |
| during #68 | 2026-11-17T15:17:44Z | 0.1 % | claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 69.0 | 1590.0 | 0x0000000000000004 (SW power cap) |
| during #69 | 2026-11-17T15:19:48Z | 0.4 % | AcPowerNotification 2.3 % of a core, claude 1.5 % of a core, claude 0.8 % of a core | 70.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #70 | 2026-11-17T15:21:51Z | 0.7 % | claude 3.9 % of a core, claude 2.3 % of a core, claude 1.5 % of a core | 69.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #71 | 2026-11-17T15:23:55Z | 0.2 % | explorer 0.8 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 69.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #72 | 2026-11-17T15:25:58Z | 0.1 % | OVRServer_x64 0.8 % of a core, CrossDeviceService 0.8 % of a core | 49.0 | 210.0 | 0x0000000000000001 |
| during #73 | 2026-11-17T15:28:02Z | 0.6 % | claude 3.9 % of a core, explorer 1.6 % of a core, claude 1.6 % of a core | 38.0 | 210.0 | 0x0000000000000001 |
| during #74 | 2026-11-17T15:30:05Z | 0.1 % | RadeonSoftware 0.8 % of a core, explorer 0.8 % of a core | 37.0 | 210.0 | 0x0000000000000001 |
| during #75 | 2026-11-17T15:32:08Z | 0.2 % | FortiTray 2.3 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #76 | 2026-11-17T15:34:12Z | 0.1 % | syncthing 0.8 % of a core, FortiTray 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #77 | 2026-11-17T15:36:15Z | 0.3 % | nvcontainer 3.1 % of a core, RuntimeBroker 0.8 % of a core, OVRServer_x64 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #78 | 2026-11-17T15:38:19Z | 0 % | ChatGPT 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #79 | 2026-11-17T15:40:22Z | 0.2 % | claude 0.8 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #80 | 2026-11-17T15:42:26Z | 0.1 % | syncthing 0.8 % of a core, claude 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #81 | 2026-11-17T15:44:29Z | 0.2 % | claude 0.8 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #82 | 2026-11-17T15:46:32Z | 0.1 % | RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #83 | 2026-11-17T15:48:36Z | 0.3 % | claude 1.5 % of a core, PowerToys.PowerLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #84 | 2026-11-17T15:50:39Z | 0.3 % | syncthing 1.5 % of a core, pwsh 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #85 | 2026-11-17T15:52:43Z | 0.3 % | claude 0.8 % of a core, CrossDeviceService 0.8 % of a core, FortiTray 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #86 | 2026-11-17T15:54:46Z | 0 % | claude 0.8 % of a core | 37.0 | 1245.0 | 0x0000000000000001 |
| end | 2026-11-17T15:56:02Z | 0.4 % | OVRServer_x64 0.8 % of a core, OneDrive.Sync.Service 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 87, 'nvidia-smi': 0, 'none': 0})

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
| preflight | 2026-11-17T12:57:36.147+00:00 | 2026-11-17T12:57:44.334+00:00 | 8.187 |
| command | 2026-11-17T12:57:44.341+00:00 | 2026-11-17T15:55:58.754+00:00 | 10694.4 |
