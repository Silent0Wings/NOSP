# Measured run: INVALID: measured under foreign load; PREFLIGHT FAIL (P4 load), ran anyway

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\90_root_split_wide_tree\run_all.bat --quick`
- started 2026-11-11T07:33:35+00:00, ended 2026-11-11T07:33:59+00:00, 24 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-11T07:33:35+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | FAIL | foreign CPU load 9.8 % (limit 8 %, provisional); top: Antigravity IDE 103.3 % of a core, Antigravity IDE 33.4 % of a core, Antigravity IDE 11.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000000; CPU performance 125.3 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | FAIL | foreign load end 9.6 % (limit 8 %); worst at end: Antigravity IDE 105.7 % of a core, CrossDeviceService 11.7 % of a core, Antigravity IDE 10.1 % of a core |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| end | 2026-11-11T07:33:59Z | 9.6 % | Antigravity IDE 105.7 % of a core, CrossDeviceService 11.7 % of a core, Antigravity IDE 10.1 % of a core |

NVIDIA after the run: P0 57 C 1245 MHz of 2100 MHz, reasons 0x0000000000000000

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 57 C 1245 MHz of 2100 MHz, reasons 0x0000000000000000 |
