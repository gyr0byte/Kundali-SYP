# Dot-source this file in the backend Windows PowerShell session AFTER load-dev-secrets.ps1
# when editorial/knowledge administration endpoints need to be enabled on development.
& {
    param($secretDirectory, $caFile)

    $ErrorActionPreference = 'Stop'
    $phase = 'checking the Windows runtime and CA bundle'
    $editorialPath = Join-Path $secretDirectory 'editorial-db.dpapi'
    $applying = $false
    $editorialValue = $null

    try {
        if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) { throw 'Windows required' }
        $ca = Get-Item -LiteralPath $caFile
        if ($ca.PSIsContainer -or $ca.Length -le 0 -or $ca.FullName -notlike 'D:\*') {
            throw 'Invalid CA file'
        }
        if (-not (Test-Path -LiteralPath $editorialPath -PathType Leaf)) {
            throw 'Editorial credential file missing'
        }

        $phase = 'loading KUNDALI_EDITORIAL_DATABASE_URL'
        $encrypted = [IO.File]::ReadAllText($editorialPath).TrimEnd()
        if ([string]::IsNullOrWhiteSpace($encrypted)) { throw 'Empty editorial credential file' }

        $secure = $null
        $buffer = [IntPtr]::Zero
        try {
            $secure = ConvertTo-SecureString -String $encrypted
            $buffer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
            $editorialValue = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($buffer)
            if ([string]::IsNullOrWhiteSpace($editorialValue) -or
                $editorialValue.Length -gt 8192 -or
                $editorialValue -match '[\x00-\x1f\x7f]') {
                throw 'Invalid editorial credential value'
            }
        } finally {
            if ($buffer -ne [IntPtr]::Zero) {
                [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($buffer)
            }
            if ($null -ne $secure) { $secure.Dispose() }
        }

        $phase = 'validating the direct restricted editorial database URL'
        $editorialRegex = '\Apostgresql(?:\+psycopg)?://kundali_dev_editorial:(?:[A-Za-z0-9._~-]|%[0-9A-Fa-f]{2})+@'
        $editorialRegex += '((?![a-z0-9-]+-pooler\.)[a-z0-9-]+(?:\.[a-z0-9-]+)*\.neon\.tech)(?::(5432))?/'
        $editorialRegex += '((?!kundali_test_)[A-Za-z0-9_-]+)(?:\?(?:sslmode=verify-full(?:&channel_binding=require)?|channel_binding=require(?:&sslmode=verify-full)?))?\z'
        if ($editorialValue -cnotmatch $editorialRegex) { throw 'Editorial role URL required' }

        $edHost = $Matches[1]
        $edPort = if ($Matches[2]) { $Matches[2] } else { '5432' }
        $edDb = $Matches[3]

        $runtimeRaw = [Environment]::GetEnvironmentVariable('DATABASE_URL', 'Process')
        if (-not [string]::IsNullOrWhiteSpace($runtimeRaw)) {
            $phase = 'verifying target parity and distinct role against DATABASE_URL'
            $runtimeRegex = '\Apostgresql(?:\+psycopg)?://([^:@]+):[^@]+@([^:/?]+)(?::([0-9]+))?/([^?]+)'
            if ($runtimeRaw -cnotmatch $runtimeRegex) { throw 'Invalid runtime DATABASE_URL' }
            $rtRole = $Matches[1]
            $rtHost = $Matches[2]
            $rtPort = if ($Matches[3]) { $Matches[3] } else { '5432' }
            $rtDb = $Matches[4]
            if ($rtRole -ceq 'kundali_dev_editorial' -or
                $edHost -cne $rtHost -or
                $edPort -cne $rtPort -or
                $edDb -cne $rtDb) {
                throw 'Editorial and runtime URLs must target the same database with distinct roles'
            }
        }

        $phase = 'setting KUNDALI_EDITORIAL_DATABASE_URL in the backend process'
        $applying = $true
        if ([string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable('KUNDALI_DB_CA_FILE', 'Process'))) {
            [Environment]::SetEnvironmentVariable('KUNDALI_DB_CA_FILE', $ca.FullName, 'Process')
        }
        [Environment]::SetEnvironmentVariable('KUNDALI_EDITORIAL_DATABASE_URL', $editorialValue, 'Process')
    } catch {
        if ($applying) {
            [Environment]::SetEnvironmentVariable('KUNDALI_EDITORIAL_DATABASE_URL', $null, 'Process')
        }
        throw "Kundali editorial credential loading stopped while $phase. Editorial administration remains disabled."
    } finally {
        $editorialValue = $null
    }
} 'D:\DevSecrets\Kundali' 'D:\DevCache\Certificates\cacert.pem'
