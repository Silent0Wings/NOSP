# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\102_occlusion_node_lod\run_all.bat`
- started 2026-11-13T18:43:47+00:00, ended 2026-11-13T21:04:03+00:00, 8417 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-13T18:43:47+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 2.1 % (limit 8 %, provisional); top: Antigravity IDE 11.7 % of a core, Antigravity IDE 7 % of a core, Antigravity IDE 3.1 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 125.6 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 0.6 % / during #2 1.1 % / during #3 0.7 % / during #4 0.4 % / during #5 0.9 % / during #6 0.6 % / during #7 1 % / during #8 0.8 % / during #9 1.7 % / during #10 0.9 % / during #11 1 % / during #12 0.9 % / during #13 0.8 % / during #14 0.4 % / during #15 0.8 % / during #16 0.5 % / during #17 0.6 % / during #18 1 % / during #19 1.5 % / during #20 0.9 % / during #21 1.1 % / during #22 1.1 % / during #23 0.5 % / during #24 0.5 % / during #25 0.7 % / during #26 1.4 % / during #27 1.3 % / during #28 0.4 % / during #29 1 % / during #30 3.1 % / during #31 0.6 % / during #32 0.4 % / during #33 2.1 % / during #34 3.4 % / during #35 0.6 % / during #36 0.7 % / during #37 12.8 % / during #38 1.9 % / during #39 3.2 % / during #40 0.8 % / during #41 3.5 % / during #42 4.5 % / during #43 1.8 % / during #44 1.3 % / during #45 2.3 % / during #46 1.3 % / during #47 0.6 % / during #48 2.3 % / during #49 0.5 % / during #50 0.7 % / during #51 13.4 % / during #52 14.1 % / during #53 3.4 % / during #54 0.9 % / during #55 0.4 % / during #56 0.5 % / during #57 1.4 % / during #58 0.5 % / during #59 0.4 % / during #60 0.4 % / during #61 0.7 % / during #62 0.7 % / during #63 10.7 % / during #64 4.2 % / during #65 3.1 % / during #66 0.8 % / during #67 1.3 % / during #68 0.4 % / end 1.1 % (limit 8 %); worst at during #52: AntigravitySetup-stable-71bedb45923debaf49871bdcb7c7d3a47918e247.tmp 110.3 % of a core, BackgroundDownload 42.4 % of a core, Antigravity IDE 33.9 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-13T18:45:49Z | 0.6 % | Antigravity IDE 4.7 % of a core, RemoteDesktopCompanion 1.6 % of a core, OVRServer_x64 1.6 % of a core |
| during #2 | 2026-11-13T18:47:52Z | 1.1 % | Antigravity IDE 4.6 % of a core, Antigravity IDE 2.3 % of a core, grep 1.5 % of a core |
| during #3 | 2026-11-13T18:49:55Z | 0.7 % | Antigravity IDE 3.1 % of a core, grep 1.6 % of a core, grep 0.8 % of a core |
| during #4 | 2026-11-13T18:51:58Z | 0.4 % | Antigravity IDE 3.9 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #5 | 2026-11-13T18:54:01Z | 0.9 % | Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, explorer 0.8 % of a core |
| during #6 | 2026-11-13T18:56:04Z | 0.6 % | Antigravity IDE 4.6 % of a core, claude 3.1 % of a core, RuntimeBroker 0.8 % of a core |
| during #7 | 2026-11-13T18:58:07Z | 1 % | Antigravity IDE 4.6 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, claude 1.5 % of a core |
| during #8 | 2026-11-13T19:00:10Z | 0.8 % | OVRServer_x64 3.9 % of a core, Antigravity IDE 3.9 % of a core, claude 2.3 % of a core |
| during #9 | 2026-11-13T19:02:13Z | 1.7 % | Antigravity IDE 6.2 % of a core, syncthing 3.1 % of a core, claude 3.1 % of a core |
| during #10 | 2026-11-13T19:04:16Z | 0.9 % | Antigravity IDE 3.9 % of a core, OVRServer_x64 3.1 % of a core, claude 2.3 % of a core |
| during #11 | 2026-11-13T19:06:19Z | 1 % | Antigravity IDE 5.4 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #12 | 2026-11-13T19:08:22Z | 0.9 % | claude 6.2 % of a core, RemoteDesktopCompanion 1.5 % of a core, Antigravity IDE 1.5 % of a core |
| during #13 | 2026-11-13T19:10:25Z | 0.8 % | Antigravity IDE 4.7 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core, PowerToys.Awake 1.6 % of a core |
| during #14 | 2026-11-13T19:12:28Z | 0.4 % | Antigravity IDE 2.3 % of a core, RemoteDesktopCompanion 1.6 % of a core, tailscale-ipn 0.8 % of a core |
| during #15 | 2026-11-13T19:14:31Z | 0.8 % | agy 3.1 % of a core, claude 2.3 % of a core, Antigravity IDE 2.3 % of a core |
| during #16 | 2026-11-13T19:16:34Z | 0.5 % | Antigravity IDE 3.1 % of a core, claude 1.5 % of a core, OVRServer_x64 0.8 % of a core |
| during #17 | 2026-11-13T19:18:37Z | 0.6 % | Antigravity IDE 3.9 % of a core, claude 3.1 % of a core, syncthing 0.8 % of a core |
| during #18 | 2026-11-13T19:20:40Z | 1 % | claude 3.1 % of a core, Antigravity IDE 3.1 % of a core, grep 1.5 % of a core |
| during #19 | 2026-11-13T19:22:43Z | 1.5 % | Antigravity IDE 4.6 % of a core, claude 3.9 % of a core, syncthing 2.3 % of a core |
| during #20 | 2026-11-13T19:24:46Z | 0.9 % | Antigravity IDE 3.8 % of a core, Antigravity IDE 3.8 % of a core, OVRServer_x64 3.1 % of a core |
| during #21 | 2026-11-13T19:26:49Z | 1.1 % | Antigravity IDE 5.4 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, msedgewebview2 0.8 % of a core |
| during #22 | 2026-11-13T19:28:52Z | 1.1 % | claude 4.6 % of a core, Antigravity IDE 3.1 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core |
| during #23 | 2026-11-13T19:30:55Z | 0.5 % | Antigravity IDE 3.9 % of a core, pwsh 0.8 % of a core, RadeonSoftware 0.8 % of a core |
| during #24 | 2026-11-13T19:32:59Z | 0.5 % | Antigravity IDE 3.9 % of a core, OVRServer_x64 1.6 % of a core, claude 1.6 % of a core |
| during #25 | 2026-11-13T19:35:02Z | 0.7 % | Antigravity IDE 3.8 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, claude 1.5 % of a core |
| during #26 | 2026-11-13T19:37:05Z | 1.4 % | Antigravity IDE 3.1 % of a core, Antigravity IDE 3.1 % of a core, OVRServer_x64 2.3 % of a core |
| during #27 | 2026-11-13T19:39:08Z | 1.3 % | Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, grep 1.5 % of a core |
| during #28 | 2026-11-13T19:41:11Z | 0.4 % | Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, claude 0.8 % of a core |
| during #29 | 2026-11-13T19:43:14Z | 1 % | Antigravity IDE 2.3 % of a core, syncthing 2.3 % of a core, OVRServer_x64 1.5 % of a core |
| during #30 | 2026-11-13T19:45:17Z | 3.1 % | Antigravity IDE 30.2 % of a core, Antigravity IDE 10.1 % of a core, claude 5.4 % of a core |
| during #31 | 2026-11-13T19:47:20Z | 0.6 % | Antigravity IDE 3.9 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, SpotifyLauncher 1.5 % of a core |
| during #32 | 2026-11-13T19:49:23Z | 0.4 % | claude 2.3 % of a core, Antigravity IDE 2.3 % of a core, RemoteDesktopCompanion 1.5 % of a core |
| during #33 | 2026-11-13T19:51:26Z | 2.1 % | claude 8.5 % of a core, Antigravity IDE 5.4 % of a core, Antigravity IDE 3.1 % of a core |
| during #34 | 2026-11-13T19:53:30Z | 3.4 % | Antigravity IDE 24 % of a core, Antigravity IDE 14.7 % of a core, claude 11.6 % of a core |
| during #35 | 2026-11-13T19:55:33Z | 0.6 % | Antigravity IDE 3.9 % of a core, claude 1.5 % of a core, Antigravity IDE 1.5 % of a core |
| during #36 | 2026-11-13T19:57:36Z | 0.7 % | Antigravity IDE 3.9 % of a core, claude 3.1 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #37 | 2026-11-13T19:59:39Z | 12.8 % | RuntimeBroker 112.4 % of a core, Antigravity IDE 59.7 % of a core, Antigravity IDE 10.1 % of a core |
| during #38 | 2026-11-13T20:01:42Z | 1.9 % | claude 13.2 % of a core, Antigravity IDE 8.5 % of a core, Antigravity IDE 4.7 % of a core |
| during #39 | 2026-11-13T20:03:45Z | 3.2 % | Antigravity IDE 20.9 % of a core, claude 15.5 % of a core, Antigravity IDE 7 % of a core |
| during #40 | 2026-11-13T20:05:48Z | 0.8 % | claude 3.1 % of a core, Antigravity IDE 2.3 % of a core, grep 1.6 % of a core |
| during #41 | 2026-11-13T20:07:51Z | 3.5 % | Antigravity IDE 10.1 % of a core, claude 7.7 % of a core, Antigravity IDE 6.2 % of a core |
| during #42 | 2026-11-13T20:09:54Z | 4.5 % | Antigravity IDE 40.6 % of a core, Antigravity IDE 13 % of a core, claude 4.6 % of a core |
| during #43 | 2026-11-13T20:11:57Z | 1.8 % | Antigravity IDE 12.4 % of a core, Antigravity IDE 10.1 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #44 | 2026-11-13T20:14:01Z | 1.3 % | Antigravity IDE 3.9 % of a core, claude 3.9 % of a core, bash 2.3 % of a core |
| during #45 | 2026-11-13T20:16:04Z | 2.3 % | AMDRSServ 10.1 % of a core, Antigravity IDE 6.2 % of a core, claude 5.4 % of a core |
| during #46 | 2026-11-13T20:18:07Z | 1.3 % | claude 9.3 % of a core, Antigravity IDE 3.9 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #47 | 2026-11-13T20:20:10Z | 0.6 % | Antigravity IDE 4.6 % of a core, claude 3.8 % of a core, Antigravity IDE 1.5 % of a core |
| during #48 | 2026-11-13T20:22:13Z | 2.3 % | ArmouryCrate.UserSessionHelper 5.4 % of a core, claude 5.4 % of a core, syncthing 4.6 % of a core |
| during #49 | 2026-11-13T20:24:16Z | 0.5 % | claude 1.6 % of a core, OVRServer_x64 1.6 % of a core, Antigravity IDE 1.6 % of a core |
| during #50 | 2026-11-13T20:26:19Z | 0.7 % | Antigravity IDE 3.9 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #51 | 2026-11-13T20:28:23Z | 13.4 % | AntigravitySetup-stable-71bedb45923debaf49871bdcb7c7d3a47918e247.tmp 117.4 % of a core, BackgroundDownload 40.9 % of a core, Antigravity IDE 28.6 % of a core |
| during #52 | 2026-11-13T20:30:26Z | 14.1 % | AntigravitySetup-stable-71bedb45923debaf49871bdcb7c7d3a47918e247.tmp 110.3 % of a core, BackgroundDownload 42.4 % of a core, Antigravity IDE 33.9 % of a core |
| during #53 | 2026-11-13T20:32:29Z | 3.4 % | BackgroundDownload 41.1 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core, Antigravity IDE 3.1 % of a core |
| during #54 | 2026-11-13T20:34:32Z | 0.9 % | Antigravity IDE 4.6 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #55 | 2026-11-13T20:36:35Z | 0.4 % | Antigravity IDE 3.9 % of a core, Antigravity IDE 1.6 % of a core, claude 0.8 % of a core |
| during #56 | 2026-11-13T20:38:38Z | 0.5 % | Antigravity IDE 3.9 % of a core, RuntimeBroker 0.8 % of a core, SpotifyLauncher 0.8 % of a core |
| during #57 | 2026-11-13T20:40:41Z | 1.4 % | Antigravity IDE 9.3 % of a core, Antigravity IDE 7.7 % of a core, claude 2.3 % of a core |
| during #58 | 2026-11-13T20:42:44Z | 0.5 % | syncthing 3.1 % of a core, Antigravity IDE 3.1 % of a core, claude 1.6 % of a core |
| during #59 | 2026-11-13T20:44:47Z | 0.4 % | agy 3.1 % of a core, Antigravity IDE 1.6 % of a core, OVRServer_x64 0.8 % of a core |
| during #60 | 2026-11-13T20:46:50Z | 0.4 % | Antigravity IDE 4.7 % of a core, claude 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core |
| during #61 | 2026-11-13T20:48:52Z | 0.7 % | Antigravity IDE 3.1 % of a core, claude 1.6 % of a core, AcPowerNotification 1.6 % of a core |
| during #62 | 2026-11-13T20:50:55Z | 0.7 % | AMDRSServ 4.7 % of a core, Antigravity IDE 3.9 % of a core, claude 2.3 % of a core |
| during #63 | 2026-11-13T20:52:59Z | 10.7 % | claude 47.2 % of a core, claude 41.8 % of a core, claude 40.2 % of a core |
| during #64 | 2026-11-13T20:55:02Z | 4.2 % | claude 28.5 % of a core, OneDrive.Sync.Service 23.9 % of a core, Antigravity IDE 3.1 % of a core |
| during #65 | 2026-11-13T20:57:05Z | 3.1 % | Antigravity IDE 18.5 % of a core, claude 10.8 % of a core, Antigravity IDE 10 % of a core |
| during #66 | 2026-11-13T20:59:08Z | 0.8 % | Antigravity IDE 4.7 % of a core, claude 3.1 % of a core, OVRServer_x64 1.6 % of a core |
| during #67 | 2026-11-13T21:01:11Z | 1.3 % | Antigravity IDE 10.1 % of a core, Antigravity IDE 8.5 % of a core, claude 0.8 % of a core |
| during #68 | 2026-11-13T21:03:14Z | 0.4 % | Antigravity IDE 3.9 % of a core, claude 1.6 % of a core, syncthing 0.8 % of a core |
| end | 2026-11-13T21:04:03Z | 1.1 % | Antigravity IDE 5.4 % of a core, claude 3.1 % of a core, bash 1.5 % of a core |

NVIDIA after the run: P0 74 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 74 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
