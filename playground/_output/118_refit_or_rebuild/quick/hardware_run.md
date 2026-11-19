# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\118_refit_or_rebuild\run_all.bat --quick --from timing`
- started 2026-11-15T20:16:15+00:00, ended 2026-11-15T20:16:30+00:00, 15 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-15T20:16:15+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 1.8 % (limit 8 %, provisional); top: claude 4.7 % of a core, ArmouryCrate.UserSessionHelper 3.9 % of a core, claude 3.1 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 108.8 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load end 0.6 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| end | 2026-11-15T20:16:30Z | 0.6 % | claude 8.5 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core |

NVIDIA after the run: P0 57 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 57 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
