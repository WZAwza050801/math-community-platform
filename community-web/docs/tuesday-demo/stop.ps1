$ErrorActionPreference = 'Stop'
$active = Join-Path $env:LOCALAPPDATA 'MathCommunityDemo\L184-tuesday-demo\active'
$pidFile = Join-Path $active 'server.pid'
if (-not (Test-Path -LiteralPath $pidFile -PathType Leaf)) { throw 'No recorded demo process.' }
$recordedId = [int](Get-Content -LiteralPath $pidFile)
$parent = Get-CimInstance Win32_Process -Filter "ProcessId=$recordedId"
$serve = (Resolve-Path (Join-Path $PSScriptRoot 'serve.py')).Path
if (-not $parent -or -not $parent.CommandLine.Contains($serve) -or -not $parent.CommandLine.Contains($active)) {
    throw 'Recorded process no longer matches this demo; no process was stopped.'
}
$children = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$recordedId" |
    Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine.Contains($serve) -and $_.CommandLine.Contains($active) })
if ($children.Count -ne 1) { throw 'Could not uniquely identify the demo server; no process was stopped.' }
Stop-Process -Id $children[0].ProcessId
Wait-Process -Id $children[0].ProcessId -ErrorAction SilentlyContinue
Write-Output 'Stopped the dedicated demonstration server.'
