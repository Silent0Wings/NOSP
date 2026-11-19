# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\163_gpu_visibility_jumpy_camera\run_all.bat`
- started 2026-11-19T09:23:37+00:00, ended 2026-11-19T12:36:25+00:00, 11568 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-19T09:23:37+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.8 % (limit 8 %, provisional); top: ArmouryCrate.UserSessionHelper 3.1 % of a core, claude 2.3 % of a core, AcPowerNotification 2.3 % of a core |
| P6 thermal | PASS | NVIDIA P0 34 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 110.6 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.3 % / during #2 0.1 % / during #3 0 % / during #4 0.2 % / during #5 0.2 % / during #6 0.2 % / during #7 0.1 % / during #8 0.1 % / during #9 0.1 % / during #10 0.2 % / during #11 0.4 % / during #12 0.3 % / during #13 0.2 % / during #14 0.1 % / during #15 0 % / during #16 0.1 % / during #17 0.1 % / during #18 0.5 % / during #19 0.2 % / during #20 1.9 % / during #21 0.3 % / during #22 0.3 % / during #23 0.2 % / during #24 0.3 % / during #25 0.2 % / during #26 0.1 % / during #27 0.1 % / during #28 0.1 % / during #29 0.6 % / during #30 0.3 % / during #31 0.3 % / during #32 0.3 % / during #33 0.3 % / during #34 0.3 % / during #35 0.3 % / during #36 0.3 % / during #37 0.1 % / during #38 0.6 % / during #39 0.3 % / during #40 0.1 % / during #41 0 % / during #42 0.5 % / during #43 0.4 % / during #44 0.1 % / during #45 0.4 % / during #46 0.2 % / during #47 0.3 % / during #48 0.2 % / during #49 0.2 % / during #50 0.2 % / during #51 0.4 % / during #52 0.1 % / during #53 0.2 % / during #54 0 % / during #55 0.3 % / during #56 0.5 % / during #57 0.5 % / during #58 0.1 % / during #59 0.3 % / during #60 0.4 % / during #61 1.7 % / during #62 0.2 % / during #63 0 % / during #64 0.1 % / during #65 0.2 % / during #66 0.3 % / during #67 0.3 % / during #68 0.2 % / during #69 0.3 % / during #70 0.4 % / during #71 0 % / during #72 0.5 % / during #73 0.1 % / during #74 0.3 % / during #75 0.3 % / during #76 0.2 % / during #77 0.2 % / during #78 0.2 % / during #79 0.2 % / during #80 0.1 % / during #81 0.7 % / during #82 0.3 % / during #83 0.4 % / during #84 0.8 % / during #85 0.1 % / during #86 0.5 % / during #87 0.2 % / during #88 0.1 % / during #89 0 % / during #90 0.2 % / during #91 0.5 % / during #92 0.6 % / during #93 0.3 % / end 0 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-19T09:25:41Z | 0.3 % | bash 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #2 | 2026-11-19T09:27:44Z | 0.1 % | RemoteDesktopCompanion 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #3 | 2026-11-19T09:29:48Z | 0 % | claude 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #4 | 2026-11-19T09:31:51Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 0.8 % of a core, AUEPMaster 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #5 | 2026-11-19T09:33:54Z | 0.2 % | claude 1.6 % of a core, AcPowerNotification 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #6 | 2026-11-19T09:35:58Z | 0.2 % | nvcontainer 3.1 % of a core, explorer 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #7 | 2026-11-19T09:38:01Z | 0.1 % | OneDrive.Sync.Service 0.8 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #8 | 2026-11-19T09:40:05Z | 0.1 % | syncthing 0.8 % of a core, claude 0.8 % of a core, AMDRSSrcExt 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #9 | 2026-11-19T09:42:08Z | 0.1 % | RadeonSoftware 1.6 % of a core, AcPowerNotification 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #10 | 2026-11-19T09:44:12Z | 0.2 % | claude 1.5 % of a core, RadeonSoftware 0.8 % of a core, explorer 0.8 % of a core | 51.0 | 1830.0 | 0x0000000000000000 |
| during #11 | 2026-11-19T09:46:15Z | 0.4 % | AcPowerNotification 2.3 % of a core, OneDrive.Sync.Service 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #12 | 2026-11-19T09:48:19Z | 0.3 % | explorer 2.3 % of a core, RadeonSoftware 0.8 % of a core, svchost 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #13 | 2026-11-19T09:50:22Z | 0.2 % | AcPowerNotification 1.6 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #14 | 2026-11-19T09:52:25Z | 0.1 % | RadeonSoftware 0.8 % of a core, OVRServer_x64 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #15 | 2026-11-19T09:54:29Z | 0 % | claude 0.8 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #16 | 2026-11-19T09:56:32Z | 0.1 % | RadeonSoftware 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 52.0 | 1830.0 | 0x0000000000000000 |
| during #17 | 2026-11-19T09:58:36Z | 0.1 % | ArmouryCrate.UserSessionHelper 0.8 % of a core, AcPowerNotification 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #18 | 2026-11-19T10:00:39Z | 0.5 % | claude 4.7 % of a core, pwsh 0.8 % of a core, OVRServer_x64 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #19 | 2026-11-19T10:02:43Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, AcPowerNotification 1.6 % of a core, claude 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #20 | 2026-11-19T10:04:46Z | 1.9 % | upc 24.9 % of a core, AcPowerNotification 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #21 | 2026-11-19T10:06:50Z | 0.3 % | claude 1.5 % of a core, AcPowerNotification 1.5 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #22 | 2026-11-19T10:08:53Z | 0.3 % | claude 3.1 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #23 | 2026-11-19T10:10:57Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, OVRServer_x64 0.8 % of a core, explorer 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #24 | 2026-11-19T10:13:00Z | 0.3 % | explorer 1.5 % of a core, nvcontainer 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #25 | 2026-11-19T10:15:04Z | 0.2 % | syncthing 3.1 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #26 | 2026-11-19T10:17:07Z | 0.1 % | sihost 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #27 | 2026-11-19T10:19:10Z | 0.1 % | syncthing 0.8 % of a core, claude 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #28 | 2026-11-19T10:21:14Z | 0.1 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #29 | 2026-11-19T10:23:17Z | 0.6 % | claude 4.7 % of a core, claude 0.8 % of a core, RuntimeBroker 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #30 | 2026-11-19T10:25:21Z | 0.3 % | claude 3.1 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #31 | 2026-11-19T10:27:24Z | 0.3 % | claude 2.3 % of a core, CrossDeviceService 0.8 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #32 | 2026-11-19T10:29:28Z | 0.3 % | OVRServer_x64 1.6 % of a core, RadeonSoftware 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #33 | 2026-11-19T10:31:31Z | 0.3 % | claude 0.8 % of a core, CrossDeviceService 0.8 % of a core, RadeonSoftware 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #34 | 2026-11-19T10:33:35Z | 0.3 % | claude 1.5 % of a core, claude 0.8 % of a core, syncthing 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #35 | 2026-11-19T10:35:38Z | 0.3 % | claude 1.6 % of a core, claude 1.6 % of a core, RadeonSoftware 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #36 | 2026-11-19T10:37:42Z | 0.3 % | OVRServer_x64 0.8 % of a core, PowerToys.ColorPickerUI 0.8 % of a core, RadeonSoftware 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #37 | 2026-11-19T10:39:45Z | 0.1 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, syncthing 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #38 | 2026-11-19T10:41:48Z | 0.6 % | claude 1.5 % of a core, PowerToys.Awake 1.5 % of a core, AcPowerNotification 1.5 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #39 | 2026-11-19T10:43:52Z | 0.3 % | ArmouryCrate.DenoiseAI 1.5 % of a core, CrossDeviceService 0.8 % of a core, MSPCManagerService 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #40 | 2026-11-19T10:45:55Z | 0.1 % | SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #41 | 2026-11-19T10:47:59Z | 0 % | none | 59.0 | 1830.0 | 0x0000000000000000 |
| during #42 | 2026-11-19T10:50:02Z | 0.5 % | nvcontainer 3.1 % of a core, OVRServer_x64 0.8 % of a core, RuntimeBroker 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #43 | 2026-11-19T10:52:06Z | 0.4 % | claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, SpotifyLauncher 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #44 | 2026-11-19T10:54:09Z | 0.1 % | PowerToys.MouseWithoutBorders 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #45 | 2026-11-19T10:56:13Z | 0.4 % | CrossDeviceService 3.1 % of a core, SpotifyLauncher 0.8 % of a core, tailscale-ipn 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #46 | 2026-11-19T10:58:16Z | 0.2 % | OneDrive.Sync.Service 1.5 % of a core, PowerToys.PowerLauncher 0.8 % of a core, claude 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #47 | 2026-11-19T11:00:20Z | 0.3 % | claude 2.3 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #48 | 2026-11-19T11:02:23Z | 0.2 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, SpotifyLauncher 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #49 | 2026-11-19T11:04:26Z | 0.2 % | OVRServer_x64 0.8 % of a core, PowerToys.ColorPickerUI 0.8 % of a core, explorer 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #50 | 2026-11-19T11:06:30Z | 0.2 % | RadeonSoftware 0.8 % of a core, SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #51 | 2026-11-19T11:08:33Z | 0.4 % | claude 0.8 % of a core, claude 0.8 % of a core, RadeonSoftware 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #52 | 2026-11-19T11:10:37Z | 0.1 % | RadeonSoftware 0.8 % of a core, OVRServer_x64 0.8 % of a core, AcPowerNotification 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #53 | 2026-11-19T11:12:40Z | 0.2 % | claude 2.3 % of a core, SpotifyLauncher 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #54 | 2026-11-19T11:14:44Z | 0 % | CrossDeviceService 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #55 | 2026-11-19T11:16:47Z | 0.3 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, OVRServer_x64 0.8 % of a core, explorer 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #56 | 2026-11-19T11:18:51Z | 0.5 % | claude 3.1 % of a core, RadeonSoftware 0.8 % of a core, OVRServer_x64 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #57 | 2026-11-19T11:20:54Z | 0.5 % | claude 5.4 % of a core, OVRServer_x64 0.8 % of a core, RadeonSoftware 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #58 | 2026-11-19T11:22:58Z | 0.1 % | SpotifyLauncher 0.8 % of a core, CrossDeviceService 0.8 % of a core, claude 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #59 | 2026-11-19T11:25:01Z | 0.3 % | claude 2.3 % of a core, explorer 0.8 % of a core, OVRServer_x64 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #60 | 2026-11-19T11:27:05Z | 0.4 % | syncthing 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, RadeonSoftware 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #61 | 2026-11-19T11:29:08Z | 1.7 % | BackgroundDownload 25.5 % of a core, SpotifyLauncher 0.8 % of a core, explorer 0.8 % of a core | 62.0 | 1830.0 | 0x0000000000000000 |
| during #62 | 2026-11-19T11:31:12Z | 0.2 % | claude 2.3 % of a core, RadeonSoftware 0.8 % of a core, AUEPMaster 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #63 | 2026-11-19T11:33:15Z | 0 % | ArmouryCrate.UserSessionHelper 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #64 | 2026-11-19T11:35:18Z | 0.1 % | claude 2.3 % of a core | 62.0 | 1830.0 | 0x0000000000000000 |
| during #65 | 2026-11-19T11:37:22Z | 0.2 % | asus_framework 1.5 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core, CrossDeviceService 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #66 | 2026-11-19T11:39:25Z | 0.3 % | claude 4.6 % of a core, claude 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #67 | 2026-11-19T11:41:29Z | 0.3 % | claude 2.3 % of a core, CrossDeviceService 0.8 % of a core, MSPCManagerService 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #68 | 2026-11-19T11:43:32Z | 0.2 % | CrossDeviceService 1.5 % of a core, asus_framework 0.8 % of a core, claude 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #69 | 2026-11-19T11:45:36Z | 0.3 % | claude 2.3 % of a core, CrossDeviceService 1.6 % of a core, SpotifyLauncher 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #70 | 2026-11-19T11:47:39Z | 0.4 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, claude 1.6 % of a core, claude 1.6 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #71 | 2026-11-19T11:49:42Z | 0 % | ArmouryCrate.UserSessionHelper 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #72 | 2026-11-19T11:51:46Z | 0.5 % | AcPowerNotification 2.3 % of a core, CrossDeviceService 1.5 % of a core, claude 1.5 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #73 | 2026-11-19T11:53:49Z | 0.1 % | ArmouryCrate.DenoiseAI 1.6 % of a core, claude 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #74 | 2026-11-19T11:55:53Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, MSPCManagerService 1.5 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #75 | 2026-11-19T11:57:56Z | 0.3 % | sihost 1.5 % of a core, RuntimeBroker 0.8 % of a core, claude 0.8 % of a core | 66.0 | 1800.0 | 0x0000000000000000 |
| during #76 | 2026-11-19T12:00:00Z | 0.2 % | claude 1.6 % of a core, explorer 0.8 % of a core, claude 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #77 | 2026-11-19T12:02:03Z | 0.2 % | nvcontainer 0.8 % of a core, syncthing 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #78 | 2026-11-19T12:04:07Z | 0.2 % | claude 0.8 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #79 | 2026-11-19T12:06:10Z | 0.2 % | claude 2.3 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #80 | 2026-11-19T12:08:14Z | 0.1 % | PowerToys.MouseWithoutBorders 0.8 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #81 | 2026-11-19T12:10:17Z | 0.7 % | claude 2.3 % of a core, CrossDeviceService 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #82 | 2026-11-19T12:12:20Z | 0.3 % | claude 1.6 % of a core, claude 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #83 | 2026-11-19T12:14:24Z | 0.4 % | claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, RadeonSoftware 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #84 | 2026-11-19T12:16:27Z | 0.8 % | ArmouryCrate.UserSessionHelper 3.1 % of a core, claude 2.3 % of a core, claude 1.6 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #85 | 2026-11-19T12:18:31Z | 0.1 % | claude 2.3 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #86 | 2026-11-19T12:20:34Z | 0.5 % | syncthing 3.1 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #87 | 2026-11-19T12:22:38Z | 0.2 % | claude 2.3 % of a core, SpotifyLauncher 0.8 % of a core, explorer 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #88 | 2026-11-19T12:24:41Z | 0.1 % | claude 1.6 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #89 | 2026-11-19T12:26:45Z | 0 % | claude 0.8 % of a core | 62.0 | 1830.0 | 0x0000000000000000 |
| during #90 | 2026-11-19T12:28:48Z | 0.2 % | SpotifyLauncher 0.8 % of a core, taskhostw 0.8 % of a core, OVRServer_x64 0.8 % of a core | 62.0 | 1830.0 | 0x0000000000000000 |
| during #91 | 2026-11-19T12:30:52Z | 0.5 % | CrossDeviceService 3.1 % of a core, explorer 0.8 % of a core, OVRServer_x64 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #92 | 2026-11-19T12:32:55Z | 0.6 % | claude 3.9 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #93 | 2026-11-19T12:34:59Z | 0.3 % | claude 3.1 % of a core, SpotifyLauncher 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| end | 2026-11-19T12:36:24Z | 0 % | syncthing 0.8 % of a core | 56.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 94, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 49 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 49 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 62.0, quiet_s 188.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-19T09:23:29.167+00:00 | 2026-11-19T09:23:37.620+00:00 | 8.453 |
| command | 2026-11-19T09:23:37.626+00:00 | 2026-11-19T12:36:20.681+00:00 | 11563.1 |
