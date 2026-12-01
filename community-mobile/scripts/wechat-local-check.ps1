param(
    [string]$Project = (Join-Path $PSScriptRoot '..\miniprogram'),
    [string]$Wcc = 'C:\Program Files (x86)\Tencent\微信web开发者工具\code\package.nw\node_modules\wcc-exec\wcc.exe',
    [string]$Wcsc = 'C:\Program Files (x86)\Tencent\微信web开发者工具\code\package.nw\node_modules\wcc-exec\wcsc.exe'
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath $Project).Path
if (-not (Test-Path -LiteralPath $Wcc -PathType Leaf)) {
    throw "微信 WXML 编译器不存在：$Wcc"
}
if (-not (Test-Path -LiteralPath $Wcsc -PathType Leaf)) {
    throw "微信 WXSS 编译器不存在：$Wcsc"
}
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    throw '没有找到 Node.js，请先在工作区根目录运行 . .\enter-community-env.ps1'
}
$pages = Join-Path $projectRoot 'pages'
if (-not (Test-Path -LiteralPath $pages -PathType Container)) {
    throw "小程序页面目录不存在：$pages"
}
$templates = @(Get-ChildItem -LiteralPath $pages -Filter '*.wxml' -Recurse -File)
$scripts = @(Get-ChildItem -LiteralPath $projectRoot -Filter '*.js' -Recurse -File |
    Where-Object { $_.FullName -notmatch '[\\/](node_modules|test)[\\/]' })
$styles = @(Get-ChildItem -LiteralPath $projectRoot -Filter '*.wxss' -Recurse -File |
    Where-Object { $_.FullName -notmatch '[\\/](node_modules|test)[\\/]' } |
    Sort-Object -Property FullName)
if ($templates.Count -eq 0 -or $scripts.Count -eq 0) {
    throw '没有找到 WXML 模板或业务 JavaScript 文件，请检查工程目录。'
}
function Invoke-NativeCheck([scriptblock]$Command) {
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $output = @(& $Command 2>&1)
        return @{ ExitCode = $LASTEXITCODE; Output = $output }
    } finally {
        $ErrorActionPreference = $previousPreference
    }
}
$failures = 0
foreach ($file in $templates) {
    $result = Invoke-NativeCheck { & $Wcc -d -o NUL $file.FullName }
    if ($result.ExitCode -ne 0) {
        $failures++
        Write-Host "WXML 编译失败：$($file.FullName)"
        $result.Output | ForEach-Object { Write-Host $_ }
    }
}
if ($styles.Count -gt 0) {
    $rootPrefix = $projectRoot.TrimEnd([char[]]@('\', '/')) + [System.IO.Path]::DirectorySeparatorChar
    $stylePaths = @($styles | ForEach-Object {
        $_.FullName.Substring($rootPrefix.Length).Replace('\', '/')
    })
    Push-Location -LiteralPath $projectRoot
    try {
        $result = Invoke-NativeCheck { & $Wcsc -lc -o NUL @stylePaths }
        if ($result.ExitCode -ne 0) {
            $failures++
            Write-Host 'WXSS 编译失败：'
            $result.Output | ForEach-Object { Write-Host $_ }
        }
    } finally {
        Pop-Location
    }
}
foreach ($file in $scripts) {
    $result = Invoke-NativeCheck { & node --check $file.FullName }
    if ($result.ExitCode -ne 0) {
        $failures++
        Write-Host "JavaScript 语法错误：$($file.FullName)"
        $result.Output | ForEach-Object { Write-Host $_ }
    }
}
Write-Host "检查完成：$($templates.Count) 个 WXML，$($styles.Count) 个 WXSS，$($scripts.Count) 个 JavaScript，错误 $failures。"
if ($failures -gt 0) { exit 1 }
