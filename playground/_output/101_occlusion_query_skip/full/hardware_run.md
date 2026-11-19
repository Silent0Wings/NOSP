# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\101_occlusion_query_skip\run_all.bat`
- started 2026-11-13T16:57:36+00:00, ended 2026-11-13T18:00:53+00:00, 3796 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-13T16:57:36+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 2.4 % (limit 8 %, provisional); top: Antigravity IDE 11.6 % of a core, Antigravity IDE 10.1 % of a core, claude 3.1 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 125.1 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.4 % / during #2 0.4 % / during #3 0.6 % / during #4 0.4 % / during #5 0.7 % / during #6 0.6 % / during #7 0.3 % / during #8 0.7 % / during #9 0.7 % / during #10 0.5 % / during #11 1.1 % / during #12 0.6 % / during #13 0.7 % / during #14 1 % / during #15 1.7 % / during #16 0.6 % / during #17 0.7 % / during #18 0.7 % / during #19 1 % / during #20 0.5 % / during #21 0.3 % / during #22 0.2 % / during #23 0.4 % / during #24 0.5 % / during #25 0.6 % / during #26 0.7 % / during #27 0.8 % / during #28 2.9 % / during #29 0.4 % / during #30 0.5 % / end 1.2 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-13T16:59:39Z | 0.4 % | Antigravity IDE 1.6 % of a core, AcPowerNotification 1.6 % of a core, tail 0.8 % of a core |
| during #2 | 2026-11-13T17:01:42Z | 0.4 % | Antigravity IDE 2.3 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, vctip 0.8 % of a core |
| during #3 | 2026-11-13T17:03:45Z | 0.6 % | Antigravity IDE 3.9 % of a core, claude 1.5 % of a core, SpotifyLauncher 0.8 % of a core |
| during #4 | 2026-11-13T17:05:47Z | 0.4 % | Antigravity IDE 3.1 % of a core, claude 0.8 % of a core, TextInputHost 0.8 % of a core |
| during #5 | 2026-11-13T17:07:50Z | 0.7 % | Antigravity IDE 4.7 % of a core, AcPowerNotification 3.1 % of a core, claude 2.3 % of a core |
| during #6 | 2026-11-13T17:09:53Z | 0.6 % | Antigravity IDE 2.3 % of a core, grep 1.5 % of a core, grep 0.8 % of a core |
| during #7 | 2026-11-13T17:11:56Z | 0.3 % | Antigravity IDE 2.3 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #8 | 2026-11-13T17:13:58Z | 0.7 % | Antigravity IDE 4.7 % of a core, grep 1.6 % of a core, grep 0.8 % of a core |
| during #9 | 2026-11-13T17:16:01Z | 0.7 % | Antigravity IDE 3.9 % of a core, explorer 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #10 | 2026-11-13T17:18:04Z | 0.5 % | Antigravity IDE 3.1 % of a core, Antigravity IDE 1.6 % of a core, claude 0.8 % of a core |
| during #11 | 2026-11-13T17:20:07Z | 1.1 % | Antigravity IDE 3.9 % of a core, nvcontainer 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #12 | 2026-11-13T17:22:09Z | 0.6 % | Antigravity IDE 3.1 % of a core, claude 1.6 % of a core, grep 0.8 % of a core |
| during #13 | 2026-11-13T17:24:12Z | 0.7 % | Antigravity IDE 3.9 % of a core, agy 3.1 % of a core, claude 1.6 % of a core |
| during #14 | 2026-11-13T17:26:15Z | 1 % | Antigravity IDE 3.1 % of a core, Antigravity IDE 2.3 % of a core, Antigravity IDE 2.3 % of a core |
| during #15 | 2026-11-13T17:28:18Z | 1.7 % | BackgroundDownload 22.4 % of a core, Antigravity IDE 2.3 % of a core, RemoteDesktopCompanion 1.5 % of a core |
| during #16 | 2026-11-13T17:30:21Z | 0.6 % | Antigravity IDE 3.1 % of a core, AcPowerNotification 2.3 % of a core, asus_framework 0.8 % of a core |
| during #17 | 2026-11-13T17:32:23Z | 0.7 % | Antigravity IDE 2.3 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #18 | 2026-11-13T17:34:26Z | 0.7 % | Antigravity IDE 3.9 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #19 | 2026-11-13T17:36:29Z | 1 % | Antigravity IDE 3.1 % of a core, claude 1.5 % of a core, Antigravity IDE 1.5 % of a core |
| during #20 | 2026-11-13T17:38:32Z | 0.5 % | Antigravity IDE 2.3 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core, SpotifyLauncher 0.8 % of a core |
| during #21 | 2026-11-13T17:40:34Z | 0.3 % | Antigravity IDE 3.9 % of a core, OVRServer_x64 0.8 % of a core, Antigravity IDE 0.8 % of a core |
| during #22 | 2026-11-13T17:42:37Z | 0.2 % | RadeonSoftware 0.8 % of a core, RemoteDesktopCompanion 0.8 % of a core, Antigravity IDE 0.8 % of a core |
| during #23 | 2026-11-13T17:44:40Z | 0.4 % | Antigravity IDE 4.6 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, Antigravity IDE 0.8 % of a core |
| during #24 | 2026-11-13T17:46:43Z | 0.5 % | claude 3.1 % of a core, Antigravity IDE 2.3 % of a core, syncthing 1.6 % of a core |
| during #25 | 2026-11-13T17:48:45Z | 0.6 % | bash 2.3 % of a core, Antigravity IDE 1.5 % of a core, grep 0.8 % of a core |
| during #26 | 2026-11-13T17:50:48Z | 0.7 % | Antigravity IDE 4.6 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, bash 1.5 % of a core |
| during #27 | 2026-11-13T17:52:51Z | 0.8 % | Antigravity IDE 3.1 % of a core, claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #28 | 2026-11-13T17:54:54Z | 2.9 % | Antigravity IDE 19.4 % of a core, claude 14.7 % of a core, Antigravity IDE 8.5 % of a core |
| during #29 | 2026-11-13T17:56:57Z | 0.4 % | Antigravity IDE 3.9 % of a core, Antigravity IDE 1.5 % of a core, claude 0.8 % of a core |
| during #30 | 2026-11-13T17:58:59Z | 0.5 % | Antigravity IDE 4.7 % of a core, RemoteDesktopCompanion 0.8 % of a core, SpotifyLauncher 0.8 % of a core |
| end | 2026-11-13T18:00:53Z | 1.2 % | Antigravity IDE 7 % of a core, Antigravity IDE 7 % of a core, RemoteDesktopCompanion 1.6 % of a core |

NVIDIA after the run: P0 58 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 58 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
