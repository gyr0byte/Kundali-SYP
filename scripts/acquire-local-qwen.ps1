[CmdletBinding()]
param([switch]$VerifyOnly)

$ErrorActionPreference = 'Stop'
$revision = '7d26695454df6de5fbcce2e58681e62dae06ce43'
$name = 'Qwen_Qwen3.5-2B-Q4_K_M.gguf'
$bytes = 1396198496
$sha256 = '57a1085840f497d764a7fc5d346922dbde961efb54cc792ea81d694fd846a1d8'
$directory = "D:\DevCache\Kundali\models\Qwen3.5-2B\$revision"
$target = Join-Path $directory $name

function Assert-PublishedModel($path) {
    if ((Get-Item -LiteralPath $path).Length -ne $bytes -or
        (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $sha256) {
        throw 'Qwen GGUF does not match the published Hugging Face LFS metadata.'
    }
}

if ($VerifyOnly -or (Test-Path -LiteralPath $target)) {
    Assert-PublishedModel $target
} else {
    New-Item -ItemType Directory -Path $directory -Force | Out-Null
    $partial = "$target.partial"
    $source = "https://huggingface.co/bartowski/Qwen_Qwen3.5-2B-GGUF/resolve/$revision/$name"
    curl.exe -q --fail --silent --show-error --location --proto '=https' --proto-redir '=https' `
        --connect-timeout 20 --max-time 1200 --continue-at - --output $partial $source
    if ($LASTEXITCODE -ne 0) { throw "Pinned Qwen download failed (curl $LASTEXITCODE)." }
    Assert-PublishedModel $partial
    Move-Item -LiteralPath $partial -Destination $target
}

[pscustomobject]@{ Path = $target; Bytes = $bytes; SHA256 = $sha256; License = 'Apache-2.0' }
