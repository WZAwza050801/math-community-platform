$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$root = Split-Path $project -Parent
$demo = Join-Path $env:LOCALAPPDATA 'MathCommunityDemo\L184-guarded-demo-v6'
$python = Join-Path $root '_scratch\l184-prototype-demo-v1\.venv\Scripts\python.exe'
$script = Join-Path $PSScriptRoot 'frozen-demo-v6-prototype.py'
if (-not (Test-Path -LiteralPath (Join-Path $demo 'prototype-prepared.json') -PathType Leaf)) { throw 'Synthetic publication is not prepared.' }
& (Join-Path $PSScriptRoot 'frozen-demo-v6-database-start.ps1')
$listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Parse('127.0.0.1'),18970)
try { $listener.Start() } catch { throw '127.0.0.1:18970 is occupied; no process was changed.' } finally { $listener.Stop() }
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-ffff'
$env:PYTHONDONTWRITEBYTECODE = '1'
$process = Start-Process -FilePath $python -ArgumentList @('-I', ('"' + $script + '"'), 'serve') `
    -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $demo "prototype-$stamp.out.log") `
    -RedirectStandardError (Join-Path $demo "prototype-$stamp.err.log")
Set-Content -LiteralPath (Join-Path $demo 'prototype.pid') -Value $process.Id -Encoding Ascii
$ready = $false
for ($attempt=0; $attempt -lt 80; $attempt++) {
    if ($process.HasExited) { break }
    $socket = [System.Net.Sockets.TcpClient]::new()
    try { $socket.Connect('127.0.0.1',18970); $ready=$true; break } catch { Start-Sleep -Milliseconds 250 } finally { $socket.Dispose() }
}
if (-not $ready) { throw "Synthetic publication did not start; inspect prototype-$stamp.err.log." }
$connections = @(Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort 18970 -State Listen -ErrorAction SilentlyContinue)
if ($connections.Count -ne 1) { throw 'Unexpected publication listener count.' }
$owner = Get-CimInstance Win32_Process -Filter ('ProcessId = ' + $connections[0].OwningProcess)
if (-not $owner -or -not $owner.CommandLine -or -not $owner.CommandLine.Contains($script) -or -not $owner.CommandLine.Contains('serve')) { throw 'Publication listener is not the expected process.' }
& $python -I $script probe
if ($LASTEXITCODE -ne 0) { throw 'Pinned TLS publication check failed.' }
Write-Output 'Started and verified the synthetic publication service.'
