# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\99_occlusion_live_onion_cache\run_all.bat`
- started 2026-11-13T13:14:34+00:00, ended 2026-11-13T15:07:56+00:00, 6802 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-13T13:14:34+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1.6 % (limit 8 %, provisional); top: Antigravity IDE 10.8 % of a core, Antigravity IDE 6.2 % of a core, claude 3.9 % of a core |
| P6 thermal | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 125 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 0.4 % / during #2 1.8 % / during #3 8.5 % / during #4 0.8 % / during #5 0.6 % / during #6 0.6 % / during #7 0.7 % / during #8 0.6 % / during #9 0.7 % / during #10 0.4 % / during #11 0.8 % / during #12 0.6 % / during #13 0.2 % / during #14 0.9 % / during #15 0.4 % / during #16 0.4 % / during #17 0.5 % / during #18 0.3 % / during #19 0.2 % / during #20 0.3 % / during #21 0.4 % / during #22 0.4 % / during #23 0.7 % / during #24 0.9 % / during #25 0.5 % / during #26 0.3 % / during #27 0.4 % / during #28 1.1 % / during #29 0.3 % / during #30 0.3 % / during #31 0.6 % / during #32 0.7 % / during #33 0.3 % / during #34 0.3 % / during #35 0.4 % / during #36 4.5 % / during #37 0.5 % / during #38 0.7 % / during #39 0.9 % / during #40 0.6 % / during #41 0.3 % / during #42 0.7 % / during #43 0.5 % / during #44 0.5 % / during #45 1.4 % / during #46 0.3 % / during #47 0.7 % / during #48 0.6 % / during #49 0.8 % / during #50 0.4 % / during #51 0.4 % / during #52 0.6 % / during #53 0.5 % / during #54 0.3 % / during #55 0.9 % / end 1.9 % (limit 8 %); worst at during #3: RuntimeBroker 120.1 % of a core, Antigravity IDE 3.9 % of a core, backgroundTaskHost 3.1 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-13T13:16:37Z | 0.4 % | Antigravity IDE 2.3 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core, SpotifyLauncher 0.8 % of a core |
| during #2 | 2026-11-13T13:18:40Z | 1.8 % | Antigravity IDE 11.6 % of a core, Antigravity IDE 7 % of a core, AMDRSServ 4.7 % of a core |
| during #3 | 2026-11-13T13:20:43Z | 8.5 % | RuntimeBroker 120.1 % of a core, Antigravity IDE 3.9 % of a core, backgroundTaskHost 3.1 % of a core |
| during #4 | 2026-11-13T13:22:45Z | 0.8 % | Antigravity IDE 3.1 % of a core, claude 1.6 % of a core, Antigravity IDE 1.6 % of a core |
| during #5 | 2026-11-13T13:24:48Z | 0.6 % | Antigravity IDE 3.1 % of a core, explorer 1.5 % of a core, Antigravity IDE 1.5 % of a core |
| during #6 | 2026-11-13T13:26:51Z | 0.6 % | Antigravity IDE 3.1 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #7 | 2026-11-13T13:28:54Z | 0.7 % | Antigravity IDE 4.7 % of a core, AcPowerNotification 1.6 % of a core, Antigravity IDE 1.6 % of a core |
| during #8 | 2026-11-13T13:30:57Z | 0.6 % | Antigravity IDE 4.7 % of a core, Antigravity IDE 1.6 % of a core, claude 0.8 % of a core |
| during #9 | 2026-11-13T13:33:00Z | 0.7 % | Antigravity IDE 1.6 % of a core, RemoteDesktopCompanion 1.6 % of a core, claude 1.6 % of a core |
| during #10 | 2026-11-13T13:35:03Z | 0.4 % | Antigravity IDE 4.7 % of a core, grep 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #11 | 2026-11-13T13:37:05Z | 0.8 % | Antigravity IDE 6.2 % of a core, agy 2.3 % of a core, grep 0.8 % of a core |
| during #12 | 2026-11-13T13:39:08Z | 0.6 % | Antigravity IDE 3.1 % of a core, Antigravity IDE 1.6 % of a core, grep 0.8 % of a core |
| during #13 | 2026-11-13T13:41:11Z | 0.2 % | Antigravity IDE 3.1 % of a core, claude 0.8 % of a core |
| during #14 | 2026-11-13T13:43:14Z | 0.9 % | claude 3.9 % of a core, Antigravity IDE 3.9 % of a core, explorer 0.8 % of a core |
| during #15 | 2026-11-13T13:45:17Z | 0.4 % | claude 2.3 % of a core, Antigravity IDE 2.3 % of a core, SpotifyLauncher 0.8 % of a core |
| during #16 | 2026-11-13T13:47:20Z | 0.4 % | Antigravity IDE 3.1 % of a core, asus_framework 0.8 % of a core, explorer 0.8 % of a core |
| during #17 | 2026-11-13T13:49:23Z | 0.5 % | Antigravity IDE 3.1 % of a core, claude 1.6 % of a core, SpotifyLauncher 0.8 % of a core |
| during #18 | 2026-11-13T13:51:25Z | 0.3 % | Antigravity IDE 3.9 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core |
| during #19 | 2026-11-13T13:53:28Z | 0.2 % | Antigravity IDE 2.3 % of a core, SpotifyLauncher 0.8 % of a core |
| during #20 | 2026-11-13T13:55:31Z | 0.3 % | Antigravity IDE 3.9 % of a core, RuntimeBroker 0.8 % of a core, Antigravity IDE 0.8 % of a core |
| during #21 | 2026-11-13T13:57:34Z | 0.4 % | Antigravity IDE 4.6 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core |
| during #22 | 2026-11-13T13:59:37Z | 0.4 % | Antigravity IDE 3.9 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #23 | 2026-11-13T14:01:40Z | 0.7 % | Antigravity IDE 4.7 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, grep 0.8 % of a core |
| during #24 | 2026-11-13T14:03:43Z | 0.9 % | AMDRSServ 4.6 % of a core, Antigravity IDE 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #25 | 2026-11-13T14:05:45Z | 0.5 % | ArmouryCrate.UserSessionHelper 2.3 % of a core, Antigravity IDE 2.3 % of a core, claude 1.6 % of a core |
| during #26 | 2026-11-13T14:07:48Z | 0.3 % | Antigravity IDE 3.1 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #27 | 2026-11-13T14:09:51Z | 0.4 % | Antigravity IDE 4.6 % of a core, claude 0.8 % of a core, asus_framework 0.8 % of a core |
| during #28 | 2026-11-13T14:11:54Z | 1.1 % | Antigravity IDE 10.8 % of a core, Antigravity IDE 4.6 % of a core, syncthing 0.8 % of a core |
| during #29 | 2026-11-13T14:13:57Z | 0.3 % | Antigravity IDE 1.6 % of a core, OVRServer_x64 0.8 % of a core, SpotifyLauncher 0.8 % of a core |
| during #30 | 2026-11-13T14:16:00Z | 0.3 % | Antigravity IDE 2.3 % of a core, OneDrive.Sync.Service 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #31 | 2026-11-13T14:18:03Z | 0.6 % | Antigravity IDE 3.1 % of a core, AcPowerNotification 2.3 % of a core, grep 0.8 % of a core |
| during #32 | 2026-11-13T14:20:05Z | 0.7 % | Antigravity IDE 4.7 % of a core, claude 1.6 % of a core, PowerToys.PowerLauncher 0.8 % of a core |
| during #33 | 2026-11-13T14:22:08Z | 0.3 % | Antigravity IDE 4.6 % of a core, Antigravity IDE 0.8 % of a core |
| during #34 | 2026-11-13T14:24:11Z | 0.3 % | Antigravity IDE 1.6 % of a core, pwsh 0.8 % of a core, syncthing 0.8 % of a core |
| during #35 | 2026-11-13T14:26:14Z | 0.4 % | Antigravity IDE 2.3 % of a core, RemoteDesktopCompanion 1.6 % of a core, SpotifyLauncher 0.8 % of a core |
| during #36 | 2026-11-13T14:28:17Z | 4.5 % | BackgroundDownload 62.6 % of a core, Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #37 | 2026-11-13T14:30:20Z | 0.5 % | Antigravity IDE 4.6 % of a core, claude 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #38 | 2026-11-13T14:32:23Z | 0.7 % | Antigravity IDE 4.6 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #39 | 2026-11-13T14:34:26Z | 0.9 % | claude 4.6 % of a core, Antigravity IDE 3.9 % of a core, SpotifyLauncher 1.5 % of a core |
| during #40 | 2026-11-13T14:36:29Z | 0.6 % | Antigravity IDE 6.2 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, tail 0.8 % of a core |
| during #41 | 2026-11-13T14:38:32Z | 0.3 % | Antigravity IDE 2.3 % of a core, SpotifyLauncher 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #42 | 2026-11-13T14:40:34Z | 0.7 % | Antigravity IDE 5.4 % of a core, claude 1.5 % of a core, Antigravity IDE 1.5 % of a core |
| during #43 | 2026-11-13T14:42:37Z | 0.5 % | Antigravity IDE 2.3 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core, grep 0.8 % of a core |
| during #44 | 2026-11-13T14:44:40Z | 0.5 % | claude 3.1 % of a core, Antigravity IDE 3.1 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core |
| during #45 | 2026-11-13T14:46:43Z | 1.4 % | Antigravity IDE 4.7 % of a core, grep 2.3 % of a core, syncthing 2.3 % of a core |
| during #46 | 2026-11-13T14:48:46Z | 0.3 % | Antigravity IDE 3.9 % of a core, tail 0.8 % of a core, Antigravity IDE 0.8 % of a core |
| during #47 | 2026-11-13T14:50:49Z | 0.7 % | Antigravity IDE 3.1 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core, Antigravity IDE 1.6 % of a core |
| during #48 | 2026-11-13T14:52:52Z | 0.6 % | Antigravity IDE 3.9 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, Antigravity IDE 1.6 % of a core |
| during #49 | 2026-11-13T14:54:54Z | 0.8 % | Antigravity IDE 5.4 % of a core, nvcontainer 1.6 % of a core, AcPowerNotification 1.6 % of a core |
| during #50 | 2026-11-13T14:56:57Z | 0.4 % | Antigravity IDE 2.3 % of a core, OVRServer_x64 0.8 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #51 | 2026-11-13T14:59:00Z | 0.4 % | Antigravity IDE 3.1 % of a core, OneDrive.Sync.Service 0.8 % of a core, SpotifyLauncher 0.8 % of a core |
| during #52 | 2026-11-13T15:01:03Z | 0.6 % | Antigravity IDE 3.9 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #53 | 2026-11-13T15:03:06Z | 0.5 % | Antigravity IDE 4.7 % of a core, claude 0.8 % of a core, SpotifyLauncher 0.8 % of a core |
| during #54 | 2026-11-13T15:05:09Z | 0.3 % | Antigravity IDE 2.3 % of a core, RadeonSoftware 0.8 % of a core, claude 0.8 % of a core |
| during #55 | 2026-11-13T15:07:12Z | 0.9 % | Antigravity IDE 3.1 % of a core, Antigravity IDE 2.3 % of a core, AcPowerNotification 1.5 % of a core |
| end | 2026-11-13T15:07:56Z | 1.9 % | Antigravity IDE 10.8 % of a core, Antigravity IDE 7 % of a core, nvcontainer 3.1 % of a core |

NVIDIA after the run: P0 74 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 74 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
