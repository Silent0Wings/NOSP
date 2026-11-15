# Measured run: INVALID: measured under foreign load

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\112_state_sort_order\run_all.bat`
- started 2026-11-15T09:20:04+00:00, ended 2026-11-15T09:43:09+00:00, 1386 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-15T09:20:04+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1.3 % (limit 8 %, provisional); top: claude 11.6 % of a core, claude 3.9 % of a core, claude 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 113.7 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 2.6 % / during #2 2.8 % / during #3 3.6 % / during #4 2.6 % / during #5 1.9 % / during #6 2.2 % / during #7 2.2 % / during #8 2.8 % / during #9 2.5 % / during #10 1.3 % / during #11 1.2 % / end 8.9 % (limit 8 %); worst at end: git 109 % of a core, claude 13.9 % of a core, claude 3.9 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-15T09:22:07Z | 2.6 % | claude 24.8 % of a core, claude 13.9 % of a core, claude 1.5 % of a core |
| during #2 | 2026-11-15T09:24:10Z | 2.8 % | claude 25.4 % of a core, claude 11.5 % of a core, syncthing 4.6 % of a core |
| during #3 | 2026-11-15T09:26:13Z | 3.6 % | claude 27.9 % of a core, claude 12.4 % of a core, AcPowerNotification 3.9 % of a core |
| during #4 | 2026-11-15T09:28:16Z | 2.6 % | claude 22.5 % of a core, claude 10.1 % of a core, claude 1.5 % of a core |
| during #5 | 2026-11-15T09:30:20Z | 1.9 % | claude 20.9 % of a core, claude 8.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| during #6 | 2026-11-15T09:32:23Z | 2.2 % | claude 24.1 % of a core, claude 9.3 % of a core, RadeonSoftware 0.8 % of a core |
| during #7 | 2026-11-15T09:34:26Z | 2.2 % | claude 22.5 % of a core, claude 8.5 % of a core, claude 1.5 % of a core |
| during #8 | 2026-11-15T09:36:29Z | 2.8 % | claude 20.2 % of a core, claude 16.3 % of a core, grep 0.8 % of a core |
| during #9 | 2026-11-15T09:38:32Z | 2.5 % | claude 20.9 % of a core, claude 10.1 % of a core, grep 1.6 % of a core |
| during #10 | 2026-11-15T09:40:35Z | 1.3 % | claude 13.2 % of a core, claude 7 % of a core |
| during #11 | 2026-11-15T09:42:38Z | 1.2 % | claude 10.9 % of a core, claude 3.9 % of a core, claude 1.6 % of a core |
| end | 2026-11-15T09:43:09Z | 8.9 % | git 109 % of a core, claude 13.9 % of a core, claude 3.9 % of a core |

NVIDIA after the run: P0 66 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 66 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
