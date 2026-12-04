# Alienware Aurora R15 Recovery Runbook (`osts-alienware-aurora-r15`)

This runbook is optimized for **5-minute physical recovery** after an unexpected
disconnect during GPU SFINCS v2.5.0 runs over Tailscale.

---

## 0) Context

- Incident window of interest: **~3:53 PM ET** disconnect (inspect around **3:00–4:30 PM**).
- Primary diagnostic/hardening script:
  `scripts/windows/harden_alienware.ps1`

---

## 1) BIOS checks (at boot, press `F2`)

In BIOS/UEFI settings, verify:

1. **Wake-on-LAN**: `Enabled`
2. **Deep Sleep Control**: `Disabled`
3. **AC Recovery / Restore on Power Loss**: `Power On`

Save changes and boot into Windows.

---

## 2) Run hardening + forensics script (elevated PowerShell)

Open **PowerShell as Administrator** and run:

```powershell
cd <path>\nyc-flood-impact
.\scripts\windows\harden_alienware.ps1 -DryRun
.\scripts\windows\harden_alienware.ps1
```

What it does:

- Collects event forensics (Kernel-Power 41, WHEA, nvlddmkm, BugCheck, Tailscale)
  for the 3:00–4:30 window into:
  `C:\Temp\alienware_crash_report.txt`
- Captures `nvidia-smi` telemetry and enables GPU persistence mode
- Disables sleep/hibernation + PCIe ASPM
- Hardens NIC/WoL power settings, prints MAC + IPv4
- Enforces unattended persistence for Tailscale + OpenSSH (`sshd`)

If needed, customize window/report path:

```powershell
.\scripts\windows\harden_alienware.ps1 `
  -StartTime (Get-Date "2026-12-04T15:00:00") `
  -EndTime   (Get-Date "2026-12-04T16:30:00") `
  -ReportPath "C:\Temp\alienware_crash_report.txt"
```

---

## 3) Check interrupted run state before restarting

### GPU/process sanity

```powershell
nvidia-smi
Get-Process | Where-Object { $_.ProcessName -match "python|sfincs|cuda|tailscale|ssh" } |
  Select-Object ProcessName, Id, CPU, StartTime
```

### Partial outputs

Inspect expected run folders for:

- partial `sfincs_map.nc`
- temporary scratch files
- stale lock files / half-written artifacts

Only clean up files you are sure belong to the interrupted run.

---

## 4) Sync repository state and resume pipeline

```powershell
cd <path>\nyc-flood-impact
git fetch origin
git checkout cursor/sfincs-local-pipeline-80f1
git pull origin cursor/sfincs-local-pipeline-80f1
```

If you need the newer stacked branch with Open Data + viz tooling:

```powershell
git checkout cursor/nyc-open-data-exposure-80f1
git pull origin cursor/nyc-open-data-exposure-80f1
```

---

## 5) Wire real Alienware SFINCS outputs into config

Update `configs/nyc_scenarios.yaml`:

```yaml
data_hooks:
  alienware_sfincs_maps:
    cpu_reference: "D:/.../cpu_baseline/sfincs_map.nc"
    gpu_candidate: "D:/.../gpu_candidate/sfincs_map.nc"
```

Use actual local Windows paths where the resumed run writes `sfincs_map.nc`.

---

## 6) Quick post-recovery validation

1. Confirm Tailscale is reachable remotely.
2. Confirm `sshd` service is running and set to automatic.
3. Confirm no automatic sleep/power-down is configured.
4. Start a short test SFINCS run and verify no disconnect over 10–15 minutes.

If another disconnect occurs, archive:

- `C:\Temp\alienware_crash_report.txt`
- `Event Viewer` exports (System/Application)
- `nvidia-smi -q` output

for deeper root-cause analysis.
