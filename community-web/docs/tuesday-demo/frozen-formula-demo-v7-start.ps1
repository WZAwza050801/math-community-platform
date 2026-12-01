$ErrorActionPreference = 'Stop'
$workspace = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$demo = Join-Path $env:LOCALAPPDATA 'MathCommunityDemo\L184-formula-demo-v7'
if (-not (Test-Path -LiteralPath (Join-Path $demo 'local-credentials.json') -PathType Leaf)) { throw 'The independent v7 demo has not been prepared.' }
$listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Parse('127.0.0.6'), 18971)
try { $listener.Start() } catch { throw '127.0.0.6:18971 is occupied; no process was changed.' } finally { $listener.Stop() }
$python = Join-Path $workspace '_scratch\l184-web-frozen-v7\community-web\.venv\Scripts\python.exe'
$serve = Join-Path $PSScriptRoot 'frozen-formula-demo-v7.py'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-ffff'
$env:PYTHONDONTWRITEBYTECODE='1'
$process = Start-Process -FilePath $python -ArgumentList @('-I', ('"' + $serve + '"'), 'serve') -WorkingDirectory (Join-Path $demo 'code') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $demo "server-$stamp.out.log") -RedirectStandardError (Join-Path $demo "server-$stamp.err.log")
Set-Content -LiteralPath (Join-Path $demo 'server.pid') -Value $process.Id -Encoding Ascii
$ready = $false
for ($attempt = 0; $attempt -lt 80; $attempt++) {
    if ($process.HasExited) { break }
    $socket = [System.Net.Sockets.TcpClient]::new()
    try { $socket.Connect('127.0.0.6',18971); $ready = $true; break } catch { Start-Sleep -Milliseconds 250 } finally { $socket.Dispose() }
}
if (-not $ready) { throw "Independent v7 demo did not start. Inspect server-$stamp.err.log in $demo" }
$connections = @(Get-NetTCPConnection -LocalAddress '127.0.0.6' -LocalPort 18971 -State Listen -ErrorAction SilentlyContinue)
if ($connections.Count -ne 1) { throw 'Could not verify independent v7 listener; no process was changed.' }
$owner = Get-CimInstance Win32_Process -Filter ("ProcessId = " + $connections[0].OwningProcess)
if (-not $owner -or -not $owner.CommandLine -or -not $owner.CommandLine.Contains($serve) -or -not $owner.CommandLine.Contains('serve')) { throw 'Listener is not independent v7; no process was changed.' }
Write-Output 'Started independent local demo: https://127.0.0.6:18971/'
