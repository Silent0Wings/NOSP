# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\122_occlusion_pooled_masks_async\run_all.bat`
- started 2026-11-14T20:46:35+00:00, ended 2026-11-14T23:59:40+00:00, 11585 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-14T20:46:35+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1.7 % (limit 8 %, provisional); top: claude 10.9 % of a core, claude 7 % of a core, grep 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 110.7 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 1.8 % / during #2 1.3 % / during #3 1.4 % / during #4 1.2 % / during #5 1.4 % / during #6 0.9 % / during #7 1.1 % / during #8 1.4 % / during #9 1.6 % / during #10 1.1 % / during #11 0.9 % / during #12 1.1 % / during #13 1.3 % / during #14 1.8 % / during #15 1.1 % / during #16 1.2 % / during #17 1.2 % / during #18 1.5 % / during #19 2 % / during #20 2.6 % / during #21 1.8 % / during #22 1.1 % / during #23 1.1 % / during #24 1.5 % / during #25 1.9 % / during #26 0.8 % / during #27 6.8 % / during #28 0.9 % / during #29 1.8 % / during #30 1.1 % / during #31 1.1 % / during #32 1 % / during #33 1.4 % / during #34 1 % / during #35 1.6 % / during #36 1.6 % / during #37 1.2 % / during #38 1.9 % / during #39 1.4 % / during #40 1.5 % / during #41 1.2 % / during #42 1.2 % / during #43 1.8 % / during #44 2.3 % / during #45 1.4 % / during #46 1.7 % / during #47 1.5 % / during #48 1.1 % / during #49 1 % / during #50 1.6 % / during #51 2.6 % / during #52 1.2 % / during #53 1.3 % / during #54 2 % / during #55 1.5 % / during #56 1.4 % / during #57 1 % / during #58 1.4 % / during #59 1.3 % / during #60 1.7 % / during #61 1.2 % / during #62 0.7 % / during #63 1.7 % / during #64 1.5 % / during #65 1.4 % / during #66 1.2 % / during #67 0.8 % / during #68 1.6 % / during #69 1.2 % / during #70 1.9 % / during #71 1.4 % / during #72 0.8 % / during #73 0.8 % / during #74 1.4 % / during #75 0.5 % / during #76 1 % / during #77 1.1 % / during #78 1 % / during #79 3.3 % / during #80 3.4 % / during #81 1.4 % / during #82 1.2 % / during #83 1.1 % / during #84 0.7 % / during #85 0.7 % / during #86 0.7 % / during #87 0.9 % / during #88 1 % / during #89 1.1 % / during #90 1.3 % / during #91 0.9 % / during #92 1.3 % / during #93 0.8 % / during #94 1.4 % / end 8.6 % (limit 8 %); worst at end: git 108.9 % of a core, claude 16.3 % of a core, claude 4.7 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-14T20:48:38Z | 1.8 % | claude 14 % of a core, claude 3.1 % of a core, claude 2.3 % of a core |
| during #2 | 2026-11-14T20:50:41Z | 1.3 % | claude 14 % of a core, claude 3.9 % of a core, claude 1.6 % of a core |
| during #3 | 2026-11-14T20:52:44Z | 1.4 % | claude 13.2 % of a core, claude 7 % of a core, RemoteDesktopCompanion 1.6 % of a core |
| during #4 | 2026-11-14T20:54:46Z | 1.2 % | claude 8.5 % of a core, claude 7.8 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #5 | 2026-11-14T20:56:49Z | 1.4 % | claude 12.4 % of a core, claude 3.9 % of a core, grep 0.8 % of a core |
| during #6 | 2026-11-14T20:58:52Z | 0.9 % | claude 9.3 % of a core, claude 3.9 % of a core, claude 0.8 % of a core |
| during #7 | 2026-11-14T21:00:55Z | 1.1 % | claude 6.2 % of a core, claude 3.1 % of a core, grep 1.6 % of a core |
| during #8 | 2026-11-14T21:02:58Z | 1.4 % | claude 11.6 % of a core, claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core |
| during #9 | 2026-11-14T21:05:01Z | 1.6 % | claude 12.4 % of a core, claude 5.4 % of a core, bash 3.1 % of a core |
| during #10 | 2026-11-14T21:07:03Z | 1.1 % | claude 9.3 % of a core, claude 3.1 % of a core, claude 3.1 % of a core |
| during #11 | 2026-11-14T21:09:06Z | 0.9 % | claude 9.3 % of a core, claude 2.3 % of a core, tail 0.8 % of a core |
| during #12 | 2026-11-14T21:11:09Z | 1.1 % | claude 5.4 % of a core, claude 3.9 % of a core, RemoteDesktopCompanion 2.3 % of a core |
| during #13 | 2026-11-14T21:13:12Z | 1.3 % | claude 10.9 % of a core, claude 3.9 % of a core, syncthing 1.6 % of a core |
| during #14 | 2026-11-14T21:15:15Z | 1.8 % | claude 13.2 % of a core, claude 7 % of a core, grep 0.8 % of a core |
| during #15 | 2026-11-14T21:17:18Z | 1.1 % | claude 10.1 % of a core, claude 4.7 % of a core, claude 1.6 % of a core |
| during #16 | 2026-11-14T21:19:20Z | 1.2 % | claude 10.1 % of a core, claude 5.4 % of a core, claude 3.1 % of a core |
| during #17 | 2026-11-14T21:21:23Z | 1.2 % | claude 9.3 % of a core, claude 7.8 % of a core, SpotifyLauncher 0.8 % of a core |
| during #18 | 2026-11-14T21:23:26Z | 1.5 % | claude 15.5 % of a core, claude 5.4 % of a core, OVRServer_x64 0.8 % of a core |
| during #19 | 2026-11-14T21:25:29Z | 2 % | claude 15.6 % of a core, claude 3.1 % of a core, RadeonSoftware 1.6 % of a core |
| during #20 | 2026-11-14T21:27:32Z | 2.6 % | claude 17.1 % of a core, claude 6.2 % of a core, claude 2.3 % of a core |
| during #21 | 2026-11-14T21:29:34Z | 1.8 % | claude 11.7 % of a core, claude 5.4 % of a core, claude 3.1 % of a core |
| during #22 | 2026-11-14T21:31:37Z | 1.1 % | claude 10.8 % of a core, claude 2.3 % of a core, bash 2.3 % of a core |
| during #23 | 2026-11-14T21:33:40Z | 1.1 % | claude 9.3 % of a core, syncthing 3.9 % of a core, claude 3.1 % of a core |
| during #24 | 2026-11-14T21:35:43Z | 1.5 % | claude 7.8 % of a core, claude 7 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core |
| during #25 | 2026-11-14T21:37:46Z | 1.9 % | claude 14 % of a core, claude 8.5 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #26 | 2026-11-14T21:39:49Z | 0.8 % | claude 7.7 % of a core, claude 2.3 % of a core, claude 2.3 % of a core |
| during #27 | 2026-11-14T21:41:52Z | 6.8 % | nvcontainer 92.3 % of a core, claude 10.9 % of a core, claude 3.9 % of a core |
| during #28 | 2026-11-14T21:43:54Z | 0.9 % | claude 10.9 % of a core, claude 2.3 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #29 | 2026-11-14T21:45:57Z | 1.8 % | claude 11.7 % of a core, claude 7.8 % of a core, grep 1.6 % of a core |
| during #30 | 2026-11-14T21:48:00Z | 1.1 % | claude 10.1 % of a core, claude 4.7 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #31 | 2026-11-14T21:50:03Z | 1.1 % | claude 10.1 % of a core, claude 5.4 % of a core, claude 0.8 % of a core |
| during #32 | 2026-11-14T21:52:06Z | 1 % | claude 7 % of a core, claude 6.2 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #33 | 2026-11-14T21:54:09Z | 1.4 % | claude 12.5 % of a core, claude 2.3 % of a core, RuntimeBroker 1.6 % of a core |
| during #34 | 2026-11-14T21:56:12Z | 1 % | claude 11.6 % of a core, claude 1.5 % of a core, RemoteDesktopCompanion 1.5 % of a core |
| during #35 | 2026-11-14T21:58:15Z | 1.6 % | claude 13.2 % of a core, claude 6.2 % of a core, claude 2.3 % of a core |
| during #36 | 2026-11-14T22:00:18Z | 1.6 % | claude 9.3 % of a core, claude 4.7 % of a core, OVRServer_x64 1.6 % of a core |
| during #37 | 2026-11-14T22:02:20Z | 1.2 % | claude 13.1 % of a core, claude 4.6 % of a core, SpotifyLauncher 0.8 % of a core |
| during #38 | 2026-11-14T22:04:23Z | 1.9 % | claude 15.5 % of a core, claude 3.9 % of a core, AcPowerNotification 1.5 % of a core |
| during #39 | 2026-11-14T22:06:26Z | 1.4 % | claude 10.8 % of a core, claude 4.6 % of a core, OVRServer_x64 1.5 % of a core |
| during #40 | 2026-11-14T22:08:29Z | 1.5 % | claude 14.7 % of a core, claude 4.6 % of a core, claude 2.3 % of a core |
| during #41 | 2026-11-14T22:10:32Z | 1.2 % | claude 13.1 % of a core, claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #42 | 2026-11-14T22:12:35Z | 1.2 % | claude 13.1 % of a core, claude 3.9 % of a core, claude 1.5 % of a core |
| during #43 | 2026-11-14T22:14:38Z | 1.8 % | claude 14 % of a core, claude 5.4 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #44 | 2026-11-14T22:16:41Z | 2.3 % | claude 10.1 % of a core, claude 8.5 % of a core, claude 3.1 % of a core |
| during #45 | 2026-11-14T22:18:44Z | 1.4 % | claude 14.7 % of a core, claude 5.4 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core |
| during #46 | 2026-11-14T22:20:47Z | 1.7 % | claude 20.9 % of a core, claude 5.4 % of a core, claude 0.8 % of a core |
| during #47 | 2026-11-14T22:22:50Z | 1.5 % | claude 14.8 % of a core, claude 6.2 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core |
| during #48 | 2026-11-14T22:24:52Z | 1.1 % | claude 10.9 % of a core, claude 4.7 % of a core, AcPowerNotification 1.6 % of a core |
| during #49 | 2026-11-14T22:26:55Z | 1 % | claude 10.8 % of a core, claude 3.9 % of a core, SpotifyLauncher 0.8 % of a core |
| during #50 | 2026-11-14T22:28:58Z | 1.6 % | claude 12.4 % of a core, claude 6.2 % of a core, OVRServer_x64 2.3 % of a core |
| during #51 | 2026-11-14T22:31:01Z | 2.6 % | claude 8.5 % of a core, claude 7 % of a core, grep 2.3 % of a core |
| during #52 | 2026-11-14T22:33:04Z | 1.2 % | claude 13.9 % of a core, claude 3.1 % of a core, RadeonSoftware 0.8 % of a core |
| during #53 | 2026-11-14T22:35:07Z | 1.3 % | claude 13.2 % of a core, claude 3.9 % of a core, SpotifyLauncher 0.8 % of a core |
| during #54 | 2026-11-14T22:37:10Z | 2 % | claude 14.7 % of a core, claude 6.2 % of a core, syncthing 2.3 % of a core |
| during #55 | 2026-11-14T22:39:13Z | 1.5 % | claude 12.4 % of a core, claude 4.7 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core |
| during #56 | 2026-11-14T22:41:16Z | 1.4 % | claude 13.9 % of a core, claude 3.9 % of a core, claude 1.5 % of a core |
| during #57 | 2026-11-14T22:43:19Z | 1 % | claude 10.9 % of a core, claude 3.9 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core |
| during #58 | 2026-11-14T22:45:22Z | 1.4 % | claude 9.3 % of a core, claude 3.9 % of a core, RemoteDesktopCompanion 1.6 % of a core |
| during #59 | 2026-11-14T22:47:25Z | 1.3 % | claude 13.2 % of a core, claude 4.7 % of a core, SpotifyLauncher 0.8 % of a core |
| during #60 | 2026-11-14T22:49:28Z | 1.7 % | claude 14.7 % of a core, claude 7 % of a core, claude 1.5 % of a core |
| during #61 | 2026-11-14T22:51:31Z | 1.2 % | claude 6.2 % of a core, claude 5.4 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #62 | 2026-11-14T22:53:34Z | 0.7 % | claude 7.8 % of a core, claude 3.1 % of a core, OVRServer_x64 0.8 % of a core |
| during #63 | 2026-11-14T22:55:37Z | 1.7 % | claude 11.6 % of a core, claude 4.6 % of a core, grep 1.5 % of a core |
| during #64 | 2026-11-14T22:57:40Z | 1.5 % | claude 11.7 % of a core, claude 4.7 % of a core, claude 1.6 % of a core |
| during #65 | 2026-11-14T22:59:43Z | 1.4 % | claude 7 % of a core, claude 6.2 % of a core, msedgewebview2 1.5 % of a core |
| during #66 | 2026-11-14T23:01:46Z | 1.2 % | claude 12.5 % of a core, claude 4.7 % of a core, OVRServer_x64 0.8 % of a core |
| during #67 | 2026-11-14T23:03:49Z | 0.8 % | claude 7.7 % of a core, claude 3.9 % of a core, explorer 0.8 % of a core |
| during #68 | 2026-11-14T23:05:51Z | 1.6 % | claude 11.6 % of a core, AcPowerNotification 2.3 % of a core, claude 2.3 % of a core |
| during #69 | 2026-11-14T23:07:54Z | 1.2 % | claude 9.3 % of a core, claude 4.7 % of a core, AcPowerNotification 1.6 % of a core |
| during #70 | 2026-11-14T23:09:57Z | 1.9 % | claude 11.7 % of a core, claude 7.8 % of a core, AcPowerNotification 3.1 % of a core |
| during #71 | 2026-11-14T23:12:00Z | 1.4 % | claude 8.5 % of a core, claude 8.5 % of a core, claude 3.1 % of a core |
| during #72 | 2026-11-14T23:14:03Z | 0.8 % | claude 9.3 % of a core, claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #73 | 2026-11-14T23:16:06Z | 0.8 % | claude 8.5 % of a core, claude 3.1 % of a core, OVRServer_x64 0.8 % of a core |
| during #74 | 2026-11-14T23:18:09Z | 1.4 % | claude 10.1 % of a core, claude 3.1 % of a core, grep 1.6 % of a core |
| during #75 | 2026-11-14T23:20:12Z | 0.5 % | claude 5.4 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #76 | 2026-11-14T23:22:15Z | 1 % | claude 9.3 % of a core, claude 3.1 % of a core, bash 1.6 % of a core |
| during #77 | 2026-11-14T23:24:18Z | 1.1 % | claude 7.8 % of a core, claude 5.4 % of a core, claude 2.3 % of a core |
| during #78 | 2026-11-14T23:26:21Z | 1 % | claude 11.6 % of a core, claude 3.9 % of a core, OVRServer_x64 0.8 % of a core |
| during #79 | 2026-11-14T23:28:24Z | 3.3 % | BackgroundDownload 31 % of a core, claude 14.7 % of a core, claude 3.1 % of a core |
| during #80 | 2026-11-14T23:30:27Z | 3.4 % | BackgroundDownload 38 % of a core, claude 11.6 % of a core, claude 4.7 % of a core |
| during #81 | 2026-11-14T23:32:30Z | 1.4 % | claude 11.7 % of a core, claude 6.2 % of a core, claude 1.6 % of a core |
| during #82 | 2026-11-14T23:34:33Z | 1.2 % | claude 12.4 % of a core, claude 3.9 % of a core, SpotifyLauncher 0.8 % of a core |
| during #83 | 2026-11-14T23:36:36Z | 1.1 % | claude 7 % of a core, sihost 5.4 % of a core, claude 3.9 % of a core |
| during #84 | 2026-11-14T23:38:39Z | 0.7 % | claude 6.2 % of a core, claude 3.9 % of a core, OneDrive.Sync.Service 0.8 % of a core |
| during #85 | 2026-11-14T23:40:42Z | 0.7 % | claude 7.8 % of a core, claude 2.3 % of a core, claude 0.8 % of a core |
| during #86 | 2026-11-14T23:42:45Z | 0.7 % | claude 6.2 % of a core, claude 3.9 % of a core, RadeonSoftware 0.8 % of a core |
| during #87 | 2026-11-14T23:44:48Z | 0.9 % | claude 8.6 % of a core, claude 4.7 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #88 | 2026-11-14T23:46:51Z | 1 % | claude 11.6 % of a core, claude 2.3 % of a core, claude 1.6 % of a core |
| during #89 | 2026-11-14T23:48:54Z | 1.1 % | claude 10.8 % of a core, claude 3.1 % of a core, explorer 0.8 % of a core |
| during #90 | 2026-11-14T23:50:56Z | 1.3 % | claude 7.7 % of a core, claude 4.6 % of a core, bash 3.1 % of a core |
| during #91 | 2026-11-14T23:52:59Z | 0.9 % | claude 9.3 % of a core, claude 2.3 % of a core, grep 0.8 % of a core |
| during #92 | 2026-11-14T23:55:02Z | 1.3 % | claude 10.9 % of a core, claude 7 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #93 | 2026-11-14T23:57:05Z | 0.8 % | claude 8.6 % of a core, claude 2.3 % of a core, claude 1.6 % of a core |
| during #94 | 2026-11-14T23:59:08Z | 1.4 % | claude 12.4 % of a core, claude 6.2 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| end | 2026-11-14T23:59:40Z | 8.6 % | git 108.9 % of a core, claude 16.3 % of a core, claude 4.7 % of a core |

NVIDIA after the run: P0 67 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 67 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
