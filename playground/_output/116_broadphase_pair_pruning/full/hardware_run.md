# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\116_broadphase_pair_pruning\run_all.bat`
- started 2026-11-15T17:08:07+00:00, ended 2026-11-15T18:09:39+00:00, 3692 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-15T17:08:07+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 0.9 % (limit 8 %, provisional); top: claude 10.9 % of a core, claude 3.1 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 110.2 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 1.2 % / during #2 1.4 % / during #3 0.7 % / during #4 1.6 % / during #5 1.4 % / during #6 1.3 % / during #7 1.5 % / during #8 1.8 % / during #9 1.5 % / during #10 3 % / during #11 5.5 % / during #12 1.1 % / during #13 1 % / during #14 0.8 % / during #15 0.9 % / during #16 0.7 % / during #17 0.9 % / during #18 1.1 % / during #19 1.2 % / during #20 1.2 % / during #21 1.2 % / during #22 1.3 % / during #23 1.5 % / during #24 0.9 % / during #25 1 % / during #26 0.8 % / during #27 1.2 % / during #28 1 % / during #29 1 % / during #30 9.3 % / end 7.9 % (limit 8 %); worst at during #30: git 108.3 % of a core, claude 27.8 % of a core, claude 5.4 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-15T17:10:10Z | 1.2 % | claude 10.1 % of a core, claude 7 % of a core, syncthing 1.6 % of a core |
| during #2 | 2026-11-15T17:12:12Z | 1.4 % | claude 10.1 % of a core, claude 3.1 % of a core, explorer 1.6 % of a core |
| during #3 | 2026-11-15T17:14:15Z | 0.7 % | claude 7 % of a core, claude 3.1 % of a core, SpotifyLauncher 0.8 % of a core |
| during #4 | 2026-11-15T17:16:18Z | 1.6 % | claude 11.7 % of a core, claude 4.7 % of a core, grep 1.6 % of a core |
| during #5 | 2026-11-15T17:18:21Z | 1.4 % | claude 14.7 % of a core, claude 5.4 % of a core, OVRServer_x64 0.8 % of a core |
| during #6 | 2026-11-15T17:20:24Z | 1.3 % | claude 14 % of a core, claude 4.7 % of a core, nvcontainer 0.8 % of a core |
| during #7 | 2026-11-15T17:22:26Z | 1.5 % | claude 11.6 % of a core, claude 5.4 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #8 | 2026-11-15T17:24:29Z | 1.8 % | claude 15.6 % of a core, claude 6.2 % of a core, claude 2.3 % of a core |
| during #9 | 2026-11-15T17:26:32Z | 1.5 % | claude 12.4 % of a core, claude 3.9 % of a core, OVRServer_x64 1.5 % of a core |
| during #10 | 2026-11-15T17:28:35Z | 3 % | BackgroundDownload 29.4 % of a core, claude 7.7 % of a core, claude 3.9 % of a core |
| during #11 | 2026-11-15T17:30:38Z | 5.5 % | BackgroundDownload 51.3 % of a core, claude 12.4 % of a core, claude 3.1 % of a core |
| during #12 | 2026-11-15T17:32:40Z | 1.1 % | claude 11.7 % of a core, claude 4.7 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #13 | 2026-11-15T17:34:43Z | 1 % | claude 7.8 % of a core, claude 3.9 % of a core, claude 2.3 % of a core |
| during #14 | 2026-11-15T17:36:46Z | 0.8 % | claude 8.6 % of a core, claude 2.3 % of a core, claude 2.3 % of a core |
| during #15 | 2026-11-15T17:38:49Z | 0.9 % | claude 7 % of a core, claude 1.5 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core |
| during #16 | 2026-11-15T17:40:51Z | 0.7 % | claude 7 % of a core, claude 3.1 % of a core, claude 0.8 % of a core |
| during #17 | 2026-11-15T17:42:54Z | 0.9 % | claude 8.5 % of a core, claude 3.9 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #18 | 2026-11-15T17:44:57Z | 1.1 % | claude 10.1 % of a core, claude 3.1 % of a core, claude 2.3 % of a core |
| during #19 | 2026-11-15T17:47:00Z | 1.2 % | claude 10.8 % of a core, claude 4.6 % of a core, OVRServer_x64 0.8 % of a core |
| during #20 | 2026-11-15T17:49:02Z | 1.2 % | claude 11.6 % of a core, claude 4.7 % of a core, RadeonSoftware 0.8 % of a core |
| during #21 | 2026-11-15T17:51:05Z | 1.2 % | claude 15.5 % of a core, claude 2.3 % of a core, explorer 0.8 % of a core |
| during #22 | 2026-11-15T17:53:08Z | 1.3 % | claude 12.4 % of a core, claude 3.1 % of a core, bash 2.3 % of a core |
| during #23 | 2026-11-15T17:55:11Z | 1.5 % | claude 10.9 % of a core, claude 5.4 % of a core, claude 2.3 % of a core |
| during #24 | 2026-11-15T17:57:13Z | 0.9 % | claude 6.2 % of a core, claude 3.1 % of a core, claude 2.3 % of a core |
| during #25 | 2026-11-15T17:59:16Z | 1 % | claude 7.8 % of a core, claude 5.5 % of a core, claude 1.6 % of a core |
| during #26 | 2026-11-15T18:01:19Z | 0.8 % | claude 10.1 % of a core, claude 1.5 % of a core, SpotifyLauncher 0.8 % of a core |
| during #27 | 2026-11-15T18:03:22Z | 1.2 % | claude 12.4 % of a core, claude 2.3 % of a core, claude 2.3 % of a core |
| during #28 | 2026-11-15T18:05:25Z | 1 % | claude 9.3 % of a core, claude 3.1 % of a core, AcPowerNotification 1.5 % of a core |
| during #29 | 2026-11-15T18:07:28Z | 1 % | claude 10.9 % of a core, claude 3.1 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #30 | 2026-11-15T18:09:30Z | 9.3 % | git 108.3 % of a core, claude 27.8 % of a core, claude 5.4 % of a core |
| end | 2026-11-15T18:09:39Z | 7.9 % | git 108.8 % of a core, claude 10.1 % of a core, claude 3.1 % of a core |

NVIDIA after the run: P0 57 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 57 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
