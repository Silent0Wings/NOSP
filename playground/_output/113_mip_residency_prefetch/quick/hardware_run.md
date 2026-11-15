# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\113_mip_residency_prefetch\run_all.bat --quick --from train`
- started 2026-11-15T12:49:17+00:00, ended 2026-11-15T12:49:34+00:00, 17 s; command exit code 3
- mode: record-only; wrapper exit code 3

### Before the run
- collected: 2026-11-15T12:49:17+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 7.9 % (limit 8 %, provisional); top: git 109.2 % of a core, claude 5.4 % of a core, claude 3.9 % of a core |
| P6 thermal | PASS | NVIDIA P0 57 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 128.7 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load end 7.1 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| end | 2026-11-15T12:49:34Z | 7.1 % | git 107.3 % of a core, claude 3.9 % of a core, claude 3.1 % of a core |

NVIDIA after the run: P0 58 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 58 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
