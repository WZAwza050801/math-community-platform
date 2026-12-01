$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$active = Join-Path $env:LOCALAPPDATA 'MathCommunityDemo\L184-tuesday-demo\active'
if (-not (Test-Path -LiteralPath (Join-Path $active 'local-credentials.json') -PathType Leaf)) {
    throw 'Demo copy is not prepared. See the README before starting.'
}
$listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 18965)
try { $listener.Start() } catch { throw 'Port 18965 is already in use; no process was changed.' } finally { $listener.Stop() }
$env:PYTHONPATH = $project
$python = Join-Path $project '.venv\Scripts\python.exe'
$serve = Join-Path $PSScriptRoot 'serve.py'
$arguments = @('"' + $serve + '"', '"' + $active + '"')
$process = Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $project -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $active 'server.out.log') -RedirectStandardError (Join-Path $active 'server.err.log')
Set-Content -LiteralPath (Join-Path $active 'server.pid') -Value $process.Id -Encoding Ascii
$ready = $false
for ($attempt = 0; $attempt -lt 40; $attempt++) {
    if ($process.HasExited) { break }
    $socket = [System.Net.Sockets.TcpClient]::new()
    try { $socket.Connect('127.0.0.1', 18965); $ready = $true; break } catch { Start-Sleep -Milliseconds 250 } finally { $socket.Dispose() }
}
if (-not $ready) { throw ("Demo did not start. Inspect " + (Join-Path $active 'server.err.log')) }
Write-Output 'Started the local-only demonstration: https://127.0.0.1:18965/'
Write-Output 'The browser will warn about the self-signed test certificate.'
Write-Output ("Account file: " + (Join-Path $active 'local-credentials.json'))
