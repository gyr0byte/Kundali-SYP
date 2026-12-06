[CmdletBinding()]
param(
    [string] $ExpectedHost,
    [string] $ExpectedDatabase,
    [switch] $SelfTest
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root 'backend\.venv\Scripts\python.exe'
$driver = Join-Path $PSScriptRoot 'verify_live_privacy.py'
$browserDriver = Join-Path $PSScriptRoot 'verify_live_privacy_browser.mjs'
$phase = 'configuration'

function New-PrivateDirectory([string] $Parent, [string] $Name) {
    New-Item -ItemType Directory -Force -Path $Parent | Out-Null
    $path = Join-Path $Parent $Name
    New-Item -ItemType Directory -Path $path | Out-Null
    $sid = [Security.Principal.WindowsIdentity]::GetCurrent().User
    $acl = [Security.AccessControl.DirectorySecurity]::new()
    $acl.SetOwner($sid)
    $acl.SetAccessRuleProtection($true, $false)
    $rule = [Security.AccessControl.FileSystemAccessRule]::new(
        $sid, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow'
    )
    $acl.AddAccessRule($rule)
    Set-Acl -LiteralPath $path -AclObject $acl
    $applied = Get-Acl -LiteralPath $path
    $rules = @($applied.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]))
    if (-not $applied.AreAccessRulesProtected -or $rules.Count -ne 1 -or $rules[0].IdentityReference -ne $sid) {
        throw [InvalidOperationException]::new('Private artifact directory ACL failed')
    }
    return $path
}

function Assert-NoLocalScheduler {
    $workers = @(Get-CimInstance Win32_Process -Filter "Name LIKE 'python%.exe'" | Where-Object {
        $_.CommandLine -match '(?i)(-m\s+app\.jobs\.scheduler\b|[/\\]app[/\\]jobs[/\\]scheduler\.py\b)'
    })
    if ($workers.Count -ne 0) { throw [InvalidOperationException]::new('Local scheduler process detected') }
}

try {
    if ($SelfTest) {
        $phase = 'local_handoff_self_test'
        . (Join-Path $PSScriptRoot 'env.ps1')
        # Self-test skips normal runtime loading and both live connections.
        $testRoot = Join-Path $root '.local-privacy-17-4-selftest'
        New-Item -ItemType Directory -Force -Path $testRoot | Out-Null
        $env:TEMP = $testRoot
        $env:TMP = $testRoot
        & $python -B $driver --self-test
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & node $browserDriver --self-test
        exit $LASTEXITCODE
    }
    $phase = 'operator_console'
    if ([Threading.Thread]::CurrentThread.ApartmentState -ne 'STA' -or [Console]::IsInputRedirected) {
        throw [InvalidOperationException]::new('Run in a dedicated interactive STA console')
    }
    if ($ExpectedHost -notmatch '^[a-z0-9.-]+\.neon\.tech$' -or $ExpectedDatabase -notmatch '^[A-Za-z0-9_-]+$') {
        throw [ArgumentException]::new('Provide the independently confirmed direct target parameters')
    }
    $phase = 'repository_baseline'
    if ((& git -C $root rev-parse HEAD) -ne '9365c1559ea6f448bb703fc12306625f3e01356e' -or
        (& git -C $root branch --show-current) -ne 'main') {
        throw [InvalidOperationException]::new('Unexpected repository baseline')
    }
    $phase = 'scheduler_process_preflight'
    Assert-NoLocalScheduler
    $phase = 'private_artifact_setup'
    $nonce = 'run-' + [Guid]::NewGuid().ToString('N')
    $evidence = New-PrivateDirectory 'D:\DevCache\Kundali\17-4' $nonce
    $screenshots = New-PrivateDirectory 'D:\DevCache\kundali-screenshots\17-4-live' $nonce
    $phase = 'normal_runtime_loader'
    . (Join-Path $PSScriptRoot 'load-dev-secrets.ps1')
    $env:TEMP = $evidence
    $env:TMP = $evidence
    $env:TRANSIT_SCHEDULER_ENABLED = 'false'
    $phase = 'operator_driver'
    & $python -B $driver --host $ExpectedHost --database $ExpectedDatabase --artifacts $evidence --shots $screenshots
    $driverExit = $LASTEXITCODE
    $phase = 'scheduler_process_postcheck'
    Assert-NoLocalScheduler
    if ($driverExit -eq 0) { Write-Host 'PASS local scheduler process absent at preflight and postcheck.' }
    exit $driverExit
} catch {
    # Do not print exception text, paths from errors, SQL or environment values.
    [ordered]@{
        phase = $phase
        check = 'powershell_handoff'
        exception = $_.Exception.GetType().Name
        sqlstate = $null
    } | ConvertTo-Json -Compress
    exit 1
} finally {
    foreach ($name in @('DATABASE_URL', 'JWT_SECRET', 'ENCRYPTION_KEY', 'KUNDALI_DB_CA_FILE')) {
        [Environment]::SetEnvironmentVariable($name, $null, 'Process')
    }
}
