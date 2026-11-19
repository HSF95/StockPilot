# 一键启动开发环境
# 用法：在仓库根目录执行  powershell -ExecutionPolicy Bypass -File scripts\start-dev.ps1
# 作用：同时拉起后端 8000 与前端 5173，并打印局域网访问地址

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
    Write-Host "请先执行 powershell -ExecutionPolicy Bypass -File scripts\setup-dev.ps1 初始化环境" -ForegroundColor Yellow
    exit 1
}

Write-Host "启动后端 8000 ..." -ForegroundColor Cyan
Start-Process -FilePath $python `
    -ArgumentList '-m', 'uvicorn', 'app.main:app', '--host', '0.0.0.0', '--port', '8000', '--reload' `
    -WorkingDirectory $backend | Out-Null

Write-Host "启动前端 5173 ..." -ForegroundColor Cyan
Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', 'npm run dev' -WorkingDirectory $frontend | Out-Null

Start-Sleep -Seconds 5

# 只取真实物理网卡地址，跳过回环、APIPA 与虚拟网卡
$ips = Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object {
        $_.IPAddress -notlike '127.*' -and
        $_.IPAddress -notlike '169.254.*' -and
        $_.IPAddress -notlike '10.19*'
    } |
    Select-Object -ExpandProperty IPAddress -Unique

Write-Host ''
Write-Host "本机访问：      http://localhost:5173" -ForegroundColor Green
foreach ($ip in $ips) {
    Write-Host ("局域网访问：    http://{0}:5173" -f $ip) -ForegroundColor Green
}
Write-Host ''
Write-Host "接口文档：      http://localhost:8000/api/docs"
Write-Host "健康检查：      http://localhost:8000/api/health"
Write-Host ''
Write-Host "关闭方式：直接关闭弹出的两个终端窗口，或在任务管理器结束 python 与 node 进程" -ForegroundColor DarkGray
