# Measured run: PREFLIGHT FAIL (P4 load), ran anyway

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\100_occlusion_node_pruning\run_all.bat`
- started 2026-11-13T15:27:30+00:00, ended 2026-11-13T16:38:56+00:00, 4287 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-13T15:27:30+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | FAIL | foreign CPU load 8.5 % (limit 8 %, provisional); top: claude 108.5 % of a core, Antigravity IDE 10.1 % of a core, Antigravity IDE 8.5 % of a core |
| P6 thermal | PASS | NVIDIA P0 57 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 126.7 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 4.5 % / during #2 0.9 % / during #3 1.7 % / during #4 2.1 % / during #5 1.9 % / during #6 1.9 % / during #7 6.2 % / during #8 2 % / during #9 1.2 % / during #10 1.6 % / during #11 2.5 % / during #12 0.5 % / during #13 0.7 % / during #14 0.4 % / during #15 0.6 % / during #16 0.2 % / during #17 0.2 % / during #18 0.5 % / during #19 0.4 % / during #20 0.4 % / during #21 0.3 % / during #22 0.4 % / during #23 0.6 % / during #24 0.5 % / during #25 0.7 % / during #26 0.5 % / during #27 0.6 % / during #28 0.8 % / during #29 1.1 % / during #30 1 % / during #31 0.2 % / during #32 0.2 % / during #33 6.5 % / during #34 0.4 % / end 0.8 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-13T15:29:33Z | 4.5 % | Antigravity IDE 33.8 % of a core, Antigravity IDE 14.6 % of a core, Antigravity IDE 5.4 % of a core |
| during #2 | 2026-11-13T15:31:36Z | 0.9 % | Antigravity IDE 6.2 % of a core, OVRServer_x64 3.1 % of a core, Antigravity IDE 1.5 % of a core |
| during #3 | 2026-11-13T15:33:41Z | 1.7 % | ArmouryCrate.UserSessionHelper 3.8 % of a core, Antigravity IDE 2.3 % of a core, Antigravity IDE 2.3 % of a core |
| during #4 | 2026-11-13T15:35:44Z | 2.1 % | syncthing 5.4 % of a core, claude 4.7 % of a core, RemoteDesktopCompanion 3.9 % of a core |
| during #5 | 2026-11-13T15:37:48Z | 1.9 % | Antigravity IDE 4.6 % of a core, bash 3.1 % of a core, claude 3.1 % of a core |
| during #6 | 2026-11-13T15:39:52Z | 1.9 % | claude 7.7 % of a core, ArmouryCrate.UserSessionHelper 4.6 % of a core, Antigravity IDE 3.9 % of a core |
| during #7 | 2026-11-13T15:41:55Z | 6.2 % | Antigravity IDE 31.7 % of a core, Antigravity IDE 24 % of a core, AMDRSServ 17 % of a core |
| during #8 | 2026-11-13T15:43:59Z | 2 % | claude 12.2 % of a core, Antigravity IDE 6.9 % of a core, AcPowerNotification 2.3 % of a core |
| during #9 | 2026-11-13T15:46:02Z | 1.2 % | Antigravity IDE 5.4 % of a core, claude 4.6 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core |
| during #10 | 2026-11-13T15:48:06Z | 1.6 % | Antigravity IDE 5.4 % of a core, OVRServer_x64 3.1 % of a core, claude 3.1 % of a core |
| during #11 | 2026-11-13T15:50:09Z | 2.5 % | Antigravity IDE 13.2 % of a core, Antigravity IDE 12.4 % of a core, claude 8.6 % of a core |
| during #12 | 2026-11-13T15:52:11Z | 0.5 % | Antigravity IDE 3.9 % of a core, OVRServer_x64 0.8 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #13 | 2026-11-13T15:54:14Z | 0.7 % | Antigravity IDE 3.9 % of a core, claude 3.1 % of a core, RemoteDesktopCompanion 1.5 % of a core |
| during #14 | 2026-11-13T15:56:17Z | 0.4 % | Antigravity IDE 3.1 % of a core, claude 1.5 % of a core, Antigravity IDE 0.8 % of a core |
| during #15 | 2026-11-13T15:58:20Z | 0.6 % | Antigravity IDE 3.9 % of a core, AUEPMaster 1.5 % of a core, Antigravity IDE 1.5 % of a core |
| during #16 | 2026-11-13T16:00:23Z | 0.2 % | Antigravity IDE 1.5 % of a core, Antigravity IDE 0.8 % of a core, AcPowerNotification 0.8 % of a core |
| during #17 | 2026-11-13T16:02:26Z | 0.2 % | Antigravity IDE 2.3 % of a core, explorer 0.8 % of a core, Antigravity IDE 0.8 % of a core |
| during #18 | 2026-11-13T16:04:29Z | 0.5 % | Antigravity IDE 3.1 % of a core, claude 1.6 % of a core, grep 0.8 % of a core |
| during #19 | 2026-11-13T16:06:31Z | 0.4 % | Antigravity IDE 2.3 % of a core, claude 0.8 % of a core, grep 0.8 % of a core |
| during #20 | 2026-11-13T16:08:34Z | 0.4 % | Antigravity IDE 2.3 % of a core, claude 1.6 % of a core, OVRServer_x64 0.8 % of a core |
| during #21 | 2026-11-13T16:10:37Z | 0.3 % | Antigravity IDE 3.9 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core, Antigravity IDE 0.8 % of a core |
| during #22 | 2026-11-13T16:12:40Z | 0.4 % | Antigravity IDE 3.9 % of a core, claude 1.6 % of a core, explorer 0.8 % of a core |
| during #23 | 2026-11-13T16:14:43Z | 0.6 % | Antigravity IDE 2.3 % of a core, explorer 1.6 % of a core, syncthing 1.6 % of a core |
| during #24 | 2026-11-13T16:16:46Z | 0.5 % | claude 3.1 % of a core, Antigravity IDE 2.3 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #25 | 2026-11-13T16:18:49Z | 0.7 % | claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, Antigravity IDE 1.5 % of a core |
| during #26 | 2026-11-13T16:20:51Z | 0.5 % | Antigravity IDE 3.1 % of a core, RemoteDesktopCompanion 1.5 % of a core, AcPowerNotification 1.5 % of a core |
| during #27 | 2026-11-13T16:22:54Z | 0.6 % | Antigravity IDE 4.7 % of a core, grep 0.8 % of a core, OVRServer_x64 0.8 % of a core |
| during #28 | 2026-11-13T16:24:57Z | 0.8 % | Antigravity IDE 4.6 % of a core, grep 0.8 % of a core, grep 0.8 % of a core |
| during #29 | 2026-11-13T16:27:00Z | 1.1 % | Antigravity IDE 8.5 % of a core, Antigravity IDE 2.3 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #30 | 2026-11-13T16:29:03Z | 1 % | Antigravity IDE 4.6 % of a core, nvcontainer 3.9 % of a core, ArmouryCrate.DenoiseAI 1.5 % of a core |
| during #31 | 2026-11-13T16:31:06Z | 0.2 % | Antigravity IDE 2.3 % of a core, Antigravity IDE 0.8 % of a core, Antigravity IDE 0.8 % of a core |
| during #32 | 2026-11-13T16:33:09Z | 0.2 % | Antigravity IDE 3.1 % of a core, Antigravity IDE 0.8 % of a core |
| during #33 | 2026-11-13T16:35:12Z | 6.5 % | RuntimeBroker 92.6 % of a core, Antigravity IDE 4.7 % of a core, claude 3.1 % of a core |
| during #34 | 2026-11-13T16:37:15Z | 0.4 % | Antigravity IDE 3.1 % of a core, Antigravity IDE 1.6 % of a core, claude 0.8 % of a core |
| end | 2026-11-13T16:38:56Z | 0.8 % | Antigravity IDE 6.2 % of a core, RemoteDesktopCompanion 1.5 % of a core, explorer 0.8 % of a core |

NVIDIA after the run: P0 74 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 74 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
