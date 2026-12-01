$ErrorActionPreference = 'Stop'
$listen = @(Get-NetTCPConnection -LocalAddress '127.0.0.6' -LocalPort 18971 -State Listen -ErrorAction SilentlyContinue)
if ($listen.Count -eq 0) { Write-Output 'Independent v7 demo is not running.'; exit 0 }
if ($listen.Count -ne 1) { throw 'Unexpected listener count; no process was changed.' }
$listenerProcess = Get-CimInstance Win32_Process -Filter ("ProcessId = " + $listen[0].OwningProcess)
$expectedScript = Join-Path $PSScriptRoot 'frozen-formula-demo-v7.py'
if (-not $listenerProcess -or -not $listenerProcess.CommandLine -or -not $listenerProcess.CommandLine.Contains($expectedScript) -or -not $listenerProcess.CommandLine.Contains('serve')) { throw 'Listener is not independent v7; no process was changed.' }
Stop-Process -Id $listenerProcess.ProcessId
Write-Output 'Stopped the independent v7 demo listener.'
