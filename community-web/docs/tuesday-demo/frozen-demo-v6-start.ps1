$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$demo = Join-Path $env:LOCALAPPDATA 'MathCommunityDemo\L184-guarded-demo-v6'
if (-not (Test-Path -LiteralPath (Join-Path $demo 'local-credentials.json') -PathType Leaf)) {
    throw 'The separate demo has not been prepared.'
}
$prototypePython = Join-Path (Split-Path $project -Parent) '_scratch\l184-prototype-demo-v1\.venv\Scripts\python.exe'
& $prototypePython -I (Join-Path $PSScriptRoot 'frozen-demo-v6-prototype.py') probe
if ($LASTEXITCODE -ne 0) { throw 'Synthetic publication service is unavailable or failed TLS verification.' }
$listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Parse('127.0.0.5'), 18969)
try { $listener.Start() } catch { throw '127.0.0.5:18969 is occupied; no process was changed.' } finally { $listener.Stop() }
$python = Join-Path (Split-Path $project -Parent) '_scratch\l184-web-frozen-v6\community-web\.venv\Scripts\python.exe'
$serve = Join-Path $PSScriptRoot 'frozen-demo-v6.py'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-ffff'
$env:PYTHONDONTWRITEBYTECODE = '1'
$arguments = @('-I', ('"' + $serve + '"'), 'serve')
$process = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory (Join-Path $demo 'code') `
    -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $demo "server-$stamp.out.log") `
    -RedirectStandardError (Join-Path $demo "server-$stamp.err.log")
Set-Content -LiteralPath (Join-Path $demo 'server.pid') -Value $process.Id -Encoding Ascii
$ready = $false
for ($attempt = 0; $attempt -lt 80; $attempt++) {
    if ($process.HasExited) { break }
    $socket = [System.Net.Sockets.TcpClient]::new()
    try { $socket.Connect('127.0.0.5', 18969); $ready = $true; break } catch { Start-Sleep -Milliseconds 250 } finally { $socket.Dispose() }
}
if (-not $ready) { throw "Separate demo did not start. Inspect server-$stamp.err.log in $demo" }
$connections = @(Get-NetTCPConnection -LocalAddress '127.0.0.5' -LocalPort 18969 -State Listen -ErrorAction SilentlyContinue)
if ($connections.Count -ne 1) { throw 'Could not verify the separate demo listener; no process was changed.' }
$owner = Get-CimInstance Win32_Process -Filter ("ProcessId = " + $connections[0].OwningProcess)
if (-not $owner -or -not $owner.CommandLine -or -not $owner.CommandLine.Contains($serve) -or
    -not $owner.CommandLine.Contains('serve')) {
    throw 'The listener is not the separate demo; no process was changed.'
}
Write-Output 'Started the separate local demo: https://127.0.0.5:18969/'
