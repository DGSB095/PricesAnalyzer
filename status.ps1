param([switch]$Demo)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/scripts/compose-common.ps1"
$original = @{ APP_PORT = $env:APP_PORT; DEMO_MODE = $env:DEMO_MODE; DATABASE_PATH = $env:DATABASE_PATH }
Push-Location $PSScriptRoot
try {
    $project = Initialize-ComposeSettings -Demo:$Demo
    $config = Read-ComposeConfig $project
    & docker compose @project ps
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось получить состояние Docker.' }
    $port = $config.services.app.ports[0].published
    try {
        Invoke-RestMethod "http://localhost:$port/api/health" -TimeoutSec 5 | Format-List
    } catch {
        Write-Warning "Приложение на порту $port недоступно."
    }
} finally {
    Restore-ComposeSettings $original
    Pop-Location
}

