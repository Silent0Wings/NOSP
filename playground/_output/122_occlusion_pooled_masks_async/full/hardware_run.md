# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\122_occlusion_pooled_masks_async\run_all.bat`
- started 2026-11-17T23:49:07+00:00, ended 2026-11-18T02:52:17+00:00, 10990 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-17T23:49:07+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.2 % (limit 8 %, provisional); top: OVRServer_x64 1.5 % of a core, claude 1.5 % of a core, syncthing 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P8 33 C 210 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 119.9 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.2 % / during #2 0.4 % / during #3 2.5 % / during #4 0.9 % / during #5 0.1 % / during #6 3.8 % / during #7 0.1 % / during #8 0.2 % / during #9 2.8 % / during #10 0.3 % / during #11 0.3 % / during #12 0.2 % / during #13 0.4 % / during #14 0 % / during #15 0 % / during #16 0.6 % / during #17 1.1 % / during #18 0.7 % / during #19 1 % / during #20 0.3 % / during #21 0.3 % / during #22 0.4 % / during #23 0.1 % / during #24 0.4 % / during #25 0.4 % / during #26 0.2 % / during #27 0.2 % / during #28 0.3 % / during #29 0.5 % / during #30 0.2 % / during #31 0.3 % / during #32 0.2 % / during #33 0.2 % / during #34 0.5 % / during #35 0.2 % / during #36 0.5 % / during #37 0.2 % / during #38 0.4 % / during #39 0.2 % / during #40 0 % / during #41 0.2 % / during #42 0.1 % / during #43 0.1 % / during #44 0.4 % / during #45 0.5 % / during #46 0.4 % / during #47 0.3 % / during #48 0.2 % / during #49 0.2 % / during #50 0.1 % / during #51 0.6 % / during #52 0.1 % / during #53 0.3 % / during #54 0.1 % / during #55 0.2 % / during #56 0.6 % / during #57 0.1 % / during #58 0.2 % / during #59 0.2 % / during #60 0.1 % / during #61 0.3 % / during #62 0.3 % / during #63 0.2 % / during #64 0 % / during #65 0.4 % / during #66 0.2 % / during #67 0.3 % / during #68 0 % / during #69 0.7 % / during #70 0.2 % / during #71 0.2 % / during #72 0.6 % / during #73 0.2 % / during #74 0.4 % / during #75 0.2 % / during #76 0.5 % / during #77 3 % / during #78 2.3 % / during #79 0.3 % / during #80 0.5 % / during #81 0.1 % / during #82 0.3 % / during #83 0.1 % / during #84 0.3 % / during #85 0.1 % / during #86 0 % / during #87 0 % / during #88 0.1 % / end 0.1 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-17T23:51:10Z | 0.2 % | claude 1.6 % of a core, RadeonSoftware 0.8 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #2 | 2026-11-17T23:53:14Z | 0.4 % | claude 1.6 % of a core, CrossDeviceService 0.8 % of a core, syncthing 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000000 |
| during #3 | 2026-11-17T23:55:18Z | 2.5 % | claude 12.4 % of a core, claude 12.4 % of a core, claude 10.1 % of a core | 66.0 | 1830.0 | 0x0000000000000000 |
| during #4 | 2026-11-17T23:57:21Z | 0.9 % | claude 7.8 % of a core, claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core | 67.0 | 1830.0 | 0x0000000000000000 |
| during #5 | 2026-11-17T23:59:24Z | 0.1 % | PowerToys.MouseWithoutBorders 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000000 |
| during #6 | 2026-11-18T00:01:28Z | 3.8 % | claude 28.7 % of a core, claude 13.2 % of a core, claude 6.2 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #7 | 2026-11-18T00:03:32Z | 0.1 % | nvcontainer 0.8 % of a core, CrossDeviceService 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #8 | 2026-11-18T00:05:35Z | 0.2 % | claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 67.0 | 1830.0 | 0x0000000000000000 |
| during #9 | 2026-11-18T00:07:39Z | 2.8 % | claude 15.5 % of a core, claude 9.3 % of a core, claude 7 % of a core | 70.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #10 | 2026-11-18T00:09:42Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, explorer 0.8 % of a core, PowerToys.Awake 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #11 | 2026-11-18T00:11:46Z | 0.3 % | claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, CrossDeviceService 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #12 | 2026-11-18T00:13:49Z | 0.2 % | claude 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #13 | 2026-11-18T00:15:53Z | 0.4 % | claude 2.3 % of a core, claude 0.8 % of a core, CrossDeviceService 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000000 |
| during #14 | 2026-11-18T00:17:56Z | 0 % | claude 0.8 % of a core | 67.0 | 1830.0 | 0x0000000000000000 |
| during #15 | 2026-11-18T00:20:00Z | 0 % | OVRServer_x64 0.8 % of a core | 68.0 | 1830.0 | 0x0000000000000000 |
| during #16 | 2026-11-18T00:22:04Z | 0.6 % | claude 3.1 % of a core, AcPowerNotification 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core | 69.0 | 1815.0 | 0x0000000000000000 |
| during #17 | 2026-11-18T00:24:07Z | 1.1 % | claude 6.2 % of a core, claude 3.9 % of a core, syncthing 3.1 % of a core | 66.0 | 1815.0 | 0x0000000000000000 |
| during #18 | 2026-11-18T00:26:11Z | 0.7 % | claude 4.6 % of a core, claude 3.1 % of a core, FortiTray 1.5 % of a core | 66.0 | 1815.0 | 0x0000000000000000 |
| during #19 | 2026-11-18T00:28:14Z | 1 % | claude 9.3 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #20 | 2026-11-18T00:30:18Z | 0.3 % | claude 1.6 % of a core, OVRServer_x64 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #21 | 2026-11-18T00:32:21Z | 0.3 % | OneDrive 1.6 % of a core, claude 1.6 % of a core, RadeonSoftware 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #22 | 2026-11-18T00:34:25Z | 0.4 % | ArmouryCrate.DenoiseAI 1.5 % of a core, PowerToys.PowerLauncher 0.8 % of a core, python3.9 0.8 % of a core | 67.0 | 1830.0 | 0x0000000000000000 |
| during #23 | 2026-11-18T00:36:28Z | 0.1 % | claude 1.6 % of a core, SpotifyLauncher 0.8 % of a core | 67.0 | 1830.0 | 0x0000000000000000 |
| during #24 | 2026-11-18T00:38:32Z | 0.4 % | AcPowerNotification 2.3 % of a core, OneDrive.Sync.Service 1.6 % of a core, RadeonSoftware 0.8 % of a core | 69.0 | 1815.0 | 0x0000000000000000 |
| during #25 | 2026-11-18T00:40:35Z | 0.4 % | ArmouryCrate.DenoiseAI 1.6 % of a core, AcPowerNotification 1.6 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 67.0 | 1815.0 | 0x0000000000000000 |
| during #26 | 2026-11-18T00:42:39Z | 0.2 % | OVRServer_x64 0.8 % of a core, RadeonSoftware 0.8 % of a core, CrossDeviceService 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #27 | 2026-11-18T00:44:42Z | 0.2 % | codex 0.8 % of a core, RadeonSoftware 0.8 % of a core, ChatGPT 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #28 | 2026-11-18T00:46:46Z | 0.3 % | OVRServer_x64 2.3 % of a core, CrossDeviceService 1.5 % of a core, claude 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000000 |
| during #29 | 2026-11-18T00:48:49Z | 0.5 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core, CrossDeviceService 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #30 | 2026-11-18T00:50:53Z | 0.2 % | claude 1.6 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #31 | 2026-11-18T00:52:56Z | 0.3 % | bash 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 0.8 % of a core | 60.0 | 1830.0 | 0x0000000000000000 |
| during #32 | 2026-11-18T00:55:00Z | 0.2 % | OVRServer_x64 1.5 % of a core, claude 1.5 % of a core, RadeonSoftware 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000000 |
| during #33 | 2026-11-18T00:57:03Z | 0.2 % | RadeonSoftware 0.8 % of a core, SpotifyLauncher 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 67.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #34 | 2026-11-18T00:59:07Z | 0.5 % | AcPowerNotification 2.3 % of a core, claude 1.6 % of a core, claude 1.6 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #35 | 2026-11-18T01:01:10Z | 0.2 % | claude 1.6 % of a core, AcPowerNotification 0.8 % of a core, claude 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #36 | 2026-11-18T01:03:14Z | 0.5 % | ArmouryCrate.DenoiseAI 1.5 % of a core, AcPowerNotification 1.5 % of a core, claude 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #37 | 2026-11-18T01:05:17Z | 0.2 % | explorer 1.6 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 65.0 | 1830.0 | 0x0000000000000000 |
| during #38 | 2026-11-18T01:07:21Z | 0.4 % | explorer 0.8 % of a core, CrossDeviceService 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #39 | 2026-11-18T01:09:24Z | 0.2 % | claude 0.8 % of a core, FortiTray 0.8 % of a core, asus_framework 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #40 | 2026-11-18T01:11:28Z | 0 % | RadeonSoftware 0.8 % of a core | 66.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #41 | 2026-11-18T01:13:31Z | 0.2 % | bash 2.3 % of a core, RuntimeBroker 0.8 % of a core, ChatGPT 0.8 % of a core | 68.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #42 | 2026-11-18T01:15:35Z | 0.1 % | PowerToys.MouseWithoutBorders 0.8 % of a core, nvcontainer 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 68.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #43 | 2026-11-18T01:17:39Z | 0.1 % | RuntimeBroker 0.8 % of a core, OVRServer_x64 0.8 % of a core | 67.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #44 | 2026-11-18T01:19:42Z | 0.4 % | claude 3.1 % of a core, claude 1.5 % of a core, OVRServer_x64 0.8 % of a core | 65.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #45 | 2026-11-18T01:21:46Z | 0.5 % | ArmouryCrate.DenoiseAI 1.5 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 67.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #46 | 2026-11-18T01:23:49Z | 0.4 % | claude 2.3 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core, OVRServer_x64 0.8 % of a core | 67.0 | 1815.0 | 0x0000000000000000 |
| during #47 | 2026-11-18T01:25:53Z | 0.3 % | claude 1.6 % of a core, OVRServer_x64 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 68.0 | 1815.0 | 0x0000000000000000 |
| during #48 | 2026-11-18T01:27:56Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, pwsh 0.8 % of a core, explorer 0.8 % of a core | 68.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #49 | 2026-11-18T01:30:00Z | 0.2 % | RadeonSoftware 1.5 % of a core, claude 1.5 % of a core, explorer 0.8 % of a core | 66.0 | 1815.0 | 0x0000000000000000 |
| during #50 | 2026-11-18T01:32:04Z | 0.1 % | SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core | 64.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #51 | 2026-11-18T01:34:07Z | 0.6 % | AcPowerNotification 2.3 % of a core, claude 1.5 % of a core, syncthing 1.5 % of a core | 67.0 | 1830.0 | 0x0000000000000000 |
| during #52 | 2026-11-18T01:36:11Z | 0.1 % | FortiTray 0.8 % of a core, conhost 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 67.0 | 1815.0 | 0x0000000000000000 |
| during #53 | 2026-11-18T01:38:15Z | 0.3 % | claude 2.3 % of a core, RadeonSoftware 0.8 % of a core, explorer 0.8 % of a core | 68.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #54 | 2026-11-18T01:40:18Z | 0.1 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, RadeonSoftware 0.8 % of a core | 68.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #55 | 2026-11-18T01:42:22Z | 0.2 % | RuntimeBroker 1.6 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 64.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #56 | 2026-11-18T01:44:26Z | 0.6 % | CrossDeviceService 3.1 % of a core, AcPowerNotification 1.6 % of a core, claude 0.8 % of a core | 66.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #57 | 2026-11-18T01:46:29Z | 0.1 % | AcPowerNotification 1.6 % of a core, claude 0.8 % of a core | 68.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #58 | 2026-11-18T01:48:33Z | 0.2 % | AcPowerNotification 1.5 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 68.0 | 1755.0 | 0x0000000000000004 (SW power cap) |
| during #59 | 2026-11-18T01:50:37Z | 0.2 % | nvcontainer 0.8 % of a core, RuntimeBroker 0.8 % of a core, claude 0.8 % of a core | 69.0 | 1725.0 | 0x0000000000000004 (SW power cap) |
| during #60 | 2026-11-18T01:52:40Z | 0.1 % | claude 1.6 % of a core, RadeonSoftware 0.8 % of a core | 69.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #61 | 2026-11-18T01:54:44Z | 0.3 % | claude 1.5 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core, RadeonSoftware 0.8 % of a core | 69.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #62 | 2026-11-18T01:56:48Z | 0.3 % | claude 1.6 % of a core, RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #63 | 2026-11-18T01:58:51Z | 0.2 % | ChatGPT 1.6 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 66.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #64 | 2026-11-18T02:00:55Z | 0 % | none | 67.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #65 | 2026-11-18T02:02:59Z | 0.4 % | AcPowerNotification 2.3 % of a core, claude 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core | 68.0 | 1815.0 | 0x0000000000000000 |
| during #66 | 2026-11-18T02:05:02Z | 0.2 % | claude 1.5 % of a core, OVRServer_x64 0.8 % of a core, explorer 0.8 % of a core | 68.0 | 1815.0 | 0x0000000000000000 |
| during #67 | 2026-11-18T02:07:06Z | 0.3 % | AcPowerNotification 2.3 % of a core, FortiTray 0.8 % of a core, claude 0.8 % of a core | 69.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #68 | 2026-11-18T02:09:10Z | 0 % | none | 68.0 | 1815.0 | 0x0000000000000000 |
| during #69 | 2026-11-18T02:11:13Z | 0.7 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core, explorer 0.8 % of a core | 63.0 | 1830.0 | 0x0000000000000000 |
| during #70 | 2026-11-18T02:13:17Z | 0.2 % | bash 1.6 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 66.0 | 1830.0 | 0x0000000000000004 (SW power cap) |
| during #71 | 2026-11-18T02:15:20Z | 0.2 % | RadeonSoftware 0.8 % of a core, RuntimeBroker 0.8 % of a core, claude 0.8 % of a core | 68.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #72 | 2026-11-18T02:17:24Z | 0.6 % | ArmouryCrate.DenoiseAI 2.3 % of a core, AcPowerNotification 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core | 69.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #73 | 2026-11-18T02:19:28Z | 0.2 % | claude 1.5 % of a core, SpotifyLauncher 0.8 % of a core, RadeonSoftware 0.8 % of a core | 69.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #74 | 2026-11-18T02:21:31Z | 0.4 % | claude 3.1 % of a core, OVRServer_x64 1.6 % of a core, claude 0.8 % of a core | 70.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #75 | 2026-11-18T02:23:35Z | 0.2 % | claude 1.5 % of a core, CrossDeviceService 0.8 % of a core, claude 0.8 % of a core | 70.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #76 | 2026-11-18T02:25:39Z | 0.5 % | claude 3.1 % of a core, explorer 0.8 % of a core, OVRServer_x64 0.8 % of a core | 64.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #77 | 2026-11-18T02:27:43Z | 3 % | BackgroundDownload 41.7 % of a core, claude 2.3 % of a core, OneDrive.Sync.Service 0.8 % of a core | 66.0 | 1725.0 | 0x0000000000000004 (SW power cap) |
| during #78 | 2026-11-18T02:29:47Z | 2.3 % | BackgroundDownload 31.7 % of a core, claude 1.5 % of a core, OVRServer_x64 0.8 % of a core | 68.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #79 | 2026-11-18T02:31:51Z | 0.3 % | claude 1.6 % of a core, smartscreen 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 69.0 | 1770.0 | 0x0000000000000004 (SW power cap) |
| during #80 | 2026-11-18T02:33:54Z | 0.5 % | claude 3.1 % of a core, CrossDeviceService 1.5 % of a core, PowerToys.ColorPickerUI 0.8 % of a core | 69.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #81 | 2026-11-18T02:35:58Z | 0.1 % | claude 0.8 % of a core, ChatGPT 0.8 % of a core | 69.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #82 | 2026-11-18T02:38:02Z | 0.3 % | explorer 1.5 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 69.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #83 | 2026-11-18T02:40:05Z | 0.1 % | CrossDeviceService 1.5 % of a core, claude 0.8 % of a core | 70.0 | 1785.0 | 0x0000000000000004 (SW power cap) |
| during #84 | 2026-11-18T02:42:09Z | 0.3 % | AcPowerNotification 1.5 % of a core, claude 0.8 % of a core, RadeonSoftware 0.8 % of a core | 70.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #85 | 2026-11-18T02:44:13Z | 0.1 % | syncthing 0.8 % of a core, claude 0.8 % of a core | 65.0 | 1815.0 | 0x0000000000000004 (SW power cap) |
| during #86 | 2026-11-18T02:46:16Z | 0 % | OVRServer_x64 0.8 % of a core | 65.0 | 1800.0 | 0x0000000000000004 (SW power cap) |
| during #87 | 2026-11-18T02:48:20Z | 0 % | none | 67.0 | 1815.0 | 0x0000000000000000 |
| during #88 | 2026-11-18T02:50:23Z | 0.1 % | SpotifyLauncher 0.8 % of a core, OneDrive.Sync.Service 0.8 % of a core, ChatGPT 0.8 % of a core | 68.0 | 1815.0 | 0x0000000000000000 |
| end | 2026-11-18T02:52:17Z | 0.1 % | RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 51.0 | 210.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 89, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P8 53 C 210 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P8 53 C 210 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 0.0, quiet_s 182.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-17T23:48:59.772+00:00 | 2026-11-17T23:49:07.412+00:00 | 7.639 |
| command | 2026-11-17T23:49:07.418+00:00 | 2026-11-18T02:52:13.680+00:00 | 10986.3 |
