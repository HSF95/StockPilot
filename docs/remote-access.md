# 远程访问 WMS 演示环境 · 操作手册

> 本文件面向 **Agent 执行**，也适合人直接照做。每一步都给了判定条件，做到哪一步卡住，直接看第 6 节故障表。
>
> 如果演示场地有局域网、学员直接用组员机的局域网地址访问，看 [demo-runbook.md](demo-runbook.md)：那份只解决一件事——组员机连不上 Dify 时怎么把 33100 转发过去，不涉及 Tailscale 准入。

## 1. 背景与目标

WMS 演示环境跑在一台内网 Windows 主机上（`192.168.11.9`）。该主机在运营商双层 NAT 之后，**没有公网 IP，也没有端口映射**，所以：

- `192.168.11.9:5173` 只在同一个局域网内可用；
- 出口 IP `61.144.67.67` 从外部无法访问任何端口。

为了让人从任意网络访问，这台主机已经接入 **Tailscale**（一个基于 WireGuard 的私有组网工具）。接入后每台设备会拿到一个 `100.x.y.z` 地址，彼此之间像在同一个局域网里，**不向公网暴露任何端口**。

目标：让访问者的机器加入同一个 tailnet，然后用浏览器打开演示地址。

## 2. 基本信息

| 项目 | 值 |
| --- | --- |
| tailnet 域名后缀 | `tailea5826.ts.net` |
| 演示主机节点名 | `wms-demo` |
| 演示主机 tailnet 地址 | `100.96.125.38` |
| 演示主机完整域名 | `wms-demo.tailea5826.ts.net` |
| 前端端口（远程演示） | `4173`，生产构建产物，**远程访问一律用这个** |
| 前端端口（本机开发） | `5173`，Vite 开发服务器，仅本机/局域网使用，不要用于远程 |
| 后端端口 | `8000`（仅调试用，页面本身不需要单独访问） |
| 演示账号 | `admin / admin123`（管理员）、`clerk / user123`（普通仓管） |
| 预授权密钥 | `<AUTH_KEY>` ← 由组长单独发给你，形如 `tskey-auth-xxxxx` |

**密钥不要写进任何仓库、群公告或文档里。** 它是加入网络的凭证，泄漏等于把内网暴露给别人。

## 3. 第 0 步：网络自检（必须先做）

Tailscale 客户端需要能连上它的控制面（`controlplane.tailscale.com`）和下载站（`pkgs.tailscale.com`）。先测这两条，**不通就不要继续装**，装了也白装。

Windows（PowerShell）：

```powershell
$ok = $true
foreach ($t in @(@{H='controlplane.tailscale.com';P=443}, @{H='pkgs.tailscale.com';P=443})) {
  $r = Test-NetConnection -ComputerName $t.H -Port $t.P -InformationLevel Quiet -WarningAction SilentlyContinue
  Write-Output ("{0}:{1} -> {2}" -f $t.H, $t.P, $(if ($r) {'可达'} else {'不可达'}))
  if (-not $r) { $ok = $false }
}
Write-Output $(if ($ok) { 'SELF-CHECK: PASS' } else { 'SELF-CHECK: FAIL' })
```

macOS / Linux：

```bash
for h in controlplane.tailscale.com pkgs.tailscale.com; do
  nc -z -w 5 "$h" 443 >/dev/null 2>&1 && echo "$h:443 可达" || echo "$h:443 不可达"
done
```

判定：

- **两条都可达** → 继续第 1 步。
- **任一条不可达** → 停止，跳到第 8 节。不要尝试用浏览器登录绕过去，那一步更容易失败。

## 4. 第 1 步：安装客户端

### Windows

装 MSI 需要管理员权限，会弹 UAC，点「是」。

