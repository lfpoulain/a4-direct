param(
    [ValidateSet('Check', 'Install', 'Remove')] [string] $Action = 'Check',
    [string] $ExpectedProfile
)
$ErrorActionPreference = 'Stop'
$name = 'A4 Direct (Bluetooth)'
$driver = 'Microsoft Print To PDF'
$tag = 'A4 Direct - Fichero 6181 - v1'
$profilePath = [Environment]::GetFolderPath('LocalApplicationData')
if (!$profilePath -or ($ExpectedProfile -and ($profilePath -ne $ExpectedProfile))) { exit 10 }
$directory = Join-Path $profilePath 'A4 Direct'
$port = Join-Path $directory 'reception.pdf'

try {
    Import-Module PrintManagement
    $queue = Get-Printer | Where-Object { $_.Name -eq $name }
    if ($queue -and ($queue.PortName -ne $port -or $queue.DriverName -ne $driver -or $queue.Comment -ne $tag)) {
        exit 11
    }
    $localPort = Get-PrinterPort | Where-Object { $_.Name -eq $port }
    if ($Action -eq 'Remove') {
        if (!$queue) { exit 12 }
        if ($queue.JobCount -gt 0) { exit 13 }
        Remove-Printer -Name $name
        if ($localPort -and !(Get-Printer | Where-Object { $_.PortName -eq $port })) {
            Remove-PrinterPort -InputObject $localPort
        }
        exit 0
    }

    if (!(Get-PrinterDriver | Where-Object { $_.Name -eq $driver })) { exit 14 }
    if ($Action -eq 'Check') { exit 0 }
    if ($queue) { exit 0 }
    if (Get-Printer | Where-Object { $_.PortName -eq $port }) { exit 11 }
    [void][IO.Directory]::CreateDirectory($directory)
    if ((Get-Item -LiteralPath $directory).Attributes -band [IO.FileAttributes]::ReparsePoint) { exit 15 }
    if (Test-Path -LiteralPath $port) { exit 16 }

    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $rights = 'D:P(A;;0xF000C;;;SY)(A;;0xF000C;;;BA)(A;;0x20008;;;' + $sid + ')(A;CIIO;0xF0030;;;CO)'
    $createdPort = $false
    $createdQueue = $false
    try {
        if (!$localPort) {
            Add-PrinterPort -Name $port
            $createdPort = $true
        }
        Add-Printer -Name $name -DriverName $driver -PortName $port -Comment $tag -PermissionSDDL $rights
        $createdQueue = $true
        Set-PrintConfiguration -PrinterName $name -PaperSize A4
        if ((Get-PrintConfiguration -PrinterName $name).PaperSize -ne 'A4') { throw 'A4 unavailable' }
    } catch {
        if ($createdQueue) { Remove-Printer -Name $name -ErrorAction SilentlyContinue }
        if ($createdPort) { Remove-PrinterPort -Name $port -ErrorAction SilentlyContinue }
        throw
    }
    exit 0
} catch {
    Write-Error -ErrorRecord $_ -ErrorAction Continue
    exit 20
}
