# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\102_occlusion_node_lod\run_all.bat --from draw`
- started 2026-11-14T16:41:39+00:00, ended 2026-11-14T17:12:29+00:00, 1851 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-14T16:41:39+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 0.8 % (limit 8 %, provisional); top: claude 7.7 % of a core, claude 5.4 % of a core |
| P6 thermal | PASS | NVIDIA P0 57 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 116.5 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 1.1 % / during #2 1.3 % / during #3 1.4 % / during #4 1.4 % / during #5 1.5 % / during #6 1 % / during #7 1.1 % / during #8 1.4 % / during #9 1.5 % / during #10 1.1 % / during #11 0.7 % / during #12 1.1 % / during #13 1 % / during #14 1.3 % / during #15 8.7 % / end 8 % (limit 8 %); worst at during #15: git 111.2 % of a core, claude 15.5 % of a core, nvcontainer 3.9 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-14T16:43:41Z | 1.1 % | claude 7.7 % of a core, claude 5.4 % of a core, syncthing 1.5 % of a core |
| during #2 | 2026-11-14T16:45:44Z | 1.3 % | claude 8.5 % of a core, claude 4.6 % of a core, grep 0.8 % of a core |
| during #3 | 2026-11-14T16:47:47Z | 1.4 % | claude 15.4 % of a core, claude 4.6 % of a core, SpotifyLauncher 0.8 % of a core |
| during #4 | 2026-11-14T16:49:50Z | 1.4 % | claude 16.3 % of a core, claude 3.1 % of a core, RadeonSoftware 1.6 % of a core |
| during #5 | 2026-11-14T16:51:53Z | 1.5 % | claude 13.1 % of a core, claude 3.9 % of a core, grep 0.8 % of a core |
| during #6 | 2026-11-14T16:53:56Z | 1 % | claude 11.6 % of a core, claude 2.3 % of a core, RemoteDesktopCompanion 0.8 % of a core |
| during #7 | 2026-11-14T16:55:58Z | 1.1 % | claude 12.4 % of a core, claude 3.1 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #8 | 2026-11-14T16:58:01Z | 1.4 % | claude 12.4 % of a core, claude 5.4 % of a core, explorer 1.5 % of a core |
| during #9 | 2026-11-14T17:00:04Z | 1.5 % | claude 10.1 % of a core, claude 5.4 % of a core, claude 2.3 % of a core |
| during #10 | 2026-11-14T17:02:07Z | 1.1 % | claude 9.3 % of a core, claude 3.9 % of a core, claude 3.1 % of a core |
| during #11 | 2026-11-14T17:04:10Z | 0.7 % | claude 7 % of a core, claude 3.1 % of a core, OVRServer_x64 0.8 % of a core |
| during #12 | 2026-11-14T17:06:13Z | 1.1 % | claude 8.6 % of a core, claude 6.2 % of a core, RadeonSoftware 0.8 % of a core |
| during #13 | 2026-11-14T17:08:15Z | 1 % | claude 9.3 % of a core, claude 3.9 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core |
| during #14 | 2026-11-14T17:10:18Z | 1.3 % | claude 10.1 % of a core, claude 3.9 % of a core, tail 0.8 % of a core |
| during #15 | 2026-11-14T17:12:21Z | 8.7 % | git 111.2 % of a core, claude 15.5 % of a core, nvcontainer 3.9 % of a core |
| end | 2026-11-14T17:12:29Z | 8 % | git 109.6 % of a core, claude 10.9 % of a core, claude 4.7 % of a core |

NVIDIA after the run: P0 69 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 69 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
