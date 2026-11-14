# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\104_occlusion_draw_order\run_all.bat --from draw`
- started 2026-11-14T11:22:20+00:00, ended 2026-11-14T12:26:33+00:00, 3853 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-14T11:22:20+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1 % (limit 8 %, provisional); top: claude 5.4 % of a core, claude 4.6 % of a core, bash 3.1 % of a core |
| P6 thermal | PASS | NVIDIA P0 52 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 119.3 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 0.6 % / during #2 0.1 % / during #3 1.8 % / during #4 1.4 % / during #5 0.2 % / during #6 0.4 % / during #7 0.3 % / during #8 0.5 % / during #9 0.2 % / during #10 0.1 % / during #11 0.3 % / during #12 8.7 % / during #13 0.3 % / during #14 0.4 % / during #15 0.1 % / during #16 0 % / during #17 7.1 % / during #18 0.2 % / during #19 0.4 % / during #20 0.1 % / during #21 0.5 % / during #22 0.5 % / during #23 0.1 % / during #24 0.6 % / during #25 0.1 % / during #26 0.2 % / during #27 0.7 % / during #28 0.5 % / during #29 0.2 % / during #30 0.2 % / during #31 0.9 % / end 9.1 % (limit 8 %); worst at end: git 105.9 % of a core, claude 32.7 % of a core, bash 3.1 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-14T11:24:23Z | 0.6 % | ArmouryCrate.DenoiseAI 2.3 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #2 | 2026-11-14T11:26:26Z | 0.1 % | claude 1.6 % of a core |
| during #3 | 2026-11-14T11:28:28Z | 1.8 % | BackgroundDownload 23.2 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #4 | 2026-11-14T11:30:31Z | 1.4 % | BackgroundDownload 18.6 % of a core, msedgewebview2 0.8 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #5 | 2026-11-14T11:32:34Z | 0.2 % | claude 1.6 % of a core, SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core |
| during #6 | 2026-11-14T11:34:37Z | 0.4 % | claude 1.6 % of a core, claude 1.6 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #7 | 2026-11-14T11:36:39Z | 0.3 % | bash 0.8 % of a core, claude 0.8 % of a core, OVRServer_x64 0.8 % of a core |
| during #8 | 2026-11-14T11:38:42Z | 0.5 % | syncthing 3.1 % of a core, claude 1.5 % of a core, AcPowerNotification 0.8 % of a core |
| during #9 | 2026-11-14T11:40:45Z | 0.2 % | claude 1.6 % of a core, RemoteDesktopCompanion 0.8 % of a core, OVRServer_x64 0.8 % of a core |
| during #10 | 2026-11-14T11:42:48Z | 0.1 % | claude 0.8 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #11 | 2026-11-14T11:44:51Z | 0.3 % | grep 0.8 % of a core, OVRServer_x64 0.8 % of a core, tail 0.8 % of a core |
| during #12 | 2026-11-14T11:46:53Z | 8.7 % | git 111.2 % of a core, claude 15.6 % of a core, claude 12.4 % of a core |
| during #13 | 2026-11-14T11:48:56Z | 0.3 % | syncthing 2.3 % of a core, claude 1.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #14 | 2026-11-14T11:50:59Z | 0.4 % | claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, OneDrive.Sync.Service 0.8 % of a core |
| during #15 | 2026-11-14T11:53:02Z | 0.1 % | OVRServer_x64 0.8 % of a core, explorer 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #16 | 2026-11-14T11:55:05Z | 0 % | claude 0.8 % of a core |
| during #17 | 2026-11-14T11:57:08Z | 7.1 % | git 108.7 % of a core, SpotifyLauncher 0.8 % of a core, nvcontainer 0.8 % of a core |
| during #18 | 2026-11-14T11:59:10Z | 0.2 % | grep 0.8 % of a core, tail 0.8 % of a core, claude 0.8 % of a core |
| during #19 | 2026-11-14T12:01:13Z | 0.4 % | claude 3.1 % of a core, RemoteDesktopCompanion 0.8 % of a core, RuntimeBroker 0.8 % of a core |
| during #20 | 2026-11-14T12:03:16Z | 0.1 % | ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #21 | 2026-11-14T12:05:19Z | 0.5 % | PowerToys.MouseWithoutBorders 1.5 % of a core, claude 1.5 % of a core, OVRServer_x64 0.8 % of a core |
| during #22 | 2026-11-14T12:07:22Z | 0.5 % | claude 2.3 % of a core, claude 1.5 % of a core, OVRServer_x64 0.8 % of a core |
| during #23 | 2026-11-14T12:09:25Z | 0.1 % | RadeonSoftware 0.8 % of a core, explorer 0.8 % of a core |
| during #24 | 2026-11-14T12:11:28Z | 0.6 % | ArmouryCrate.DenoiseAI 1.6 % of a core, claude 1.6 % of a core, grep 0.8 % of a core |
| during #25 | 2026-11-14T12:13:30Z | 0.1 % | grep 0.8 % of a core, grep 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #26 | 2026-11-14T12:15:33Z | 0.2 % | claude 1.5 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #27 | 2026-11-14T12:17:36Z | 0.7 % | ArmouryCrate.DenoiseAI 1.6 % of a core, claude 1.6 % of a core, claude 0.8 % of a core |
| during #28 | 2026-11-14T12:19:39Z | 0.5 % | claude 2.3 % of a core, grep 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #29 | 2026-11-14T12:21:42Z | 0.2 % | syncthing 1.6 % of a core, claude 1.6 % of a core, claude 0.8 % of a core |
| during #30 | 2026-11-14T12:23:45Z | 0.2 % | claude 3.1 % of a core |
| during #31 | 2026-11-14T12:25:48Z | 0.9 % | claude 3.1 % of a core, explorer 2.3 % of a core, SpotifyLauncher 1.6 % of a core |
| end | 2026-11-14T12:26:33Z | 9.1 % | git 105.9 % of a core, claude 32.7 % of a core, bash 3.1 % of a core |

NVIDIA after the run: P0 67 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 67 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
