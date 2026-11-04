# Measured run: PREFLIGHT FAIL (P3 power), ran anyway

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\15_model2_learned_lut\run_all.bat --quick`
- started 2026-11-03T21:23:07+00:00, ended 2026-11-03T21:23:39+00:00, 32 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-03T21:23:07+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | FAIL | power plan 'Turbo', this machine's runs use 'Performance' (machines.json) |
| P4 load | PASS | foreign CPU load 11 % (limit 15 %, provisional); top: OneDrive.Sync.Service 108.6 % of a core, OneDrive 21.9 % of a core, explorer 13.3 % of a core |
| P6 thermal | PASS | NVIDIA P0 52 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 129.8 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load end 13.5 % (limit 15 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| end | 2026-11-03T21:23:39Z | 13.5 % | OneDrive.Sync.Service 137.5 % of a core, sihost 18.8 % of a core, OneDrive 18 % of a core |

NVIDIA after the run: P3 51 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P3 51 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
