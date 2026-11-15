# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\108_adaptive_froxels\run_all.bat`
- started 2026-11-15T02:32:58+00:00, ended 2026-11-15T05:33:41+00:00, 10843 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-15T02:32:58+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1.1 % (limit 8 %, provisional); top: claude 10.1 % of a core, claude 4.7 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 104.6 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 1.4 % / during #2 1.3 % / during #3 1.1 % / during #4 1 % / during #5 0.9 % / during #6 1.1 % / during #7 1.3 % / during #8 1.2 % / during #9 1.8 % / during #10 1.4 % / during #11 1.3 % / during #12 1.4 % / during #13 0.9 % / during #14 0.9 % / during #15 1.4 % / during #16 1.1 % / during #17 1 % / during #18 1.1 % / during #19 1 % / during #20 1.3 % / during #21 1.4 % / during #22 1.8 % / during #23 1.6 % / during #24 1.4 % / during #25 1.5 % / during #26 1.6 % / during #27 1 % / during #28 1 % / during #29 1.2 % / during #30 1.4 % / during #31 1.4 % / during #32 1.3 % / during #33 0.9 % / during #34 1.4 % / during #35 1.2 % / during #36 1.2 % / during #37 2 % / during #38 1.2 % / during #39 1.2 % / during #40 1.1 % / during #41 1.8 % / during #42 1.4 % / during #43 1.2 % / during #44 0.9 % / during #45 1.4 % / during #46 1.3 % / during #47 0.8 % / during #48 1.3 % / during #49 1.1 % / during #50 1.5 % / during #51 1.9 % / during #52 1.4 % / during #53 1.4 % / during #54 1.3 % / during #55 0.8 % / during #56 1.2 % / during #57 1.7 % / during #58 1.3 % / during #59 0.8 % / during #60 1.5 % / during #61 1.4 % / during #62 1.4 % / during #63 0.8 % / during #64 1.2 % / during #65 1.4 % / during #66 1 % / during #67 0.9 % / during #68 1.3 % / during #69 1.2 % / during #70 1 % / during #71 1.5 % / during #72 0 % / during #73 0.4 % / during #74 0.8 % / during #75 2.5 % / during #76 0.4 % / during #77 1.1 % / during #78 3.2 % / during #79 0.3 % / during #80 0.7 % / during #81 0.2 % / during #82 3.2 % / during #83 1.2 % / during #84 0.8 % / during #85 0.4 % / during #86 1.5 % / during #87 1 % / during #88 0.7 % / end 7.8 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-15T02:35:00Z | 1.4 % | claude 13.2 % of a core, claude 5.4 % of a core, claude 1.6 % of a core |
| during #2 | 2026-11-15T02:37:03Z | 1.3 % | claude 10.9 % of a core, claude 3.9 % of a core, AcPowerNotification 1.6 % of a core |
| during #3 | 2026-11-15T02:39:06Z | 1.1 % | claude 11.6 % of a core, claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #4 | 2026-11-15T02:41:09Z | 1 % | claude 7.7 % of a core, claude 3.9 % of a core, explorer 1.5 % of a core |
| during #5 | 2026-11-15T02:43:12Z | 0.9 % | claude 8.5 % of a core, claude 3.1 % of a core, claude 1.5 % of a core |
| during #6 | 2026-11-15T02:45:14Z | 1.1 % | claude 7.8 % of a core, claude 6.2 % of a core, tail 0.8 % of a core |
| during #7 | 2026-11-15T02:47:17Z | 1.3 % | claude 13.9 % of a core, claude 3.9 % of a core, OVRServer_x64 0.8 % of a core |
| during #8 | 2026-11-15T02:49:20Z | 1.2 % | claude 14.8 % of a core, claude 3.1 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core |
| during #9 | 2026-11-15T02:51:23Z | 1.8 % | claude 11.7 % of a core, claude 3.1 % of a core, grep 1.6 % of a core |
| during #10 | 2026-11-15T02:53:26Z | 1.4 % | claude 11.6 % of a core, claude 7 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #11 | 2026-11-15T02:55:28Z | 1.3 % | claude 13.9 % of a core, claude 2.3 % of a core, claude 2.3 % of a core |
| during #12 | 2026-11-15T02:57:31Z | 1.4 % | claude 11.6 % of a core, claude 4.6 % of a core, AcPowerNotification 1.5 % of a core |
| during #13 | 2026-11-15T02:59:34Z | 0.9 % | claude 9.3 % of a core, claude 3.9 % of a core, SpotifyLauncher 0.8 % of a core |
| during #14 | 2026-11-15T03:01:37Z | 0.9 % | claude 7 % of a core, claude 4.7 % of a core, OVRServer_x64 0.8 % of a core |
| during #15 | 2026-11-15T03:03:39Z | 1.4 % | claude 7.8 % of a core, claude 3.9 % of a core, syncthing 1.6 % of a core |
| during #16 | 2026-11-15T03:05:42Z | 1.1 % | claude 8.6 % of a core, claude 7 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #17 | 2026-11-15T03:07:45Z | 1 % | claude 9.3 % of a core, claude 3.1 % of a core, claude 1.6 % of a core |
| during #18 | 2026-11-15T03:09:48Z | 1.1 % | claude 7.7 % of a core, claude 4.6 % of a core, RemoteDesktopCompanion 1.5 % of a core |
| during #19 | 2026-11-15T03:11:51Z | 1 % | claude 8.5 % of a core, claude 5.4 % of a core, sihost 0.8 % of a core |
| during #20 | 2026-11-15T03:13:53Z | 1.3 % | claude 12.4 % of a core, claude 3.9 % of a core, OVRServer_x64 0.8 % of a core |
| during #21 | 2026-11-15T03:15:56Z | 1.4 % | claude 15.6 % of a core, claude 6.2 % of a core, RuntimeBroker 0.8 % of a core |
| during #22 | 2026-11-15T03:17:59Z | 1.8 % | claude 16.3 % of a core, claude 3.1 % of a core, bash 2.3 % of a core |
| during #23 | 2026-11-15T03:20:02Z | 1.6 % | claude 15.6 % of a core, claude 3.1 % of a core, RemoteDesktopCompanion 1.6 % of a core |
| during #24 | 2026-11-15T03:22:05Z | 1.4 % | claude 15.5 % of a core, claude 3.1 % of a core, RemoteDesktopCompanion 1.6 % of a core |
| during #25 | 2026-11-15T03:24:07Z | 1.5 % | claude 14.8 % of a core, claude 6.2 % of a core, claude 1.6 % of a core |
| during #26 | 2026-11-15T03:26:10Z | 1.6 % | claude 10.1 % of a core, claude 3.9 % of a core, claude 3.9 % of a core |
| during #27 | 2026-11-15T03:28:13Z | 1 % | claude 6.2 % of a core, claude 4.6 % of a core, AcPowerNotification 1.5 % of a core |
| during #28 | 2026-11-15T03:30:16Z | 1 % | claude 5.4 % of a core, claude 3.9 % of a core, claude 2.3 % of a core |
| during #29 | 2026-11-15T03:32:18Z | 1.2 % | claude 10.9 % of a core, claude 5.4 % of a core, tail 0.8 % of a core |
| during #30 | 2026-11-15T03:34:21Z | 1.4 % | claude 12.4 % of a core, claude 5.4 % of a core, OVRServer_x64 0.8 % of a core |
| during #31 | 2026-11-15T03:36:24Z | 1.4 % | claude 14 % of a core, claude 4.7 % of a core, RuntimeBroker 0.8 % of a core |
| during #32 | 2026-11-15T03:38:27Z | 1.3 % | claude 10.1 % of a core, claude 4.6 % of a core, grep 0.8 % of a core |
| during #33 | 2026-11-15T03:40:30Z | 0.9 % | claude 10.1 % of a core, claude 3.9 % of a core |
| during #34 | 2026-11-15T03:42:32Z | 1.4 % | claude 9.3 % of a core, claude 4.7 % of a core, syncthing 1.6 % of a core |
| during #35 | 2026-11-15T03:44:35Z | 1.2 % | claude 13.9 % of a core, claude 3.1 % of a core, RadeonSoftware 1.5 % of a core |
| during #36 | 2026-11-15T03:46:38Z | 1.2 % | claude 10.1 % of a core, claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #37 | 2026-11-15T03:48:41Z | 2 % | claude 13.1 % of a core, claude 7 % of a core, syncthing 3.1 % of a core |
| during #38 | 2026-11-15T03:50:44Z | 1.2 % | claude 9.3 % of a core, claude 7 % of a core, OneDrive.Sync.Service 0.8 % of a core |
| during #39 | 2026-11-15T03:52:46Z | 1.2 % | claude 10.9 % of a core, claude 2.3 % of a core, grep 0.8 % of a core |
| during #40 | 2026-11-15T03:54:49Z | 1.1 % | claude 7.8 % of a core, claude 3.9 % of a core, claude 2.3 % of a core |
| during #41 | 2026-11-15T03:56:52Z | 1.8 % | claude 10.1 % of a core, claude 7.7 % of a core, claude 3.1 % of a core |
| during #42 | 2026-11-15T03:58:55Z | 1.4 % | claude 13.2 % of a core, claude 3.9 % of a core, RuntimeBroker 1.6 % of a core |
| during #43 | 2026-11-15T04:00:57Z | 1.2 % | claude 8.6 % of a core, claude 3.9 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core |
| during #44 | 2026-11-15T04:03:00Z | 0.9 % | claude 9.3 % of a core, claude 3.9 % of a core, tail 0.8 % of a core |
| during #45 | 2026-11-15T04:05:03Z | 1.4 % | claude 7.7 % of a core, claude 7.7 % of a core, grep 0.8 % of a core |
| during #46 | 2026-11-15T04:07:06Z | 1.3 % | claude 8.5 % of a core, claude 5.4 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #47 | 2026-11-15T04:09:09Z | 0.8 % | claude 7 % of a core, claude 2.3 % of a core, OVRServer_x64 1.6 % of a core |
| during #48 | 2026-11-15T04:11:11Z | 1.3 % | claude 10.1 % of a core, syncthing 4.6 % of a core, claude 3.9 % of a core |
| during #49 | 2026-11-15T04:13:14Z | 1.1 % | claude 10.9 % of a core, claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #50 | 2026-11-15T04:15:17Z | 1.5 % | claude 12.4 % of a core, claude 4.6 % of a core, bash 1.5 % of a core |
| during #51 | 2026-11-15T04:17:20Z | 1.9 % | claude 20.1 % of a core, claude 5.4 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #52 | 2026-11-15T04:19:23Z | 1.4 % | claude 15.5 % of a core, claude 4.7 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #53 | 2026-11-15T04:21:25Z | 1.4 % | claude 17.8 % of a core, claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #54 | 2026-11-15T04:23:28Z | 1.3 % | claude 10.1 % of a core, claude 4.6 % of a core, claude 1.5 % of a core |
| during #55 | 2026-11-15T04:25:31Z | 0.8 % | claude 7 % of a core, claude 3.9 % of a core, claude 0.8 % of a core |
| during #56 | 2026-11-15T04:27:34Z | 1.2 % | claude 14.7 % of a core, claude 4.7 % of a core |
| during #57 | 2026-11-15T04:29:36Z | 1.7 % | claude 10.1 % of a core, claude 3.9 % of a core, claude 3.1 % of a core |
| during #58 | 2026-11-15T04:31:39Z | 1.3 % | claude 8.6 % of a core, claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #59 | 2026-11-15T04:33:42Z | 0.8 % | claude 7.8 % of a core, claude 3.9 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #60 | 2026-11-15T04:35:45Z | 1.5 % | claude 12.4 % of a core, claude 3.9 % of a core, claude 1.5 % of a core |
| during #61 | 2026-11-15T04:37:48Z | 1.4 % | claude 12.5 % of a core, claude 2.3 % of a core, claude 2.3 % of a core |
| during #62 | 2026-11-15T04:39:50Z | 1.4 % | claude 14 % of a core, claude 2.3 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core |
| during #63 | 2026-11-15T04:41:53Z | 0.8 % | claude 6.2 % of a core, claude 4.7 % of a core, bash 1.6 % of a core |
| during #64 | 2026-11-15T04:43:56Z | 1.2 % | claude 9.3 % of a core, claude 6.2 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #65 | 2026-11-15T04:45:59Z | 1.4 % | claude 13.9 % of a core, claude 4.6 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core |
| during #66 | 2026-11-15T04:48:02Z | 1 % | claude 11.7 % of a core, claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #67 | 2026-11-15T04:50:04Z | 0.9 % | claude 9.3 % of a core, claude 3.1 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #68 | 2026-11-15T04:52:07Z | 1.3 % | claude 10.1 % of a core, claude 4.7 % of a core, AcPowerNotification 1.6 % of a core |
| during #69 | 2026-11-15T04:54:10Z | 1.2 % | claude 9.3 % of a core, claude 4.7 % of a core, syncthing 3.1 % of a core |
| during #70 | 2026-11-15T04:56:13Z | 1 % | claude 11.7 % of a core, claude 3.9 % of a core |
| during #71 | 2026-11-15T04:58:16Z | 1.5 % | claude 9.3 % of a core, claude 5.4 % of a core, claude 4.7 % of a core |
| during #72 | 2026-11-15T05:00:18Z | 0 % | none |
| during #73 | 2026-11-15T05:02:21Z | 0.4 % | claude 3.1 % of a core, claude 1.5 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core |
| during #74 | 2026-11-15T05:04:24Z | 0.8 % | claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, grep 0.8 % of a core |
| during #75 | 2026-11-15T05:06:27Z | 2.5 % | claude 35.6 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, claude 1.5 % of a core |
| during #76 | 2026-11-15T05:08:30Z | 0.4 % | claude 3.1 % of a core, claude 1.6 % of a core, SpotifyLauncher 0.8 % of a core |
| during #77 | 2026-11-15T05:10:33Z | 1.1 % | bash 3.9 % of a core, OneDrive.Sync.Service 3.9 % of a core, claude 2.3 % of a core |
| during #78 | 2026-11-15T05:12:36Z | 3.2 % | OneDrive.Sync.Service 42 % of a core, claude 3.9 % of a core, asus_framework 2.3 % of a core |
| during #79 | 2026-11-15T05:14:39Z | 0.3 % | claude 1.6 % of a core, grep 0.8 % of a core, PhoneExperienceHost 0.8 % of a core |
| during #80 | 2026-11-15T05:16:41Z | 0.7 % | claude 4.6 % of a core, OneDrive.Sync.Service 2.3 % of a core, syncthing 2.3 % of a core |
| during #81 | 2026-11-15T05:18:44Z | 0.2 % | claude 1.6 % of a core, explorer 0.8 % of a core, claude 0.8 % of a core |
| during #82 | 2026-11-15T05:20:47Z | 3.2 % | OneDrive.Sync.Service 45 % of a core, claude 3.1 % of a core, syncthing 0.8 % of a core |
| during #83 | 2026-11-15T05:22:50Z | 1.2 % | OneDrive.Sync.Service 10.1 % of a core, claude 3.1 % of a core, grep 0.8 % of a core |
| during #84 | 2026-11-15T05:24:53Z | 0.8 % | claude 3.9 % of a core, claude 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core |
| during #85 | 2026-11-15T05:26:56Z | 0.4 % | claude 4.7 % of a core, claude 0.8 % of a core, asus_framework 0.8 % of a core |
| during #86 | 2026-11-15T05:28:59Z | 1.5 % | BackgroundDownload 17.1 % of a core, claude 3.9 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #87 | 2026-11-15T05:31:01Z | 1 % | claude 2.3 % of a core, claude 2.3 % of a core, grep 1.5 % of a core |
| during #88 | 2026-11-15T05:33:04Z | 0.7 % | claude 3.1 % of a core, claude 3.1 % of a core, claude 1.6 % of a core |
| end | 2026-11-15T05:33:41Z | 7.8 % | git 110 % of a core, claude 3.9 % of a core, claude 3.1 % of a core |

NVIDIA after the run: P0 65 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 65 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
