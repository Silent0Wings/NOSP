# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\113_mip_residency_prefetch\run_all.bat`
- started 2026-11-15T13:39:22+00:00, ended 2026-11-15T14:04:33+00:00, 1511 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-15T13:39:22+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1.5 % (limit 8 %, provisional); top: claude 14.7 % of a core, claude 7 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 116.4 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 1.9 % / during #2 3.1 % / during #3 2.8 % / during #4 2.5 % / during #5 2.5 % / during #6 2.5 % / during #7 2.9 % / during #8 2.8 % / during #9 2.9 % / during #10 2.2 % / during #11 2.5 % / during #12 2.8 % / end 8.1 % (limit 8 %); worst at end: git 107.3 % of a core, claude 11.7 % of a core, claude 5.4 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-15T13:41:25Z | 1.9 % | claude 19.4 % of a core, claude 7.8 % of a core, SpotifyLauncher 0.8 % of a core |
| during #2 | 2026-11-15T13:43:28Z | 3.1 % | claude 27 % of a core, claude 11.6 % of a core, AcPowerNotification 1.5 % of a core |
| during #3 | 2026-11-15T13:45:31Z | 2.8 % | claude 23.2 % of a core, claude 16.2 % of a core, OVRServer_x64 3.1 % of a core |
| during #4 | 2026-11-15T13:47:34Z | 2.5 % | claude 20.1 % of a core, claude 16.2 % of a core, grep 0.8 % of a core |
| during #5 | 2026-11-15T13:49:37Z | 2.5 % | claude 23.3 % of a core, claude 14.7 % of a core, claude 1.6 % of a core |
| during #6 | 2026-11-15T13:51:40Z | 2.5 % | claude 21.7 % of a core, claude 12.4 % of a core, syncthing 3.9 % of a core |
| during #7 | 2026-11-15T13:53:43Z | 2.9 % | claude 24 % of a core, claude 17.8 % of a core, OVRServer_x64 1.6 % of a core |
| during #8 | 2026-11-15T13:55:46Z | 2.8 % | claude 25.6 % of a core, claude 14.7 % of a core, OVRServer_x64 0.8 % of a core |
| during #9 | 2026-11-15T13:57:48Z | 2.9 % | claude 20.1 % of a core, claude 13.2 % of a core, grep 1.5 % of a core |
| during #10 | 2026-11-15T13:59:51Z | 2.2 % | claude 23.2 % of a core, claude 12.4 % of a core |
| during #11 | 2026-11-15T14:01:54Z | 2.5 % | claude 17.8 % of a core, claude 15.5 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #12 | 2026-11-15T14:03:57Z | 2.8 % | claude 17.8 % of a core, claude 13.9 % of a core, grep 1.5 % of a core |
| end | 2026-11-15T14:04:33Z | 8.1 % | git 107.3 % of a core, claude 11.7 % of a core, claude 5.4 % of a core |

NVIDIA after the run: P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
