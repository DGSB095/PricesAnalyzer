param([switch]$Demo, [switch]$OpenBrowser)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/scripts/compose-common.ps1"
$original = @{ APP_PORT = $env:APP_PORT; DEMO_MODE = $env:DEMO_MODE; DATABASE_PATH = $env:DATABASE_PATH }
Push-Location $PSScriptRoot
try {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker не найден. Установите и запустите Docker Desktop.'
    }
    & docker compose version
    if ($LASTEXITCODE -ne 0) { throw 'Расширение Docker Compose недоступно.' }
    & docker info --format '{{.ServerVersion}}'
    if ($LASTEXITCODE -ne 0) { throw 'Движок Docker не запущен. Откройте Docker Desktop и дождитесь готовности.' }
    if (-not (Test-Path .env)) { Copy-Item .env.example .env }
    $project = Initialize-ComposeSettings -Demo:$Demo
    $config = Read-ComposeConfig $project
    $port = $config.services.app.ports[0].published
    $backend = $config.services.backend.environment
    $hostOllama = $env:OLLAMA_HOST_CHECK_URL
    if (-not $hostOllama) {
        $setting = Get-Content .env | Where-Object { $_ -match '^OLLAMA_HOST_CHECK_URL=' } | Select-Object -First 1
        if ($setting) { $hostOllama = ($setting -split '=', 2)[1].Trim().Trim('"').Trim("'") }
        else { $hostOllama = 'http://127.0.0.1:11434' }
    }

    try {
        $models = (Invoke-RestMethod "$($hostOllama.TrimEnd('/'))/api/tags" -TimeoutSec 4).models
        if ($backend.OLLAMA_MODEL -notin @($models | ForEach-Object name)) {
            Write-Warning "В Ollama на хосте отсутствует модель $($backend.OLLAMA_MODEL)."
        }
    } catch {
        Write-Warning 'Ollama на хосте сейчас недоступна. Сохранённые данные можно открыть после запуска.'
    }

    & docker compose @project up --build -d
    if ($LASTEXITCODE -ne 0) { throw 'Compose не запустил приложение. Проверьте сообщения сборки.' }
    $address = "http://localhost:$port"
    $deadline = (Get-Date).AddSeconds(90)
    $state = $null
    while ((Get-Date) -lt $deadline) {
        try {
            $state = Invoke-RestMethod "$address/api/health" -TimeoutSec 5
            if ($state.go -and $state.python -and $state.sqlite -and $state.worker) { break }
        } catch { $state = $null }
        Start-Sleep -Seconds 2
    }
    if (-not ($state.go -and $state.python -and $state.sqlite -and $state.worker)) {
        & docker compose @project ps
        throw 'Компоненты приложения не стали готовы. Проверьте docker compose logs.'
    }
    if ($Demo) {
        & docker compose @project exec -T -e LOG_LEVEL=WARNING backend python -m prices_analyzer.server --db $backend.DATABASE_PATH demo-seed
        if ($LASTEXITCODE -ne 0) { throw 'Не удалось подготовить отдельную учебную базу.' }
    }
    if (-not $state.ollama -or -not $state.qwen) {
        Write-Warning 'Python-контейнер не видит Ollama или модель. Для сбора проверьте адрес хоста и раздел диагностики README.'
    }
    Write-Host "PricesAnalyzer доступен по адресу $address"
    if ($OpenBrowser) { Start-Process $address }
} finally {
    Restore-ComposeSettings $original
    Pop-Location
}

