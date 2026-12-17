param(
    [string]$PythonPath = "python",
    [string]$EnvFile = ".env.local",
    [int]$Port = 0,
    [string]$DatabasePath = "",
    [string]$RunId = ""
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$EnvPath = if ([System.IO.Path]::IsPathRooted($EnvFile)) {
    $EnvFile
} else {
    Join-Path $ProjectRoot $EnvFile
}

if (-not (Test-Path -LiteralPath $EnvPath -PathType Leaf)) {
    throw "找不到本机运行配置：$EnvPath"
}

foreach ($RawLine in Get-Content -LiteralPath $EnvPath -Encoding UTF8) {
    $Line = $RawLine.Trim()
    if (-not $Line -or $Line.StartsWith("#")) {
        continue
    }
    $Separator = $Line.IndexOf("=")
    if ($Separator -le 0) {
        throw "本机运行配置存在无效行：$RawLine"
    }
    $Name = $Line.Substring(0, $Separator).Trim()
    $Value = $Line.Substring($Separator + 1).Trim()
    [Environment]::SetEnvironmentVariable($Name, $Value, "Process")
}

if (-not $env:DIMAS_DIFY_API_KEY) {
    throw "本机运行配置缺少DIMAS_DIFY_API_KEY"
}
if ($Port -gt 0) {
    $env:DIMAS_API_PORT = "$Port"
}
if ($DatabasePath) {
    $env:DIMAS_DATABASE_PATH = if ([System.IO.Path]::IsPathRooted($DatabasePath)) {
        $DatabasePath
    } else {
        Join-Path $ProjectRoot $DatabasePath
    }
}
if ($RunId) {
    $env:DIMAS_RUN_ID = $RunId
}

Set-Location $ProjectRoot
& $PythonPath -m server.dimas_server.api_cli
exit $LASTEXITCODE