```powershell
$msi = "$env:TEMP\tailscale-setup.msi"
Invoke-WebRequest -Uri "https://pkgs.tailscale.com/stable/tailscale-setup-latest-amd64.msi" -OutFile $msi -UseBasicParsing
Start-Process msiexec.exe -ArgumentList "/i `"$msi`" /qn /norestart" -Verb RunAs -Wait
Test-Path "$env:ProgramFiles\Tailscale\tailscale.exe"
```

最后一行必须返回 `True`。有 winget 的机器也可以 `winget install -e --id Tailscale.Tailscale`。

### macOS

```bash
brew install --cask tailscale
open -a Tailscale
```

App Store 版也可以，但命令行工具需要额外打开 CLI 集成（菜单栏图标 → Settings → CLI integration）。

## 5. 第 2 步：用预授权密钥接入（**不要点浏览器登录**）

这一步是整个流程的关键。常规做法是执行 `tailscale up` 后打开网页授权，但那个页面会走 Google reCAPTCHA，国内直连多半打不开。用预授权密钥可以**完全跳过浏览器**。

Windows，**必须用管理员身份**运行，否则设备名和登录状态写不进系统服务，最后会停在 `NeedsLogin`：

```powershell
$ts = "$env:ProgramFiles\Tailscale\tailscale.exe"
Start-Process $ts -Verb RunAs -Wait -ArgumentList @(
  'up',
  '--auth-key=<AUTH_KEY>',
  '--hostname=<你的设备名>',
  '--accept-dns=false',
  '--accept-routes=false',
  '--reset'
)
```

参数说明：

- `--auth-key`：组长给的一次性/可复用密钥，替代网页授权。
- `--hostname`：在管理后台显示的名字，建议 `wms-<你的名字拼音>`，不要重名。
- `--accept-dns=false`：不让 Tailscale 接管本机 DNS。**强烈建议保留**，避免和其他内网、代理的 DNS 配置打架。
- `--accept-routes=false`：只走 tailnet，不接管别的路由。
- `--reset`：清掉可能残留的旧偏好，避免半登录状态。

macOS：

```bash
sudo tailscale up --auth-key=<AUTH_KEY> --hostname=<你的设备名> --accept-dns=false --accept-routes=false --reset
```

命令正常会**很快返回且没有输出**。如果它开始打印 `To authenticate, visit: https://login.tailscale.com/a/...`，说明没有以管理员身份运行，或者密钥无效/过期，按第 6 节处理。

## 6. 第 3 步：验证

依次执行，四项都要对上：

```powershell
$ts = "$env:ProgramFiles\Tailscale\tailscale.exe"

# 1) 状态必须是 Running
(& $ts status --json | ConvertFrom-Json).BackendState

# 2) 必须拿到 100 开头的 IPv4 地址
& $ts ip -4

# 3) 必须能看到 wms-demo 这台主机，且不是 offline
& $ts status

# 4) 直连测试，期望返回 200
Invoke-WebRequest -Uri "http://100.96.125.38:4173/" -UseBasicParsing -TimeoutSec 10 | Select-Object -ExpandProperty StatusCode
```

第 3 步的输出里，`wms-demo` 那一行如果写着 `direct`，说明是端到端直连，速度最好；写着 `relay "hk"` 之类也没问题，只是绕了一次中继，会慢一些但能用。

四项都通过后，浏览器打开：

```
http://wms-demo.tailea5826.ts.net:4173
```

打不开就换 IP 形式：

```
http://100.96.125.38:4173
```

**为什么是 4173 而不是 5173**：5173 是 Vite 开发服务器，它在浏览器里按需编译、逐个下发模块，首屏要发几百个请求。走 DERP 中继时每个请求都要付几百毫秒往返，页面会一直转圈直到浏览器判定超时（表现为标题已经出现、内容始终不出来）。4173 是构建后的产物，首屏只有 `index.html` 加 3 个静态文件，中转一次就够。

域名依赖 MagicDNS 解析（已验证可用），IP 形式不依赖任何解析，作为兜底。

### 打不开的第一嫌疑：系统代理

Tailscale 用的是 `100.64.0.0/10` 网段。它和家宽里常见的 `192.168.*`、`10.*`、`172.16~31.*` 不是一回事，而绝大多数代理软件（Clash、V2Ray 一类）的「绕过局域网」默认列表里**恰好没有这个网段**。于是浏览器把「访问 100.x」的请求原样丢给代理，代理拿着一个公网上根本不存在的地址去回源，只能一直等到超时——表现就是标题已经显示出来、页面一直转圈、最后提示「服务器响应时间过长」，而同一条地址在命令行里 `Invoke-WebRequest` 却返回 200。

这个坑有一个三十秒的自检：

```powershell
# 直连（不走代理）——期望 200，几十毫秒内返回
curl.exe -s -o NUL --noproxy "*" -w "direct %{http_code} %{time_total}s`n" http://100.96.125.38:4173/

