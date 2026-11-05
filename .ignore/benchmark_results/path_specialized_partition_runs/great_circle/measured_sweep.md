# Measured run: VALID

- command: `C:/Users/Gica/Github_Clones/NOSP-/build/bin/nosp_path_tree.exe build --poses .ignore/benchmark_results/path_specialized_partition_runs/great_circle/poses.csv --out .ignore/benchmark_results/path_specialized_partition_runs/great_circle/tree_a0.75.nosppt --mesh bunny --alpha 0.75 --rays 64 --alpha-sweep 0,0.25,0.5,0.9,1 --root-plane --csv .ignore/benchmark_results/path_specialized_partition_runs/great_circle/report.csv --per-frame-csv .ignore/benchmark_results/path_specialized_partition_runs/great_circle/per_frame.csv --leaf-depth-csv .ignore/benchmark_results/path_specialized_partition_runs/great_circle/leaf_depth.csv`
- started 2026-11-04T22:44:24+00:00, ended 2026-11-04T22:46:26+00:00, 122 s; command exit code 0
- mode: enforced; wrapper exit code 0

### Before the run
- collected: 2026-11-04T22:44:24+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) = baseline |
| P2 gpu | PASS | GPUs: NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics; expecting 'RTX 3080' |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 4.7 % (limit 15 %, provisional); top: Antigravity IDE 18 % of a core, Antigravity IDE 8.6 % of a core, Antigravity IDE 7 % of a core |
| P6 thermal | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 112.2 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 2.1 % / during #2 3.2 % / during #3 2.3 % / end 10.8 % (limit 15 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-04T22:44:56Z | 2.1 % | Antigravity IDE 10.9 % of a core, Antigravity IDE 8.6 % of a core, claude 2.3 % of a core |
| during #2 | 2026-11-04T22:45:28Z | 3.2 % | Antigravity IDE 11.7 % of a core, Antigravity IDE 7 % of a core, agy 1.6 % of a core |
| during #3 | 2026-11-04T22:46:00Z | 2.3 % | Antigravity IDE 7.8 % of a core, Antigravity IDE 3.1 % of a core, Antigravity IDE 0.8 % of a core |
| end | 2026-11-04T22:46:26Z | 10.8 % | Antigravity IDE 30.5 % of a core, Antigravity IDE 28.9 % of a core, Antigravity IDE 16.4 % of a core |

NVIDIA after the run: P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
