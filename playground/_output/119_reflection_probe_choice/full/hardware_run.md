# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\119_reflection_probe_choice\run_all.bat`
- started 2026-11-15T23:05:55+00:00, ended 2026-11-16T00:41:36+00:00, 5741 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-15T23:05:55+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 2.2 % (limit 8 %, provisional); top: claude 15.6 % of a core, claude 14 % of a core, claude 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 113.6 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.7 % / during #2 0.8 % / during #3 0.3 % / during #4 0.4 % / during #5 0.5 % / during #6 0.7 % / during #7 0.4 % / during #8 0.5 % / during #9 0.7 % / during #10 0.3 % / during #11 2.8 % / during #12 0.5 % / during #13 0.4 % / during #14 0.8 % / during #15 1.3 % / during #16 0.5 % / during #17 0.6 % / during #18 0.6 % / during #19 1.1 % / during #20 0.4 % / during #21 0.6 % / during #22 0.5 % / during #23 1 % / during #24 0.5 % / during #25 0.3 % / during #26 0.6 % / during #27 0.4 % / during #28 0.8 % / during #29 0.9 % / during #30 0.4 % / during #31 0.3 % / during #32 0.5 % / during #33 0.9 % / during #34 0.6 % / during #35 0.4 % / during #36 1 % / during #37 0.5 % / during #38 0.3 % / during #39 0.4 % / during #40 0.8 % / during #41 0.5 % / during #42 0.7 % / during #43 0.6 % / during #44 0.9 % / during #45 0.7 % / during #46 0.5 % / end 0.4 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-15T23:07:58Z | 0.7 % | claude 3.9 % of a core, claude 2.3 % of a core, grep 0.8 % of a core |
| during #2 | 2026-11-15T23:10:01Z | 0.8 % | claude 3.9 % of a core, claude 1.6 % of a core, claude 1.6 % of a core |
| during #3 | 2026-11-15T23:12:04Z | 0.3 % | claude 3.1 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core, OVRServer_x64 0.8 % of a core |
| during #4 | 2026-11-15T23:14:06Z | 0.4 % | claude 6.2 % of a core, claude 0.8 % of a core |
| during #5 | 2026-11-15T23:16:09Z | 0.5 % | claude 5.4 % of a core, syncthing 1.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #6 | 2026-11-15T23:18:12Z | 0.7 % | claude 4.7 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, grep 0.8 % of a core |
| during #7 | 2026-11-15T23:20:15Z | 0.4 % | claude 3.9 % of a core, tail 0.8 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core |
| during #8 | 2026-11-15T23:22:18Z | 0.5 % | claude 1.5 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core, claude 1.5 % of a core |
| during #9 | 2026-11-15T23:24:21Z | 0.7 % | bash 3.1 % of a core, claude 2.3 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core |
| during #10 | 2026-11-15T23:26:24Z | 0.3 % | claude 3.1 % of a core, RemoteDesktopCompanion 0.8 % of a core, claude 0.8 % of a core |
| during #11 | 2026-11-15T23:28:27Z | 2.8 % | BackgroundDownload 30.3 % of a core, claude 3.1 % of a core, claude 2.3 % of a core |
| during #12 | 2026-11-15T23:30:30Z | 0.5 % | claude 2.3 % of a core, claude 1.6 % of a core, grep 0.8 % of a core |
| during #13 | 2026-11-15T23:32:32Z | 0.4 % | claude 3.1 % of a core, claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #14 | 2026-11-15T23:34:35Z | 0.8 % | claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core, claude 2.3 % of a core |
| during #15 | 2026-11-15T23:36:38Z | 1.3 % | claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, syncthing 1.6 % of a core |
| during #16 | 2026-11-15T23:38:41Z | 0.5 % | claude 2.3 % of a core, claude 1.5 % of a core, grep 0.8 % of a core |
| during #17 | 2026-11-15T23:40:44Z | 0.6 % | claude 5.4 % of a core, claude 0.8 % of a core, PowerToys.MouseWithoutBorders 0.8 % of a core |
| during #18 | 2026-11-15T23:42:47Z | 0.6 % | claude 2.3 % of a core, claude 2.3 % of a core, grep 0.8 % of a core |
| during #19 | 2026-11-15T23:44:50Z | 1.1 % | claude 3.9 % of a core, claude 1.5 % of a core, claude 1.5 % of a core |
| during #20 | 2026-11-15T23:46:53Z | 0.4 % | claude 3.1 % of a core, claude 1.6 % of a core, RadeonSoftware 0.8 % of a core |
| during #21 | 2026-11-15T23:48:55Z | 0.6 % | claude 3.9 % of a core, claude 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #22 | 2026-11-15T23:50:58Z | 0.5 % | claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, pwsh 0.8 % of a core |
| during #23 | 2026-11-15T23:53:01Z | 1 % | claude 3.9 % of a core, claude 2.3 % of a core, explorer 1.5 % of a core |
| during #24 | 2026-11-15T23:55:04Z | 0.5 % | claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, grep 0.8 % of a core |
| during #25 | 2026-11-15T23:57:07Z | 0.3 % | claude 3.9 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core |
| during #26 | 2026-11-15T23:59:10Z | 0.6 % | syncthing 4.6 % of a core, claude 2.3 % of a core, tail 0.8 % of a core |
| during #27 | 2026-11-16T00:01:13Z | 0.4 % | claude 2.3 % of a core, claude 2.3 % of a core, sihost 1.5 % of a core |
| during #28 | 2026-11-16T00:03:16Z | 0.8 % | claude 3.1 % of a core, claude 2.3 % of a core, syncthing 1.5 % of a core |
| during #29 | 2026-11-16T00:05:19Z | 0.9 % | claude 3.1 % of a core, grep 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #30 | 2026-11-16T00:07:21Z | 0.4 % | claude 4.6 % of a core, claude 1.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #31 | 2026-11-16T00:09:24Z | 0.3 % | claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #32 | 2026-11-16T00:11:27Z | 0.5 % | claude 3.9 % of a core, grep 0.8 % of a core, OVRServer_x64 0.8 % of a core |
| during #33 | 2026-11-16T00:13:30Z | 0.9 % | claude 4.6 % of a core, RemoteDesktopCompanion 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #34 | 2026-11-16T00:15:33Z | 0.6 % | claude 2.3 % of a core, ArmouryCrate.DenoiseAI 2.3 % of a core, OVRServer_x64 1.5 % of a core |
| during #35 | 2026-11-16T00:17:36Z | 0.4 % | claude 3.9 % of a core, OVRServer_x64 1.6 % of a core, msedgewebview2 0.8 % of a core |
| during #36 | 2026-11-16T00:19:39Z | 1 % | claude 5.4 % of a core, syncthing 3.1 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core |
| during #37 | 2026-11-16T00:21:42Z | 0.5 % | claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core, SpotifyLauncher 0.8 % of a core |
| during #38 | 2026-11-16T00:23:44Z | 0.3 % | claude 3.9 % of a core, RemoteDesktopCompanion 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #39 | 2026-11-16T00:25:47Z | 0.4 % | claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, tail 0.8 % of a core |
| during #40 | 2026-11-16T00:27:50Z | 0.8 % | claude 3.9 % of a core, claude 1.6 % of a core, grep 0.8 % of a core |
| during #41 | 2026-11-16T00:29:53Z | 0.5 % | claude 4.7 % of a core, claude 2.3 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #42 | 2026-11-16T00:31:56Z | 0.7 % | claude 7 % of a core, claude 1.5 % of a core, OVRServer_x64 0.8 % of a core |
| during #43 | 2026-11-16T00:33:59Z | 0.6 % | claude 2.3 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #44 | 2026-11-16T00:36:02Z | 0.9 % | claude 4.6 % of a core, claude 2.3 % of a core, explorer 1.5 % of a core |
| during #45 | 2026-11-16T00:38:04Z | 0.7 % | claude 3.9 % of a core, claude 2.3 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core |
| during #46 | 2026-11-16T00:40:07Z | 0.5 % | claude 3.1 % of a core, claude 2.3 % of a core, RuntimeBroker 0.8 % of a core |
| end | 2026-11-16T00:41:36Z | 0.4 % | nvcontainer 4.6 % of a core, claude 0.8 % of a core, claude 0.8 % of a core |

NVIDIA after the run: P0 61 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 61 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
