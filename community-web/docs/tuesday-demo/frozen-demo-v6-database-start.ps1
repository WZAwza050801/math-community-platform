$ErrorActionPreference = 'Stop'
$cluster = 'D:\l184-postgresql-isolated-v1\cluster-v39'
$ctl = 'D:\l184-postgresql-isolated-v1\pgsql\bin\pg_ctl.exe'
$psql = 'D:\l184-postgresql-isolated-v1\pgsql\bin\psql.exe'
$demo = Join-Path $env:LOCALAPPDATA 'MathCommunityDemo\L184-guarded-demo-v6'
if (-not (Test-Path -LiteralPath $cluster -PathType Container) -or -not (Test-Path -LiteralPath $demo -PathType Container)) { throw 'Separate database cluster or demo is absent.' }
$connections = @(Get-NetTCPConnection -LocalPort 25439 -State Listen -ErrorAction SilentlyContinue)
if ($connections.Count -eq 0) {
    & $ctl status -D $cluster *> $null
    if ($LASTEXITCODE -eq 0) { throw 'The cluster is already running without the expected listener.' }
    & $ctl -D $cluster -l (Join-Path $demo 'prototype-postgres.log') -o '-h 127.0.0.1 -p 25439 -c cluster_name=l184-demo-public-v1' -w start
    if ($LASTEXITCODE -ne 0) { throw 'Separate PostgreSQL did not start.' }
} elseif ($connections.Count -ne 1 -or $connections[0].LocalAddress -ne '127.0.0.1') { throw 'Port 25439 is occupied by an unexpected listener.' }
$identity = & $psql -h 127.0.0.1 -p 25439 -U l184 -d postgres -Atc "select current_setting('cluster_name') || '|' || current_setting('data_directory')"
if ($LASTEXITCODE -ne 0) { throw 'Unable to verify database identity.' }
$expected = 'l184-demo-public-v1|' + $cluster.Replace('\','/')
if ($identity.Trim() -ne $expected) { throw 'Unexpected database identity; no process was stopped.' }
Write-Output 'Verified separate local PostgreSQL demo instance.'
