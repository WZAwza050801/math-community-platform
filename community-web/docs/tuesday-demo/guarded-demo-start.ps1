$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$demo = Join-Path $env:LOCALAPPDATA 'MathCommunityDemo\L184-guarded-demo-v1'
if (-not (Test-Path -LiteralPath (Join-Path $demo 'local-credentials.json') -PathType Leaf)) {
    throw 'The guarded demo has not been prepared.'
}
$listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Parse('127.0.0.2'), 18966)
try { $listener.Start() } catch { throw '127.0.0.2:18966 is occupied; no process was changed.' } finally { $listener.Stop() }
$python = Join-Path $project '.venv\Scripts\python.exe'
$serve = Join-Path $PSScriptRoot 'guarded-demo-serve.py'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-ffff'
$arguments = @('"' + $serve + '"', '"' + $demo + '"')
$env:PYTHONDONTWRITEBYTECODE = '1'
$process = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory (Join-Path $demo 'code') `
    -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $demo "server-$stamp.out.log") `
    -RedirectStandardError (Join-Path $demo "server-$stamp.err.log")
Set-Content -LiteralPath (Join-Path $demo 'server.pid') -Value $process.Id -Encoding Ascii
$ready = $false
for ($attempt = 0; $attempt -lt 80; $attempt++) {
    if ($process.HasExited) { break }
    $socket = [System.Net.Sockets.TcpClient]::new()
    try { $socket.Connect('127.0.0.2', 18966); $ready = $true; break } catch { Start-Sleep -Milliseconds 250 } finally { $socket.Dispose() }
}
if (-not $ready) { throw "Guarded demo did not start. Inspect server-$stamp.err.log in $demo" }
Write-Output 'Started the guarded local demonstration: https://127.0.0.2:18966/'
Write-Output ("Local credential file: " + (Join-Path $demo 'local-credentials.json'))
