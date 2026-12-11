[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet('SaveKey', 'Preview', 'Evaluate', 'Demo')][string]$Action,
    [ValidateSet('Groq', 'Gemini')][string]$Provider,
    [switch]$ReplaceKey,
    [ValidatePattern('\A[0-9a-f]{64}\z')][string]$ApprovedFixtureSha256,
    [ValidateRange(1, 16)][int]$FreeTierCalls = 16,
    [string]$ModelOrder,
    [switch]$ConfirmFreeTier,
    [switch]$ConfirmGroqZdr,
    [switch]$AcceptGeminiUnpaidTerms,
    [switch]$Comparison,
    [switch]$Study,
    [switch]$AuthorizeStudy,
    [string]$Output
)

$ErrorActionPreference = 'Stop'
$store = 'D:\DevSecrets\Kundali'
$repo = Split-Path $PSScriptRoot -Parent
if ($Comparison -and $Action -ne 'Evaluate') { throw 'Comparison requires Evaluate.' }
if ($Study -and ($Comparison -or $Action -notin @('Evaluate','Demo'))) {
    throw 'Study requires Evaluate or Demo and a separate authorization.'
}
if ($Study -ne $AuthorizeStudy) { throw 'Supply -Study and -AuthorizeStudy together after approval.' }
if ($Action -eq 'SaveKey') {
    if (-not $Provider) { throw 'Select Groq or Gemini.' }
    [void][IO.Directory]::CreateDirectory($store)
    $path = Join-Path $store ($Provider.ToLowerInvariant() + '-api-key.dpapi')
    if ((Test-Path -LiteralPath $path) -and -not $ReplaceKey) {
        throw 'A protected key already exists. Use it or explicitly choose -ReplaceKey.'
    }
    $secure = Read-Host "Enter the $Provider API key" -AsSecureString
    try {
        if ($secure.Length -eq 0) { throw 'An API key is required.' }
        [IO.File]::WriteAllText($path, (ConvertFrom-SecureString -SecureString $secure))
    } finally {
        $secure.Dispose()
    }
    Write-Host "Saved the $Provider key for this Windows account."
    return
}

. (Join-Path $PSScriptRoot 'env.ps1')
$start = [Diagnostics.ProcessStartInfo]::new()
$start.UseShellExecute = $false
$names = @(
    'GROQ_API_KEY', 'GEMINI_API_KEY', 'HOSTED_ASSISTANT_DEMO_ENABLED',
    'HOSTED_ASSISTANT_FIXTURE_SHA256', 'HOSTED_ASSISTANT_FREE_TIER_CALLS',
    'HOSTED_ASSISTANT_MODEL_ORDER', 'HOSTED_ASSISTANT_GROQ_ZDR_CONFIRMED',
    'HOSTED_ASSISTANT_GEMINI_UNPAID_TERMS_ACCEPTED'
    'HOSTED_ASSISTANT_STUDY_SHA256'
    'HOSTED_ASSISTANT_STUDY_AUTHORIZED'
)
foreach ($name in $names) { $start.EnvironmentVariables.Remove($name) }

if ($Action -ne 'Preview') {
    $pin = 'b5670f5f109b0e2e87b22a9f5d9f9004cd289b58620d3268b87a536ed4df303e'
    if ($Study) {
        $pin = '3356d17c6ab91dbc4059f57fbb9920c537b37a71b7d4ce82a77e77b3964efe09'
        if ($FreeTierCalls -ne 16 -or $ModelOrder -match ',') {
            throw 'A study run requires one model and a sixteen-probe allocation.'
        }
    }
    if (-not $ConfirmFreeTier -or $ApprovedFixtureSha256 -cne $pin -or
        $ModelOrder -cnotmatch '\A[a-z0-9.,:/_+-]{1,600}\z') {
        throw 'Provide the approved fixture digest, free-tier confirmation and per-model order.'
    }
    if ($Study) {
        $start.EnvironmentVariables['HOSTED_ASSISTANT_STUDY_SHA256'] = $pin
        $start.EnvironmentVariables['HOSTED_ASSISTANT_STUDY_AUTHORIZED'] = 'true'
    } else {
        $start.EnvironmentVariables['HOSTED_ASSISTANT_FIXTURE_SHA256'] = $pin
    }
    $start.EnvironmentVariables['HOSTED_ASSISTANT_FREE_TIER_CALLS'] = [string]$FreeTierCalls
    $start.EnvironmentVariables['HOSTED_ASSISTANT_MODEL_ORDER'] = $ModelOrder
    $start.EnvironmentVariables['HOSTED_ASSISTANT_GROQ_ZDR_CONFIRMED'] = ([bool]$ConfirmGroqZdr).ToString().ToLowerInvariant()
    $start.EnvironmentVariables['HOSTED_ASSISTANT_GEMINI_UNPAID_TERMS_ACCEPTED'] = ([bool]$AcceptGeminiUnpaidTerms).ToString().ToLowerInvariant()
}

if ($Action -eq 'Evaluate') {
    if (-not $Output) { throw 'Choose a new D: JSON report path.' }
    $path = [IO.Path]::GetFullPath($Output)
    if ($path -notlike 'D:\*.json' -or $path.Contains('"')) { throw 'Choose a new D: JSON report path.' }
    $start.FileName = Join-Path $repo 'backend\.venv\Scripts\python.exe'
    $start.WorkingDirectory = Join-Path $repo 'backend'
    $start.Arguments = '-B -m app.ai.evaluate_hosted_assistant --live --output "' + $path + '"'
    if ($Comparison) { $start.Arguments += ' --comparison' }
    if ($Study) { $start.Arguments += ' --study' }
} else {
    $start.FileName = Join-Path $PSHOME 'powershell.exe'
    $start.WorkingDirectory = $repo
    $start.Arguments = '-NoProfile -File "' + (Join-Path $PSScriptRoot 'academic-demo.ps1') + '" Start -Legacy'
    $start.EnvironmentVariables['HOSTED_ASSISTANT_DEMO_ENABLED'] = 'true'
}

$child = $null
try {
    if ($Action -ne 'Preview') {
        $providers = @{ groq = [bool]$ConfirmGroqZdr; gemini = [bool]$AcceptGeminiUnpaidTerms }
        foreach ($id in $providers.Keys) {
            if (-not $providers[$id] -or $ModelOrder -cnotmatch "(^|,)${id}:") { continue }
            $path = Join-Path $store ($id + '-api-key.dpapi')
            if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { continue }
            $secure = $null
            $buffer = [IntPtr]::Zero
            try {
                $secure = ConvertTo-SecureString -String ([IO.File]::ReadAllText($path).TrimEnd())
                $buffer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
                $start.EnvironmentVariables[$id.ToUpperInvariant() + '_API_KEY'] = (
                    [Runtime.InteropServices.Marshal]::PtrToStringBSTR($buffer)
                )
            } catch {
                throw "Unable to load the protected $id API key for this Windows account."
            } finally {
                if ($buffer -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($buffer) }
                if ($null -ne $secure) { $secure.Dispose() }
            }
        }
    }
    $child = [Diagnostics.Process]::Start($start)
} finally {
    $start.EnvironmentVariables.Remove('GROQ_API_KEY')
    $start.EnvironmentVariables.Remove('GEMINI_API_KEY')
}
try {
    while (-not $child.WaitForExit(500)) {}
    if ($child.ExitCode -ne 0) { throw 'Hosted Assistant command failed.' }
} finally {
    $child.Dispose()
}
