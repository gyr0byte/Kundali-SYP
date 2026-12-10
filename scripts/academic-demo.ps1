param(
    [ValidateSet('Start', 'Stop', 'Password')][string]$Action = 'Start',
    [ValidateSet('user', 'astrologer', 'admin')][string]$Role = 'user'
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$demo = 'D:\DevCache\Kundali\academic-demo-0017'
if (-not (Test-Path -LiteralPath (Join-Path $demo 'provisioned') -PathType Leaf)) {
    throw 'The dedicated synthetic demo has not been provisioned.'
}
$lockPath = Join-Path $demo 'running.lock'
$stopPath = Join-Path $demo 'stop.request'
if ($Action -eq 'Stop') {
    if (Test-Path -LiteralPath $lockPath) {
        try {
            $lock = [IO.File]::Open($lockPath, 'Open', 'ReadWrite', 'None')
            $lock.Dispose()
            Write-Host 'The demo launcher is stopped.'
            return
        } catch [IO.IOException] {
            [IO.File]::WriteAllText($stopPath, 'stop')
            Write-Host 'Shutdown requested. Wait for the launcher to report that services stopped.'
            return
        }
    }
    Write-Host 'The demo launcher is stopped.'
    return
}

$protected = (Get-Content -Raw -LiteralPath (Join-Path $demo 'secrets.dpapi')).Trim()
$secret = ConvertTo-SecureString -String $protected
$privateJson = [Net.NetworkCredential]::new('', $secret).Password
if ($Action -eq 'Password') {
    $account = ($privateJson | ConvertFrom-Json).accounts.$Role
    if (-not $account) { throw 'Synthetic role credentials are unavailable.' }
    Set-Clipboard -Value $account
    Write-Host "Copied the password for kundali-demo-$Role@example.com. Paste it into the local sign-in form, then clear the clipboard."
    return
}

. (Join-Path $PSScriptRoot 'env.ps1')
$lock = [IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None')
try {
    if (Test-Path -LiteralPath $stopPath) { Remove-Item -LiteralPath $stopPath }
    $launch = [Diagnostics.ProcessStartInfo]::new()
    $launch.FileName = Join-Path $repo 'backend\.venv\Scripts\python.exe'
    $launch.Arguments = '-B "' + (Join-Path $PSScriptRoot 'academic_demo.py') + '"'
    $launch.UseShellExecute = $false
    $launch.EnvironmentVariables['KUNDALI_LOCAL_DEMO_PRIVATE'] = $privateJson
    $supervisor = [Diagnostics.Process]::Start($launch)
    try {
        $launch.EnvironmentVariables.Remove('KUNDALI_LOCAL_DEMO_PRIVATE')
        $privateJson = $null
        while (-not $supervisor.WaitForExit(500)) { }
        if ($supervisor.ExitCode -ne 0) { throw 'Demo launch failed. See the service logs on D:.' }
    } finally {
        if (-not $supervisor.HasExited) {
            [IO.File]::WriteAllText($stopPath, 'stop')
            [void]$supervisor.WaitForExit(45000)
        }
        $supervisor.Dispose()
    }
} finally {
    $lock.Dispose()
}
