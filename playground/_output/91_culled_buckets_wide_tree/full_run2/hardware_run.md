# Measured run: INVALID: measured under foreign load; PREFLIGHT FAIL (P3 power, P4 load), ran anyway

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\91_culled_buckets_wide_tree\run_all.bat`
- started 2026-11-11T14:57:26+00:00, ended 2026-11-11T15:01:56+00:00, 270 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-11T14:57:26+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | FAIL | power plan 'Turbo', this machine's runs use 'Performance' (machines.json) |
| P4 load | FAIL | foreign CPU load 9.6 % (limit 8 %, provisional); top: Antigravity IDE 106 % of a core, Antigravity IDE 20.1 % of a core, Antigravity IDE 13.2 % of a core |
| P6 thermal | PASS | NVIDIA P0 43 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 129.4 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load during #1 11.6 % / during #2 9.1 % / end 7.9 % (limit 8 %); worst at during #1: Antigravity IDE 105.7 % of a core, Zoom 45.1 % of a core, Antigravity IDE 17.9 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-11T14:59:29Z | 11.6 % | Antigravity IDE 105.7 % of a core, Zoom 45.1 % of a core, Antigravity IDE 17.9 % of a core |
| during #2 | 2026-11-11T15:01:32Z | 9.1 % | Antigravity IDE 108.6 % of a core, Antigravity IDE 16.3 % of a core, Antigravity IDE 6.2 % of a core |
| end | 2026-11-11T15:01:56Z | 7.9 % | Antigravity IDE 101.5 % of a core, Antigravity IDE 10.8 % of a core, Antigravity IDE 3.9 % of a core |

NVIDIA after the run: P0 45 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 45 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
