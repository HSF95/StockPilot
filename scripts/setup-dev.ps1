# 开发环境初始化
# 用法（仓库根目录）：
#   powershell -ExecutionPolicy Bypass -File scripts\setup-dev.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\setup-dev.ps1 -SkipSeed    # 不灌演示数据
#
# 作用：检查工具链与版本、创建虚拟环境、安装前后端依赖、生成配置、初始化数据库、自检。
# 说明：不安装系统级软件。缺什么会打印下载地址并退出，装完重跑即可（本脚本可重复执行）。

param([switch]$SkipSeed)

$ErrorActionPreference = 'Stop'

$root     = Split-Path -Parent $PSScriptRoot
$backend  = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'

function Write-Step { param([string]$Text) Write-Host ""; Write-Host $Text -ForegroundColor Cyan }
function Write-Ok   { param([string]$Text) Write-Host ("  [OK]   " + $Text) -ForegroundColor Green }
function Write-Warn { param([string]$Text) Write-Host ("  [WARN] " + $Text) -ForegroundColor Yellow }
function Fail {
    param([string]$Text)
    Write-Host ""
    Write-Host ("FAIL: " + $Text) -ForegroundColor Red
    exit 1
}

# ---------------------------------------------------------------- 1 工具链
Write-Step "[1/6] 检查工具链与版本"

# 有些机器装了工具但没进 PATH（Git 安装时勾了 Git Bash Only、自定义安装目录等），
# 这里先查 PATH，再查常见安装位置，找到就把所在目录补进当前会话 PATH。
function Resolve-Tool {
    param([string]$Name, [string[]]$Candidates = @())
    $cmd = Get-Command $Name -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($p in $Candidates) {
        if ($p -and (Test-Path $p)) {
            $dir = Split-Path -Parent $p
            if (($env:PATH -split ';') -notcontains $dir) { $env:PATH = $dir + ';' + $env:PATH }
            return $p
        }
    }
    return $null
}

$gitExe = Resolve-Tool 'git' @(
    "$env:ProgramFiles\Git\cmd\git.exe",
    "${env:ProgramFiles(x86)}\Git\cmd\git.exe",
    "$env:LOCALAPPDATA\Programs\Git\cmd\git.exe"
)
if (-not $gitExe) {
    Fail "未找到 git。下载 https://git-scm.com/download/win 安装后重开终端（安装时选 Git from the command line）。"
}
Write-Ok ("git      " + (& $gitExe --version))

$nodeDir = $null
try { $nodeDir = (Get-ItemProperty 'HKLM:\SOFTWARE\Node.js' -ErrorAction Stop).InstallPath } catch { }
$nodeExe = Resolve-Tool 'node' @(
    (Join-Path $nodeDir 'node.exe'),
    "$env:ProgramFiles\nodejs\node.exe",
    "${env:ProgramFiles(x86)}\nodejs\node.exe",
    "$env:LOCALAPPDATA\Programs\nodejs\node.exe"
)
if (-not $nodeExe) {
    Fail "未找到 node。下载 https://nodejs.org/zh-cn 的 LTS 版（需 20.19 以上）安装后重开终端。"
}
$nodeVer = (& $nodeExe -v) -replace '^v', ''
if ([version]$nodeVer -lt [version]'20.19') {
    Fail "Node 版本过低（当前 $nodeVer，需要 20.19 以上）。请安装新版 LTS。"
}
Write-Ok ("node     v" + $nodeVer)

$npmCmd = Resolve-Tool 'npm' @(
    (Join-Path (Split-Path -Parent $nodeExe) 'npm.cmd'),
    "$env:ProgramFiles\nodejs\npm.cmd"
)
if (-not $npmCmd) {
    Fail "未找到 npm，通常随 Node.js 一起安装，请重装 Node.js。"
}
Write-Ok ("npm      " + (& $npmCmd -v))

