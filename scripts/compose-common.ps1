function Initialize-ComposeSettings([switch]$Demo) {
    $project = 'pricesanalyzer'
    if ($Demo) {
        $project = 'pricesanalyzer-demo'
        $env:APP_PORT = '8081'
        $env:DEMO_MODE = 'true'
        $env:DATABASE_PATH = '/data/demo.sqlite3'
    }
    return @('-p', $project)
}

function Read-ComposeConfig([string[]]$ComposeProject) {
    $json = & docker compose @ComposeProject config --format json
    if ($LASTEXITCODE -ne 0) { throw 'Проверьте конфигурацию Compose и файл .env.' }
    return ($json | Out-String | ConvertFrom-Json)
}

function Restore-ComposeSettings($Original) {
    foreach ($key in $Original.Keys) {
        [Environment]::SetEnvironmentVariable($key, $Original[$key], 'Process')
    }
}

