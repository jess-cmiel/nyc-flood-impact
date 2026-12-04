#Requires -RunAsAdministrator
[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'Medium')]
param(
    [switch]$DryRun,
    [datetime]$StartTime = (Get-Date -Hour 15 -Minute 0 -Second 0),
    [datetime]$EndTime = (Get-Date -Hour 16 -Minute 30 -Second 0),
    [string]$ReportPath = "C:\Temp\alienware_crash_report.txt"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
if ($DryRun) { $WhatIfPreference = $true }

function Write-Section {
    param([string]$Title)
    Write-Host ""
    Write-Host ("=" * 78) -ForegroundColor DarkCyan
    Write-Host ("[SECTION] {0}" -f $Title) -ForegroundColor Cyan
    Write-Host ("=" * 78) -ForegroundColor DarkCyan
}

function Write-Info {
    param([string]$Message)
    Write-Host ("[INFO] {0}" -f $Message) -ForegroundColor Gray
}

function Write-Ok {
    param([string]$Message)
    Write-Host ("[OK]   {0}" -f $Message) -ForegroundColor Green
}

function Write-WarnMsg {
    param([string]$Message)
    Write-Host ("[WARN] {0}" -f $Message) -ForegroundColor Yellow
}

function Invoke-SafeAction {
    param(
        [string]$Description,
        [scriptblock]$Script
    )
    if ($PSCmdlet.ShouldProcess("localhost", $Description)) {
        & $Script
    }
}

function Set-ServiceAutoRecovery {
    param([Parameter(Mandatory = $true)][string]$ServiceName)
    # Restart on 1st/2nd/3rd failure with 60-second delay.
    Invoke-SafeAction -Description "Configure service recovery for $ServiceName" -Script {
        sc.exe failure $ServiceName reset= 86400 actions= restart/60000/restart/60000/restart/60000 | Out-Null
    }
}

function Resolve-TailscaleExe {
    $candidates = @(
        (Get-Command tailscale -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -ErrorAction SilentlyContinue),
        "$env:ProgramFiles\Tailscale\tailscale.exe",
        "$env:ProgramFiles(x86)\Tailscale\tailscale.exe"
    ) | Where-Object { $_ -and (Test-Path $_) }
    return $candidates | Select-Object -First 1
}

Write-Host "[START] harden_alienware.ps1" -ForegroundColor Magenta
Write-Info ("DryRun mode: {0}" -f [bool]$DryRun)
Write-Info ("Forensics window: {0:u} -> {1:u}" -f $StartTime, $EndTime)

Write-Section "1) Crash & Disconnect Forensics (System/Application + Tailscale)"

$reportDir = Split-Path -Parent $ReportPath
if (-not (Test-Path $reportDir)) {
    Invoke-SafeAction -Description "Create report directory $reportDir" -Script {
        New-Item -ItemType Directory -Path $reportDir -Force | Out-Null
    }
}

$header = @(
    "Alienware Crash & Disconnect Diagnostic Report"
    "Generated: $(Get-Date -Format o)"
    "Computer: $env:COMPUTERNAME"
    "Window: $($StartTime.ToString('o')) -> $($EndTime.ToString('o'))"
    ""
)
Invoke-SafeAction -Description "Initialize crash report at $ReportPath" -Script {
    Set-Content -Path $ReportPath -Value $header -Encoding UTF8
}

$keywords = @("Kernel-Power", "WHEA-Logger", "nvlddmkm", "BugCheck", "Tailscale")

function Add-EventBlock {
    param(
        [string]$Title,
        [array]$Events
    )
    Invoke-SafeAction -Description "Append event block $Title to crash report" -Script {
        Add-Content -Path $ReportPath -Value ("`n=== {0} ===" -f $Title) -Encoding UTF8
        if (-not $Events -or $Events.Count -eq 0) {
            Add-Content -Path $ReportPath -Value "No matching events found." -Encoding UTF8
            return
        }
        $lines = $Events | Select-Object TimeCreated, LogName, ProviderName, Id, LevelDisplayName, Message |
            Format-Table -AutoSize | Out-String -Width 400
        Add-Content -Path $ReportPath -Value $lines -Encoding UTF8
    }
}

try {
    $sysFilter = @{
        LogName   = 'System'
        StartTime = $StartTime
        EndTime   = $EndTime
    }
    $appFilter = @{
        LogName   = 'Application'
        StartTime = $StartTime
        EndTime   = $EndTime
    }
    $systemEvents = Get-WinEvent -FilterHashtable $sysFilter -ErrorAction SilentlyContinue |
        Where-Object {
            $_.LevelDisplayName -in @("Critical", "Error") -or
            $_.Id -eq 41 -or
            $_.ProviderName -in @("Microsoft-Windows-Kernel-Power", "Microsoft-Windows-WHEA-Logger") -or
            ($_.Message -match "nvlddmkm|BugCheck|Tailscale")
        } |
        Sort-Object TimeCreated
    $applicationEvents = Get-WinEvent -FilterHashtable $appFilter -ErrorAction SilentlyContinue |
        Where-Object {
            $_.LevelDisplayName -in @("Critical", "Error") -or
            ($_.Message -match "Tailscale|BugCheck|nvlddmkm")
        } |
        Sort-Object TimeCreated

    $tailscaleEvents = @()
    foreach ($logName in @("System", "Application", "Microsoft-Windows-TaskScheduler/Operational")) {
        $ts = Get-WinEvent -FilterHashtable @{ LogName = $logName; StartTime = $StartTime; EndTime = $EndTime } -ErrorAction SilentlyContinue |
            Where-Object { $_.ProviderName -match "Tailscale" -or $_.Message -match "Tailscale" }
        if ($ts) { $tailscaleEvents += $ts }
    }
    $tailscaleEvents = $tailscaleEvents | Sort-Object TimeCreated -Unique

    Add-EventBlock -Title "System Critical/Error + Kernel-Power/WHEA/nvlddmkm/BugCheck/Tailscale" -Events $systemEvents
    Add-EventBlock -Title "Application Critical/Error + BugCheck/Tailscale/nvlddmkm" -Events $applicationEvents
    Add-EventBlock -Title "Tailscale-specific events (all logs probed)" -Events $tailscaleEvents
    Write-Ok "Crash report generated at $ReportPath"
}
catch {
    Write-WarnMsg ("Forensics query failed: {0}" -f $_.Exception.Message)
}

Write-Section "2) GPU & Thermal Telemetry Check"
try {
    $nvidiaSmi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if (-not $nvidiaSmi) {
        Write-WarnMsg "nvidia-smi not found on PATH; skipping GPU telemetry."
    }
    else {
        $smiPath = $nvidiaSmi.Source
        $query = & $smiPath --query-gpu=name,driver_version,persistence_mode,power.limit,temperature.gpu --format=csv,noheader 2>$null
        if ($query) {
            Write-Info "nvidia-smi telemetry:"
            $query | ForEach-Object { Write-Host ("       {0}" -f $_) -ForegroundColor Gray }
            Invoke-SafeAction -Description "Append nvidia-smi telemetry to crash report" -Script {
                Add-Content -Path $ReportPath -Value "`n=== NVIDIA Telemetry ===" -Encoding UTF8
                Add-Content -Path $ReportPath -Value ($query | Out-String) -Encoding UTF8
            }
        }
        Invoke-SafeAction -Description "Enable NVIDIA persistence mode" -Script {
            & $smiPath -pm 1 | Out-Null
        }
        Write-Ok "Requested NVIDIA persistence mode (-pm 1)."
    }
}
catch {
    Write-WarnMsg ("GPU telemetry/persistence step failed: {0}" -f $_.Exception.Message)
}

Write-Section "3) Zero-Sleep & PCIe Power Hardening"
try {
    $activePlan = (powercfg /GETACTIVESCHEME) 2>&1
    Write-Info ("Current active plan: {0}" -f ($activePlan -join " "))

    $ultimateGuid = "e9a42b02-d5df-448d-aa00-03f14749eb61"
    $highPerfGuid = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"

    $ultimateExists = (powercfg /L) -match $ultimateGuid
    if ($ultimateExists) {
        Invoke-SafeAction -Description "Set active power scheme to Ultimate Performance" -Script { powercfg /S $ultimateGuid | Out-Null }
        Write-Ok "Ultimate Performance plan activated."
    }
    else {
        Invoke-SafeAction -Description "Set active power scheme to High performance" -Script { powercfg /S $highPerfGuid | Out-Null }
        Write-Ok "High Performance plan activated."
    }

    Invoke-SafeAction -Description "Disable monitor/disk/system sleep and hibernation on AC" -Script {
        powercfg /change monitor-timeout-ac 0 | Out-Null
        powercfg /change disk-timeout-ac 0 | Out-Null
        powercfg /change standby-timeout-ac 0 | Out-Null
        powercfg /change hibernate-timeout-ac 0 | Out-Null
        powercfg /h off | Out-Null
    }
    Invoke-SafeAction -Description "Disable PCIe ASPM (Link State Power Management)" -Script {
        powercfg /SETACVALUEINDEX SCHEME_CURRENT SUB_PCIEXPRESS ASPM 0 | Out-Null
        powercfg /SETACTIVE SCHEME_CURRENT | Out-Null
    }
    Write-Ok "Sleep/hibernation and PCIe ASPM hardening applied."
}
catch {
    Write-WarnMsg ("Power hardening step failed: {0}" -f $_.Exception.Message)
}

Write-Section "4) Network Adapter & Wake-on-LAN Hardening"
try {
    $adapters = Get-NetAdapter -Physical -ErrorAction SilentlyContinue |
        Where-Object { $_.Status -in @("Up", "Disconnected") }
    if (-not $adapters) {
        Write-WarnMsg "No physical adapters found."
    }
    foreach ($adapter in $adapters) {
        Write-Info ("Adapter: {0} ({1}) MAC={2}" -f $adapter.Name, $adapter.InterfaceDescription, $adapter.MacAddress)
        $ips = (Get-NetIPAddress -InterfaceIndex $adapter.IfIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object { $_.IPAddress -notlike "169.254.*" }).IPAddress
        if ($ips) { Write-Info ("IPv4: {0}" -f ($ips -join ", ")) }

        Invoke-SafeAction -Description "Disable NIC power-off + enable WakeOnMagicPacket for $($adapter.Name)" -Script {
            try {
                Set-NetAdapterPowerManagement -Name $adapter.Name -AllowComputerToTurnOffDevice Disabled -WakeOnMagicPacket Enabled -ErrorAction Stop
            }
            catch {
                Write-WarnMsg ("Set-NetAdapterPowerManagement failed for {0}: {1}" -f $adapter.Name, $_.Exception.Message)
            }
        }
    }
    Write-Ok "Network adapter hardening processed."
}
catch {
    Write-WarnMsg ("Network hardening step failed: {0}" -f $_.Exception.Message)
}

Write-Section "5) Tailscale & OpenSSH Unattended Persistence"
try {
    $tsExe = Resolve-TailscaleExe
    if ($tsExe) {
        Invoke-SafeAction -Description "Enable Tailscale unattended mode" -Script {
            & $tsExe set --unattended | Out-Null
        }
        Write-Ok "Tailscale unattended mode requested."
    }
    else {
        Write-WarnMsg "tailscale.exe not found; skipped `tailscale set --unattended`."
    }

    Invoke-SafeAction -Description "Set Tailscale service startup to Automatic" -Script {
        Set-Service -Name "Tailscale" -StartupType Automatic -ErrorAction SilentlyContinue
    }
    Set-ServiceAutoRecovery -ServiceName "Tailscale"

    Invoke-SafeAction -Description "Set OpenSSH sshd startup to Automatic" -Script {
        Set-Service -Name "sshd" -StartupType Automatic -ErrorAction SilentlyContinue
    }
    Set-ServiceAutoRecovery -ServiceName "sshd"

    Write-Ok "Service persistence configured for Tailscale + OpenSSH."
}
catch {
    Write-WarnMsg ("Tailscale/OpenSSH persistence step failed: {0}" -f $_.Exception.Message)
}

Write-Section "Summary"
Write-Info ("Crash report path: {0}" -f $ReportPath)
Write-Info "If this run was DryRun, rerun without -DryRun to apply settings."
Write-Host "[DONE] harden_alienware.ps1" -ForegroundColor Magenta
