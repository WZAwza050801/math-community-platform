$ErrorActionPreference = 'Stop'
$site = @(Get-NetTCPConnection -LocalPort 18969 -State Listen -ErrorAction SilentlyContinue)
if ($site.Count -ne 0) { throw 'Stop the separate v6 community site before stopping its publication service.' }
$listen = @(Get-NetTCPConnection -LocalPort 18970 -State Listen -ErrorAction SilentlyContinue)
if ($listen.Count -gt 1 -or ($listen.Count -eq 1 -and $listen[0].LocalAddress -ne '127.0.0.1')) { throw 'Unexpected publication listener; no process was changed.' }
if ($listen.Count -eq 1) {
    $owner = Get-CimInstance Win32_Process -Filter ('ProcessId = ' + $listen[0].OwningProcess)
    $script = Join-Path $PSScriptRoot 'frozen-demo-v6-prototype.py'
    if (-not $owner -or -not $owner.CommandLine -or -not $owner.CommandLine.Contains($script) -or -not $owner.CommandLine.Contains('serve')) { throw 'The publication listener is not the separate demo.' }
    Stop-Process -Id $owner.ProcessId
}
$cluster = 'D:\l184-postgresql-isolated-v1\cluster-v39'
$ctl = 'D:\l184-postgresql-isolated-v1\pgsql\bin\pg_ctl.exe'
$psql = 'D:\l184-postgresql-isolated-v1\pgsql\bin\psql.exe'
$pg = @(Get-NetTCPConnection -LocalPort 25439 -State Listen -ErrorAction SilentlyContinue)
if ($pg.Count -eq 0) { Write-Output 'Separate publication database is not running.'; exit 0 }
if ($pg.Count -ne 1 -or $pg[0].LocalAddress -ne '127.0.0.1') { throw 'Unexpected database listener; no database process was stopped.' }
$identity = & $psql -h 127.0.0.1 -p 25439 -U l184 -d postgres -Atc "select current_setting('cluster_name') || '|' || current_setting('data_directory')"
if ($LASTEXITCODE -ne 0 -or $identity.Trim() -ne ('l184-demo-public-v1|' + $cluster.Replace('\','/'))) { throw 'Unexpected database identity; no database process was stopped.' }
$count = & $psql -h 127.0.0.1 -p 25439 -U l184 -d postgres -Atc 'select count(*) from pg_stat_activity where datname is not null and pid <> pg_backend_pid()'
if ($LASTEXITCODE -ne 0 -or $count.Trim() -ne '0') { throw 'The separate database has other connections; it was not stopped.' }
& $ctl -D $cluster -m fast -w stop
if ($LASTEXITCODE -ne 0) { throw 'Failed to stop separate PostgreSQL.' }
Write-Output 'Stopped the separate publication service and PostgreSQL instance.'
