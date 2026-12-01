# Dot-source this file to use the shared tools for this PowerShell session.
$flutterBin = 'C:\DevToolchain\Flutter\bin'
$nodeBin = 'C:\DevToolchain\Node22'
if (-not (Test-Path -LiteralPath (Join-Path $flutterBin 'flutter.bat'))) {
    throw "Flutter SDK not found: $flutterBin"
}
if (-not (Test-Path -LiteralPath (Join-Path $nodeBin 'node.exe'))) {
    throw "Node.js not found: $nodeBin"
}
$paths = $env:Path -split ';' | Where-Object { $_ -and $_ -ne $flutterBin -and $_ -ne $nodeBin }
$env:Path = (@($flutterBin, $nodeBin) + $paths) -join ';'
Write-Output "Community Flutter: $flutterBin"
Write-Output "Community Node.js: $nodeBin"
