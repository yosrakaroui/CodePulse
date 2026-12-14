param([switch]$Refresh)

$ErrorActionPreference = "Stop"

$profileName = "codepulse-lab"
$awsDirectory = Join-Path $env:USERPROFILE ".aws"
$credentialsPath = Join-Path $awsDirectory "credentials"
$configPath = Join-Path $awsDirectory "config"

New-Item -ItemType Directory -Path $awsDirectory -Force | Out-Null

if (Test-Path $credentialsPath) {
    $existingCredentials = Get-Content -Path $credentialsPath -Raw
    $credentialPattern = "(?ms)^\[$([regex]::Escape($profileName))\]\r?\n.*?(?=^\[|\z)"
    $hasCredentialProfile = $existingCredentials -match $credentialPattern
    if ($hasCredentialProfile -and -not $Refresh) {
        throw "The AWS profile '$profileName' already exists. Remove or rename it before running this helper."
    }
    $existingCredentials = [regex]::Replace($existingCredentials, $credentialPattern, "").TrimEnd()
}

if (Test-Path $configPath) {
    $existingConfig = Get-Content -Path $configPath -Raw
    $configPattern = "(?ms)^\[profile\s+$([regex]::Escape($profileName))\]\r?\n.*?(?=^\[|\z)"
    $hasConfigProfile = $existingConfig -match $configPattern
    if ($hasConfigProfile -and -not $Refresh) {
        throw "The AWS config profile '$profileName' already exists. Remove or rename it before running this helper."
    }
    $existingConfig = [regex]::Replace($existingConfig, $configPattern, "").TrimEnd()
}

function ConvertFrom-SecureInput {
    param([System.Security.SecureString]$Value)

    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Value)
    try {
        [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
    }
    finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
    }
}

$accessKeyId = Read-Host "AWS access key ID from the Learner Lab"
$secretSecure = Read-Host "AWS secret access key (input hidden)" -AsSecureString
$sessionTokenSecure = Read-Host "AWS session token (input hidden)" -AsSecureString
$accessKeyId = $accessKeyId.Trim()
$secretAccessKey = ConvertFrom-SecureInput $secretSecure
$sessionToken = ConvertFrom-SecureInput $sessionTokenSecure

try {
    if ($accessKeyId -notmatch "^ASIA[A-Z0-9]{16}$") {
        throw "The access key ID does not look like a temporary Learner Lab key. Nothing was written."
    }
    if ($secretAccessKey.Length -lt 30) {
        throw "The secret access key looks incomplete. Nothing was written."
    }
    if ($sessionToken.Length -lt 100) {
        throw "The session token looks incomplete. Copy the entire value from AWS Details. Nothing was written."
    }

    $credentialBlock = "[$profileName]`naws_access_key_id = $accessKeyId`naws_secret_access_key = $secretAccessKey`naws_session_token = $sessionToken`n"
    $configBlock = "[profile $profileName]`nregion = us-east-1`noutput = json`n"

    $credentialText = if ($existingCredentials) { "$existingCredentials`n`n$credentialBlock" } else { $credentialBlock }
    $configText = if ($existingConfig) { "$existingConfig`n`n$configBlock" } else { $configBlock }

    if (Test-Path $credentialsPath) {
        [IO.File]::WriteAllText($credentialsPath, $credentialText, [Text.UTF8Encoding]::new($false))
    }
    else {
        [IO.File]::WriteAllText($credentialsPath, $credentialText, [Text.UTF8Encoding]::new($false))
    }

    if (Test-Path $configPath) {
        [IO.File]::WriteAllText($configPath, $configText, [Text.UTF8Encoding]::new($false))
    }
    else {
        [IO.File]::WriteAllText($configPath, $configText, [Text.UTF8Encoding]::new($false))
    }

    Write-Output "Learner Lab profile saved locally as '$profileName'. No credential values were displayed."
}
finally {
    $accessKeyId = $null
    $secretAccessKey = $null
    $sessionToken = $null
    $credentialText = $null
    $configText = $null
    $existingCredentials = $null
    $existingConfig = $null
    $secretSecure.Dispose()
    $sessionTokenSecure.Dispose()
    [GC]::Collect()
}
