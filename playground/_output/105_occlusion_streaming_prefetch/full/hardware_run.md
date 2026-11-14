# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\105_occlusion_streaming_prefetch\run_all.bat`
- started 2026-11-14T01:04:20+00:00, ended 2026-11-14T03:52:42+00:00, 10102 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-14T01:04:20+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 2.6 % (limit 8 %, provisional); top: Antigravity IDE 15.5 % of a core, Antigravity IDE 9.3 % of a core, Antigravity IDE 7 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 125.7 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 9 % / during #2 8.4 % / during #3 1.2 % / during #4 1.2 % / during #5 0.9 % / during #6 0.6 % / during #7 0.9 % / during #8 1.7 % / during #9 1.5 % / during #10 1.1 % / during #11 1.2 % / during #12 1.4 % / during #13 0.8 % / during #14 1.2 % / during #15 2.5 % / during #16 1.2 % / during #17 1.7 % / during #18 5 % / during #19 0.9 % / during #20 2.2 % / during #21 2 % / during #22 2 % / during #23 1.6 % / during #24 1.8 % / during #25 2 % / during #26 0.7 % / during #27 1.9 % / during #28 1 % / during #29 2.5 % / during #30 0.5 % / during #31 1 % / during #32 0.5 % / during #33 0.6 % / during #34 1.1 % / during #35 0.5 % / during #36 0.6 % / during #37 0.6 % / during #38 0.7 % / during #39 0.9 % / during #40 0.5 % / during #41 11.6 % / during #42 1.6 % / during #43 1.5 % / during #44 0.5 % / during #45 1.4 % / during #46 0.9 % / during #47 0.7 % / during #48 1 % / during #49 0.5 % / during #50 0.7 % / during #51 0.7 % / during #52 0.5 % / during #53 0.6 % / during #54 0.5 % / during #55 0.5 % / during #56 0.3 % / during #57 0.2 % / during #58 0.5 % / during #59 0.4 % / during #60 0.6 % / during #61 0.6 % / during #62 1 % / during #63 0.5 % / during #64 0.5 % / during #65 0.2 % / during #66 1.1 % / during #67 3.3 % / during #68 1.1 % / during #69 0.4 % / during #70 0.4 % / during #71 1 % / during #72 0.6 % / during #73 0.9 % / during #74 0.5 % / during #75 0.3 % / during #76 0.5 % / during #77 0.7 % / during #78 0.7 % / during #79 0.8 % / during #80 0.4 % / during #81 0.7 % / during #82 2.2 % / end 2.2 % (limit 8 %); worst at during #41: BackgroundDownload 173.6 % of a core, Antigravity IDE 3.9 % of a core, claude 3.1 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-14T01:06:23Z | 9 % | python3.9 109.8 % of a core, Antigravity IDE 11.6 % of a core, Antigravity IDE 9.3 % of a core |
| during #2 | 2026-11-14T01:08:27Z | 8.4 % | python3.9 120.5 % of a core, Antigravity IDE 4.6 % of a core, claude 3.9 % of a core |
| during #3 | 2026-11-14T01:10:30Z | 1.2 % | Antigravity IDE 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, claude 1.5 % of a core |
| during #4 | 2026-11-14T01:12:34Z | 1.2 % | claude 5.4 % of a core, Antigravity IDE 5.4 % of a core, OVRServer_x64 2.3 % of a core |
| during #5 | 2026-11-14T01:14:37Z | 0.9 % | Antigravity IDE 3.9 % of a core, claude 3.1 % of a core, AcPowerNotification 2.3 % of a core |
| during #6 | 2026-11-14T01:16:41Z | 0.6 % | Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, grep 0.8 % of a core |
| during #7 | 2026-11-14T01:18:44Z | 0.9 % | Antigravity IDE 4.6 % of a core, Antigravity IDE 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #8 | 2026-11-14T01:20:48Z | 1.7 % | claude 7 % of a core, Antigravity IDE 5.4 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core |
| during #9 | 2026-11-14T01:22:52Z | 1.5 % | claude 5.4 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core, Antigravity IDE 2.3 % of a core |
| during #10 | 2026-11-14T01:24:55Z | 1.1 % | Antigravity IDE 4.6 % of a core, claude 4.6 % of a core, Antigravity IDE 3.1 % of a core |
| during #11 | 2026-11-14T01:26:59Z | 1.2 % | Antigravity IDE 4.6 % of a core, claude 3.1 % of a core, OneDrive.Sync.Service 1.5 % of a core |
| during #12 | 2026-11-14T01:29:03Z | 1.4 % | Antigravity IDE 3.9 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #13 | 2026-11-14T01:31:06Z | 0.8 % | Antigravity IDE 3.9 % of a core, RemoteDesktopCompanion 2.3 % of a core, claude 1.5 % of a core |
| during #14 | 2026-11-14T01:33:10Z | 1.2 % | Antigravity IDE 5.4 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core, Antigravity IDE 2.3 % of a core |
| during #15 | 2026-11-14T01:35:14Z | 2.5 % | claude 6.9 % of a core, syncthing 5.4 % of a core, ArmouryCrate.UserSessionHelper 3.8 % of a core |
| during #16 | 2026-11-14T01:37:18Z | 1.2 % | claude 5.4 % of a core, Antigravity IDE 3.1 % of a core, RemoteDesktopCompanion 2.3 % of a core |
| during #17 | 2026-11-14T01:39:21Z | 1.7 % | Antigravity IDE 7.7 % of a core, Antigravity IDE 5.4 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core |
| during #18 | 2026-11-14T01:41:25Z | 5 % | Antigravity IDE 31.8 % of a core, Antigravity IDE 26.4 % of a core, Antigravity IDE 6.2 % of a core |
| during #19 | 2026-11-14T01:43:29Z | 0.9 % | Antigravity IDE 4.6 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core |
| during #20 | 2026-11-14T01:45:32Z | 2.2 % | Antigravity IDE 5.4 % of a core, ArmouryCrate.UserSessionHelper 3.9 % of a core, Antigravity IDE 3.9 % of a core |
| during #21 | 2026-11-14T01:47:36Z | 2 % | Antigravity IDE 4.6 % of a core, RemoteDesktopCompanion 2.3 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #22 | 2026-11-14T01:49:40Z | 2 % | claude 7.7 % of a core, Antigravity IDE 3.9 % of a core, RemoteDesktopCompanion 3.1 % of a core |
| during #23 | 2026-11-14T01:51:44Z | 1.6 % | syncthing 6.2 % of a core, claude 3.8 % of a core, bash 2.3 % of a core |
| during #24 | 2026-11-14T01:53:48Z | 1.8 % | Antigravity IDE 3.8 % of a core, Antigravity IDE 3.8 % of a core, claude 3.1 % of a core |
| during #25 | 2026-11-14T01:55:51Z | 2 % | claude 8.4 % of a core, Antigravity IDE 6.1 % of a core, Antigravity IDE 3.8 % of a core |
| during #26 | 2026-11-14T01:57:55Z | 0.7 % | claude 3.9 % of a core, Antigravity IDE 3.1 % of a core, SpotifyLauncher 0.8 % of a core |
| during #27 | 2026-11-14T01:59:59Z | 1.9 % | ArmouryCrate.UserSessionHelper 3.9 % of a core, claude 3.1 % of a core, ArmouryCrate.DenoiseAI 2.3 % of a core |
| during #28 | 2026-11-14T02:02:03Z | 1 % | syncthing 6.2 % of a core, Antigravity IDE 4.6 % of a core, claude 1.5 % of a core |
| during #29 | 2026-11-14T02:04:06Z | 2.5 % | grep 3.8 % of a core, grep 3.8 % of a core, grep 3.8 % of a core |
| during #30 | 2026-11-14T02:06:09Z | 0.5 % | Antigravity IDE 3.1 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #31 | 2026-11-14T02:08:12Z | 1 % | Antigravity IDE 5.4 % of a core, syncthing 1.6 % of a core, grep 0.8 % of a core |
| during #32 | 2026-11-14T02:10:15Z | 0.5 % | Antigravity IDE 1.6 % of a core, Antigravity IDE 1.6 % of a core, explorer 0.8 % of a core |
| during #33 | 2026-11-14T02:12:18Z | 0.6 % | Antigravity IDE 5.4 % of a core, claude 2.3 % of a core, SpotifyLauncher 0.8 % of a core |
| during #34 | 2026-11-14T02:14:20Z | 1.1 % | Antigravity IDE 3.9 % of a core, claude 2.3 % of a core, Antigravity IDE 2.3 % of a core |
| during #35 | 2026-11-14T02:16:23Z | 0.5 % | Antigravity IDE 3.9 % of a core, claude 1.6 % of a core, AcPowerNotification 1.6 % of a core |
| during #36 | 2026-11-14T02:18:26Z | 0.6 % | Antigravity IDE 6.2 % of a core, OVRServer_x64 1.6 % of a core, claude 1.6 % of a core |
| during #37 | 2026-11-14T02:20:29Z | 0.6 % | claude 5.4 % of a core, Antigravity IDE 3.1 % of a core, OVRServer_x64 0.8 % of a core |
| during #38 | 2026-11-14T02:22:32Z | 0.7 % | Antigravity IDE 3.9 % of a core, claude 2.3 % of a core, OVRServer_x64 1.5 % of a core |
| during #39 | 2026-11-14T02:24:35Z | 0.9 % | Antigravity IDE 5.4 % of a core, Antigravity IDE 1.6 % of a core, grep 0.8 % of a core |
| during #40 | 2026-11-14T02:26:37Z | 0.5 % | Antigravity IDE 4.7 % of a core, nvcontainer 1.6 % of a core, OVRServer_x64 0.8 % of a core |
| during #41 | 2026-11-14T02:28:40Z | 11.6 % | BackgroundDownload 173.6 % of a core, Antigravity IDE 3.9 % of a core, claude 3.1 % of a core |
| during #42 | 2026-11-14T02:30:43Z | 1.6 % | Antigravity IDE 3.9 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, grep 1.6 % of a core |
| during #43 | 2026-11-14T02:32:46Z | 1.5 % | Antigravity IDE 5.4 % of a core, ArmouryCrate.DenoiseAI 2.3 % of a core, Antigravity IDE 2.3 % of a core |
| during #44 | 2026-11-14T02:34:49Z | 0.5 % | Antigravity IDE 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, pwsh 0.8 % of a core |
| during #45 | 2026-11-14T02:36:52Z | 1.4 % | Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, OVRServer_x64 1.5 % of a core |
| during #46 | 2026-11-14T02:38:55Z | 0.9 % | bash 1.5 % of a core, Antigravity IDE 1.5 % of a core, grep 0.8 % of a core |
| during #47 | 2026-11-14T02:40:57Z | 0.7 % | Antigravity IDE 4.6 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, explorer 0.8 % of a core |
| during #48 | 2026-11-14T02:43:00Z | 1 % | claude 2.3 % of a core, grep 1.5 % of a core, Antigravity IDE 1.5 % of a core |
| during #49 | 2026-11-14T02:45:03Z | 0.5 % | claude 3.9 % of a core, Antigravity IDE 2.3 % of a core, Antigravity IDE 1.6 % of a core |
| during #50 | 2026-11-14T02:47:06Z | 0.7 % | Antigravity IDE 3.9 % of a core, explorer 1.6 % of a core, OVRServer_x64 1.6 % of a core |
| during #51 | 2026-11-14T02:49:09Z | 0.7 % | Antigravity IDE 2.3 % of a core, Antigravity IDE 1.6 % of a core, PhoneExperienceHost 0.8 % of a core |
| during #52 | 2026-11-14T02:51:12Z | 0.5 % | syncthing 3.1 % of a core, Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #53 | 2026-11-14T02:53:14Z | 0.6 % | Antigravity IDE 2.3 % of a core, claude 1.5 % of a core, msedgewebview2 1.5 % of a core |
| during #54 | 2026-11-14T02:55:17Z | 0.5 % | Antigravity IDE 3.9 % of a core, claude 2.3 % of a core, grep 0.8 % of a core |
| during #55 | 2026-11-14T02:57:20Z | 0.5 % | Antigravity IDE 5.4 % of a core, Antigravity IDE 1.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #56 | 2026-11-14T02:59:23Z | 0.3 % | Antigravity IDE 3.1 % of a core, RemoteDesktopCompanion 0.8 % of a core, claude 0.8 % of a core |
| during #57 | 2026-11-14T03:01:26Z | 0.2 % | Antigravity IDE 3.9 % of a core |
| during #58 | 2026-11-14T03:03:29Z | 0.5 % | Antigravity IDE 3.1 % of a core, claude 1.6 % of a core, agy 1.6 % of a core |
| during #59 | 2026-11-14T03:05:31Z | 0.4 % | Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, Antigravity IDE 0.8 % of a core |
| during #60 | 2026-11-14T03:07:34Z | 0.6 % | Antigravity IDE 4.7 % of a core, claude 3.1 % of a core, OVRServer_x64 0.8 % of a core |
| during #61 | 2026-11-14T03:09:37Z | 0.6 % | claude 3.1 % of a core, Antigravity IDE 3.1 % of a core, RuntimeBroker 0.8 % of a core |
| during #62 | 2026-11-14T03:11:40Z | 1 % | Antigravity IDE 5.4 % of a core, Antigravity IDE 2.3 % of a core, grep 0.8 % of a core |
| during #63 | 2026-11-14T03:13:43Z | 0.5 % | Antigravity IDE 3.1 % of a core, claude 2.3 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #64 | 2026-11-14T03:15:46Z | 0.5 % | Antigravity IDE 4.7 % of a core, claude 1.6 % of a core, agy 0.8 % of a core |
| during #65 | 2026-11-14T03:17:49Z | 0.2 % | Antigravity IDE 2.3 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #66 | 2026-11-14T03:19:52Z | 1.1 % | claude 12.4 % of a core, Antigravity IDE 2.3 % of a core, OVRServer_x64 1.5 % of a core |
| during #67 | 2026-11-14T03:21:54Z | 3.3 % | claude 17.8 % of a core, Antigravity IDE 14.7 % of a core, Antigravity IDE 7 % of a core |
| during #68 | 2026-11-14T03:23:57Z | 1.1 % | Antigravity IDE 2.3 % of a core, AcPowerNotification 1.6 % of a core, claude 1.6 % of a core |
| during #69 | 2026-11-14T03:26:00Z | 0.4 % | Antigravity IDE 5.4 % of a core, agy 0.8 % of a core |
| during #70 | 2026-11-14T03:28:03Z | 0.4 % | Antigravity IDE 4.7 % of a core, SpotifyLauncher 0.8 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #71 | 2026-11-14T03:30:06Z | 1 % | Antigravity IDE 4.6 % of a core, claude 3.1 % of a core, OVRServer_x64 1.5 % of a core |
| during #72 | 2026-11-14T03:32:09Z | 0.6 % | Antigravity IDE 1.5 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #73 | 2026-11-14T03:34:11Z | 0.9 % | Antigravity IDE 6.2 % of a core, claude 2.3 % of a core, explorer 0.8 % of a core |
| during #74 | 2026-11-14T03:36:14Z | 0.5 % | Antigravity IDE 4.7 % of a core, claude 2.3 % of a core, explorer 0.8 % of a core |
| during #75 | 2026-11-14T03:38:17Z | 0.3 % | Antigravity IDE 3.9 % of a core, claude 0.8 % of a core |
| during #76 | 2026-11-14T03:40:20Z | 0.5 % | Antigravity IDE 4.7 % of a core, AUEPMaster 1.6 % of a core, Antigravity IDE 0.8 % of a core |
| during #77 | 2026-11-14T03:42:23Z | 0.7 % | claude 4.6 % of a core, Antigravity IDE 3.9 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #78 | 2026-11-14T03:44:26Z | 0.7 % | Antigravity IDE 4.7 % of a core, claude 1.6 % of a core, SpotifyLauncher 0.8 % of a core |
| during #79 | 2026-11-14T03:46:28Z | 0.8 % | Antigravity IDE 5.4 % of a core, claude 3.1 % of a core, asus_framework 1.5 % of a core |
| during #80 | 2026-11-14T03:48:31Z | 0.4 % | claude 3.1 % of a core, Antigravity IDE 3.1 % of a core |
| during #81 | 2026-11-14T03:50:34Z | 0.7 % | claude 3.1 % of a core, Antigravity IDE 2.3 % of a core, grep 0.8 % of a core |
| during #82 | 2026-11-14T03:52:37Z | 2.2 % | claude 21.7 % of a core, Antigravity IDE 3.9 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| end | 2026-11-14T03:52:42Z | 2.2 % | Antigravity IDE 13.2 % of a core, claude 7.8 % of a core, Antigravity IDE 4.7 % of a core |

NVIDIA after the run: P0 61 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 61 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
