# Measured run: VALID

- command: `C:/Users/Gica/Github_Clones/NOSP-/build/bin/nosp_swap_scheduler.exe build --poses .ignore/benchmark_results/path_segment_swap_scheduler_runs/poses_front_arc.csv --mesh bunny --out .ignore/benchmark_results/path_segment_swap_scheduler_runs/N64/front_arc/build --segments 64 --alpha 0.75 --rays 64`
- started 2026-11-04T22:50:35+00:00, ended 2026-11-04T22:51:13+00:00, 38 s; command exit code 0
- mode: enforced; wrapper exit code 0

### Before the run
- collected: 2026-11-04T22:50:35+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) = baseline |
| P2 gpu | PASS | GPUs: NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics; expecting 'RTX 3080' |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 4.2 % (limit 15 %, provisional); top: Antigravity IDE 14 % of a core, Antigravity IDE 5.4 % of a core, claude 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 112 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 3.1 % / end 7.3 % (limit 15 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-04T22:51:08Z | 3.1 % | Antigravity IDE 13.3 % of a core, Antigravity IDE 5.5 % of a core, Antigravity IDE 1.6 % of a core |
| end | 2026-11-04T22:51:13Z | 7.3 % | Antigravity IDE 30.2 % of a core, Antigravity IDE 24.8 % of a core, Antigravity IDE 14 % of a core |

NVIDIA after the run: P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