# Python 启动器可能是 python / python3 / py -3，也可能装在非标准目录，逐个试到能执行为止
$pyCandidates = New-Object System.Collections.Generic.List[string]
foreach ($cand in @('python', 'python3', 'py')) {
    $cmd = Get-Command $cand -ErrorAction SilentlyContinue
    if (-not $cmd) { continue }
    $probeArgs = @()
    if ($cand -eq 'py') { $probeArgs = @('-3') }
    $probe = & $cand @probeArgs -c "import sys; print(sys.executable)" 2>$null
    if ($LASTEXITCODE -eq 0 -and $probe) { $pyCandidates.Add($probe.Trim()) }
}
foreach ($pat in @(
    (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python3*\python.exe'),
    'C:\Python3*\python.exe',
    'C:\Program Files\Python3*\python.exe'
)) {
    Get-ChildItem $pat -ErrorAction SilentlyContinue | Sort-Object FullName -Descending |
        ForEach-Object { $pyCandidates.Add($_.FullName) }
}

$pyExe = $null
foreach ($cand in $pyCandidates) {
    if (-not (Test-Path $cand)) { continue }
    $v = & $cand -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
    if ($LASTEXITCODE -eq 0 -and $v -and [version]$v -ge [version]'3.10') { $pyExe = $cand; break }
}
if (-not $pyExe) {
    Fail "未找到 3.10 以上的 Python。下载 https://www.python.org/downloads/ ，安装时务必勾选 Add python.exe to PATH。"
}
$pyVer = & $pyExe -c "import sys; print('%d.%d' % sys.version_info[:2])"
Write-Ok ("python   " + $pyVer + "  " + $pyExe)

# ---------------------------------------------------------------- 2 虚拟环境
Write-Step "[2/6] 准备后端虚拟环境"

$venv    = Join-Path $backend '.venv'
$venvPy  = Join-Path $venv 'Scripts\python.exe'
if (-not (Test-Path $venvPy)) {
    & $pyExe -m venv $venv
    if ($LASTEXITCODE -ne 0) { Fail "创建虚拟环境失败：$venv" }
    Write-Ok "已创建 backend/.venv"
} else {
    Write-Ok "backend/.venv 已存在，跳过创建"
}

# ---------------------------------------------------------------- 3 后端依赖
Write-Step "[3/6] 安装后端依赖（约 1~3 分钟）"

$req = Join-Path $backend 'requirements.txt'
& $venvPy -m pip install --disable-pip-version-check -q --upgrade pip 2>$null
& $venvPy -m pip install --disable-pip-version-check -q -r $req
if ($LASTEXITCODE -ne 0) {
    Write-Warn "默认源安装失败，改用清华镜像重试一次"
    & $venvPy -m pip install --disable-pip-version-check -q -r $req `
        -i https://pypi.tuna.tsinghua.edu.cn/simple
    if ($LASTEXITCODE -ne 0) {
        Fail "后端依赖安装失败。若网络受限，请让组长提供离线 wheel 包，执行：`n  .venv\Scripts\python.exe -m pip install --no-index --find-links=<wheel目录> -r requirements.txt"
    }
    Write-Ok "后端依赖安装完成（清华镜像）"
} else {
    Write-Ok "后端依赖安装完成"
}

# 真正能导入才算装上，避免"安装成功但缺依赖"
Push-Location $backend
try {
    & $venvPy -c "import fastapi, sqlalchemy, jwt, bcrypt, pydantic_settings" 2>$null
    if ($LASTEXITCODE -ne 0) { Fail "依赖已安装但导入失败，请把上面的报错发给组长。" }
    Write-Ok "依赖导入检查通过"
} finally {
    Pop-Location
}

# ---------------------------------------------------------------- 4 前端依赖
Write-Step "[4/6] 安装前端依赖（约 2~5 分钟，首次较慢）"

Push-Location $frontend
try {
    & $npmCmd install --no-fund --no-audit
    if ($LASTEXITCODE -ne 0) {
        Write-Warn "默认源安装失败，改用国内镜像重试一次"
        & $npmCmd install --no-fund --no-audit --registry=https://registry.npmmirror.com
        if ($LASTEXITCODE -ne 0) { Fail "前端依赖安装失败，请检查网络或换用手机热点重试。" }
    }
    if (-not (Test-Path (Join-Path $frontend 'node_modules\vite'))) {
        Fail "node_modules 已生成但缺少 vite，请删除 frontend/node_modules 后重跑本脚本。"
    }
    Write-Ok "前端依赖安装完成"
} finally {
    Pop-Location
}

# ---------------------------------------------------------------- 5 配置文件
Write-Step "[5/6] 生成本地配置"

$envFile = Join-Path $backend '.env'
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $backend '.env.example') $envFile
    Write-Ok "已从 .env.example 生成 backend/.env"
} else {
    Write-Ok "backend/.env 已存在，未覆盖"
}

# ---------------------------------------------------------------- 6 数据库与自检
Write-Step "[6/6] 初始化数据库并自检"

Push-Location $backend
try {
    $dbFile = Join-Path $backend 'wms.db'
    if ($SkipSeed) {
        Write-Warn "已指定 -SkipSeed，跳过建库与灌数"
    } elseif (Test-Path $dbFile) {
        Write-Ok "wms.db 已存在，保留现有数据（如需重置：python seed.py --reset）"
    } else {
        & $venvPy seed.py
        if ($LASTEXITCODE -ne 0) { Fail "初始化数据库失败，请把上面的报错发给组长。" }
        Write-Ok "已建表并灌入演示数据"
    }

    # 自检：依赖导入、表与账号、账实一致性、前端依赖（只读，见 scripts/check_env.py）
    $check = & $venvPy (Join-Path $root 'scripts\check_env.py') $backend
    $check | ForEach-Object { Write-Host ("  " + $_) }
    if ($LASTEXITCODE -ne 0) {
        Fail "自检未通过（见上方 IMPORT / TABLES / LEDGER_MISMATCH / FRONTEND_DEPS 各项）。"
    }
    Write-Ok "自检通过"
} finally {
    Pop-Location
}

# ---------------------------------------------------------------- 结束
Write-Host ""
Write-Host "PASS: 开发环境就绪" -ForegroundColor Green
Write-Host ""
Write-Host "下一步：" -ForegroundColor Cyan
Write-Host "  powershell -ExecutionPolicy Bypass -File scripts\start-dev.ps1"
Write-Host "  然后浏览器打开 http://localhost:5173 ，账号 admin / admin123"
Write-Host ""
