# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\102_occlusion_node_lod\run_all.bat --from draw`
- started 2026-11-14T13:20:02+00:00, ended 2026-11-14T13:50:47+00:00, 1845 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-14T13:20:02+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1.4 % (limit 8 %, provisional); top: claude 14 % of a core, claude 4.7 % of a core, grep 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 116.8 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 1.7 % / during #2 1.4 % / during #3 1.6 % / during #4 1.3 % / during #5 2 % / during #6 1.4 % / during #7 1.2 % / during #8 1.1 % / during #9 1.4 % / during #10 1.4 % / during #11 1.5 % / during #12 1.3 % / during #13 1.6 % / during #14 1.8 % / during #15 8.6 % / end 2 % (limit 8 %); worst at during #15: git 109.1 % of a core, claude 13.9 % of a core, claude 3.9 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-14T13:22:05Z | 1.7 % | claude 18.5 % of a core, claude 4.6 % of a core, claude 3.1 % of a core |
| during #2 | 2026-11-14T13:24:08Z | 1.4 % | claude 13.9 % of a core, claude 5.4 % of a core, explorer 0.8 % of a core |
| during #3 | 2026-11-14T13:26:11Z | 1.6 % | claude 13.2 % of a core, claude 4.7 % of a core, syncthing 2.3 % of a core |
| during #4 | 2026-11-14T13:28:14Z | 1.3 % | claude 13.9 % of a core, claude 3.9 % of a core, claude 1.5 % of a core |
| during #5 | 2026-11-14T13:30:16Z | 2 % | claude 11.6 % of a core, claude 5.4 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core |
| during #6 | 2026-11-14T13:32:19Z | 1.4 % | claude 13.2 % of a core, claude 5.4 % of a core, grep 0.8 % of a core |
| during #7 | 2026-11-14T13:34:22Z | 1.2 % | claude 13.2 % of a core, claude 4.7 % of a core, AMDRSSrcExt 0.8 % of a core |
| during #8 | 2026-11-14T13:36:25Z | 1.1 % | claude 10.9 % of a core, claude 4.7 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #9 | 2026-11-14T13:38:28Z | 1.4 % | claude 13.2 % of a core, claude 4.7 % of a core, claude 1.6 % of a core |
| during #10 | 2026-11-14T13:40:30Z | 1.4 % | claude 12.4 % of a core, claude 7.7 % of a core, tail 0.8 % of a core |
| during #11 | 2026-11-14T13:42:33Z | 1.5 % | claude 13.9 % of a core, claude 7 % of a core, claude 1.5 % of a core |
| during #12 | 2026-11-14T13:44:36Z | 1.3 % | claude 14 % of a core, claude 5.4 % of a core, SpotifyLauncher 0.8 % of a core |
| during #13 | 2026-11-14T13:46:39Z | 1.6 % | claude 17.1 % of a core, claude 4.7 % of a core, claude 2.3 % of a core |
| during #14 | 2026-11-14T13:48:42Z | 1.8 % | claude 17.9 % of a core, claude 8.6 % of a core, RemoteDesktopCompanion 1.6 % of a core |
| during #15 | 2026-11-14T13:50:45Z | 8.6 % | git 109.1 % of a core, claude 13.9 % of a core, claude 3.9 % of a core |
| end | 2026-11-14T13:50:47Z | 2 % | claude 19.4 % of a core, claude 4.7 % of a core, claude 1.6 % of a core |

NVIDIA after the run: P0 68 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 68 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
