# Measured run: VALID

- command: `C:/Users/Gica/Github_Clones/NOSP-/build/bin/nosp_path_tree.exe build --poses .ignore/benchmark_results/path_specialized_partition_runs/front_arc/poses.csv --out .ignore/benchmark_results/path_specialized_partition_runs/front_arc/tree_a0.75.nosppt --mesh bunny --alpha 0.75 --rays 64 --alpha-sweep 0,0.25,0.5,0.9,1 --root-plane --csv .ignore/benchmark_results/path_specialized_partition_runs/front_arc/report.csv --per-frame-csv .ignore/benchmark_results/path_specialized_partition_runs/front_arc/per_frame.csv --leaf-depth-csv .ignore/benchmark_results/path_specialized_partition_runs/front_arc/leaf_depth.csv`
- started 2026-11-04T22:41:59+00:00, ended 2026-11-04T22:44:02+00:00, 123 s; command exit code 0
- mode: enforced; wrapper exit code 0

### Before the run
- collected: 2026-11-04T22:41:59+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) = baseline |
| P2 gpu | PASS | GPUs: NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics; expecting 'RTX 3080' |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 4.1 % (limit 15 %, provisional); top: Antigravity IDE 16.3 % of a core, Antigravity IDE 7 % of a core, Antigravity IDE 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 121.2 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 3.6 % / during #2 2.7 % / during #3 2.7 % / end 10 % (limit 15 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-04T22:42:31Z | 3.6 % | Antigravity IDE 14 % of a core, Antigravity IDE 6.2 % of a core, syncthing 0.8 % of a core |
| during #2 | 2026-11-04T22:43:03Z | 2.7 % | Antigravity IDE 17.1 % of a core, Antigravity IDE 7 % of a core, claude 1.6 % of a core |
| during #3 | 2026-11-04T22:43:35Z | 2.7 % | Antigravity IDE 14.8 % of a core, Antigravity IDE 5.5 % of a core, claude 1.6 % of a core |
| end | 2026-11-04T22:44:02Z | 10 % | Antigravity IDE 35.7 % of a core, Antigravity IDE 28.7 % of a core, Antigravity IDE 14.7 % of a core |

NVIDIA after the run: P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
