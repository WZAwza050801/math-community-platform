$ErrorActionPreference = 'Stop'
$listen = @(Get-NetTCPConnection -LocalAddress '127.0.0.4' -LocalPort 18968 -State Listen -ErrorAction SilentlyContinue)
if ($listen.Count -eq 0) { Write-Output 'Separate demo is not running.'; exit 0 }
if ($listen.Count -ne 1) { throw 'Unexpected listener count; no process was changed.' }
$listenerProcess = Get-CimInstance Win32_Process -Filter ("ProcessId = " + $listen[0].OwningProcess)
$expectedScript = Join-Path $PSScriptRoot 'frozen-demo-v4.py'
if (-not $listenerProcess -or -not $listenerProcess.CommandLine -or
    -not $listenerProcess.CommandLine.Contains($expectedScript) -or
    -not $listenerProcess.CommandLine.Contains('serve')) {
    throw 'The listener is not the separate demo; no process was changed.'
}
Stop-Process -Id $listenerProcess.ProcessId
Write-Output 'Stopped the separate demo listener.'
