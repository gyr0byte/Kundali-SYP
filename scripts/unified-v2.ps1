[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Start','Stop','Status','Credential')][string]$Action,
    [ValidateSet('admin','astrologer','user')][string]$Account = 'user',
    [switch]$VerifyRestore,
    [switch]$Synthetic
)
$ErrorActionPreference = 'Stop'
$root = 'D:\DevCache\Kundali\v2k'
$repo = Split-Path $PSScriptRoot
$python = Join-Path $repo 'backend\.venv\Scripts\python.exe'
$runner = Join-Path $PSScriptRoot 'unified_v2.py'
$pointer = Join-Path $root 'active.txt'
function Get-UnifiedSupervisor {
    if (!(Test-Path -LiteralPath $pointer)) { return }
    $name = Get-Content -LiteralPath $pointer -Raw
    if ($name -notmatch '^session-[a-f0-9]{32}$') { throw 'Unrecognized session' }
    $folder = Join-Path $root $name
    $record = Get-Content -LiteralPath "$folder\owner.json" -Raw | ConvertFrom-Json
    $process = Get-Process -Id $record.id -ErrorAction SilentlyContinue
    if (!$process) { return }
    if ($process.StartTime.ToUniversalTime().Ticks.ToString() -ne $record.started -or
        (Split-Path $process.Path -Leaf) -ne 'python.exe') { throw 'Supervisor identity mismatch' }
    return [pscustomobject]@{ Process=$process; Folder=$folder }
}
function Test-UnifiedReady($folder) {
    if ((Test-Path "$folder\stop") -or !(Test-Path -LiteralPath "$folder\ready")) { return $false }
    $ids = Get-Content "$folder\ready" -Raw | ConvertFrom-Json
    foreach ($id in $ids[0..2]) {
        if (!(Get-Process -Id $id -ErrorAction SilentlyContinue)) { return $false }
    }
    return $true
}
$session = Get-UnifiedSupervisor
if ($Action -eq 'Status') {
    if (!$session) { 'Stopped' }
    elseif (Test-UnifiedReady $session.Folder) { 'Ready at http://127.0.0.1:3271/login' }
    else { 'Starting or stopping' }
    return
}
if ($Action -eq 'Stop') {
    if (!$session) { 'Stopped'; return }
    if ($VerifyRestore) { New-Item -ItemType File -Path "$($session.Folder)\verify-restore" -Force | Out-Null }
    New-Item -ItemType File -Path "$($session.Folder)\stop" -Force | Out-Null
    if (!$session.Process.WaitForExit(240000)) { throw 'Shutdown unconfirmed. No forced stop attempted.' }
    if (!(Test-Path "$($session.Folder)\stopped")) { throw 'Check isolated supervisor log' }
    'Stopped'
    return
}
if ($Action -eq 'Credential') {
    if (!$session -or !(Test-UnifiedReady $session.Folder)) { throw 'No ready session' }
    $secure = Get-Content -LiteralPath "$($session.Folder)\$Account.dpapi" | ConvertTo-SecureString
    return [pscredential]::new("demo-$Account@example.com",$secure)
}
if (!$Synthetic -or $session) { throw 'Start requires -Synthetic and no running session' }
if ($repo -ne 'D:\SYP\Kundali' -or (Test-Path "$repo\backend\.env")) { throw 'Unexpected checkout or environment file' }
. "$PSScriptRoot\env.ps1"
New-Item -ItemType Directory -Force -Path $root | Out-Null
$env:TEMP=$env:TMP=$env:XDG_CACHE_HOME=$root
$env:PYTHONDONTWRITEBYTECODE='1'
$folder = Join-Path $root ('session-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $folder | Out-Null
$secrets = @{}
try {
    foreach ($role in 'user','admin','astrologer') {
        $bytes = [byte[]]::new(32)
        [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
        $secrets[$role] = [Convert]::ToBase64String($bytes)+'aA1!'
        ConvertTo-SecureString $secrets[$role] -AsPlainText -Force | ConvertFrom-SecureString |
            Set-Content -LiteralPath "$folder\$role.dpapi"
    }
    $env:V2K_ACCOUNTS = $secrets | ConvertTo-Json -Compress
    $process = Start-Process -FilePath $python -ArgumentList @('-B','-u',$runner,$folder) -PassThru -WindowStyle Hidden -WorkingDirectory "$repo\backend" -RedirectStandardOutput "$folder\service.log" -RedirectStandardError "$folder\errors.log"
} finally {
    $env:V2K_ACCOUNTS = $null
    $secrets.Clear()
}
@{id=$process.Id;started=$process.StartTime.ToUniversalTime().Ticks.ToString()} | ConvertTo-Json | Set-Content "$folder\owner.json"
Set-Content -LiteralPath $pointer -Value (Split-Path $folder -Leaf) -NoNewline
for ($i=0; $i -lt 900; $i++) {
    if ($process.HasExited) { throw "Startup failed. Check $folder\service.log" }
    if (Test-UnifiedReady $folder) { 'Ready at http://127.0.0.1:3271/login'; return }
    Start-Sleep -Seconds 1
}
New-Item -ItemType File -Path "$folder\stop" -Force | Out-Null
throw 'Startup timed out. Shutdown requested.'
