[CmdletBinding()]
param(
    [switch]$VerifyOnly
)

$ErrorActionPreference = 'Stop'
$revision = '0a68dcd3dad5b4962a78daa930087728292b241d'
$directory = "D:\DevCache\Kundali\models\multilingual-e5-small\$revision"
$source = "https://huggingface.co/intfloat/multilingual-e5-small/resolve/$revision"

# Git blob IDs for ordinary files and LFS SHA-256 for large files at the pinned revision.
$files = [ordered]@{
    'config.json'              = @(655, '60a2a84020f1d74cc53ea9e8c4e91cf4af6c2b68')
    'modules.json'             = @(387, 'ac2039abdf6ff023b27c919bb9675cfe378cb10f')
    'sentence_bert_config.json' = @(57, '4eca68d85ecd3034cf4174d8a4033a75344ea62d')
    '1_Pooling/config.json'    = @(200, 'acbd4014202bf4dbc6c03229bcbeef7c4feafb58')
    'tokenizer_config.json'    = @(443, '059214673d9d6d2ee319411e2ffec8c024b816d5')
    'special_tokens_map.json'  = @(167, 'e0b1d18ecd0ae4ff1d47bd297d910c0cf83e504b')
    'tokenizer.json'           = @(17082730, '0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39')
    'model.safetensors'        = @(470641600, '1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477')
}

function Assert-PinnedFile($path, $bytes, $digest) {
    if ((Get-Item -LiteralPath $path).Length -ne $bytes) {
        throw "Model file length mismatch at $path"
    }
    if ($digest.Length -eq 64) {
        $actual = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
    } else {
        $actual = git hash-object --no-filters -- $path
        if ($LASTEXITCODE -ne 0) { throw "Cannot calculate Git blob ID at $path" }
    }
    if ($actual -ne $digest) { throw "Model file checksum mismatch at $path" }
}

foreach ($name in $files.Keys) {
    $target = Join-Path $directory $name
    $bytes, $digest = $files[$name]
    if ((Test-Path -LiteralPath $target) -or $VerifyOnly) {
        Assert-PinnedFile $target $bytes $digest
        continue
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target) | Out-Null
    $partial = "$target.partial"
    curl.exe -q --fail --silent --show-error --location --proto '=https' --proto-redir '=https' `
        --connect-timeout 15 --retry 2 --max-time 600 --output $partial "$source/$name"
    if ($LASTEXITCODE -ne 0) { throw "Model download failed for $name" }
    Assert-PinnedFile $partial $bytes $digest
    Move-Item -LiteralPath $partial -Destination $target
}

$files.Keys | ForEach-Object {
    $path = Join-Path $directory $_
    [pscustomobject]@{
        File = $_
        Bytes = (Get-Item -LiteralPath $path).Length
        SHA256 = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
    }
} | ConvertTo-Json
