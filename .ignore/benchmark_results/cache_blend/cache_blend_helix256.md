# Measured run: VALID

- command: `C:/Users/Gica/Github_Clones/NOSP-/build-variants/gcc/bin/nosp_cache_blend_compare.exe --model .ignore/benchmark_results/model2_great_circle/helix_256_e2000/model2_path.onnx --out-md .ignore/benchmark_results/cache_blend/helix256_model.md --bake-counts 512,4096,32768,131072 --held-out 500 --replay-frames 2000`
- started 2026-11-05T00:06:52+00:00, ended 2026-11-05T00:07:06+00:00, 14 s; command exit code 0
- mode: enforced; wrapper exit code 0

### Before the run
- collected: 2026-11-05T00:06:52+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 4.2 % (limit 15 %, provisional); top: Antigravity IDE 13.2 % of a core, Antigravity IDE 5.4 % of a core, AcPowerNotification 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 53 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 102.6 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 2.6 % / end 7 % (limit 15 %) |

| Sample | UTC | Foreign load | Top foreign processes |
|---|---|---|---|
| during #1 | 2026-11-05T00:06:59Z | 2.6 % | Antigravity IDE 13.3 % of a core, Antigravity IDE 4.7 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core |
| end | 2026-11-05T00:07:06Z | 7 % | Antigravity IDE 38.3 % of a core, Antigravity IDE 15.6 % of a core, Antigravity IDE 10.9 % of a core |

NVIDIA after the run: P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 54 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |
