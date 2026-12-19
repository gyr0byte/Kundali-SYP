# One V2.1S.3 diagnostic. Rehearse is credential-free. Never supply a key on the command line.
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
$demo = 'D:\DevCache\Kundali\academic-demo-v21u'
$store = 'D:\DevSecrets\Kundali'
$vault = Join-Path $store 'v21s3'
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
Assert-SLCustody $vault
if (Get-ChildItem -LiteralPath $vault -Force) { throw 'Already reserved' }
$head = git rev-parse HEAD
if ($LASTEXITCODE -or (git rev-parse HEAD^) -ne '63068f4c8e8f22c2dee5c74af0009f3c4133ec55') { throw 'Wrong parent' }
foreach ($rev in @($head,'63068f4c8e8f22c2dee5c74af0009f3c4133ec55','25dd3867bddc473d9043dcd3aba75004a78c380d')) {
    git -c "gpg.ssh.allowedSignersFile=$demo\git-allowed-signers" verify-commit $rev
    if ($LASTEXITCODE) { throw 'Unsigned' }
}
git diff --exit-code --quiet HEAD --
if ($LASTEXITCODE -or (git ls-files --others --exclude-standard -- backend scripts)) { throw 'Unexpected source' }
if ((git diff --name-only HEAD^ HEAD) -join "," -ne "backend/tests/unit/test_v21s3.py,backend/tests/v21s3_live.py,docs/architecture/assistant-v21s3-manifest.json,docs/architecture/assistant-v21s3-protocol.md,scripts/v21s3.ps1") { throw "Scope" }
$env:PYTHONUTF8='1'
$env:PYTHONDONTWRITEBYTECODE='1'
Set-Location backend
$py = '.\.venv\Scripts\python.exe'
$entry = 'import sys,runpy;sys.path.insert(0,"D:/SYP/Kundali/backend");runpy.run_module("tests.v21s3_live",run_name="__main__")'
if ($Mode -eq 'Rehearse') {
    & $py -I -X utf8 -B -u -c $entry rehearse $head
} else {
    $age = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - $OwnerVerifiedUtc
    if (!$AllPrivateConditionsVerified -or $age -lt 0 -or $age -gt 4199) { throw 'Current private preflight required' }
    Assert-SLCustody (Join-Path $store 'v21s3-rehearsal.dpapi')
    Assert-SLCustody (Join-Path $store 'groq-api-key.dpapi')
    $env:KUNDALI_S3_GATE=$head
    try {
        & $py -I -X utf8 -B -u -c $entry operator $head $OwnerVerifiedUtc
    } finally {
        $env:KUNDALI_S3_GATE=$null
    }
}
if ($LASTEXITCODE) { throw 'Operator stopped. No retry.' }
