param(
    [ValidateSet('Start', 'Stop', 'Password', 'Transit')][string]$Action = 'Start',
    [ValidateSet('user', 'astrologer', 'reviewer', 'admin', 'editor')][string]$Role = 'user',
    [switch]$Legacy,
    [switch]$Unified,
    [switch]$Prototype,
    [switch]$Conversation,
    [switch]$Semantic,
    [switch]$MockSelector,
    [switch]$MockComposer
)

$ErrorActionPreference = 'Stop'
if ($MockComposer -and (!$Prototype -or $Action -ne 'Start')) { throw 'Use MockComposer only with Start -Prototype.' }
if ($Action -eq 'Transit' -and (!$Prototype -or $Unified -or $Legacy -or $Semantic -or $Conversation -or $MockSelector)) {
    throw 'Use Transit only with -Prototype.'
}
$repo = Split-Path $PSScriptRoot -Parent
if ($MockSelector -and !$Semantic) { throw 'Only the semantic demo supports a mock.' }
if ($Semantic -and ($Conversation -or $Prototype)) { throw 'Choose one prototype.' }
if ($Semantic) { $Unified = $true }
if ($Conversation -and $Prototype) { throw "Choose one prototype." }
if ($Prototype -or $Conversation) { $Unified = $true }
if ($Legacy -and $Unified) { throw 'Select one demonstration environment.' }
$demo = if ($Semantic) { 'D:\DevCache\Kundali\academic-demo-v21t2' }
        elseif ($Conversation) { 'D:\DevCache\Kundali\academic-demo-v21t1' }
        elseif ($Prototype) { 'D:\DevCache\Kundali\academic-demo-v21u' }
        elseif ($Unified) { 'D:\DevCache\Kundali\academic-demo-unified' }
        elseif ($Legacy) { 'D:\DevCache\Kundali\academic-demo-0017' }
        else { 'D:\DevCache\Kundali\academic-demo-0020' }
if (-not (Test-Path -LiteralPath (Join-Path $demo 'provisioned') -PathType Leaf)) {
    throw 'The dedicated synthetic demo has not been provisioned.'
}
$stopPath = Join-Path $demo 'stop.request'

$protected = (Get-Content -Raw -LiteralPath (Join-Path $demo 'secrets.dpapi')).Trim()
$secret = ConvertTo-SecureString -String $protected
$privateJson = [Net.NetworkCredential]::new('', $secret).Password
if ($Action -eq 'Password') {
    if ($Conversation -or $Semantic) {
        if ($Role -ne 'user') { throw 'This demo uses the synthetic student account.' }
        $student = ConvertTo-SecureString (Get-Content -Raw -LiteralPath (Join-Path $demo 'student.dpapi')).Trim()
        Set-Clipboard -Value ([Net.NetworkCredential]::new('', $student).Password)
        Write-Host 'Paste the password for conversation-lab@example.com into the local login form, then clear the clipboard.'
        return
    }
    $account = ($privateJson | ConvertFrom-Json).accounts.$Role
    if (-not $account) { throw 'Synthetic role credentials are unavailable.' }
    Set-Clipboard -Value $account
    $prefix = if ($Unified) { 'tier1-viva' } elseif ($Legacy) { 'kundali-demo' } else { 'tier1-demo' }
    Write-Host "Copied the password for $prefix-$Role@example.com. Paste it into the local sign-in form, then clear the clipboard."
    return
}

. (Join-Path $PSScriptRoot 'env.ps1')
$launch = [Diagnostics.ProcessStartInfo]::new()
$launch.FileName = Join-Path $repo 'backend\.venv\Scripts\python.exe'
$launch.Arguments = '-B "' + (Join-Path $PSScriptRoot 'academic_demo.py') + '"'
$launch.UseShellExecute = $false
$launch.CreateNoWindow = $true
$launch.RedirectStandardOutput = $true
$launch.RedirectStandardError = $true
if ($Legacy) { $launch.Arguments += ' --legacy' }
if ($Semantic) { $launch.Arguments += ' --semantic' }
elseif ($Conversation) { $launch.Arguments += ' --conversation' }
elseif ($Prototype) { $launch.Arguments += ' --prototype' }
elseif ($Unified) { $launch.Arguments += ' --unified' }
if ($MockSelector) { $launch.Arguments += ' --mock-selector' }
if ($MockComposer) { $launch.Arguments += ' --mock-composer' }
if ($Action -eq 'Transit') {
    $launch.Arguments = '-B "' + (Join-Path $PSScriptRoot 'academic_transit.py') + '"'
    $launch.WorkingDirectory = Join-Path $repo 'backend'
    $launch.EnvironmentVariables.Clear()
    foreach ($key in 'PATH','SystemRoot','WINDIR','SystemDrive','ComSpec','PATHEXT','TEMP','TMP','TMPDIR') {
        $launch.EnvironmentVariables[$key] = [Environment]::GetEnvironmentVariable($key)
    }
    $launch.EnvironmentVariables['KUNDALI_LOCAL_DEMO_PRIVATE'] = (
        $privateJson | ConvertFrom-Json | Select-Object runtime, fernet, oid | ConvertTo-Json -Compress
    )
} elseif ($Action -eq 'Stop') {
    $port = [int]($privateJson | ConvertFrom-Json).port
    if ($Prototype -or $Conversation -or $Semantic) { $port = 56607 }
    $launch.Arguments += " --stop $port"
} else {
    $launch.EnvironmentVariables['KUNDALI_LOCAL_DEMO_PRIVATE'] = (
        $privateJson | ConvertFrom-Json |
        Select-Object port, runtime, editorial, jwt, fernet, oid |
        ConvertTo-Json -Compress
    )
}
$supervisor = [Diagnostics.Process]::Start($launch)
try {
    $launch.EnvironmentVariables.Remove('KUNDALI_LOCAL_DEMO_PRIVATE')
    $privateJson = $null
    $errors = $supervisor.StandardError.ReadToEndAsync()
    while ($true) {
        $line = $supervisor.StandardOutput.ReadLineAsync()
        while (-not $line.Wait(500)) { }
        if ($null -eq $line.Result) { break }
        Write-Host $line.Result
    }
    $supervisor.WaitForExit()
    if ($errors.Result -match '(?m)^Academic demo failed [^\r\n]+') {
        Write-Warning $Matches[0]
    }
    if ($supervisor.ExitCode -ne 0) { throw 'Demo command failed. See the service logs on D:.' }
} finally {
    if ($Action -eq 'Start' -and -not $supervisor.HasExited) {
        [IO.File]::WriteAllText($stopPath, 'stop')
        [void]$supervisor.WaitForExit(100000)
    }
    $supervisor.Dispose()
}