# 强行走系统代理——如果这里超时或返回 502，浏览器就一定打不开
curl.exe -s -o NUL -x http://127.0.0.1:7890 -m 10 -w "proxy  %{http_code} %{time_total}s`n" http://100.96.125.38:4173/
```

第二条里的 `7890` 换成自己代理软件的实际端口。两行结果一差，就说明是这个原因，按下面三选一处理：

1. 代理软件里加直连规则：`IP-CIDR,100.64.0.0/10,DIRECT` 与 `DOMAIN-SUFFIX,ts.net,DIRECT`；
2. Windows「设置 → 网络和 Internet → 代理 → 手动设置代理 → 请勿对以下列条目开头的地址使用代理服务器」追加 `100.*;*.ts.net`；
3. 演示期间直接关掉系统代理，最省事，本机已实测有效。

改完必须**完全退出浏览器再重新打开**，只刷新标签页不生效——浏览器的代理配置是启动时读取的。

## 7. 故障表

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 自检 `pkgs.tailscale.com` 不可达 | 所在网络拦截，或需要代理 | 不要继续，改用第 8 节兜底方案 |
| `up` 命令打印 `To authenticate, visit: ...` | 没有管理员身份，或密钥无效/已被撤销 | 用管理员身份重跑；确认密钥没过期、没被删除 |
| `status` 一直是 `NeedsLogin` | 同上，偏好没写进服务 | 管理员身份执行 `tailscale up --reset --auth-key=...` |
| `status` 是 `Running` 但没有 IP | 服务刚起，稍等 5~10 秒 | 重新执行 `tailscale ip -4` |
| 能看到 `wms-demo` 但标注 `offline` | 演示主机关机或休眠了 | 联系组长开机；这是最常见的原因 |
| `Invoke-WebRequest` 超时 | 本机防火墙拦了出站，或主机侧防火墙拦了入站 | 主机侧已放行 `100.64.0.0/10`；先试 `ping 100.96.125.38` |
| 浏览器显示 `Blocked request. This host is not allowed.` | Vite 的 Host 白名单没放行该域名 | 改用 IP 形式访问，或让组长把域名加进 `vite.config.ts` 的 `allowedHosts` |
| 命令行 `Invoke-WebRequest` 返回 200，浏览器却一直转圈直到超时 | 系统代理劫持了 `100.64.0.0/10`，绕过列表里没有这个网段 | 见第 6 节「打不开的第一嫌疑」；这是命令行与浏览器表现不一致最常见的原因 |
| 改完代理设置浏览器还是打不开 | 没有重启浏览器 | 完全退出浏览器进程再打开；刷新标签页不生效 |
| 标题栏显示出系统名，页面一直转圈，最后提示"服务器响应时间过长" | 三类：①访问了开发端口 5173；②系统代理劫持；③首屏体积过大 | 先改用 `:4173`，再查代理，最后看 `tailscale ping` 是否 `via DERP` |
| 首屏能开但切换页面很慢 | 走中继（`tailscale ping` 显示 `via DERP`），且是懒加载的页面分块 | 属正常现象；直连时明显更快 |
| 页面白屏、控制台报 `/api` 请求失败 | 后端没起 | 让组长检查 8000 端口；页面本身只连 4173 |
| 打开很慢、几秒才出页面 | 走了 DERP 中继（尤其是香港节点） | 正常现象；不影响功能，只影响体验 |
| 登录后接口全部 401 | 令牌过期（默认 12 小时） | 退出重新登录 |

## 8. 网络受限时的兜底

如果第 0 步自检就不通过，说明这台机器所在网络到 Tailscale 控制面不通，组网方案走不通。按优先级：

1. **屏幕共享**：组长在自己机器上演示，访问者只看画面。零配置，路演场合最稳。
2. **临时公网链接**：由组长在自己的主机上开一条国内内网穿透隧道（cpolar / 花生壳一类），生成一个 https 地址，访问者用浏览器直接打开，**不需要装任何客户端**。代价是链接对公网可见，需要临时改掉演示口令，用完立即关闭。
3. **云服务器部署**：把前后端整体部署到一台公网服务器。最正规，但要额外采购与运维。

这三种都需要组长操作，访问者只需等待链接。

## 9. 用完怎么退出

演示结束后建议断开，避免长期占用授权：

```powershell
& "$env:ProgramFiles\Tailscale\tailscale.exe" down      # 临时断开，保留登录
& "$env:ProgramFiles\Tailscale\tailscale.exe" logout    # 退出登录，节点从 tailnet 移除
```

彻底卸载：

```powershell
Start-Process msiexec.exe -ArgumentList "/x `"$env:TEMP\tailscale-setup.msi`" /qn" -Verb RunAs -Wait
```

## 10. 安全与合规

