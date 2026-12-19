# One V2.1T.2-L diagnostic. Rehearse uses only the synthetic demo. Never supply a key on the command line.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('Rehearse','Live')][string]$Mode,
    [long]$OwnerVerifiedUtc = 0,
    [switch]$AllPrivateConditionsVerified
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot
if ($repo -ne 'D:\SYP\Kundali' -or $PSVersionTable.PSVersion.Major -lt 7) { throw 'Wrong host' }
Set-Location $repo
. .\scripts\env.ps1
$demo = 'D:\DevCache\Kundali\academic-demo-v21t2'
$store = 'D:\DevSecrets\Kundali'
$vault = Join-Path $store 'v21t2l'
$owner = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
function Assert-SLCustody([string]$Path) {
    if ((Get-Item -LiteralPath $Path).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Link' }
    $acl = Get-Acl -LiteralPath $Path
    if ($acl.GetOwner([Security.Principal.SecurityIdentifier]).Value -notin @($owner,'S-1-5-18','S-1-5-32-544')) { throw 'Unexpected owner' }
    foreach ($ace in $acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])) {
        if ($ace.AccessControlType -eq 'Allow' -and $ace.IdentityReference.Value -notin @($owner,'S-1-5-18')) { throw 'Unsafe ACL' }
    }
}
Assert-SLCustody $store
if (!(Test-Path -LiteralPath $vault)) { New-Item -ItemType Directory -Path $vault | Out-Null }
Assert-SLCustody $vault
if (Test-Path -LiteralPath "$vault\live") { throw 'Already reserved' }
if (Test-Path -LiteralPath 'backend\.env') { throw 'Unexpected dotenv' }
$base = '6f3d19d0bfcc32ea56f5dd0c94917974334155e0'
$head = git rev-parse HEAD
git -c "gpg.ssh.allowedSignersFile=$demo\allowed-signers" verify-commit $base
if ($LASTEXITCODE) { throw 'Unsigned protocol' }
if ($Mode -eq 'Live') {
    $age = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - $OwnerVerifiedUtc
    if (!$AllPrivateConditionsVerified -or $age -lt 0 -or $age -ge 5400) { throw 'Current private preflight required' }
    if ((git rev-parse HEAD^) -ne $base) { throw 'Wrong parent' }
    git -c "gpg.ssh.allowedSignersFile=$demo\allowed-signers" verify-commit $head
    if ($LASTEXITCODE) { throw 'Unsigned operator' }
    git diff --quiet HEAD --
    if ($LASTEXITCODE -or (git ls-files --others --exclude-standard -- backend scripts)) { throw 'Unexpected source' }
    Assert-SLCustody "$vault\ready"
    Assert-SLCustody "$store\groq-api-key.dpapi"
}
git diff --quiet $base -- backend/app backend/tests/v21t2.py backend/tests/fixtures/v21t2.json docs/architecture/assistant-v21t2.md
if ($LASTEXITCODE) { throw 'Changed protocol' }
Set-Location backend
$env:T2_GATE=$head
$entry = 'import sys,runpy;sys.path.insert(0,"D:/SYP/Kundali/backend");runpy.run_module("tests.v21t2_live",run_name="__main__")'
$action = if ($Mode -eq 'Live') {'live'} else {'offline'}
try {
    & .\.venv\Scripts\python.exe -I -X utf8 -B -u -c $entry $action $head $OwnerVerifiedUtc
    if ($LASTEXITCODE) { throw 'Operator stopped. No retry.' }
} finally {
    Remove-Item Env:T2_GATE
}
