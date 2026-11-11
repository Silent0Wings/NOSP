# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\89_view_culled_closed_meshes\run_all.bat --quick`
- started 2026-11-11T04:05:35+00:00, ended 2026-11-11T04:06:01+00:00, 26 s; command exit code 4
- mode: record-only; wrapper exit code 4

### Before the run
- collected: 2026-11-11T04:05:35+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61); Microsoft Remote Display Adapter (driver 10.0.26100.9711)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 6.1 % (limit 8 %, provisional); top: MSBuild 25.7 % of a core, Antigravity IDE 21.8 % of a core, MSBuild 17.9 % of a core |
| P6 thermal | PASS | NVIDIA P3 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 126.1 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load end 5 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| end | 2026-11-11T04:06:01Z | 5 % | claude 11.7 % of a core, Antigravity IDE 7 % of a core, MSBuild 7 % of a core |

NVIDIA after the run: P3 58 C 1245 MHz of 2100 MHz, reasons 0x0000000000000024 -- slowdown: SW power cap

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P3 58 C 1245 MHz of 2100 MHz, reasons 0x0000000000000024 (pstate P3, idle: SW power cap not judged) |
