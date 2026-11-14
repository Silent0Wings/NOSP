# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\104_occlusion_draw_order\run_all.bat`
- started 2026-11-13T22:10:56+00:00, ended 2026-11-14T00:54:45+00:00, 9829 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-13T22:10:56+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 0.1 % (limit 8 %, provisional); top: OVRServer_x64 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 123.8 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 8.1 % / during #2 7.8 % / during #3 0.8 % / during #4 0.8 % / during #5 1.3 % / during #6 1.3 % / during #7 1.4 % / during #8 1 % / during #9 1.2 % / during #10 0.6 % / during #11 1.3 % / during #12 1.6 % / during #13 0.9 % / during #14 2.4 % / during #15 1.2 % / during #16 1 % / during #17 2.1 % / during #18 1.3 % / during #19 1 % / during #20 1.3 % / during #21 1.2 % / during #22 1.1 % / during #23 1.2 % / during #24 1.1 % / during #25 1.3 % / during #26 2.2 % / during #27 1.1 % / during #28 1.5 % / during #29 1.8 % / during #30 0.7 % / during #31 1.5 % / during #32 0.9 % / during #33 1.2 % / during #34 7 % / during #35 1.5 % / during #36 1.8 % / during #37 3.1 % / during #38 3.3 % / during #39 6.8 % / during #40 1.7 % / during #41 1.8 % / during #42 1.3 % / during #43 3.7 % / during #44 3.6 % / during #45 1.4 % / during #46 2.1 % / during #47 2.5 % / during #48 0.1 % / during #49 0.7 % / during #50 0.5 % / during #51 0.8 % / during #52 0.3 % / during #53 0.6 % / during #54 0.4 % / during #55 0.6 % / during #56 0.5 % / during #57 0.5 % / during #58 0.6 % / during #59 0.3 % / during #60 0.4 % / during #61 0.4 % / during #62 0.4 % / during #63 0.2 % / during #64 0.7 % / during #65 0.8 % / during #66 1.3 % / during #67 0.6 % / during #68 0.7 % / during #69 1 % / during #70 0.6 % / during #71 0.5 % / during #72 0.3 % / during #73 0.6 % / during #74 0.5 % / during #75 0.6 % / during #76 0.3 % / during #77 0.7 % / during #78 0.4 % / during #79 0.4 % / end 3 % (limit 8 %); worst at during #1: python3.9 117.7 % of a core, claude 2.3 % of a core, Antigravity IDE 2.3 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-13T22:12:59Z | 8.1 % | python3.9 117.7 % of a core, claude 2.3 % of a core, Antigravity IDE 2.3 % of a core |
| during #2 | 2026-11-13T22:15:03Z | 7.8 % | python3.9 117.1 % of a core, Antigravity IDE 3.1 % of a core, claude 1.5 % of a core |
| during #3 | 2026-11-13T22:17:06Z | 0.8 % | RemoteDesktopCompanion 1.5 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core, OVRServer_x64 1.5 % of a core |
| during #4 | 2026-11-13T22:19:09Z | 0.8 % | OVRServer_x64 3.1 % of a core, claude 1.5 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core |
| during #5 | 2026-11-13T22:21:13Z | 1.3 % | ArmouryCrate.UserSessionHelper 3.9 % of a core, Antigravity IDE 3.1 % of a core, claude 2.3 % of a core |
| during #6 | 2026-11-13T22:23:16Z | 1.3 % | claude 8.6 % of a core, Antigravity IDE 4.7 % of a core, OVRServer_x64 3.9 % of a core |
| during #7 | 2026-11-13T22:25:19Z | 1.4 % | AUEPMaster 4.6 % of a core, claude 3.9 % of a core, Antigravity IDE 3.1 % of a core |
| during #8 | 2026-11-13T22:27:23Z | 1 % | Antigravity IDE 3.9 % of a core, RemoteDesktopCompanion 1.5 % of a core, OVRServer_x64 0.8 % of a core |
| during #9 | 2026-11-13T22:29:26Z | 1.2 % | claude 5.4 % of a core, Antigravity IDE 3.9 % of a core, Antigravity IDE 2.3 % of a core |
| during #10 | 2026-11-13T22:31:30Z | 0.6 % | Antigravity IDE 3.1 % of a core, SpotifyLauncher 0.8 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #11 | 2026-11-13T22:33:33Z | 1.3 % | claude 3.9 % of a core, Antigravity IDE 3.9 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #12 | 2026-11-13T22:35:36Z | 1.6 % | ArmouryCrate.UserSessionHelper 3.1 % of a core, grep 2.3 % of a core, claude 2.3 % of a core |
| during #13 | 2026-11-13T22:37:40Z | 0.9 % | Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core, grep 2.3 % of a core |
| during #14 | 2026-11-13T22:39:43Z | 2.4 % | grep 5.4 % of a core, Antigravity IDE 5.4 % of a core, grep 3.9 % of a core |
| during #15 | 2026-11-13T22:41:47Z | 1.2 % | ArmouryCrate.UserSessionHelper 3.9 % of a core, Antigravity IDE 3.9 % of a core, claude 2.3 % of a core |
| during #16 | 2026-11-13T22:43:50Z | 1 % | claude 7 % of a core, Antigravity IDE 4.7 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #17 | 2026-11-13T22:45:53Z | 2.1 % | claude 6.2 % of a core, syncthing 3.1 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #18 | 2026-11-13T22:47:57Z | 1.3 % | claude 7 % of a core, Antigravity IDE 3.1 % of a core, RuntimeBroker 1.5 % of a core |
| during #19 | 2026-11-13T22:50:00Z | 1 % | claude 5.4 % of a core, Antigravity IDE 3.1 % of a core, RemoteDesktopCompanion 2.3 % of a core |
| during #20 | 2026-11-13T22:52:04Z | 1.3 % | Antigravity IDE 6.2 % of a core, claude 2.3 % of a core, Antigravity IDE 2.3 % of a core |
| during #21 | 2026-11-13T22:54:07Z | 1.2 % | Antigravity IDE 4.6 % of a core, RemoteDesktopCompanion 2.3 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core |
| during #22 | 2026-11-13T22:56:10Z | 1.1 % | Antigravity IDE 4.6 % of a core, claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #23 | 2026-11-13T22:58:14Z | 1.2 % | Antigravity IDE 4.6 % of a core, syncthing 3.9 % of a core, claude 2.3 % of a core |
| during #24 | 2026-11-13T23:00:17Z | 1.1 % | Antigravity IDE 3.1 % of a core, claude 2.3 % of a core, Antigravity IDE 1.5 % of a core |
| during #25 | 2026-11-13T23:02:21Z | 1.3 % | claude 5.4 % of a core, Antigravity IDE 4.6 % of a core, OVRServer_x64 2.3 % of a core |
| during #26 | 2026-11-13T23:04:24Z | 2.2 % | grep 4.6 % of a core, grep 3.9 % of a core, grep 3.9 % of a core |
| during #27 | 2026-11-13T23:06:28Z | 1.1 % | Antigravity IDE 3.1 % of a core, claude 2.3 % of a core, bash 2.3 % of a core |
| during #28 | 2026-11-13T23:08:31Z | 1.5 % | Antigravity IDE 4.6 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core, grep 2.3 % of a core |
| during #29 | 2026-11-13T23:10:35Z | 1.8 % | Antigravity IDE 4.6 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, claude 2.3 % of a core |
| during #30 | 2026-11-13T23:12:38Z | 0.7 % | Antigravity IDE 2.3 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core, OVRServer_x64 1.5 % of a core |
| during #31 | 2026-11-13T23:14:42Z | 1.5 % | claude 7 % of a core, Antigravity IDE 3.1 % of a core, Antigravity IDE 3.1 % of a core |
| during #32 | 2026-11-13T23:16:45Z | 0.9 % | claude 5.4 % of a core, Antigravity IDE 3.1 % of a core, RadeonSoftware 0.8 % of a core |
| during #33 | 2026-11-13T23:18:49Z | 1.2 % | claude 6.2 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, ArmouryCrate.DenoiseAI 2.3 % of a core |
| during #34 | 2026-11-13T23:20:52Z | 7 % | Antigravity IDE 71.4 % of a core, Antigravity IDE 14.7 % of a core, claude 9.3 % of a core |
| during #35 | 2026-11-13T23:22:55Z | 1.5 % | Antigravity IDE 4.6 % of a core, OVRServer_x64 3.8 % of a core, ArmouryCrate.UserSessionHelper 3.8 % of a core |
| during #36 | 2026-11-13T23:24:59Z | 1.8 % | claude 5.4 % of a core, Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core |
| during #37 | 2026-11-13T23:27:02Z | 3.1 % | Antigravity IDE 32.5 % of a core, Antigravity IDE 6.2 % of a core, claude 3.1 % of a core |
| during #38 | 2026-11-13T23:29:06Z | 3.3 % | BackgroundDownload 42.7 % of a core, Antigravity IDE 3.1 % of a core, claude 1.6 % of a core |
| during #39 | 2026-11-13T23:31:10Z | 6.8 % | BackgroundDownload 50.1 % of a core, Antigravity IDE 20.8 % of a core, Antigravity IDE 13.1 % of a core |
| during #40 | 2026-11-13T23:33:13Z | 1.7 % | Antigravity IDE 3.1 % of a core, claude 2.3 % of a core, bash 2.3 % of a core |
| during #41 | 2026-11-13T23:35:16Z | 1.8 % | claude 4.6 % of a core, Antigravity IDE 3.9 % of a core, grep 1.5 % of a core |
| during #42 | 2026-11-13T23:37:20Z | 1.3 % | Antigravity IDE 4.6 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, Antigravity IDE 2.3 % of a core |
| during #43 | 2026-11-13T23:39:23Z | 3.7 % | Antigravity IDE 27.8 % of a core, OVRServer_x64 4.6 % of a core, claude 3.9 % of a core |
| during #44 | 2026-11-13T23:41:27Z | 3.6 % | claude 39.3 % of a core, Antigravity IDE 6.2 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #45 | 2026-11-13T23:43:30Z | 1.4 % | claude 3.9 % of a core, Antigravity IDE 3.1 % of a core, Antigravity IDE 2.3 % of a core |
| during #46 | 2026-11-13T23:45:34Z | 2.1 % | Antigravity IDE 5.4 % of a core, ArmouryCrate.UserSessionHelper 5.4 % of a core, ArmouryCrate.DenoiseAI 3.9 % of a core |
| during #47 | 2026-11-13T23:47:37Z | 2.5 % | sihost 21.5 % of a core, backgroundTaskHost 3.8 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #48 | 2026-11-13T23:49:40Z | 0.1 % | Antigravity IDE 1.6 % of a core, Antigravity IDE 0.8 % of a core |
| during #49 | 2026-11-13T23:51:43Z | 0.7 % | claude 2.3 % of a core, syncthing 2.3 % of a core, Antigravity IDE 1.6 % of a core |
| during #50 | 2026-11-13T23:53:45Z | 0.5 % | Antigravity IDE 4.7 % of a core, claude 0.8 % of a core, SpotifyLauncher 0.8 % of a core |
| during #51 | 2026-11-13T23:55:48Z | 0.8 % | Antigravity IDE 2.3 % of a core, AcPowerNotification 2.3 % of a core, grep 0.8 % of a core |
| during #52 | 2026-11-13T23:57:51Z | 0.3 % | Antigravity IDE 3.9 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core |
| during #53 | 2026-11-13T23:59:54Z | 0.6 % | Antigravity IDE 3.1 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #54 | 2026-11-14T00:01:57Z | 0.4 % | Antigravity IDE 3.9 % of a core, SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core |
| during #55 | 2026-11-14T00:04:00Z | 0.6 % | Antigravity IDE 3.9 % of a core, claude 3.1 % of a core, grep 0.8 % of a core |
| during #56 | 2026-11-14T00:06:03Z | 0.5 % | Antigravity IDE 3.9 % of a core, claude 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #57 | 2026-11-14T00:08:06Z | 0.5 % | Antigravity IDE 3.1 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #58 | 2026-11-14T00:10:08Z | 0.6 % | Antigravity IDE 3.1 % of a core, AcPowerNotification 2.3 % of a core, claude 1.5 % of a core |
| during #59 | 2026-11-14T00:12:11Z | 0.3 % | Antigravity IDE 2.3 % of a core, OVRServer_x64 0.8 % of a core, conhost 0.8 % of a core |
| during #60 | 2026-11-14T00:14:14Z | 0.4 % | claude 3.1 % of a core, Antigravity IDE 2.3 % of a core, SpotifyLauncher 0.8 % of a core |
| during #61 | 2026-11-14T00:16:17Z | 0.4 % | Antigravity IDE 3.9 % of a core, syncthing 0.8 % of a core, OVRServer_x64 0.8 % of a core |
| during #62 | 2026-11-14T00:18:20Z | 0.4 % | claude 2.3 % of a core, Antigravity IDE 2.3 % of a core, SpotifyLauncher 0.8 % of a core |
| during #63 | 2026-11-14T00:20:23Z | 0.2 % | Antigravity IDE 1.5 % of a core, explorer 0.8 % of a core, AcPowerNotification 0.8 % of a core |
| during #64 | 2026-11-14T00:22:26Z | 0.7 % | Antigravity IDE 2.3 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #65 | 2026-11-14T00:24:28Z | 0.8 % | Antigravity IDE 3.1 % of a core, Antigravity IDE 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #66 | 2026-11-14T00:26:31Z | 1.3 % | Antigravity IDE 13.2 % of a core, claude 2.3 % of a core, Antigravity IDE 2.3 % of a core |
| during #67 | 2026-11-14T00:28:34Z | 0.6 % | Antigravity IDE 3.9 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, syncthing 1.5 % of a core |
| during #68 | 2026-11-14T00:30:37Z | 0.7 % | Antigravity IDE 4.6 % of a core, OVRServer_x64 1.5 % of a core, grep 0.8 % of a core |
| during #69 | 2026-11-14T00:32:40Z | 1 % | Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, Antigravity IDE 1.5 % of a core |
| during #70 | 2026-11-14T00:34:43Z | 0.6 % | Antigravity IDE 3.1 % of a core, Antigravity IDE 1.6 % of a core, grep 0.8 % of a core |
| during #71 | 2026-11-14T00:36:46Z | 0.5 % | Antigravity IDE 3.1 % of a core, Antigravity IDE 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #72 | 2026-11-14T00:38:49Z | 0.3 % | claude 2.3 % of a core, Antigravity IDE 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #73 | 2026-11-14T00:40:51Z | 0.6 % | Antigravity IDE 3.9 % of a core, claude 2.3 % of a core, RuntimeBroker 0.8 % of a core |
| during #74 | 2026-11-14T00:42:54Z | 0.5 % | Antigravity IDE 3.1 % of a core, claude 2.3 % of a core, RuntimeBroker 0.8 % of a core |
| during #75 | 2026-11-14T00:44:57Z | 0.6 % | Antigravity IDE 3.1 % of a core, Antigravity IDE 1.6 % of a core, Antigravity IDE 1.6 % of a core |
| during #76 | 2026-11-14T00:47:00Z | 0.3 % | Antigravity IDE 1.6 % of a core, explorer 0.8 % of a core, tail 0.8 % of a core |
| during #77 | 2026-11-14T00:49:03Z | 0.7 % | Antigravity IDE 4.6 % of a core, claude 1.5 % of a core, grep 0.8 % of a core |
| during #78 | 2026-11-14T00:51:06Z | 0.4 % | Antigravity IDE 2.3 % of a core, grep 0.8 % of a core, tail 0.8 % of a core |
| during #79 | 2026-11-14T00:53:09Z | 0.4 % | claude 3.9 % of a core, Antigravity IDE 2.3 % of a core, OVRServer_x64 0.8 % of a core |
| end | 2026-11-14T00:54:45Z | 3 % | claude 35.8 % of a core, Antigravity IDE 5.4 % of a core, Antigravity IDE 3.9 % of a core |

NVIDIA after the run: P0 73 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 73 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
