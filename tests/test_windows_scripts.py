from __future__ import annotations

import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PS1 = ROOT / "scripts" / "windows" / "harden_alienware.ps1"
RUNBOOK = ROOT / "docs" / "ALIENWARE_RECOVERY.md"


def _balanced_pairs(text: str, left: str, right: str) -> bool:
    depth = 0
    for ch in text:
        if ch == left:
            depth += 1
        elif ch == right:
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def test_windows_hardening_script_exists_and_utf8():
    assert PS1.exists(), PS1
    data = PS1.read_bytes()
    text = data.decode("utf-8")
    assert text.strip()
    assert "#Requires -RunAsAdministrator" in text
    assert "[CmdletBinding(" in text
    assert "param(" in text
    assert "DryRun" in text
    assert "SupportsShouldProcess" in text


def test_windows_hardening_script_structure_and_key_cmdlets():
    text = PS1.read_text(encoding="utf-8")
    assert _balanced_pairs(text, "{", "}")
    # Parentheses appear heavily inside strings; rely on the PowerShell parser
    # test (when pwsh exists) for full syntax validation.

    required_snippets = [
        "Get-WinEvent",
        "Kernel-Power",
        "WHEA-Logger",
        "nvlddmkm",
        "BugCheck",
        "nvidia-smi",
        "-pm 1",
        "powercfg /change standby-timeout-ac 0",
        "powercfg /change hibernate-timeout-ac 0",
        "powercfg /h off",
        "SUB_PCIEXPRESS ASPM",
        "Get-NetAdapter",
        "Set-NetAdapterPowerManagement",
        "WakeOnMagicPacket",
        "tailscale set --unattended",
        "Set-Service -Name \"sshd\" -StartupType Automatic",
        "sc.exe failure",
        "C:\\Temp\\alienware_crash_report.txt",
    ]
    for snippet in required_snippets:
        assert snippet in text, f"Missing snippet: {snippet}"


def test_powershell_parser_if_available():
    # Optional validation on macOS/Linux when pwsh is installed.
    if subprocess.run(["bash", "-lc", "command -v pwsh"], capture_output=True).returncode != 0:
        return
    cmd = [
        "pwsh",
        "-NoProfile",
        "-Command",
        (
            "$null = [System.Management.Automation.Language.Parser]::ParseFile("
            f"'{PS1.as_posix()}', [ref]$null, [ref]$errs); "
            "if ($errs.Count -gt 0) { $errs | Format-Table | Out-String | Write-Output; exit 1 }"
        ),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr


def test_recovery_runbook_non_empty_and_contains_required_steps():
    assert RUNBOOK.exists(), RUNBOOK
    text = RUNBOOK.read_text(encoding="utf-8")
    assert len(text.strip()) > 400
    for snippet in [
        "Wake-on-LAN",
        "Deep Sleep Control",
        "Restore on Power Loss",
        "harden_alienware.ps1",
        "C:\\Temp\\alienware_crash_report.txt",
        "git fetch origin",
        "configs/nyc_scenarios.yaml",
        "data_hooks",
        "alienware_sfincs_maps",
        "sfincs_map.nc",
    ]:
        assert snippet in text, f"Missing runbook snippet: {snippet}"
