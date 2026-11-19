# Measured run: INVALID: measured under foreign load; PREFLIGHT FAIL (P4 load), ran anyway

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\91_culled_buckets_wide_tree\run_all.bat`
- started 2026-11-11T10:48:08+00:00, ended 2026-11-11T10:52:37+00:00, 269 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-11T10:48:08+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | FAIL | foreign CPU load 10.7 % (limit 8 %, provisional); top: Antigravity IDE 105.3 % of a core, Antigravity IDE 40.3 % of a core, Antigravity IDE 13.2 % of a core |
| P6 thermal | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000000; CPU performance 126.2 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 8.5 % / during #2 8.6 % / end 9.3 % (limit 8 %); worst at end: Antigravity IDE 106.2 % of a core, Antigravity IDE 20.9 % of a core, Antigravity IDE 13.2 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-11T10:50:11Z | 8.5 % | Antigravity IDE 107.8 % of a core, Antigravity IDE 14 % of a core, Antigravity IDE 7.8 % of a core |
| during #2 | 2026-11-11T10:52:14Z | 8.6 % | Antigravity IDE 105 % of a core, Antigravity IDE 14 % of a core, Antigravity IDE 6.2 % of a core |
| end | 2026-11-11T10:52:37Z | 9.3 % | Antigravity IDE 106.2 % of a core, Antigravity IDE 20.9 % of a core, Antigravity IDE 13.2 % of a core |

NVIDIA after the run: P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000000

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000000 |
