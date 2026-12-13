param(
    [switch]$IncludeSonar
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

docker build `
    --file (Join-Path $repoRoot "sandbox/python/Dockerfile") `
    --tag codepulseai/test-python:local `
    (Join-Path $repoRoot "sandbox")
if ($LASTEXITCODE -ne 0) { throw "La construction de l'image Python sandbox a échoué." }

docker build `
    --file (Join-Path $repoRoot "sandbox/node/Dockerfile") `
    --tag codepulseai/test-node:local `
    (Join-Path $repoRoot "sandbox")
if ($LASTEXITCODE -ne 0) { throw "La construction de l'image Node sandbox a échoué." }

if ($IncludeSonar) {
    docker build `
        --file (Join-Path $repoRoot "sandbox/sonar/Dockerfile") `
        --tag codepulseai/sonar-scanner:local `
        (Join-Path $repoRoot "sandbox")
    if ($LASTEXITCODE -ne 0) { throw "La construction de l'image Sonar sandbox a échoué." }
}

Write-Host "Images sandbox construites : codepulseai/test-python:local et codepulseai/test-node:local"
if ($IncludeSonar) { Write-Host "Image sandbox construite : codepulseai/sonar-scanner:local" }
