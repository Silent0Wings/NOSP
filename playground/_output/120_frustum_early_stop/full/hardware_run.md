# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\120_frustum_early_stop\run_all.bat`
- started 2026-11-16T01:35:11+00:00, ended 2026-11-16T01:50:04+00:00, 893 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-16T01:35:11+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 2.9 % (limit 8 %, provisional); top: claude 10.9 % of a core, claude 5.4 % of a core, ArmouryCrate.DenoiseAI 3.1 % of a core |
| P6 thermal | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 104.1 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.9 % / during #2 3.2 % / during #3 3.6 % / during #4 3.4 % / during #5 5.3 % / during #6 1.3 % / during #7 1.3 % / end 1.1 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-16T01:37:14Z | 0.9 % | claude 9.3 % of a core, claude 3.1 % of a core, tail 0.8 % of a core |
| during #2 | 2026-11-16T01:39:17Z | 3.2 % | claude 31.9 % of a core, claude 14 % of a core, RemoteDesktopCompanion 1.6 % of a core |
| during #3 | 2026-11-16T01:41:21Z | 3.6 % | claude 37.8 % of a core, claude 14.7 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |
| during #4 | 2026-11-16T01:43:24Z | 3.4 % | claude 27.9 % of a core, claude 17.9 % of a core, OVRServer_x64 2.3 % of a core |
| during #5 | 2026-11-16T01:45:27Z | 5.3 % | claude 42.5 % of a core, claude 18.5 % of a core, ArmouryCrate.DenoiseAI 3.1 % of a core |
| during #6 | 2026-11-16T01:47:30Z | 1.3 % | claude 12.4 % of a core, claude 3.1 % of a core, OVRServer_x64 1.6 % of a core |
| during #7 | 2026-11-16T01:49:33Z | 1.3 % | claude 9.3 % of a core, claude 7.8 % of a core, RadeonSoftware 0.8 % of a core |
| end | 2026-11-16T01:50:04Z | 1.1 % | claude 10.1 % of a core, claude 4.7 % of a core, RadeonSoftware 0.8 % of a core |

NVIDIA after the run: P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
