$ErrorActionPreference = 'Stop'
$demo = Join-Path $env:LOCALAPPDATA 'MathCommunityDemo\L184-guarded-demo-v1'
$listen = @(Get-NetTCPConnection -LocalAddress '127.0.0.2' -LocalPort 18966 -State Listen -ErrorAction SilentlyContinue)
if ($listen.Count -eq 0) { Write-Output 'Guarded demo is not running.'; exit 0 }
if ($listen.Count -ne 1) { throw 'Unexpected listener count; no process was changed.' }
$listenerProcess = Get-CimInstance Win32_Process -Filter ("ProcessId = " + $listen[0].OwningProcess)
if (-not $listenerProcess -or -not $listenerProcess.CommandLine -or
    -not $listenerProcess.CommandLine.Contains('guarded-demo-serve.py') -or
    -not $listenerProcess.CommandLine.Contains($demo)) {
    throw 'The listener is not the dedicated guarded demo; no process was changed.'
}
Stop-Process -Id $listenerProcess.ProcessId
Write-Output 'Stopped the dedicated guarded demo listener.'
