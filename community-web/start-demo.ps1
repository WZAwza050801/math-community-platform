param(
  [ValidateRange(1, 65535)]
  [int]$Port = 8000,
  [ValidateSet('127.0.0.1', 'localhost')]
  [string]$PublicHost = '127.0.0.1'
)

$ErrorActionPreference = 'Stop'
$workspace = Split-Path -Parent $PSScriptRoot
. (Join-Path $workspace 'enter-community-env.ps1')

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  throw '未找到 uv。请先按 community-web\README.md 恢复 Python 3.12 和 uv。'
}

$listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
$listener.ExclusiveAddressUse = $true
try {
  $listener.Start()
} catch {
  if ($Port -eq 8997) {
    throw '本机端口 8997 已被占用，未改动正在运行的服务。请选择其他空闲端口，例如 start-demo.ps1 -Port 8998。'
  }
  if ($Port -eq 8998) {
    throw '本机端口 8998 已被占用，未改动正在运行的服务。请确认是否已经启动最新版演示，再打开 http://localhost:8998。'
  }
  throw "本机端口 $Port 已被占用，未改动正在运行的服务。可双击 start-demo-8997.cmd 启动另一个本机演示。"
} finally {
  $listener.Stop()
}

$dataDir = Join-Path $env:LOCALAPPDATA 'MathCommunityDemo'
New-Item -ItemType Directory -Force -Path $dataDir | Out-Null
$env:SITE_ENV = 'dev'
$env:DEMO_FIXTURES = '1'
$env:COMMUNITY_DB = Join-Path $dataDir "demo-$Port.sqlite"
$env:SESSION_SECRET = 'dev-only-secret'
$env:PUBLIC_ORIGIN = "http://${PublicHost}:$Port"

Write-Host "数学社区合成数据演示：$env:PUBLIC_ORIGIN"
Write-Host "本机演示数据库：$env:COMMUNITY_DB"
Write-Host '请勿录入真实个人或研究数据。关闭此窗口或按 Ctrl+C 停止服务。'
if ($Port -ne 8000) { Write-Host '小程序默认访问 8000；微信开发者工具开发版可在“我的 - 本机演示连接”切换到本端口。' }

Push-Location $PSScriptRoot
try {
  & uv run --locked uvicorn site_app.main:app --host 127.0.0.1 --port $Port
  if ($LASTEXITCODE -ne 0) { throw "网站进程退出，代码 $LASTEXITCODE。" }
} finally {
  Pop-Location
}
