# Measured run: PREFLIGHT FAIL (P3 power), ran anyway

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\114_pick_ray_first_node\run_all.bat`
- started 2026-11-17T00:37:10+00:00, ended 2026-11-17T00:37:48+00:00, 37 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-17T00:37:10+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | FAIL | power plan 'Turbo', this machine's runs use 'Performance' (machines.json) |
| P4 load | PASS | foreign CPU load 0.3 % (limit 8 %, provisional); top: claude 3.1 % of a core, OVRServer_x64 1.5 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 39 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 134.6 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load end 0.6 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| end | 2026-11-17T00:37:48Z | 0.6 % | claude 3.9 % of a core, claude 3.1 % of a core, claude 1.5 % of a core |

NVIDIA after the run: P0 41 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 41 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
