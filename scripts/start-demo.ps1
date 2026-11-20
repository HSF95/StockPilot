# 一键启动演示环境（生产构建 + 预览服务）
# 用法：在仓库根目录执行  powershell -ExecutionPolicy Bypass -File scripts\start-demo.ps1
# 与 start-dev.ps1 的区别：前端改为构建产物（4173），首屏请求数从数百降到个位数。
# 远程访问（Tailscale 中继）必须用这个，用开发服务器会一直转圈直到超时。

$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    Write-Host "[错误] 未找到后端虚拟环境：$python" -ForegroundColor Red
    Write-Host "请先执行 powershell -ExecutionPolicy Bypass -File scripts\setup-dev.ps1 初始化环境" -ForegroundColor Yellow
    exit 1
}

if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
    Write-Host "[错误] 未找到前端依赖目录 frontend/node_modules" -ForegroundColor Red
    exit 1
}

Write-Host "构建前端 ..." -ForegroundColor Cyan
Push-Location $frontend
try {
    npm run build
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[错误] 前端构建失败，请查看上方输出" -ForegroundColor Red
        exit 1
    }
}
finally {
    Pop-Location
}

Write-Host "启动后端 8000 ..." -ForegroundColor Cyan
Start-Process -FilePath $python `
    -ArgumentList '-m', 'uvicorn', 'app.main:app', '--host', '0.0.0.0', '--port', '8000' `
    -WorkingDirectory $backend | Out-Null

Write-Host "启动演示服务 4173 ..." -ForegroundColor Cyan
$serveScript = Join-Path $PSScriptRoot 'serve-dist.mjs'
$node = (Get-Command node -ErrorAction SilentlyContinue).Source
if (-not $node) {
    Write-Host "[错误] 未找到 node，请确认已安装 Node.js 并在 PATH 中" -ForegroundColor Red
    exit 1
}
Start-Process -FilePath $node -ArgumentList $serveScript, '4173' -WorkingDirectory $root | Out-Null

Start-Sleep -Seconds 5

$ips = Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object {
        $_.IPAddress -notlike '127.*' -and
        $_.IPAddress -notlike '169.254.*' -and
        $_.IPAddress -notlike '10.19*'
    } |
    Select-Object -ExpandProperty IPAddress -Unique

$tailscale = Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe'
$tailnetIp = $null
if (Test-Path $tailscale) {
    $tailnetIp = (& $tailscale ip -4 2>$null | Select-Object -First 1)
}

Write-Host ''
Write-Host "本机访问：      http://localhost:4173" -ForegroundColor Green
foreach ($ip in $ips) {
    Write-Host ("局域网访问：    http://{0}:4173" -f $ip) -ForegroundColor Green
}
if ($tailnetIp) {
    Write-Host ("远程访问：      http://{0}:4173" -f $tailnetIp) -ForegroundColor Green
    Write-Host  "                （对方需已加入 tailnet，步骤见 docs/remote-access.md）" -ForegroundColor DarkGray
}
Write-Host ''
Write-Host "接口文档：      http://localhost:8000/api/docs"
Write-Host "健康检查：      http://localhost:8000/api/health"
Write-Host ''
Write-Host "关闭方式：直接关闭弹出的终端窗口，或在任务管理器结束 python 与 node 进程" -ForegroundColor DarkGray
