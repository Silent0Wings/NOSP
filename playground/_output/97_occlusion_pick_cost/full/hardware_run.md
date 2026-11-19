# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\97_occlusion_pick_cost\run_all.bat`
- started 2026-11-13T11:16:53+00:00, ended 2026-11-13T11:17:59+00:00, 65 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-13T11:16:53+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 0.6 % (limit 8 %, provisional); top: Antigravity IDE 3.9 % of a core, bash 2.3 % of a core, explorer 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 125.8 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load end 1.3 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| end | 2026-11-13T11:17:58Z | 1.3 % | Antigravity IDE 6.2 % of a core, Antigravity IDE 3.9 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core |

NVIDIA after the run: P0 59 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 59 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
