### Hardware preflight (`tools/bench/preflight.py`)
- collected: 2026-11-07T07:16:45+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Performance

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Performance = registry |
| P4 load | FAIL | foreign CPU load 36 % (limit 8 %, provisional); top: node 326.4 % of a core, Antigravity IDE 61.9 % of a core, Antigravity IDE 33.3 % of a core |
| P6 thermal | PASS | NVIDIA P3 59 C 1245 MHz of 2100 MHz, reasons 0x0000000000000024 (pstate P3, idle: SW power cap not judged); CPU performance 119.9 % of base, CPU temperature unreadable (needs admin) |
