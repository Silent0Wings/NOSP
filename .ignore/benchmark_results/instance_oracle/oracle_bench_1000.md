# Measured run: VALID

- command: `C:/Users/Gica/Github_Clones/NOSP-/build-variants/gcc/bin/nosp_instance_oracle_bench.exe --labels .ignore/benchmark_results/instance_oracle/bunny_uniform_1000.nospinst --instances 1000 --poses 300 --repetitions 5 --out-md .ignore/benchmark_results/instance_oracle/bunny_uniform_1000.md`
- started 2026-11-05T00:14:36+00:00, ended 2026-11-05T00:14:39+00:00, 3 s; command exit code 0
- mode: enforced; wrapper exit code 0

### Before the run
- collected: 2026-11-05T00:14:36+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 4.6 % (limit 15 %, provisional); top: Antigravity IDE 18.8 % of a core, Antigravity IDE 18 % of a core, claude 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 124.2 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load end 11.8 % (limit 15 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| end | 2026-11-05T00:14:39Z | 11.8 % | Antigravity IDE 64.3 % of a core, Antigravity IDE 14.7 % of a core, Antigravity IDE 13.2 % of a core |

NVIDIA after the run: P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
