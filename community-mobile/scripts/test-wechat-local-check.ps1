param(
    [string]$Wcc = 'C:\Program Files (x86)\Tencent\微信web开发者工具\code\package.nw\node_modules\wcc-exec\wcc.exe',
    [string]$Wcsc = 'C:\Program Files (x86)\Tencent\微信web开发者工具\code\package.nw\node_modules\wcc-exec\wcsc.exe'
)

$ErrorActionPreference = 'Stop'
$tempRoot = [System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
$project = Join-Path $tempRoot ('wechat-check-test-' + [guid]::NewGuid().ToString('N'))
$checker = Join-Path $PSScriptRoot 'wechat-local-check.ps1'
$shell = (Get-Process -Id $PID).Path
try {
    [void](New-Item -ItemType Directory -Path (Join-Path $project 'pages'))
    [System.IO.File]::WriteAllText((Join-Path $project 'app.js'), 'App({})')
    [System.IO.File]::WriteAllText((Join-Path $project 'pages\index.wxml'), '<view>ok</view>')
    [void](New-Item -ItemType Directory -Path (Join-Path $project 'vendor'))
    [System.IO.File]::WriteAllText((Join-Path $project 'vendor\child.wxss'), '.math { color: blue; }')
    [System.IO.File]::WriteAllText((Join-Path $project 'app.wxss'), '@import "./vendor/child.wxss"; page { color: red; }')
    $valid = & $shell -NoProfile -File $checker -Project $project -Wcc $Wcc -Wcsc $Wcsc 2>&1
    if ($LASTEXITCODE -ne 0) { throw "有效样式未通过：$valid" }

    [System.IO.File]::WriteAllText((Join-Path $project 'app.wxss'), 'page { color: red;')
    $invalid = & $shell -NoProfile -File $checker -Project $project -Wcc $Wcc -Wcsc $Wcsc 2>&1
    if ($LASTEXITCODE -eq 0) { throw "损坏的 WXSS 未被拒绝：$invalid" }
    if (($invalid -join "`n") -notmatch 'WXSS') { throw "失败未指明 WXSS：$invalid" }
    [System.IO.File]::WriteAllText((Join-Path $project 'app.wxss'), '@import "./vendor/child.wxss"; page { color: red; }')
    [System.IO.File]::WriteAllText((Join-Path $project 'vendor\child.wxss'), '.math { color: blue;')
    $invalidImport = & $shell -NoProfile -File $checker -Project $project -Wcc $Wcc -Wcsc $Wcsc 2>&1
    if ($LASTEXITCODE -eq 0 -or ($invalidImport -join "`n") -notmatch 'WXSS') {
        throw "损坏的引用样式未被拒绝：$invalidImport"
    }
    [System.IO.File]::WriteAllText((Join-Path $project 'vendor\child.wxss'), '.math { color: blue; }')
    [System.IO.File]::WriteAllText((Join-Path $project 'app.wxss'), '@import "./missing.wxss";')
    $missingImport = & $shell -NoProfile -File $checker -Project $project -Wcc $Wcc -Wcsc $Wcsc 2>&1
    if ($LASTEXITCODE -eq 0 -or ($missingImport -join "`n") -notmatch 'WXSS') {
        throw "缺失的引用样式未被拒绝：$missingImport"
    }
    [System.IO.File]::WriteAllText((Join-Path $project 'app.wxss'), 'page { color: red; }')
    [System.IO.File]::WriteAllText((Join-Path $project 'pages\index.wxml'), '<view>')
    $invalidTemplate = & $shell -NoProfile -File $checker -Project $project -Wcc $Wcc -Wcsc $Wcsc 2>&1
    if ($LASTEXITCODE -eq 0 -or ($invalidTemplate -join "`n") -notmatch 'WXML') {
        throw "损坏的 WXML 未被拒绝：$invalidTemplate"
    }
    [System.IO.File]::WriteAllText((Join-Path $project 'pages\index.wxml'), '<view>ok</view>')
    [System.IO.File]::WriteAllText((Join-Path $project 'app.js'), 'const =')
    $invalidScript = & $shell -NoProfile -File $checker -Project $project -Wcc $Wcc -Wcsc $Wcsc 2>&1
    if ($LASTEXITCODE -eq 0 -or ($invalidScript -join "`n") -notmatch 'JavaScript') {
        throw "损坏的 JavaScript 未被拒绝：$invalidScript"
    }
    Write-Output '有效项目及损坏 WXML、WXSS、JavaScript 检查通过。'
} finally {
    if (Test-Path -LiteralPath $project) {
        $resolved = (Resolve-Path -LiteralPath $project).Path
        if ([System.IO.Path]::GetDirectoryName($resolved) -ne $tempRoot.TrimEnd([System.IO.Path]::DirectorySeparatorChar) -or
            -not [System.IO.Path]::GetFileName($resolved).StartsWith('wechat-check-test-')) {
            throw '测试目录不在预期临时目录，拒绝清理。'
        }
        [System.IO.Directory]::Delete($resolved, $true)
    }
}
