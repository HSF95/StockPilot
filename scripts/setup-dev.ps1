# 开发环境初始化
# 用法：在仓库根目录执行  powershell -ExecutionPolicy Bypass -File scripts\setup-dev.ps1
# 作用：检查工具链、创建虚拟环境、安装前后端依赖、准备配置文件
# 说明：本脚本不安装系统级软件。缺什么会提示下载地址，装完重跑即可。

$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'

function Test-Tool {
    param([string]$Name, [string]$Hint)
    $cmd = Get-Command $Name -ErrorAction SilentlyContinue
    if ($cmd) {
        Write-Host ("[通过] {0,-8} {1}" -f $Name, $cmd.Source) -ForegroundColor Green
        return $true
    }
    Write-Host ("[缺失] {0,-8} {1}" -f $Name, $Hint) -ForegroundColor Red
    return $false
}

Write-Host "第一步：检查工具链" -ForegroundColor Cyan
$ok = $true
$ok = (Test-Tool 'git'    'https://git-scm.com/download/win') -and $ok
$ok = (Test-Tool 'node'   'https://nodejs.org/zh-cn/download  选 LTS 版') -and $ok
$ok = (Test-Tool 'npm'    '随 Node.js 一起安装') -and $ok
$ok = (Test-Tool 'python' 'https://www.python.org/downloads/  安装时务必勾选 Add to PATH') -and $ok

if (-not $ok) {
    Write-Host ''
    Write-Host "请先安装上述缺失项，重新打开终端后再次运行本脚本。" -ForegroundColor Yellow
    exit 1
}

Write-Host ""
Write-Host "第二步：配镜像源（已配置则跳过）" -ForegroundColor Cyan
& npm config set registry https://registry.npmmirror.com
& python -m pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple | Out-Null
Write-Host "已设置 npm 与 pip 国内源"

Write-Host ""
Write-Host "第三步：后端虚拟环境与依赖" -ForegroundColor Cyan
$venv = Join-Path $backend '.venv'
if (-not (Test-Path (Join-Path $venv 'Scripts\python.exe'))) {
    & python -m venv $venv
    Write-Host "已创建 backend/.venv"
} else {
    Write-Host "虚拟环境已存在，跳过创建"
}
& (Join-Path $venv 'Scripts\python.exe') -m pip install --disable-pip-version-check -q -r (Join-Path $backend 'requirements.txt')
Write-Host "后端依赖安装完成"

Write-Host ""
Write-Host "第四步：前端依赖" -ForegroundColor Cyan
Push-Location $frontend
try {
    & npm install --no-fund --no-audit
} finally {
    Pop-Location
}
Write-Host "前端依赖安装完成"

Write-Host ""
Write-Host "第五步：配置文件" -ForegroundColor Cyan
$envFile = Join-Path $backend '.env'
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $backend '.env.example') $envFile
    Write-Host "已从示例生成 backend/.env，如需修改数据库连接请自行编辑"
} else {
    Write-Host "backend/.env 已存在，未覆盖"
}

Write-Host ""
Write-Host "初始化完成。执行 powershell -ExecutionPolicy Bypass -File scripts\start-dev.ps1 启动服务。" -ForegroundColor Green
