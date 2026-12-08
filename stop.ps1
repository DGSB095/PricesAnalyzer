param([switch]$Demo)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/scripts/compose-common.ps1"
$original = @{ APP_PORT = $env:APP_PORT; DEMO_MODE = $env:DEMO_MODE; DATABASE_PATH = $env:DATABASE_PATH }
Push-Location $PSScriptRoot
try {
    $project = Initialize-ComposeSettings -Demo:$Demo
    & docker compose @project stop
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось остановить контейнеры.' }
    Write-Host 'Контейнеры остановлены. База и том сохранены.'
} finally {
    Restore-ComposeSettings $original
    Pop-Location
}

