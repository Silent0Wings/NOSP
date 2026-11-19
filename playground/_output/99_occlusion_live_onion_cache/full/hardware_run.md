# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\99_occlusion_live_onion_cache\run_all.bat --from live`
- started 2026-11-14T06:06:00+00:00, ended 2026-11-14T07:57:33+00:00, 6693 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-14T06:06:00+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 3.7 % (limit 8 %, provisional); top: Antigravity IDE 14.8 % of a core, Antigravity IDE 13.2 % of a core, claude 4.7 % of a core |
| P6 thermal | PASS | NVIDIA P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 111.4 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.3 % / during #2 0.3 % / during #3 0.4 % / during #4 0.4 % / during #5 0.4 % / during #6 0.6 % / during #7 0.7 % / during #8 0.9 % / during #9 1.1 % / during #10 0.7 % / during #11 1.2 % / during #12 0.7 % / during #13 1.3 % / during #14 0.4 % / during #15 0.5 % / during #16 0.6 % / during #17 0.4 % / during #18 0.3 % / during #19 0.7 % / during #20 0.6 % / during #21 0.5 % / during #22 0.9 % / during #23 0.7 % / during #24 0.4 % / during #25 0.7 % / during #26 0.5 % / during #27 0.2 % / during #28 1.3 % / during #29 0.8 % / during #30 0.6 % / during #31 0.6 % / during #32 0.7 % / during #33 0.4 % / during #34 0.9 % / during #35 0.6 % / during #36 0.7 % / during #37 0.2 % / during #38 0.6 % / during #39 0.8 % / during #40 0.6 % / during #41 0.5 % / during #42 0.7 % / during #43 0.7 % / during #44 0.6 % / during #45 0.4 % / during #46 0.8 % / during #47 0.9 % / during #48 0.5 % / during #49 0.8 % / during #50 0.7 % / during #51 0.7 % / during #52 0.9 % / during #53 0.7 % / during #54 3.3 % / end 2.5 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-14T06:08:03Z | 0.3 % | Antigravity IDE 3.1 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #2 | 2026-11-14T06:10:06Z | 0.3 % | Antigravity IDE 3.1 % of a core, claude 2.3 % of a core |
| during #3 | 2026-11-14T06:12:09Z | 0.4 % | Antigravity IDE 4.7 % of a core, explorer 0.8 % of a core, Antigravity IDE 0.8 % of a core |
| during #4 | 2026-11-14T06:14:11Z | 0.4 % | Antigravity IDE 3.1 % of a core, syncthing 1.6 % of a core, claude 0.8 % of a core |
| during #5 | 2026-11-14T06:16:14Z | 0.4 % | Antigravity IDE 4.6 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #6 | 2026-11-14T06:18:17Z | 0.6 % | Antigravity IDE 2.3 % of a core, RemoteDesktopCompanion 1.6 % of a core, claude 1.6 % of a core |
| during #7 | 2026-11-14T06:20:20Z | 0.7 % | Antigravity IDE 4.7 % of a core, claude 2.3 % of a core, RemoteDesktopCompanion 1.6 % of a core |
| during #8 | 2026-11-14T06:22:23Z | 0.9 % | Antigravity IDE 3.9 % of a core, claude 2.3 % of a core, OVRServer_x64 0.8 % of a core |
| during #9 | 2026-11-14T06:24:26Z | 1.1 % | Antigravity IDE 4.7 % of a core, claude 3.1 % of a core, OVRServer_x64 1.6 % of a core |
| during #10 | 2026-11-14T06:26:28Z | 0.7 % | Antigravity IDE 3.9 % of a core, Antigravity IDE 2.3 % of a core, AcPowerNotification 1.6 % of a core |
| during #11 | 2026-11-14T06:28:31Z | 1.2 % | Antigravity IDE 3.1 % of a core, MSPCManagerCore 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #12 | 2026-11-14T06:30:34Z | 0.7 % | Antigravity IDE 3.9 % of a core, OVRServer_x64 0.8 % of a core, grep 0.8 % of a core |
| during #13 | 2026-11-14T06:32:37Z | 1.3 % | AMDRSServ 5.4 % of a core, Antigravity IDE 3.1 % of a core, AcPowerNotification 2.3 % of a core |
| during #14 | 2026-11-14T06:34:40Z | 0.4 % | Antigravity IDE 4.7 % of a core, SpotifyLauncher 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core |
| during #15 | 2026-11-14T06:36:43Z | 0.5 % | Antigravity IDE 3.9 % of a core, syncthing 1.5 % of a core, MSPCManagerCore 1.5 % of a core |
| during #16 | 2026-11-14T06:38:45Z | 0.6 % | Antigravity IDE 3.1 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #17 | 2026-11-14T06:40:48Z | 0.4 % | Antigravity IDE 3.9 % of a core, OVRServer_x64 0.8 % of a core, RadeonSoftware 0.8 % of a core |
| during #18 | 2026-11-14T06:42:51Z | 0.3 % | Antigravity IDE 3.1 % of a core, SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core |
| during #19 | 2026-11-14T06:44:54Z | 0.7 % | Antigravity IDE 4.7 % of a core, MicrosoftStartFeedProvider 2.3 % of a core, claude 1.6 % of a core |
| during #20 | 2026-11-14T06:46:57Z | 0.6 % | Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, claude 1.5 % of a core |
| during #21 | 2026-11-14T06:49:00Z | 0.5 % | Antigravity IDE 3.9 % of a core, claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #22 | 2026-11-14T06:51:02Z | 0.9 % | claude 5.4 % of a core, Antigravity IDE 3.1 % of a core, AcPowerNotification 2.3 % of a core |
| during #23 | 2026-11-14T06:53:05Z | 0.7 % | claude 7 % of a core, Antigravity IDE 4.7 % of a core |
| during #24 | 2026-11-14T06:55:08Z | 0.4 % | Antigravity IDE 3.9 % of a core, claude 2.3 % of a core, SpotifyLauncher 0.8 % of a core |
| during #25 | 2026-11-14T06:57:11Z | 0.7 % | Antigravity IDE 3.9 % of a core, claude 1.6 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core |
| during #26 | 2026-11-14T06:59:14Z | 0.5 % | Antigravity IDE 3.9 % of a core, claude 1.6 % of a core, RadeonSoftware 0.8 % of a core |
| during #27 | 2026-11-14T07:01:17Z | 0.2 % | Antigravity IDE 1.6 % of a core, claude 0.8 % of a core, Antigravity IDE 0.8 % of a core |
| during #28 | 2026-11-14T07:03:20Z | 1.3 % | claude 13.9 % of a core, Antigravity IDE 3.1 % of a core, OVRServer_x64 0.8 % of a core |
| during #29 | 2026-11-14T07:05:22Z | 0.8 % | claude 4.7 % of a core, Antigravity IDE 4.7 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #30 | 2026-11-14T07:07:25Z | 0.6 % | Antigravity IDE 3.9 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #31 | 2026-11-14T07:09:28Z | 0.6 % | Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, claude 1.5 % of a core |
| during #32 | 2026-11-14T07:11:31Z | 0.7 % | Antigravity IDE 4.7 % of a core, AcPowerNotification 2.3 % of a core, PhoneExperienceHost 0.8 % of a core |
| during #33 | 2026-11-14T07:13:34Z | 0.4 % | Antigravity IDE 3.9 % of a core, claude 1.5 % of a core, bash 0.8 % of a core |
| during #34 | 2026-11-14T07:15:37Z | 0.9 % | claude 3.1 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #35 | 2026-11-14T07:17:40Z | 0.6 % | Antigravity IDE 5.4 % of a core, RemoteDesktopCompanion 3.1 % of a core, syncthing 0.8 % of a core |
| during #36 | 2026-11-14T07:19:43Z | 0.7 % | Antigravity IDE 3.9 % of a core, syncthing 3.9 % of a core, OVRServer_x64 0.8 % of a core |
| during #37 | 2026-11-14T07:21:45Z | 0.2 % | RuntimeBroker 1.5 % of a core, Antigravity IDE 1.5 % of a core, explorer 0.8 % of a core |
| during #38 | 2026-11-14T07:23:48Z | 0.6 % | Antigravity IDE 4.6 % of a core, explorer 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #39 | 2026-11-14T07:25:51Z | 0.8 % | Antigravity IDE 3.9 % of a core, claude 2.3 % of a core, grep 0.8 % of a core |
| during #40 | 2026-11-14T07:27:54Z | 0.6 % | Antigravity IDE 3.9 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #41 | 2026-11-14T07:29:57Z | 0.5 % | Antigravity IDE 3.9 % of a core, claude 3.1 % of a core, Antigravity IDE 0.8 % of a core |
| during #42 | 2026-11-14T07:32:00Z | 0.7 % | Antigravity IDE 5.4 % of a core, claude 3.9 % of a core, Antigravity IDE 0.8 % of a core |
| during #43 | 2026-11-14T07:34:03Z | 0.7 % | Antigravity IDE 3.9 % of a core, OVRServer_x64 2.3 % of a core, pwsh 0.8 % of a core |
| during #44 | 2026-11-14T07:36:06Z | 0.6 % | Antigravity IDE 3.9 % of a core, RemoteDesktopCompanion 1.5 % of a core, OVRServer_x64 0.8 % of a core |
| during #45 | 2026-11-14T07:38:08Z | 0.4 % | Antigravity IDE 3.1 % of a core, explorer 0.8 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #46 | 2026-11-14T07:40:11Z | 0.8 % | Antigravity IDE 3.9 % of a core, syncthing 3.1 % of a core, Antigravity IDE 1.5 % of a core |
| during #47 | 2026-11-14T07:42:14Z | 0.9 % | Antigravity IDE 3.9 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, Antigravity IDE 1.6 % of a core |
| during #48 | 2026-11-14T07:44:17Z | 0.5 % | Antigravity IDE 3.9 % of a core, claude 1.5 % of a core, SpotifyLauncher 0.8 % of a core |
| during #49 | 2026-11-14T07:46:20Z | 0.8 % | claude 2.3 % of a core, Antigravity IDE 1.5 % of a core, grep 1.5 % of a core |
| during #50 | 2026-11-14T07:48:23Z | 0.7 % | Antigravity IDE 3.1 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, Antigravity IDE 1.5 % of a core |
| during #51 | 2026-11-14T07:50:26Z | 0.7 % | Antigravity IDE 4.6 % of a core, claude 3.1 % of a core, AcPowerNotification 1.5 % of a core |
| during #52 | 2026-11-14T07:52:29Z | 0.9 % | Antigravity IDE 7 % of a core, Antigravity IDE 2.3 % of a core, ctfmon 1.6 % of a core |
| during #53 | 2026-11-14T07:54:32Z | 0.7 % | Antigravity IDE 3.9 % of a core, Antigravity IDE 2.3 % of a core, claude 0.8 % of a core |
| during #54 | 2026-11-14T07:56:34Z | 3.3 % | Antigravity IDE 35.7 % of a core, Antigravity IDE 10.9 % of a core, OVRServer_x64 2.3 % of a core |
| end | 2026-11-14T07:57:33Z | 2.5 % | Antigravity IDE 18.7 % of a core, Antigravity IDE 11.7 % of a core, Antigravity IDE 3.9 % of a core |

NVIDIA after the run: P0 73 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 73 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
