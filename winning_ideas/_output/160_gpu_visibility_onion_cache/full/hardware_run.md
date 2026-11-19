# Measured run: VALID

- command: `cmd /c call C:\Users\Gica\Github_Clones\NOSP-\playground\160_gpu_visibility_onion_cache\run_all.bat`
- started 2026-11-19T00:17:21+00:00, ended 2026-11-19T01:01:55+00:00, 2674 s; command exit code 0
- mode: record-only; wrapper exit code 0

### Before the run
- collected: 2026-11-19T00:17:21+00:00
- CPU: AMD Ryzen 9 5900HS with Radeon Graphics (8 cores / 16 threads); RAM 31.4 GB
- OS: Microsoft Windows 11 Pro 10.0.26200
- GPUs: Meta Virtual Monitor (driver 11.1.45.729); NVIDIA GeForce RTX 3080 Laptop GPU (driver 32.0.16.1088); AMD Radeon(TM) Graphics (driver 31.0.21924.61)
- power: BatteryStatus 2; plan Turbo

| Check | Status | Detail |
|---|---|---|
| P1 machine | PASS | amd-5900hs-laptop (AMD Ryzen 9 5900HS with Radeon Graphics) |
| P2 gpu | WARN | hybrid machine (NVIDIA GeForce RTX 3080 Laptop GPU, AMD Radeon(TM) Graphics): pass --expect-gpu and check the report's renderer line |
| P3 power | PASS | AC (BatteryStatus 2); plan Turbo = registry |
| P4 load | PASS | foreign CPU load 0.4 % (limit 8 %, provisional); top: claude 6.2 % of a core, RadeonSoftware 0.8 % of a core |
| P6 thermal | PASS | NVIDIA P0 32 C 1245 MHz of 2100 MHz, reasons 0x0000000000000001; CPU performance 104.8 % of base, CPU temperature unreadable (needs admin) |

### During the run

| Check | Status | Detail |
|---|---|---|
| P4 load (during) | PASS | foreign load during #1 0.4 % / during #2 0.4 % / during #3 0.2 % / during #4 0.4 % / during #5 0.2 % / during #6 0.3 % / during #7 0.2 % / during #8 0.4 % / during #9 0.6 % / during #10 0.1 % / during #11 0.6 % / during #12 0.4 % / during #13 0.6 % / during #14 0.5 % / during #15 0.3 % / during #16 1.1 % / during #17 0.1 % / during #18 0.2 % / during #19 0.2 % / during #20 0 % / during #21 0.2 % / end 0.5 % (limit 8 %) |

| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |
|---|---|---|---|---|---|---|
| during #1 | 2026-11-19T00:19:25Z | 0.4 % | explorer 1.6 % of a core, claude 0.8 % of a core, tailscale-ipn 0.8 % of a core | 43.0 | 1245.0 | 0x0000000000000001 |
| during #2 | 2026-11-19T00:21:28Z | 0.4 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core, claude 0.8 % of a core | 51.0 | 1830.0 | 0x0000000000000000 |
| during #3 | 2026-11-19T00:23:31Z | 0.2 % | explorer 0.8 % of a core, RadeonSoftware 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #4 | 2026-11-19T00:25:35Z | 0.4 % | claude 2.3 % of a core, ArmouryCrate.UserSessionHelper 1.5 % of a core, PowerToys.PowerLauncher 0.8 % of a core | 48.0 | 1830.0 | 0x0000000000000000 |
| during #5 | 2026-11-19T00:27:38Z | 0.2 % | claude 0.8 % of a core, OVRServer_x64 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 51.0 | 1830.0 | 0x0000000000000000 |
| during #6 | 2026-11-19T00:29:42Z | 0.3 % | ArmouryCrate.UserSessionHelper 1.6 % of a core, RadeonSoftware 0.8 % of a core, StartMenuExperienceHost 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #7 | 2026-11-19T00:31:45Z | 0.2 % | explorer 0.8 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 50.0 | 1830.0 | 0x0000000000000000 |
| during #8 | 2026-11-19T00:33:49Z | 0.4 % | claude 2.3 % of a core, ArmouryCrate.DenoiseAI 1.6 % of a core, RadeonSoftware 0.8 % of a core | 53.0 | 1830.0 | 0x0000000000000000 |
| during #9 | 2026-11-19T00:35:52Z | 0.6 % | OneDrive.Sync.Service 2.3 % of a core, CrossDeviceService 2.3 % of a core, MSPCManagerService 1.6 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #10 | 2026-11-19T00:37:56Z | 0.1 % | RuntimeBroker 0.8 % of a core, claude 0.8 % of a core, claude 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #11 | 2026-11-19T00:39:59Z | 0.6 % | claude 3.9 % of a core, AcPowerNotification 2.3 % of a core, MSPCManagerService 0.8 % of a core | 50.0 | 1830.0 | 0x0000000000000000 |
| during #12 | 2026-11-19T00:42:03Z | 0.4 % | claude 2.3 % of a core, explorer 1.6 % of a core, SpotifyLauncher 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #13 | 2026-11-19T00:44:06Z | 0.6 % | syncthing 2.3 % of a core, CrossDeviceService 2.3 % of a core, claude 2.3 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #14 | 2026-11-19T00:46:09Z | 0.5 % | AcPowerNotification 3.9 % of a core, claude 3.1 % of a core, SpotifyLauncher 0.8 % of a core | 54.0 | 1830.0 | 0x0000000000000000 |
| during #15 | 2026-11-19T00:48:13Z | 0.3 % | claude 3.1 % of a core, claude 0.8 % of a core, ArmouryCrate.UserSessionHelper 0.8 % of a core | 57.0 | 1830.0 | 0x0000000000000000 |
| during #16 | 2026-11-19T00:50:16Z | 1.1 % | explorer 3.1 % of a core, ArmouryCrate.UserSessionHelper 3.1 % of a core, RuntimeBroker 2.3 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #17 | 2026-11-19T00:52:20Z | 0.1 % | RadeonSoftware 0.8 % of a core, ArmouryCrate.DenoiseAI 0.8 % of a core | 55.0 | 1830.0 | 0x0000000000000000 |
| during #18 | 2026-11-19T00:54:23Z | 0.2 % | claude 2.3 % of a core, PowerToys.ColorPickerUI 0.8 % of a core, AUEPMaster 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #19 | 2026-11-19T00:56:27Z | 0.2 % | ArmouryCrate.DenoiseAI 1.5 % of a core, PowerToys.ColorPickerUI 0.8 % of a core, explorer 0.8 % of a core | 59.0 | 1830.0 | 0x0000000000000000 |
| during #20 | 2026-11-19T00:58:30Z | 0 % | SpotifyLauncher 0.8 % of a core | 56.0 | 1830.0 | 0x0000000000000000 |
| during #21 | 2026-11-19T01:00:34Z | 0.2 % | ArmouryCrate.UserSessionHelper 1.5 % of a core, OVRServer_x64 0.8 % of a core, claude 0.8 % of a core | 51.0 | 1830.0 | 0x0000000000000000 |
| end | 2026-11-19T01:01:54Z | 0.5 % | claude 3.1 % of a core, sihost 1.5 % of a core, RemoteDesktopCompanion 0.8 % of a core | 53.0 | 1245.0 | 0x0000000000000001 |

GPU readings from: nvml ({'nvml': 22, 'nvidia-smi': 0, 'none': 0})

NVIDIA after the run: P8 39 C 210 MHz of 2100 MHz, reasons 0x0000000000000001

| Check | Status | Detail |
|---|---|---|
| P6 thermal (after run) | PASS | NVIDIA P8 39 C 210 MHz of 2100 MHz, reasons 0x0000000000000001 |

### Thermal pauses

Guard on: pause at or above 78 C, resume below 47 C; 0 pause(s), 0 s paused (never timed; a paused run is not INVALID by itself).

Pinned: child_affinity_mask 0x30, child_priority HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege), wrapper_affinity_mask 0xffcf, wrapper_affinity_before 0xffff

Launcher waits before this run: cooldown_s 1.0, quiet_s 188.0

| Box | Start UTC | End UTC | Seconds |
|---|---|---|---|
| preflight | 2026-11-19T00:17:13.205+00:00 | 2026-11-19T00:17:21.680+00:00 | 8.476 |
| command | 2026-11-19T00:17:21.687+00:00 | 2026-11-19T01:01:51.504+00:00 | 2669.82 |
