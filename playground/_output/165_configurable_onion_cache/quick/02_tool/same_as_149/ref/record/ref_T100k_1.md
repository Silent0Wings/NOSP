# Measured run: NOT MEASURED: command could not be launched (C:\Users\Gica\Github_Clones\NOSP-\build-variants\x149\bin\nosp_x149_gpu_visibility.exe: the wrapper's cores 0x30 lie inside --pin-cores 0x30)

- command: `C:\Users\Gica\Github_Clones\NOSP-\build-variants\x149\bin\nosp_x149_gpu_visibility.exe --mode time --mesh C:\Users\Gica\Github_Clones\NOSP-\playground\_output\95_occlusion_mesh_size_tiers\full\04_merge\T100k_1.obj --max-group 64 --rig 1.04999995,0.5,0.490914166 --unit 3.79344463 --poses C:\Users\Gica\Github_Clones\NOSP-\playground\_output\95_occlusion_mesh_size_tiers\full\05_costs\T100k_1\poses.csv --rows C:\Users\Gica\Github_Clones\NOSP-\playground\_output\165_configurable_onion_cache\quick\02_tool\same_as_149\ref\ref_T100k_1_rows.txt --out C:\Users\Gica\Github_Clones\NOSP-\playground\_output\165_configurable_onion_cache\quick\02_tool\same_as_149\ref\ref_T100k_1 --width 1024 --height 1024 --hiz-base 512 --hiz-levels 4 --frames 64 --path-amp 4.0 --warmup 0 --repeats 1 --order-seed 20261165 --shells-per-octave 2 --slots 64 --verify-every 16 --verify-mod 8 --fallback-limit 64 --warm-cycles 4 --audit-stride 4 --arm v2=v2:C:\Users\Gica\Github_Clones\NOSP-\playground\_output\149_gpu_resident_visibility\full\05_export\T100k_1\seed1337_all.x149net`
- started 2026-11-19T06:21:03+00:00; the command could NOT be launched: C:\Users\Gica\Github_Clones\NOSP-\build-variants\x149\bin\nosp_x149_gpu_visibility.exe: the wrapper's cores 0x30 lie inside --pin-cores 0x30
- mode: enforced; wrapper exit code 3

### Before the run
- collected: 2026-11-19T06:21:03+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.8 % (limit 8 %, provisional); top: claude 4.7 % of a core, ArmouryCrate.UserSessionHelper 2.3 % of a core, CrossDeviceService 1.6 % of a core |
| P6 thermal | PASS | NVIDIA P0 35 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 109.5 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load end 0.1 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| end | 2026-11-19T06:21:07Z | 0.1 % | OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 35.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 1, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P0 35 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P0 35 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001 |

Launcher waits before this run: cooldown_s 1.0, quiet_s 189.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-19T06:20:54.517+00:00 | 2026-11-19T06:21:03.463+00:00 | 8.946 |
| command | 2026-11-19T06:21:03.469+00:00 | 2026-11-19T06:21:03.469+00:00 | 0 |
