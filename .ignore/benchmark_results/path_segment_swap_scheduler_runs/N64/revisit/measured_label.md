# Measured run: VALID

- command: `C:/Users/Gica/Github_Clones/NOSP-/build/bin/nosp_swap_scheduler.exe label --bucket .ignore/benchmark_results/path_segment_swap_scheduler_runs/N64/revisit/build/bucket.nospswb --poses .ignore/benchmark_results/path_segment_swap_scheduler_runs/poses_revisit.csv --mesh bunny --out .ignore/benchmark_results/path_segment_swap_scheduler_runs/N64/revisit/label --runs 64 --val 8 --heldout 32 --lambda-sweep --store disk`
- started 2026-11-04T23:07:48+00:00, ended 2026-11-04T23:15:52+00:00, 483 s; command exit code 0
- mode: enforced; wrapper exit code 0

### Before the run
- collected: 2026-11-04T23:07:48+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) = baseline |
| P2 gpu | PASS | GPUs: NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics; expecting 'RTX 3080' |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 4.4 % (limit 15 %, provisional); top: Antigravity IDE 23.3 % of a core, Antigravity IDE 6.2 % of a core, claude 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 122.7 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 2.8 % / during #2 6.1 % / during #3 2.4 % / during #4 3.8 % / during #5 4.6 % / during #6 4.1 % / during #7 3.7 % / during #8 2.3 % / during #9 3.9 % / during #10 2.5 % / during #11 3.2 % / during #12 5 % / during #13 2.7 % / during #14 3.2 % / during #15 2.6 % / end 11 % (limit 15 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-04T23:08:20Z | 2.8 % | Antigravity IDE 14.7 % of a core, Antigravity IDE 3.9 % of a core, bash 1.6 % of a core |
| during #2 | 2026-11-04T23:08:52Z | 6.1 % | Antigravity IDE 13.3 % of a core, Antigravity IDE 5.5 % of a core, claude 4.7 % of a core |
| during #3 | 2026-11-04T23:09:25Z | 2.4 % | Antigravity IDE 14.1 % of a core, Antigravity IDE 3.1 % of a core, OVRServer_x64 1.6 % of a core |
| during #4 | 2026-11-04T23:09:57Z | 3.8 % | Antigravity IDE 15.5 % of a core, Antigravity IDE 7 % of a core, bash 1.6 % of a core |
| during #5 | 2026-11-04T23:10:29Z | 4.6 % | Antigravity IDE 16.3 % of a core, Antigravity IDE 10.9 % of a core, Antigravity IDE 5.4 % of a core |
| during #6 | 2026-11-04T23:11:01Z | 4.1 % | Antigravity IDE 15.5 % of a core, Antigravity IDE 6.2 % of a core, syncthing 4.7 % of a core |
| during #7 | 2026-11-04T23:11:33Z | 3.7 % | Antigravity IDE 10.9 % of a core, Antigravity IDE 4.7 % of a core, bash 3.1 % of a core |
| during #8 | 2026-11-04T23:12:05Z | 2.3 % | Antigravity IDE 9.3 % of a core, Antigravity IDE 7.8 % of a core, claude 1.6 % of a core |
| during #9 | 2026-11-04T23:12:37Z | 3.9 % | Antigravity IDE 10.9 % of a core, Antigravity IDE 3.1 % of a core, CrossDeviceService 1.6 % of a core |
| during #10 | 2026-11-04T23:13:09Z | 2.5 % | Antigravity IDE 11.7 % of a core, Antigravity IDE 6.2 % of a core, claude 2.3 % of a core |
| during #11 | 2026-11-04T23:13:41Z | 3.2 % | Antigravity IDE 7 % of a core, Antigravity IDE 6.2 % of a core, bash 2.3 % of a core |
| during #12 | 2026-11-04T23:14:13Z | 5 % | Antigravity IDE 9.3 % of a core, Antigravity IDE 5.4 % of a core, claude 2.3 % of a core |
| during #13 | 2026-11-04T23:14:45Z | 2.7 % | Antigravity IDE 9.3 % of a core, Antigravity IDE 2.3 % of a core, claude 2.3 % of a core |
| during #14 | 2026-11-04T23:15:17Z | 3.2 % | Antigravity IDE 14.8 % of a core, Antigravity IDE 7.8 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core |
| during #15 | 2026-11-04T23:15:49Z | 2.6 % | Antigravity IDE 12.5 % of a core, Antigravity IDE 3.1 % of a core, claude 1.6 % of a core |
| end | 2026-11-04T23:15:52Z | 11 % | Antigravity IDE 32 % of a core, Antigravity IDE 17.2 % of a core, Antigravity IDE 14.8 % of a core |

NVIDIA after the run: P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 55 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
