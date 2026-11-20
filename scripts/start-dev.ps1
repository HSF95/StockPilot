# 一键启动开发环境
# 用法（仓库根目录）：powershell -ExecutionPolicy Bypass -File scripts\start-dev.ps1
# 作用：拉起后端 8000 与前端 5173，轮询确认两者真正可用，最后打印 PASS。

$ErrorActionPreference = 'Stop'

$root     = Split-Path -Parent $PSScriptRoot
$backend  = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$venvPy   = Join-Path $backend '.venv\Scripts\python.exe'

function Fail {
    param([string]$Text)
    Write-Host ""
    Write-Host ("FAIL: " + $Text) -ForegroundColor Red
    exit 1
}

# 工具可能装了但没进 PATH，这里补一次（与 setup-dev.ps1 同样的处理）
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

# 前置检查
if (-not (Test-Path $venvPy)) {
    Fail "未找到后端虚拟环境。请先执行 powershell -ExecutionPolicy Bypass -File scripts\setup-dev.ps1"
}
if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
    Fail "未找到 frontend/node_modules。请先执行 scripts\setup-dev.ps1"
}

$nodeDir = $null
try { $nodeDir = (Get-ItemProperty 'HKLM:\SOFTWARE\Node.js' -ErrorAction Stop).InstallPath } catch { }
$nodeExe = Resolve-Tool 'node' @((Join-Path $nodeDir 'node.exe'), "$env:ProgramFiles\nodejs\node.exe")
$npmCmd  = Resolve-Tool 'npm'  @((Join-Path (Split-Path -Parent $nodeExe) 'npm.cmd'), "$env:ProgramFiles\nodejs\npm.cmd")
if (-not $nodeExe -or -not $npmCmd) { Fail "未找到 node/npm，请先安装 Node.js LTS。" }

# 端口占用检查：被占用时直接说清楚，不要让 uvicorn 起不来又不报错
foreach ($port in 8000, 5173) {
    $busy = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if ($busy) {
        $owner = ($busy | Select-Object -First 1).OwningProcess
        $proc = Get-Process -Id $owner -ErrorAction SilentlyContinue
        Fail ("端口 $port 已被占用（PID $owner，$($proc.ProcessName)）。请先关闭该进程，或确认是否已经在运行。")
    }
}

Write-Host "启动后端 8000 ..." -ForegroundColor Cyan
Start-Process -FilePath $venvPy `
    -ArgumentList '-m', 'uvicorn', 'app.main:app', '--host', '0.0.0.0', '--port', '8000', '--reload' `
    -WorkingDirectory $backend | Out-Null

Write-Host "启动前端 5173 ..." -ForegroundColor Cyan
Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', "`"$npmCmd`" run dev" -WorkingDirectory $frontend | Out-Null

# 轮询确认服务真正可用，而不是"进程起来了"就算成功
function Wait-Http {
    param([string]$Url, [int]$TimeoutSec)
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        try {
            $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
            if ($resp.StatusCode -eq 200) { return $true }
        } catch { }
        Start-Sleep -Milliseconds 800
    }
    return $false
}

Write-Host ""
Write-Host "等待服务就绪 ..." -ForegroundColor Cyan
if (-not (Wait-Http 'http://127.0.0.1:8000/api/health' 45)) {
    Fail "后端 45 秒内没有响应。检查 8000 端口、backend/.env 与数据库文件，或看后端窗口的报错。"
}
Write-Host "  后端 /api/health 正常" -ForegroundColor Green

if (-not (Wait-Http 'http://127.0.0.1:5173/' 90)) {
    Fail "前端 90 秒内没有响应。检查前端窗口是否报依赖缺失或端口冲突。"
}
Write-Host "  前端 5173 正常" -ForegroundColor Green

# 局域网地址（跳过回环、APIPA 与常见虚拟网卡）
$ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object {
        $_.IPAddress -notlike '127.*' -and
        $_.IPAddress -notlike '169.254.*' -and
        $_.IPAddress -notlike '10.19*' -and
        $_.IPAddress -notlike '100.*'
    } |
    Select-Object -ExpandProperty IPAddress -Unique

Write-Host ""
Write-Host "PASS: 开发环境已启动" -ForegroundColor Green
Write-Host ("  本机访问    http://localhost:5173")
foreach ($ip in $ips) {
    Write-Host ("  局域网访问  http://{0}:5173" -f $ip)
}
Write-Host ("  接口文档    http://localhost:8000/api/docs")
Write-Host ("  账号        admin / admin123    clerk / user123")
Write-Host ""
Write-Host "关闭方式：关闭弹出的两个终端窗口，或结束 python 与 node 进程。" -ForegroundColor DarkGray