- 这条通道是**私有**的：只有加入同一 tailnet 的设备能访问，公网扫不到 `4173` 和 `8000`。
- 演示账号是弱口令（`admin123`），仅因为通道私有才可接受。**不要让这条通道变成公网可访问**；如果改用第 8 节方案 2，必须先改口令。
- 授权密钥等同凭证，用完请组长在管理后台撤销（Settings → Keys）。
- 主机上挂有单位 VPN，对外提供访问前请确认符合单位网络管理规定。

## 11. 给 Agent 的一次性执行清单

把 `<AUTH_KEY>` 和 `<设备名>` 换成实际值后整体执行，任一判定失败即停止并汇报：

```powershell
$ErrorActionPreference = 'Stop'
$ts = "$env:ProgramFiles\Tailscale\tailscale.exe"

Write-Output "[1/5] 网络自检"
foreach ($h in 'controlplane.tailscale.com','pkgs.tailscale.com') {
  if (-not (Test-NetConnection -ComputerName $h -Port 443 -InformationLevel Quiet -WarningAction SilentlyContinue)) {
    Write-Output "FAIL: $h 不可达，停止"; exit 1
  }
}

Write-Output "[2/5] 安装（已装则跳过）"
if (-not (Test-Path $ts)) {
  $msi = "$env:TEMP\tailscale-setup.msi"
  Invoke-WebRequest -Uri "https://pkgs.tailscale.com/stable/tailscale-setup-latest-amd64.msi" -OutFile $msi -UseBasicParsing
  Start-Process msiexec.exe -ArgumentList "/i `"$msi`" /qn /norestart" -Verb RunAs -Wait
  Start-Sleep -Seconds 5
}

Write-Output "[3/5] 接入 tailnet"
Start-Process $ts -Verb RunAs -Wait -ArgumentList @('up','--auth-key=<AUTH_KEY>','--hostname=<设备名>','--accept-dns=false','--accept-routes=false','--reset')

Write-Output "[4/5] 验证"
$j = & $ts status --json | ConvertFrom-Json
Write-Output ("BackendState = " + $j.BackendState)
if ($j.BackendState -ne 'Running') { Write-Output "FAIL: 未接入，检查密钥与管理员身份"; exit 1 }
Write-Output ("本机 IP = " + ((& $ts ip -4) -join ', '))

Write-Output "[5/6] 连通测试（绕过代理）"
$code = (curl.exe -s -o NUL --noproxy "*" -w "%{http_code}" http://100.96.125.38:4173/)
Write-Output ("前端 HTTP = " + $code)
if ($code -ne '200') { Write-Output "FAIL: 页面不可达"; exit 1 }

Write-Output "[6/6] 把 Tailscale 网段加进系统代理绕过列表"
$k = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings"
$cur = (Get-ItemProperty $k).ProxyOverride
if ($cur -notmatch "100\.\*") {
  Set-ItemProperty $k -Name ProxyOverride -Value ($cur.TrimEnd(';') + ";100.*;*.ts.net")
  Write-Output "已追加 100.*;*.ts.net，需要完全退出浏览器再打开"
} else {
  Write-Output "绕过项已存在"
}

Write-Output "PASS: 完全退出浏览器后打开 http://100.96.125.38:4173，账号 admin / admin123"
```

成功标志：最后一行输出 `PASS`。若 `[6/6]` 打印「已追加」，务必提醒用户**完全退出浏览器再重开**，只刷新标签页不生效。

另外，如果这台机器开着 Clash 之类的代理软件，即使改了 Windows 的绕过列表，代理软件仍可能自己接管 `100.64.0.0/10`。最稳的做法是让它在演示期间关掉系统代理；退一步也要在软件内加 `IP-CIDR,100.64.0.0/10,DIRECT`。

## 12. 附：为什么不用局域网地址、为什么不挂公网

| 方案 | 可行性 | 说明 |
| --- | --- | --- |
| `192.168.11.9:5173` | 仅同局域网 | 跨网络不可达 |
| 端口映射到公网 | 不可行 | 主机在运营商 + 上级路由两层 NAT 之后，且运营商侧设备无管理权 |
| 公网域名直连 | 不可行 | 无公网 IP；实测 `61.144.67.67:5173` 超时 |
| Tailscale 组网 | 可行 | 无需公网 IP，不暴露端口，本方案；打洞失败时走中继，需用 4173 生产端口 |
| 内网穿透 | 可行 | 生成公网链接，需注册账号，暴露面较大，仅作兜底 |
