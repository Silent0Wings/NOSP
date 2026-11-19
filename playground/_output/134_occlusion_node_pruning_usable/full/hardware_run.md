# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\134_occlusion_node_pruning_usable\run_all.bat`
- started 2026-11-16T02:47:57+00:00, ended 2026-11-16T03:57:41+00:00, 4184 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-16T02:47:57+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 0.7 % (limit 8 %, provisional); top: claude 7 % of a core, claude 3.9 % of a core, OVRServer_x64 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 104.2 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 4.1 % / during #2 5.4 % / during #3 1.2 % / during #4 3.6 % / during #5 2.4 % / during #6 1.6 % / during #7 1.6 % / during #8 1.4 % / during #9 2.4 % / during #10 2.5 % / during #11 0.6 % / during #12 0.8 % / during #13 0.7 % / during #14 0.5 % / during #15 0.3 % / during #16 0.4 % / during #17 0.2 % / during #18 0.6 % / during #19 0.3 % / during #20 0.7 % / during #21 0.5 % / during #22 0.7 % / during #23 0.4 % / during #24 0.3 % / during #25 0.4 % / during #26 1 % / during #27 0.1 % / during #28 0.8 % / during #29 0.8 % / during #30 0.8 % / during #31 1 % / during #32 0.6 % / during #33 1 % / end 1.1 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-16T02:50:00Z | 4.1 % | claude 35 % of a core, claude 20.2 % of a core, claude 3.1 % of a core |
| during #2 | 2026-11-16T02:52:04Z | 5.4 % | claude 51.8 % of a core, claude 21.6 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #3 | 2026-11-16T02:54:08Z | 1.2 % | claude 4.6 % of a core, syncthing 4.6 % of a core, OVRServer_x64 2.3 % of a core |
| during #4 | 2026-11-16T02:56:11Z | 3.6 % | claude 20.6 % of a core, OVRServer_x64 6.1 % of a core, claude 3.8 % of a core |
| during #5 | 2026-11-16T02:58:15Z | 2.4 % | claude 6.1 % of a core, claude 4.6 % of a core, claude 3.8 % of a core |
| during #6 | 2026-11-16T03:00:19Z | 1.6 % | claude 6.2 % of a core, RemoteDesktopCompanion 3.1 % of a core, grep 3.1 % of a core |
| during #7 | 2026-11-16T03:02:23Z | 1.6 % | claude 5.4 % of a core, claude 3.9 % of a core, grep 3.1 % of a core |
| during #8 | 2026-11-16T03:04:26Z | 1.4 % | claude 4.6 % of a core, bash 4.6 % of a core, claude 3.8 % of a core |
| during #9 | 2026-11-16T03:06:30Z | 2.4 % | claude 7.7 % of a core, claude 6.9 % of a core, claude 3.9 % of a core |
| during #10 | 2026-11-16T03:08:34Z | 2.5 % | claude 11.6 % of a core, claude 7.7 % of a core, claude 3.9 % of a core |
| during #11 | 2026-11-16T03:10:37Z | 0.6 % | claude 6.2 % of a core, RuntimeBroker 0.8 % of a core, syncthing 0.8 % of a core |
| during #12 | 2026-11-16T03:12:40Z | 0.8 % | claude 5.4 % of a core, claude 2.3 % of a core, syncthing 1.5 % of a core |
| during #13 | 2026-11-16T03:14:43Z | 0.7 % | claude 4.7 % of a core, claude 3.1 % of a core, OVRServer_x64 0.8 % of a core |
| during #14 | 2026-11-16T03:16:45Z | 0.5 % | claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, grep 0.8 % of a core |
| during #15 | 2026-11-16T03:18:48Z | 0.3 % | claude 2.3 % of a core, claude 0.8 % of a core, RadeonSoftware 0.8 % of a core |
| during #16 | 2026-11-16T03:20:51Z | 0.4 % | claude 3.9 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core |
| during #17 | 2026-11-16T03:22:54Z | 0.2 % | claude 2.3 % of a core, claude 0.8 % of a core |
| during #18 | 2026-11-16T03:24:57Z | 0.6 % | claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, AcPowerNotification 1.6 % of a core |
| during #19 | 2026-11-16T03:26:59Z | 0.3 % | claude 3.9 % of a core, claude 0.8 % of a core, claude 0.8 % of a core |
| during #20 | 2026-11-16T03:29:02Z | 0.7 % | claude 4.7 % of a core, claude 1.6 % of a core, grep 0.8 % of a core |
| during #21 | 2026-11-16T03:31:05Z | 0.5 % | claude 4.7 % of a core, bash 1.6 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #22 | 2026-11-16T03:33:08Z | 0.7 % | syncthing 5.4 % of a core, claude 3.1 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #23 | 2026-11-16T03:35:11Z | 0.4 % | claude 3.1 % of a core, claude 2.3 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #24 | 2026-11-16T03:37:14Z | 0.3 % | claude 2.3 % of a core, claude 1.6 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #25 | 2026-11-16T03:39:17Z | 0.4 % | claude 3.1 % of a core, RadeonSoftware 1.6 % of a core, claude 0.8 % of a core |
| during #26 | 2026-11-16T03:41:20Z | 1 % | claude 4.6 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #27 | 2026-11-16T03:43:22Z | 0.1 % | claude 2.3 % of a core |
| during #28 | 2026-11-16T03:45:25Z | 0.8 % | claude 3.1 % of a core, claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #29 | 2026-11-16T03:47:28Z | 0.8 % | claude 3.9 % of a core, claude 3.9 % of a core, claude 2.3 % of a core |
| during #30 | 2026-11-16T03:49:31Z | 0.8 % | claude 4.7 % of a core, claude 3.1 % of a core, claude 2.3 % of a core |
| during #31 | 2026-11-16T03:51:34Z | 1 % | claude 3.1 % of a core, grep 1.5 % of a core, grep 1.5 % of a core |
| during #32 | 2026-11-16T03:53:37Z | 0.6 % | claude 3.9 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core, claude 1.6 % of a core |
| during #33 | 2026-11-16T03:55:39Z | 1 % | ArmouryCrate.DenoiseAI 3.1 % of a core, claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| end | 2026-11-16T03:57:41Z | 1.1 % | claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, AcPowerNotification 1.6 % of a core |

NVIDIA after the run: P0 66 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 66 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
