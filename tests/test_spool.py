import os
import subprocess
from pathlib import Path

import pytest

import spool


def test_only_complete_pdf_and_only_once(tmp_path):
    inbox = spool.Inbox(tmp_path)
    src = tmp_path / spool.PORT_FILE
    src.write_bytes(b"unfinished")
    assert inbox.capture() is None
    src.write_bytes(b"%PDF-1.6\npartial")
    assert inbox.capture() is None
    with src.open("ab") as stream:
        stream.write(b"\n%%EOF\r\n")
        if os.name == "nt":
            stream.flush()
            assert inbox.capture() is None
    a = inbox.capture()
    assert a.is_file() and not src.exists() and inbox.capture() is None
    src.write_bytes(b"%PDF-1.7\nsecond\n%%EOF")
    b = inbox.capture()
    assert b != a and inbox.pending() == [a, b]
    assert b.read_bytes().startswith(b"%PDF-1.7")


@pytest.mark.skipif(os.name != "nt", reason="Windows PowerShell only")
@pytest.mark.parametrize(
    ("action", "state", "code", "calls"),
    [
        ("Install", "empty", 0, "port+ queue+ A4"),
        ("Install", "conflict", 11, ""),
        ("Install", "missing", 14, ""),
        ("Install", "failed", 20, "port+ queue+ A4 queue- port-"),
        ("Remove", "installed", 0, "queue- port-"),
        ("Remove", "busy", 13, ""),
        ("Remove", "conflict", 11, ""),
        ("Remove", "empty", 12, ""),
        ("Check", "empty", 0, ""),
    ],
)
def test_queue_manager_with_fake_cmdlets(tmp_path, action, state, code, calls):
    # Use a private temporary directory and stub every PrintManagement operation.
    script = Path(spool.__file__).with_name("windows.ps1").read_text(encoding="ascii")
    script = script.replace("[Environment]::GetFolderPath('LocalApplicationData')", "$env:A4_TEST_DIR")
    script = script.replace("Import-Module PrintManagement", "")
    script = script.replace("[Security.Principal.WindowsIdentity]::GetCurrent().User.Value", "'S-1-5-21-99'")
    stub = r"""
$script:state = $env:A4_TEST_STATE
function Get-Printer {
    if ($script:state -in 'conflict','busy','installed') {
        $currentDriver = if ($script:state -eq 'conflict') { 'Other printer' } else { $driver }
        [pscustomobject]@{Name=$name; PortName=$port; DriverName=$currentDriver; Comment=$tag; JobCount=[int]($script:state -eq 'busy')}
    }
}
function Get-PrinterPort { if (Get-Printer) { [pscustomobject]@{Name=$port} } }
function Get-PrinterDriver { if ($script:state -ne 'missing') { [pscustomobject]@{Name=$driver} } }
function Get-PrintConfiguration { [pscustomobject]@{PaperSize='A4'} }
function Add-PrinterPort { 'port+' }
function Add-Printer {
    param($Name, $DriverName, $PortName, $Comment, $PermissionSDDL)
    if ($DriverName -ne 'Microsoft Print To PDF' -or $PortName -ne $port -or $Name -ne 'A4 Direct (Bluetooth)') { throw 'guard' }
    'queue+'
}
function Set-PrintConfiguration {
    param($PrinterName, $PaperSize)
    $PaperSize
    if ($script:state -eq 'failed') { throw 'simulated failure' }
}
function Remove-Printer { 'queue-'; $script:state = 'empty' }
function Remove-PrinterPort { 'port-' }
"""
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", f"{stub}\n& {{\n{script}\n}} -Action {action}"],
        env={**os.environ, "A4_TEST_DIR": str(tmp_path), "A4_TEST_STATE": state},
        capture_output=True, timeout=15, check=False,
    )
    assert result.returncode == code, result.stderr
    assert " ".join(result.stdout.decode().split()) == calls
