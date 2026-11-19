### Hardware preflight (`tools/bench/preflight.py`)
- collected: 2026-11-04T04:06:08+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) = baseline |
| P2 gpu | PASS | GPUs: NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics; expecting 'Radeon' |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | PASS | foreign CPU load 2.4 % (limit 15 %, provisional); top: Antigravity IDE 25.8 % of a core, Antigravity IDE 8.6 % of a core, Antigravity IDE 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 56 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 111.8 % of base, CPU temperature unreadable (needs admin) |

### During the matrix

| P4 load (during) | PASS | foreign load during #1 0.6 % / during #2 0.9 % / end 2.3 % (limit 15 %) |
