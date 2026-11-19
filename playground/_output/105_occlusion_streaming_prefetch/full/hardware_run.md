# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\105_occlusion_streaming_prefetch\run_all.bat --from timing`
- started 2026-11-14T04:01:35+00:00, ended 2026-11-14T05:44:00+00:00, 6145 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-14T04:01:35+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1.2 % (limit 8 %, provisional); top: Antigravity IDE 8.6 % of a core, Antigravity IDE 8.6 % of a core, OVRServer_x64 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 126.1 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.4 % / during #2 0.3 % / during #3 1 % / during #4 1 % / during #5 0.6 % / during #6 0.7 % / during #7 0.5 % / during #8 0.2 % / during #9 0.2 % / during #10 0.4 % / during #11 0.5 % / during #12 0.4 % / during #13 1.3 % / during #14 1 % / during #15 0.3 % / during #16 0.6 % / during #17 0.7 % / during #18 0.7 % / during #19 0.9 % / during #20 0.2 % / during #21 0.1 % / during #22 0.8 % / during #23 0.8 % / during #24 0.8 % / during #25 3.6 % / during #26 1.3 % / during #27 3.4 % / during #28 0.9 % / during #29 0.3 % / during #30 1.3 % / during #31 0.7 % / during #32 1.2 % / during #33 0.9 % / during #34 0.9 % / during #35 0.1 % / during #36 0.3 % / during #37 0.3 % / during #38 0.6 % / during #39 1.6 % / during #40 0.4 % / during #41 0.4 % / during #42 6.7 % / during #43 0.2 % / during #44 0 % / during #45 0.4 % / during #46 0.2 % / during #47 0.3 % / during #48 0.3 % / during #49 0.9 % / during #50 2.7 % / end 1.3 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-14T04:03:38Z | 0.4 % | claude 3.1 % of a core, Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #2 | 2026-11-14T04:05:41Z | 0.3 % | Antigravity IDE 3.9 % of a core, RemoteDesktopCompanion 0.8 % of a core, claude 0.8 % of a core |
| during #3 | 2026-11-14T04:07:43Z | 1 % | Antigravity IDE 3.9 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, PowerToys.MouseWithoutBorders 1.6 % of a core |
| during #4 | 2026-11-14T04:09:46Z | 1 % | Antigravity IDE 3.9 % of a core, bash 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #5 | 2026-11-14T04:11:49Z | 0.6 % | Antigravity IDE 4.7 % of a core, claude 1.6 % of a core, SpotifyLauncher 0.8 % of a core |
| during #6 | 2026-11-14T04:13:52Z | 0.7 % | Antigravity IDE 3.1 % of a core, OVRServer_x64 2.3 % of a core, syncthing 2.3 % of a core |
| during #7 | 2026-11-14T04:15:55Z | 0.5 % | claude 2.3 % of a core, OVRServer_x64 1.6 % of a core, Antigravity IDE 1.6 % of a core |
| during #8 | 2026-11-14T04:17:58Z | 0.2 % | OVRServer_x64 1.6 % of a core, RemoteDesktopCompanion 0.8 % of a core, Antigravity IDE 0.8 % of a core |
| during #9 | 2026-11-14T04:20:01Z | 0.2 % | Antigravity IDE 2.3 % of a core, RemoteDesktopCompanion 0.8 % of a core, explorer 0.8 % of a core |
| during #10 | 2026-11-14T04:22:03Z | 0.4 % | Antigravity IDE 6.2 % of a core, claude 0.8 % of a core |
| during #11 | 2026-11-14T04:24:06Z | 0.5 % | Antigravity IDE 3.1 % of a core, OVRServer_x64 1.5 % of a core, bash 1.5 % of a core |
| during #12 | 2026-11-14T04:26:09Z | 0.4 % | bash 2.3 % of a core, Antigravity IDE 2.3 % of a core, Antigravity IDE 1.5 % of a core |
| during #13 | 2026-11-14T04:28:12Z | 1.3 % | Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, grep 1.5 % of a core |
| during #14 | 2026-11-14T04:30:15Z | 1 % | Antigravity IDE 4.7 % of a core, Antigravity IDE 1.6 % of a core, grep 0.8 % of a core |
| during #15 | 2026-11-14T04:32:18Z | 0.3 % | Antigravity IDE 3.9 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #16 | 2026-11-14T04:34:20Z | 0.6 % | claude 3.1 % of a core, Antigravity IDE 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #17 | 2026-11-14T04:36:23Z | 0.7 % | Antigravity IDE 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, OVRServer_x64 0.8 % of a core |
| during #18 | 2026-11-14T04:38:26Z | 0.7 % | Antigravity IDE 3.1 % of a core, claude 1.5 % of a core, AcPowerNotification 1.5 % of a core |
| during #19 | 2026-11-14T04:40:29Z | 0.9 % | Antigravity IDE 3.1 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #20 | 2026-11-14T04:42:32Z | 0.2 % | Antigravity IDE 2.3 % of a core, claude 1.6 % of a core |
| during #21 | 2026-11-14T04:44:34Z | 0.1 % | Antigravity IDE 2.3 % of a core |
| during #22 | 2026-11-14T04:46:37Z | 0.8 % | Antigravity IDE 7.8 % of a core, OVRServer_x64 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #23 | 2026-11-14T04:48:40Z | 0.8 % | claude 6.2 % of a core, Antigravity IDE 4.6 % of a core, SpotifyLauncher 0.8 % of a core |
| during #24 | 2026-11-14T04:50:43Z | 0.8 % | Antigravity IDE 4.6 % of a core, syncthing 2.3 % of a core, Antigravity IDE 1.5 % of a core |
| during #25 | 2026-11-14T04:52:46Z | 3.6 % | Antigravity IDE 27.2 % of a core, Antigravity IDE 10.9 % of a core, Antigravity IDE 4.7 % of a core |
| during #26 | 2026-11-14T04:54:49Z | 1.3 % | Antigravity IDE 5.4 % of a core, AMDRSServ 5.4 % of a core, Antigravity IDE 3.1 % of a core |
| during #27 | 2026-11-14T04:56:52Z | 3.4 % | Antigravity IDE 29.6 % of a core, Antigravity IDE 13.2 % of a core, claude 3.9 % of a core |
| during #28 | 2026-11-14T04:58:55Z | 0.9 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, Antigravity IDE 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core |
| during #29 | 2026-11-14T05:00:57Z | 0.3 % | bash 2.3 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core |
| during #30 | 2026-11-14T05:03:00Z | 1.3 % | Antigravity IDE 2.3 % of a core, Antigravity IDE 2.3 % of a core, claude 1.5 % of a core |
| during #31 | 2026-11-14T05:05:03Z | 0.7 % | Antigravity IDE 3.1 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #32 | 2026-11-14T05:07:06Z | 1.2 % | Antigravity IDE 3.1 % of a core, agy 2.3 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #33 | 2026-11-14T05:09:09Z | 0.9 % | Antigravity IDE 4.7 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #34 | 2026-11-14T05:11:12Z | 0.9 % | claude 8.5 % of a core, Antigravity IDE 3.9 % of a core, syncthing 1.6 % of a core |
| during #35 | 2026-11-14T05:13:14Z | 0.1 % | Antigravity IDE 2.3 % of a core |
| during #36 | 2026-11-14T05:15:17Z | 0.3 % | Antigravity IDE 2.3 % of a core, OVRServer_x64 0.8 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core |
| during #37 | 2026-11-14T05:17:20Z | 0.3 % | grep 0.8 % of a core, grep 0.8 % of a core, tail 0.8 % of a core |
| during #38 | 2026-11-14T05:19:23Z | 0.6 % | Antigravity IDE 1.6 % of a core, Antigravity IDE 1.6 % of a core, OVRServer_x64 0.8 % of a core |
| during #39 | 2026-11-14T05:21:26Z | 1.6 % | claude 7 % of a core, ArmouryCrate.DenoiseAI 3.1 % of a core, Antigravity IDE 2.3 % of a core |
| during #40 | 2026-11-14T05:23:29Z | 0.4 % | Antigravity IDE 4.7 % of a core, explorer 0.8 % of a core, claude 0.8 % of a core |
| during #41 | 2026-11-14T05:25:31Z | 0.4 % | claude 3.1 % of a core, Antigravity IDE 3.1 % of a core, OVRServer_x64 0.8 % of a core |
| during #42 | 2026-11-14T05:27:34Z | 6.7 % | BackgroundDownload 102.8 % of a core, RemoteDesktopCompanion 1.5 % of a core, tail 0.8 % of a core |
| during #43 | 2026-11-14T05:29:37Z | 0.2 % | claude 3.1 % of a core |
| during #44 | 2026-11-14T05:31:40Z | 0 % | explorer 0.8 % of a core |
| during #45 | 2026-11-14T05:33:43Z | 0.4 % | claude 3.1 % of a core, syncthing 1.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #46 | 2026-11-14T05:35:46Z | 0.2 % | RadeonSoftware 0.8 % of a core, SpotifyLauncher 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #47 | 2026-11-14T05:37:49Z | 0.3 % | claude 3.1 % of a core, Antigravity IDE 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #48 | 2026-11-14T05:39:51Z | 0.3 % | claude 0.8 % of a core, explorer 0.8 % of a core, SpotifyLauncher 0.8 % of a core |
| during #49 | 2026-11-14T05:41:54Z | 0.9 % | claude 2.3 % of a core, grep 1.6 % of a core, grep 1.6 % of a core |
| during #50 | 2026-11-14T05:43:57Z | 2.7 % | Antigravity IDE 26.4 % of a core, Antigravity IDE 8.5 % of a core, AMDRSServ 3.9 % of a core |
| end | 2026-11-14T05:44:00Z | 1.3 % | claude 6.2 % of a core, Antigravity IDE 3.1 % of a core, AcPowerNotification 2.3 % of a core |

NVIDIA after the run: P0 60 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 60 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
