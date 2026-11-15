# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\111_instance_culling\run_all.bat`
- started 2026-11-15T08:00:10+00:00, ended 2026-11-15T08:09:12+00:00, 541 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-15T08:00:10+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1.6 % (limit 8 %, provisional); top: claude 10.8 % of a core, claude 5.4 % of a core, ArmouryCrate.UserSessionHelper 3.9 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 112.9 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 2.8 % / during #2 2.9 % / during #3 3.3 % / during #4 0.9 % / end 7.9 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-15T08:02:14Z | 2.8 % | claude 30.1 % of a core, claude 10 % of a core, claude 2.3 % of a core |
| during #2 | 2026-11-15T08:04:17Z | 2.9 % | claude 31 % of a core, claude 9.3 % of a core, claude 2.3 % of a core |
| during #3 | 2026-11-15T08:06:21Z | 3.3 % | claude 29.5 % of a core, claude 10.9 % of a core, claude 1.6 % of a core |
| during #4 | 2026-11-15T08:08:23Z | 0.9 % | claude 7 % of a core, claude 3.1 % of a core, claude 1.6 % of a core |
| end | 2026-11-15T08:09:12Z | 7.9 % | git 108 % of a core, claude 13.2 % of a core, claude 4.7 % of a core |

NVIDIA after the run: P0 57 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 57 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
