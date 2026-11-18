# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\124_occlusion_visible_part_lod\run_all.bat`
- started 2026-11-18T03:50:25+00:00, ended 2026-11-18T08:18:50+00:00, 16106 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-18T03:50:25+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 2.7 % (limit 8 %, provisional); top: claude 19.4 % of a core, claude 13.2 % of a core, claude 9.3 % of a core |
| P6 thermal | PASS | NVIDIA P8 33 C 210 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 120.7 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 3.7 % / during #2 3.4 % / during #3 3 % / during #4 3.2 % / during #5 3.6 % / during #6 3.1 % / during #7 3.3 % / during #8 3.5 % / during #9 5.7 % / during #10 3 % / during #11 3.8 % / during #12 4.1 % / during #13 3.4 % / during #14 3.9 % / during #15 6.4 % / during #16 3.1 % / during #17 0.7 % / during #18 0.2 % / during #19 0.3 % / during #20 0.7 % / during #21 0.1 % / during #22 0.5 % / during #23 0.1 % / during #24 0.3 % / during #25 0.3 % / during #26 0.3 % / during #27 0.3 % / during #28 0.3 % / during #29 0.1 % / during #30 0.2 % / during #31 0.4 % / during #32 0.3 % / during #33 0.1 % / during #34 0.3 % / during #35 0.2 % / during #36 1.3 % / during #37 0.5 % / during #38 0.4 % / during #39 0.3 % / during #40 0.4 % / during #41 0.2 % / during #42 17.3 % / during #43 0.5 % / during #44 0.4 % / during #45 0.9 % / during #46 0.5 % / during #47 0.7 % / during #48 0.3 % / during #49 0.2 % / during #50 0.1 % / during #51 0.2 % / during #52 7.3 % / during #53 8 % / during #54 6.6 % / during #55 8.4 % / during #56 3.8 % / during #57 3.7 % / during #58 2.7 % / during #59 4.8 % / during #60 4.1 % / during #61 3.8 % / during #62 2.2 % / during #63 1.5 % / during #64 2.4 % / during #65 2.4 % / during #66 1.7 % / during #67 3.4 % / during #68 3.8 % / during #69 16 % / during #70 0.3 % / during #71 0.1 % / during #72 0.4 % / during #73 0.4 % / during #74 0 % / during #75 0.4 % / during #76 0.4 % / during #77 0.2 % / during #78 0 % / during #79 0.3 % / during #80 0.2 % / during #81 0.9 % / during #82 0.3 % / during #83 0.8 % / during #84 0.7 % / during #85 0.3 % / during #86 0.4 % / during #87 0.2 % / during #88 0.3 % / during #89 0.4 % / during #90 0.4 % / during #91 0.2 % / during #92 0.3 % / during #93 0.3 % / during #94 0 % / during #95 0.6 % / during #96 1.1 % / during #97 0.5 % / during #98 0.3 % / during #99 0.1 % / during #100 0.6 % / during #101 0.2 % / during #102 0.3 % / during #103 0.2 % / during #104 0.6 % / during #105 0.1 % / during #106 0.3 % / during #107 0 % / during #108 0.1 % / during #109 0.1 % / during #110 0.5 % / during #111 0.2 % / during #112 0.4 % / during #113 0.1 % / during #114 0.3 % / during #115 0.2 % / during #116 0 % / during #117 0.1 % / during #118 0.1 % / during #119 0.1 % / during #120 0.1 % / during #121 0.3 % / during #122 0.6 % / during #123 0.3 % / during #124 0.3 % / during #125 0.2 % / during #126 0.2 % / during #127 0.2 % / during #128 0 % / during #129 0.4 % / during #130 1.2 % / end 0.8 % (limit 8 %); worst at during #42: AUEPMaster 113.5 % of a core, git 105.8 % of a core, GitHubDesktop 26.4 % of a core |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-18T03:52:28Z | 3.7 % | claude 20.2 % of a core, claude 17.9 % of a core, claude 5.4 % of a core | 40.0 | 1245.0 | 0x0000000000000001 |
| during #2 | 2026-11-18T03:54:32Z | 3.4 % | claude 22.4 % of a core, claude 16.2 % of a core, claude 10.8 % of a core | 40.0 | 1245.0 | 0x0000000000000001 |
| during #3 | 2026-11-18T03:56:36Z | 3 % | claude 22.4 % of a core, claude 19.3 % of a core, RadeonSoftware 1.5 % of a core | 34.0 | 210.0 | 0x0000000000000001 |
| during #4 | 2026-11-18T03:58:40Z | 3.2 % | claude 21.6 % of a core, claude 17.8 % of a core, claude 3.1 % of a core | 33.0 | 210.0 | 0x0000000000000001 |
| during #5 | 2026-11-18T04:00:43Z | 3.6 % | claude 24.7 % of a core, claude 18.6 % of a core, claude 7 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #6 | 2026-11-18T04:02:47Z | 3.1 % | claude 29.4 % of a core, claude 17.8 % of a core, SpotifyLauncher 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #7 | 2026-11-18T04:04:51Z | 3.3 % | claude 29.6 % of a core, claude 20.2 % of a core, claude 0.8 % of a core | 32.0 | 210.0 | 0x0000000000000001 |
| during #8 | 2026-11-18T04:06:55Z | 3.5 % | claude 26.3 % of a core, claude 17 % of a core, AcPowerNotification 2.3 % of a core | 33.0 | 210.0 | 0x0000000000000001 |
| during #9 | 2026-11-18T04:08:58Z | 5.7 % | claude 28.8 % of a core, claude 19.4 % of a core, sihost 14.8 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #10 | 2026-11-18T04:11:02Z | 3 % | claude 23.3 % of a core, claude 20.2 % of a core, CrossDeviceService 0.8 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #11 | 2026-11-18T04:13:06Z | 3.8 % | claude 31 % of a core, claude 13.9 % of a core, claude 4.6 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #12 | 2026-11-18T04:15:10Z | 4.1 % | claude 25.6 % of a core, claude 17 % of a core, claude 13.9 % of a core | 32.0 | 210.0 | 0x0000000000000001 |
| during #13 | 2026-11-18T04:17:13Z | 3.4 % | claude 19.5 % of a core, claude 19.5 % of a core, claude 7.8 % of a core | 34.0 | 210.0 | 0x0000000000000001 |
| during #14 | 2026-11-18T04:19:17Z | 3.9 % | claude 22.5 % of a core, claude 17.8 % of a core, ArmouryCrate.DenoiseAI 3.9 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #15 | 2026-11-18T04:21:21Z | 6.4 % | claude 31.9 % of a core, claude 27.2 % of a core, claude 26.4 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #16 | 2026-11-18T04:23:25Z | 3.1 % | claude 27.2 % of a core, claude 8.5 % of a core, claude 7 % of a core | 31.0 | 210.0 | 0x0000000000000001 |
| during #17 | 2026-11-18T04:25:28Z | 0.7 % | claude 7 % of a core, claude 1.5 % of a core, PowerToys.PowerLauncher 0.8 % of a core | 33.0 | 210.0 | 0x0000000000000001 |
| during #18 | 2026-11-18T04:27:32Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, OVRServer_x64 0.8 % of a core, CrossDeviceService 0.8 % of a core | 34.0 | 210.0 | 0x0000000000000001 |
| during #19 | 2026-11-18T04:29:35Z | 0.3 % | ArmouryCrate.DenoiseAI 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 0.8 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #20 | 2026-11-18T04:31:39Z | 0.7 % | claude 2.3 % of a core, AcPowerNotification 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core | 34.0 | 210.0 | 0x0000000000000001 |
| during #21 | 2026-11-18T04:33:42Z | 0.1 % | RadeonSoftware 1.5 % of a core | 31.0 | 210.0 | 0x0000000000000001 |
| during #22 | 2026-11-18T04:35:46Z | 0.5 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, bash 1.6 % of a core, FortiTray 0.8 % of a core | 34.0 | 210.0 | 0x0000000000000001 |
| during #23 | 2026-11-18T04:37:49Z | 0.1 % | RadeonSoftware 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, AcPowerNotification 0.8 % of a core | 34.0 | 210.0 | 0x0000000000000001 |
| during #24 | 2026-11-18T04:39:53Z | 0.3 % | AcPowerNotification 2.3 % of a core, claude 1.5 % of a core, claude 0.8 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #25 | 2026-11-18T04:41:56Z | 0.3 % | claude 3.1 % of a core, RadeonSoftware 0.8 % of a core, CrossDeviceService 0.8 % of a core | 33.0 | 210.0 | 0x0000000000000001 |
| during #26 | 2026-11-18T04:44:00Z | 0.3 % | CrossDeviceService 0.8 % of a core, OVRServer_x64 0.8 % of a core, syncthing 0.8 % of a core | 33.0 | 210.0 | 0x0000000000000001 |
| during #27 | 2026-11-18T04:46:03Z | 0.3 % | CrossDeviceService 1.6 % of a core, ChatGPT 0.8 % of a core, AMDRSSrcExt 0.8 % of a core | 34.0 | 210.0 | 0x0000000000000001 |
| during #28 | 2026-11-18T04:48:06Z | 0.3 % | syncthing 3.1 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #29 | 2026-11-18T04:50:10Z | 0.1 % | OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #30 | 2026-11-18T04:52:13Z | 0.2 % | claude 1.6 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 31.0 | 210.0 | 0x0000000000000001 |
| during #31 | 2026-11-18T04:54:17Z | 0.4 % | claude 3.1 % of a core, OVRServer_x64 1.6 % of a core, RadeonSoftware 0.8 % of a core | 33.0 | 210.0 | 0x0000000000000001 |
| during #32 | 2026-11-18T04:56:20Z | 0.3 % | claude 2.3 % of a core, msedgewebview2 0.8 % of a core, CrossDeviceService 0.8 % of a core | 34.0 | 210.0 | 0x0000000000000001 |
| during #33 | 2026-11-18T04:58:24Z | 0.1 % | CrossDeviceService 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #34 | 2026-11-18T05:00:27Z | 0.3 % | explorer 0.8 % of a core, OVRServer_x64 0.8 % of a core, RuntimeBroker 0.8 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #35 | 2026-11-18T05:02:31Z | 0.2 % | RadeonSoftware 1.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, CrossDeviceService 0.8 % of a core | 31.0 | 210.0 | 0x0000000000000001 |
| during #36 | 2026-11-18T05:04:34Z | 1.3 % | claude 6.2 % of a core, AMDRSServ 5.4 % of a core, claude 2.3 % of a core | 34.0 | 210.0 | 0x0000000000000001 |
| during #37 | 2026-11-18T05:06:38Z | 0.5 % | claude 4.7 % of a core, syncthing 2.3 % of a core, codex 0.8 % of a core | 34.0 | 210.0 | 0x0000000000000001 |
| during #38 | 2026-11-18T05:08:41Z | 0.4 % | AcPowerNotification 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, nvcontainer 0.8 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #39 | 2026-11-18T05:10:45Z | 0.3 % | claude 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, OneDrive.Sync.Service 0.8 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #40 | 2026-11-18T05:12:48Z | 0.4 % | PowerToys.PowerLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core, RemoteDesktopCompanion 0.8 % of a core | 31.0 | 210.0 | 0x0000000000000001 |
| during #41 | 2026-11-18T05:14:52Z | 0.2 % | claude 0.8 % of a core, pwsh 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 33.0 | 210.0 | 0x0000000000000001 |
| during #42 | 2026-11-18T05:16:56Z | 17.3 % | AUEPMaster 113.5 % of a core, git 105.8 % of a core, GitHubDesktop 26.4 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #43 | 2026-11-18T05:18:59Z | 0.5 % | GitHubDesktop 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core, claude 1.6 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #44 | 2026-11-18T05:21:03Z | 0.4 % | GitHubDesktop 3.1 % of a core, claude 2.3 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #45 | 2026-11-18T05:23:06Z | 0.9 % | GitHubDesktop 3.9 % of a core, FortiTray 2.3 % of a core, claude 2.3 % of a core | 34.0 | 210.0 | 0x0000000000000001 |
| during #46 | 2026-11-18T05:25:10Z | 0.5 % | claude 3.1 % of a core, GitHubDesktop 2.3 % of a core, RuntimeBroker 0.8 % of a core | 32.0 | 210.0 | 0x0000000000000001 |
| during #47 | 2026-11-18T05:27:13Z | 0.7 % | GitHubDesktop 2.3 % of a core, CrossDeviceService 2.3 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core | 34.0 | 210.0 | 0x0000000000000001 |
| during #48 | 2026-11-18T05:29:17Z | 0.3 % | claude 0.8 % of a core, claude 0.8 % of a core, RadeonSoftware 0.8 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #49 | 2026-11-18T05:31:20Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, RadeonSoftware 0.8 % of a core, msedgewebview2 0.8 % of a core | 35.0 | 210.0 | 0x0000000000000001 |
| during #50 | 2026-11-18T05:33:24Z | 0.1 % | ArmouryCrate.UserSessionHelper 2.3 % of a core | 36.0 | 210.0 | 0x0000000000000001 |
| during #51 | 2026-11-18T05:35:27Z | 0.2 % | ArmouryCrate.DenoiseAI 1.6 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 31.0 | 210.0 | 0x0000000000000001 |
| during #52 | 2026-11-18T05:37:31Z | 7.3 % | OneDrive.Sync.Service 110.5 % of a core, CrossDeviceService 1.5 % of a core, AcPowerNotification 1.5 % of a core | 34.0 | 210.0 | 0x0000000000000001 |
| during #53 | 2026-11-18T05:39:35Z | 8 % | claude 46.7 % of a core, claude 36.5 % of a core, claude 30.3 % of a core | 34.0 | 1245.0 | 0x0000000000000001 |
| during #54 | 2026-11-18T05:41:40Z | 6.6 % | claude 34.9 % of a core, claude 33.3 % of a core, claude 22.5 % of a core | 34.0 | 1245.0 | 0x0000000000000001 |
| during #55 | 2026-11-18T05:43:46Z | 8.4 % | chrome 48.1 % of a core, chrome 37.2 % of a core, claude 23.3 % of a core | 34.0 | 1245.0 | 0x0000000000000001 |
| during #56 | 2026-11-18T05:45:51Z | 3.8 % | chrome 25.6 % of a core, chrome 20.9 % of a core, chrome 7 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |
| during #57 | 2026-11-18T05:47:55Z | 3.7 % | chrome 25.5 % of a core, chrome 20.1 % of a core, claude 3.1 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |
| during #58 | 2026-11-18T05:50:00Z | 2.7 % | chrome 21.6 % of a core, chrome 19.3 % of a core, explorer 0.8 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |
| during #59 | 2026-11-18T05:52:04Z | 4.8 % | chrome 32.4 % of a core, chrome 20.9 % of a core, claude 10 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |
| during #60 | 2026-11-18T05:54:09Z | 4.1 % | chrome 27.2 % of a core, chrome 25.6 % of a core, claude 5.4 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |
| during #61 | 2026-11-18T05:56:14Z | 3.8 % | chrome 22.4 % of a core, chrome 20.1 % of a core, chrome 6.2 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |
| during #62 | 2026-11-18T05:58:19Z | 2.2 % | chrome 17 % of a core, chrome 13.9 % of a core, claude 1.5 % of a core | 38.0 | 1245.0 | 0x0000000000000001 |
| during #63 | 2026-11-18T06:00:24Z | 1.5 % | chrome 14 % of a core, chrome 6.2 % of a core, RadeonSoftware 0.8 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #64 | 2026-11-18T06:02:29Z | 2.4 % | chrome 18.6 % of a core, chrome 13.2 % of a core, chrome 1.6 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #65 | 2026-11-18T06:04:35Z | 2.4 % | chrome 22.4 % of a core, chrome 12.4 % of a core, AcPowerNotification 1.5 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #66 | 2026-11-18T06:06:40Z | 1.7 % | chrome 14.8 % of a core, chrome 10.9 % of a core, claude 0.8 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #67 | 2026-11-18T06:08:45Z | 3.4 % | chrome 20.1 % of a core, chrome 17.8 % of a core, chrome 10.8 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #68 | 2026-11-18T06:10:50Z | 3.8 % | chrome 36.3 % of a core, chrome 15.5 % of a core, sihost 3.9 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #69 | 2026-11-18T06:12:56Z | 16 % | claude 104.3 % of a core, claude 50.6 % of a core, chrome 13.8 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #70 | 2026-11-18T06:14:59Z | 0.3 % | claude 2.3 % of a core, claude 1.6 % of a core, OVRServer_x64 0.8 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #71 | 2026-11-18T06:17:04Z | 0.1 % | OVRServer_x64 0.8 % of a core, chrome 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #72 | 2026-11-18T06:19:09Z | 0.4 % | claude 1.6 % of a core, claude 0.8 % of a core, RadeonSoftware 0.8 % of a core | 33.0 | 1170.0 | 0x0000000000000004 (SW power cap) |
| during #73 | 2026-11-18T06:21:14Z | 0.4 % | claude 2.3 % of a core, OneDrive.Sync.Service 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #74 | 2026-11-18T06:23:18Z | 0 % | claude 0.8 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #75 | 2026-11-18T06:25:22Z | 0.4 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, PowerToys.Awake 0.8 % of a core, PowerToys.ColorPickerUI 0.8 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #76 | 2026-11-18T06:27:26Z | 0.4 % | claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, SpotifyLauncher 0.8 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #77 | 2026-11-18T06:29:31Z | 0.2 % | CrossDeviceService 0.8 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 33.0 | 1170.0 | 0x0000000000000004 (SW power cap) |
| during #78 | 2026-11-18T06:31:35Z | 0 % | RadeonSoftware 0.8 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #79 | 2026-11-18T06:33:40Z | 0.3 % | claude 1.5 % of a core, OVRServer_x64 0.8 % of a core, RadeonSoftware 0.8 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #80 | 2026-11-18T06:35:45Z | 0.2 % | CrossDeviceService 0.8 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #81 | 2026-11-18T06:37:50Z | 0.9 % | AsusSoftwareManagerAgent 6.2 % of a core, bash 1.5 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #82 | 2026-11-18T06:39:55Z | 0.3 % | claude 2.3 % of a core, CrossDeviceService 0.8 % of a core, claude 0.8 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #83 | 2026-11-18T06:42:00Z | 0.8 % | claude 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core | 33.0 | 1245.0 | 0x0000000000000001 |
| during #84 | 2026-11-18T06:44:05Z | 0.7 % | chrome 2.3 % of a core, claude 1.5 % of a core, chrome 1.5 % of a core | 54.0 | 1590.0 | 0x0000000000000004 (SW power cap) |
| during #85 | 2026-11-18T06:46:08Z | 0.3 % | ArmouryCrate.UserSessionHelper 3.1 % of a core, PhoneExperienceHost 0.8 % of a core, CrossDeviceService 0.8 % of a core | 66.0 | 1680.0 | 0x0000000000000004 (SW power cap) |
| during #86 | 2026-11-18T06:48:12Z | 0.4 % | claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, explorer 0.8 % of a core | 60.0 | 1440.0 | 0x0000000000000004 (SW power cap) |
| during #87 | 2026-11-18T06:50:15Z | 0.2 % | ArmouryCrate.DenoiseAI 1.5 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 65.0 | 1605.0 | 0x0000000000000004 (SW power cap) |
| during #88 | 2026-11-18T06:52:19Z | 0.3 % | claude 1.6 % of a core, claude 1.6 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 67.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| during #89 | 2026-11-18T06:54:22Z | 0.4 % | claude 5.4 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 68.0 | 1530.0 | 0x0000000000000004 (SW power cap) |
| during #90 | 2026-11-18T06:56:26Z | 0.4 % | ArmouryCrate.UserSessionHelper 4.6 % of a core, pwsh 0.8 % of a core, MSPCManagerService 0.8 % of a core | 69.0 | 1695.0 | 0x0000000000000004 (SW power cap) |
| during #91 | 2026-11-18T06:58:29Z | 0.2 % | CrossDeviceService 1.6 % of a core, syncthing 0.8 % of a core, chrome 0.8 % of a core | 69.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| during #92 | 2026-11-18T07:00:33Z | 0.3 % | claude 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 62.0 | 1605.0 | 0x0000000000000004 (SW power cap) |
| during #93 | 2026-11-18T07:02:36Z | 0.3 % | syncthing 4.7 % of a core | 66.0 | 1590.0 | 0x0000000000000004 (SW power cap) |
| during #94 | 2026-11-18T07:04:40Z | 0 % | none | 67.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #95 | 2026-11-18T07:06:43Z | 0.6 % | chrome 1.5 % of a core, claude 1.5 % of a core, chrome 0.8 % of a core | 68.0 | 1590.0 | 0x0000000000000004 (SW power cap) |
| during #96 | 2026-11-18T07:08:47Z | 1.1 % | nvcontainer 3.9 % of a core, claude 3.1 % of a core, OVRServer_x64 2.3 % of a core | 61.0 | 1245.0 | 0x0000000000000001 |
| during #97 | 2026-11-18T07:10:50Z | 0.5 % | sihost 3.9 % of a core, claude 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core | 69.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #98 | 2026-11-18T07:12:54Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, CrossDeviceService 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 65.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #99 | 2026-11-18T07:14:57Z | 0.1 % | ArmouryCrate.UserSessionHelper 1.5 % of a core | 64.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #100 | 2026-11-18T07:17:01Z | 0.6 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, RadeonSoftware 1.6 % of a core, explorer 1.6 % of a core | 66.0 | 1695.0 | 0x0000000000000004 (SW power cap) |
| during #101 | 2026-11-18T07:19:04Z | 0.2 % | claude 2.3 % of a core, CrossDeviceService 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 67.0 | 1485.0 | 0x0000000000000004 (SW power cap) |
| during #102 | 2026-11-18T07:21:08Z | 0.3 % | syncthing 1.5 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 68.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #103 | 2026-11-18T07:23:11Z | 0.2 % | claude 3.1 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 69.0 | 1635.0 | 0x0000000000000004 (SW power cap) |
| during #104 | 2026-11-18T07:25:15Z | 0.6 % | CrossDeviceService 2.3 % of a core, claude 1.5 % of a core, AcPowerNotification 1.5 % of a core | 69.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #105 | 2026-11-18T07:27:18Z | 0.1 % | OneDrive.Sync.Service 0.8 % of a core, claude 0.8 % of a core | 68.0 | 1740.0 | 0x0000000000000004 (SW power cap) |
| during #106 | 2026-11-18T07:29:22Z | 0.3 % | claude 0.8 % of a core, Microsoft.CmdPal.UI 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 63.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #107 | 2026-11-18T07:31:25Z | 0 % | OVRServer_x64 0.8 % of a core | 66.0 | 1590.0 | 0x0000000000000004 (SW power cap) |
| during #108 | 2026-11-18T07:33:29Z | 0.1 % | AcPowerNotification 1.6 % of a core, OVRServer_x64 0.8 % of a core | 67.0 | 1590.0 | 0x0000000000000004 (SW power cap) |
| during #109 | 2026-11-18T07:35:32Z | 0.1 % | SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 68.0 | 1575.0 | 0x0000000000000004 (SW power cap) |
| during #110 | 2026-11-18T07:37:36Z | 0.5 % | claude 5.4 % of a core, syncthing 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 68.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #111 | 2026-11-18T07:39:39Z | 0.2 % | CrossDeviceService 0.8 % of a core, SpotifyLauncher 0.8 % of a core, AcPowerNotification 0.8 % of a core | 68.0 | 1605.0 | 0x0000000000000004 (SW power cap) |
| during #112 | 2026-11-18T07:41:43Z | 0.4 % | claude 1.5 % of a core, RadeonSoftware 0.8 % of a core, OVRServer_x64 0.8 % of a core | 69.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #113 | 2026-11-18T07:43:46Z | 0.1 % | RadeonSoftware 0.8 % of a core, claude 0.8 % of a core | 67.0 | 1560.0 | 0x0000000000000004 (SW power cap) |
| during #114 | 2026-11-18T07:45:50Z | 0.3 % | claude 0.8 % of a core, CrossDeviceService 0.8 % of a core, OVRServer_x64 0.8 % of a core | 63.0 | 1545.0 | 0x0000000000000004 (SW power cap) |
| during #115 | 2026-11-18T07:47:53Z | 0.2 % | claude 1.5 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 66.0 | 1575.0 | 0x0000000000000004 (SW power cap) |
| during #116 | 2026-11-18T07:49:57Z | 0 % | ArmouryCrate.UserSessionHelper 0.8 % of a core | 67.0 | 1605.0 | 0x0000000000000004 (SW power cap) |
| during #117 | 2026-11-18T07:52:00Z | 0.1 % | python3.9 0.8 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 67.0 | 1515.0 | 0x0000000000000004 (SW power cap) |
| during #118 | 2026-11-18T07:54:04Z | 0.1 % | RuntimeBroker 0.8 % of a core, claude 0.8 % of a core | 68.0 | 1605.0 | 0x0000000000000004 (SW power cap) |
| during #119 | 2026-11-18T07:56:07Z | 0.1 % | syncthing 0.8 % of a core, RuntimeBroker 0.8 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core | 68.0 | 1500.0 | 0x0000000000000004 (SW power cap) |
| during #120 | 2026-11-18T07:58:11Z | 0.1 % | SpotifyLauncher 0.8 % of a core, chrome 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 68.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #121 | 2026-11-18T08:00:14Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 1.6 % of a core, AMDRSSrcExt 0.8 % of a core | 63.0 | 1665.0 | 0x0000000000000004 (SW power cap) |
| during #122 | 2026-11-18T08:02:18Z | 0.6 % | claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, SpotifyLauncher 0.8 % of a core | 65.0 | 1575.0 | 0x0000000000000004 (SW power cap) |
| during #123 | 2026-11-18T08:04:21Z | 0.3 % | AcPowerNotification 1.6 % of a core, CrossDeviceService 0.8 % of a core, RadeonSoftware 0.8 % of a core | 67.0 | 1605.0 | 0x0000000000000004 (SW power cap) |
| during #124 | 2026-11-18T08:06:25Z | 0.3 % | explorer 1.6 % of a core, AcPowerNotification 1.6 % of a core, RuntimeBroker 0.8 % of a core | 67.0 | 1560.0 | 0x0000000000000004 (SW power cap) |
| during #125 | 2026-11-18T08:08:28Z | 0.2 % | OVRServer_x64 0.8 % of a core, SpotifyLauncher 0.8 % of a core, explorer 0.8 % of a core | 68.0 | 1620.0 | 0x0000000000000004 (SW power cap) |
| during #126 | 2026-11-18T08:10:32Z | 0.2 % | claude 0.8 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 68.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #127 | 2026-11-18T08:12:35Z | 0.2 % | claude 1.6 % of a core, syncthing 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 68.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #128 | 2026-11-18T08:14:39Z | 0 % | none | 69.0 | 1650.0 | 0x0000000000000004 (SW power cap) |
| during #129 | 2026-11-18T08:16:42Z | 0.4 % | claude 3.1 % of a core, sihost 1.6 % of a core, CrossDeviceService 1.6 % of a core | 63.0 | 1680.0 | 0x0000000000000004 (SW power cap) |
| during #130 | 2026-11-18T08:18:46Z | 1.2 % | claude 3.1 % of a core, claude 2.3 % of a core, CrossDeviceService 2.3 % of a core | 68.0 | 1245.0 | 0x0000000000000001 |
| end | 2026-11-18T08:18:50Z | 0.8 % | nvcontainer 3.9 % of a core, claude 2.3 % of a core, OVRServer_x64 1.5 % of a core | 68.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 131, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 51 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 51 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 0.0, quiet_s 182.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-18T03:50:17.566+00:00 | 2026-11-18T03:50:25.403+00:00 | 7.837 |
| command | 2026-11-18T03:50:25.410+00:00 | 2026-11-18T08:18:43.549+00:00 | 16098.1 |
