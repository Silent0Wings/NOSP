# Measured run: VALID

- command: `C:/Users/Gica/Github_Clones/NOSP-/build/bin/nosp_swap_scheduler.exe label --bucket .ignore/benchmark_results/path_segment_swap_scheduler_runs/N64/helix/build/bucket.nospswb --poses .ignore/benchmark_results/path_segment_swap_scheduler_runs/poses_helix.csv --mesh bunny --out .ignore/benchmark_results/path_segment_swap_scheduler_runs/N64/helix/label --runs 64 --val 8 --heldout 32 --lambda-sweep --store disk`
- started 2026-11-04T23:02:09+00:00, ended 2026-11-04T23:06:17+00:00, 248 s; command exit code 0
- mode: enforced; wrapper exit code 0

### Before the run
- collected: 2026-11-04T23:02:09+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) = baseline |
| P2 gpu | PASS | GPUs: NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics; expecting 'RTX 3080' |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 3.6 % (limit 15 %, provisional); top: Antigravity IDE 14.7 % of a core, Antigravity IDE 5.4 % of a core, claude 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 57 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 126.5 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 3.3 % / during #2 3.1 % / during #3 4.1 % / during #4 2.6 % / during #5 2.9 % / during #6 4.2 % / during #7 2.1 % / end 13.3 % (limit 15 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-04T23:02:41Z | 3.3 % | Antigravity IDE 12.5 % of a core, Antigravity IDE 6.2 % of a core, Antigravity IDE 1.6 % of a core |
| during #2 | 2026-11-04T23:03:13Z | 3.1 % | Antigravity IDE 12.4 % of a core, Antigravity IDE 5.4 % of a core, claude 3.1 % of a core |
| during #3 | 2026-11-04T23:03:45Z | 4.1 % | Antigravity IDE 12.4 % of a core, Antigravity IDE 4.7 % of a core, bash 3.9 % of a core |
| during #4 | 2026-11-04T23:04:17Z | 2.6 % | Antigravity IDE 17.8 % of a core, Antigravity IDE 4.7 % of a core, claude 1.6 % of a core |
| during #5 | 2026-11-04T23:04:49Z | 2.9 % | Antigravity IDE 12.4 % of a core, Antigravity IDE 6.2 % of a core, claude 2.3 % of a core |
| during #6 | 2026-11-04T23:05:21Z | 4.2 % | Antigravity IDE 10.1 % of a core, claude 10.1 % of a core, Antigravity IDE 4.7 % of a core |
| during #7 | 2026-11-04T23:05:53Z | 2.1 % | Antigravity IDE 10.2 % of a core, Antigravity IDE 5.5 % of a core, OneDrive.Sync.Service 1.6 % of a core |
| end | 2026-11-04T23:06:17Z | 13.3 % | Antigravity IDE 41.1 % of a core, Antigravity IDE 28.7 % of a core, Antigravity IDE 14.7 % of a core |

NVIDIA after the run: P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
