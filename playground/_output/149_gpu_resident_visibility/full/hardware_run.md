# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\149_gpu_resident_visibility\run_all.bat`
- started 2026-11-18T23:29:28+00:00, ended 2026-11-19T00:13:54+00:00, 2667 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-18T23:29:28+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 1.7 % (limit 8 %, provisional); top: BackgroundDownload 18.6 % of a core, claude 3.9 % of a core, claude 1.5 % of a core |
| P6 thermal | PASS | NVIDIA P0 34 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 128.5 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 1 % / during #2 1 % / during #3 0.4 % / during #4 0.3 % / during #5 0.2 % / during #6 0.5 % / during #7 0.1 % / during #8 0.3 % / during #9 0.2 % / during #10 0.6 % / during #11 0.5 % / during #12 0 % / during #13 0.2 % / during #14 0.3 % / during #15 0.7 % / during #16 0.3 % / during #17 0.1 % / during #18 0.1 % / during #19 0.6 % / during #20 0.5 % / during #21 0.2 % / end 0.4 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-18T23:31:31Z | 1 % | nvcontainer 5.4 % of a core, claude 3.9 % of a core, RadeonSoftware 1.6 % of a core | 44.0 | 1245.0 | 0x0000000000000001 |
| during #2 | 2026-11-18T23:33:34Z | 1 % | syncthing 5.4 % of a core, claude 4.7 % of a core, CrossDeviceService 3.1 % of a core | 50.0 | 1800.0 | 0x0000000000000000 |
| during #3 | 2026-11-18T23:35:38Z | 0.4 % | ArmouryCrate.DenoiseAI 1.5 % of a core, AcPowerNotification 1.5 % of a core, CrossDeviceService 0.8 % of a core | 50.0 | 1800.0 | 0x0000000000000000 |
| during #4 | 2026-11-18T23:37:41Z | 0.3 % | ArmouryCrate.DenoiseAI 1.5 % of a core, OVRServer_x64 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 49.0 | 1800.0 | 0x0000000000000000 |
| during #5 | 2026-11-18T23:39:45Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, PowerToys.PowerLauncher 0.8 % of a core, claude 0.8 % of a core | 50.0 | 1800.0 | 0x0000000000000000 |
| during #6 | 2026-11-18T23:41:48Z | 0.5 % | ArmouryCrate.DenoiseAI 1.6 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #7 | 2026-11-18T23:43:52Z | 0.1 % | SpotifyLauncher 0.8 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 52.0 | 1830.0 | 0x0000000000000000 |
| during #8 | 2026-11-18T23:45:55Z | 0.3 % | claude 2.3 % of a core, explorer 1.6 % of a core, svchost 0.8 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #9 | 2026-11-18T23:47:59Z | 0.2 % | OVRServer_x64 0.8 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #10 | 2026-11-18T23:50:02Z | 0.6 % | ArmouryCrate.DenoiseAI 2.3 % of a core, claude 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core | 50.0 | 1800.0 | 0x0000000000000000 |
| during #11 | 2026-11-18T23:52:05Z | 0.5 % | ArmouryCrate.DenoiseAI 1.6 % of a core, AcPowerNotification 1.6 % of a core, OVRServer_x64 0.8 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #12 | 2026-11-18T23:54:09Z | 0 % | RadeonSoftware 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #13 | 2026-11-18T23:56:12Z | 0.2 % | claude 1.6 % of a core, AcPowerNotification 1.6 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #14 | 2026-11-18T23:58:16Z | 0.3 % | ArmouryCrate.DenoiseAI 2.3 % of a core, claude 0.8 % of a core, SpotifyLauncher 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #15 | 2026-11-19T00:00:19Z | 0.7 % | RadeonSoftware 1.6 % of a core, claude 1.6 % of a core, ArmouryCrate.UserSessionHelper 1.6 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #16 | 2026-11-19T00:02:23Z | 0.3 % | RadeonSoftware 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core, AcPowerNotification 0.8 % of a core | 61.0 | 1830.0 | 0x0000000000000000 |
| during #17 | 2026-11-19T00:04:26Z | 0.1 % | PowerToys.MouseWithoutBorders 0.8 % of a core, claude 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #18 | 2026-11-19T00:06:30Z | 0.1 % | claude 0.8 % of a core, chrome 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #19 | 2026-11-19T00:08:33Z | 0.6 % | nvcontainer 3.1 % of a core, claude 2.3 % of a core, msedgewebview2 0.8 % of a core | 58.0 | 1830.0 | 0x0000000000000000 |
| during #20 | 2026-11-19T00:10:36Z | 0.5 % | claude 3.1 % of a core, syncthing 1.6 % of a core, RadeonSoftware 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #21 | 2026-11-19T00:12:40Z | 0.2 % | claude 1.5 % of a core, OVRServer_x64 0.8 % of a core, explorer 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| end | 2026-11-19T00:13:54Z | 0.4 % | claude 3.1 % of a core, SpotifyLauncher 0.8 % of a core, claude 0.8 % of a core | 54.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 22, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P8 45 C 210 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P8 45 C 210 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 2.0, quiet_s 189.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-18T23:29:19.517+00:00 | 2026-11-18T23:29:28.035+00:00 | 8.518 |
| command | 2026-11-18T23:29:28.042+00:00 | 2026-11-19T00:13:50.778+00:00 | 2662.74 |
