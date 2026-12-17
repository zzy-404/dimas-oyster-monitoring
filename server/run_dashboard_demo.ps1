param(
    [string]$PythonPath = "python",
    [int]$Port = 8000,
    [switch]$RebuildDemo
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$DatabasePath = Join-Path $ProjectRoot "data\dashboard-demo.sqlite3"
$LogPath = Join-Path $ProjectRoot "data\dashboard-api.log"

Set-Location $ProjectRoot

if ($RebuildDemo -or -not (Test-Path -LiteralPath $DatabasePath)) {
    $Arguments = @(
        "-m", "server.dimas_server.demo_cli",
        "--database", $DatabasePath,
        "--run-id", "software_demo_001"
    )
    if ($RebuildDemo) {
        $Arguments += "--replace"
    }
    & $PythonPath @Arguments
}

$env:DIMAS_DATABASE_PATH = $DatabasePath
$env:DIMAS_RUN_ID = "software_demo_001"
$env:DIMAS_TANK_ID = "tank01"
$env:DIMAS_API_HOST = "127.0.0.1"
$env:DIMAS_API_PORT = "$Port"
Remove-Item Env:DIMAS_DIFY_API_KEY -ErrorAction SilentlyContinue

$ErrorActionPreference = "Continue"
& $PythonPath -m server.dimas_server.api_cli >> $LogPath 2>&1
