# 组员机访问不到 Dify 转发端口（33100）· 排查手册

> **面向 Agent 执行。** 按节顺序做，每节都有明确判定；命中分支就跳到指定节，不要跳步、不要凭猜测改配置。
>
> 适用现象：组员机执行 `python scripts/check_env.py --require-dify` 报 `DIFY_REACH unreachable`；或 `curl` 访问 `http://100.96.125.38:33100/v1/parameters` 返回 `000`。
>
> **所有命令均在 cmd 中执行**（不要用 PowerShell，`curl` 在 PowerShell 里是 `Invoke-WebRequest` 的别名，参数语义完全不同，会得到假结果）。

---

## 0. 先看懂链路，再看责任面

```
组员机 ──Tailscale 100.64/10──▶ 本机 wms-demo 100.96.125.38:33100
                                        │
                                        └──OpenVPN 隧道──▶ Dify 192.1.80.109:33100
```

本段很重要：**组员机不需要、也不能直连 `192.1.80.109`**。组员机没有 VPN，那个地址在它那边是不可路由的。它只能走 `100.96.125.38:33100` 这一个入口。

### 本机（组长侧）已确认的状态，不要重复验证

以下结论已于 2026-11-21 11:20 实测确认：

| 检查项 | 结果 |
| --- | --- |
| 33100 监听 | `0.0.0.0:33100 LISTENING`（PID 6352） |
| 4173 监听（对照组） | `0.0.0.0:4173 LISTENING`（PID 7424） |
| Tailscale Shields Up | 关闭 |
| 入站规则 `Dify Relay 33100` | 方向=入站，操作=允许，协议=TCP，端口=33100，配置文件=域/专用/公用 |
| 阻止 33100 的入站规则 | 无 |
| 本机自测 `100.96.125.38:33100` | 返回 `401`（通了，只是没带 key） |

**结论：本机侧目前没有可调整的地方。** 故障只可能在这三处：

- **A. 组员机系统代理劫持了 `100.64/10`**
- **B. 组员机 tailnet 数据面没通**
- **C. curl 命令用错 / 组员机出站被安全软件拦截**

若第 1 节的对照实验证明是 A 或 B，组员侧就能自行解决；只有落在「本机入站」这一格时才需要交回组长。

---

## 1. 三分钟对照实验（先做这个，信息量最大）

4173 是同一主机上的另一个监听端口（此前已用于 tailnet 远程演示），33100 是本次待查对象。两条一起打，用差异定位。注意：若 `4173` 也返回 `000`，说明对照基准本身失效，此时不能据此判定为本机入站问题，按第 2 节排查组员机。

```cmd
curl.exe -s -o NUL -w "4173 =%{http_code} %{time_total}s\n" --noproxy "*" --max-time 8 http://100.96.125.38:4173/
curl.exe -s -o NUL -w "33100=%{http_code} %{time_total}s\n" --noproxy "*" --max-time 8 http://100.96.125.38:33100/v1/parameters
```

判定矩阵：

| 4173 | 33100 | 含义 | 下一步 |
| --- | --- | --- | --- |
| `200` | `401` | 两个端口都通。`401` 是**正常响应**：`/v1/parameters` 需要 Bearer key，没带就返 401 | 跳到 **第 5 节** 收尾 |
| `200` | `000` | 组员机 tailnet 正常，唯独 33100 打不进去 → 本机入站问题 | 跳到 **第 4 节** |
| `000` | `000` | 组员机侧整体不通：代理、路由或出站拦截 | 依次做 **第 2 节 → 第 3 节** |
| 超时 / `502` | 同左 | 典型代理劫持：请求被交给了公网代理去回源 | 直接跳 **第 3 节** |

> **`401` 不是错误。** 见到 401 说明 TCP 握手、HTTP 报文往返、Dify 响应全部正常，只是没带鉴权头。把 401 当成失败是本问题里最常见的误判。

---

## 2. 确认 tailnet 数据面

### 2.1 四项基础状态

```cmd
"%ProgramFiles%\Tailscale\tailscale.exe" status
"%ProgramFiles%\Tailscale\tailscale.exe" ip -4
"%ProgramFiles%\Tailscale\tailscale.exe" ping 100.96.125.38
"%ProgramFiles%\Tailscale\tailscale.exe" netcheck
```

逐项判定：

| 检查 | 通过标准 |
| --- | --- |
| `status` 自身状态 | 第一行本机节点存在，`BackendState` 为 `Running`（`status` 末行会写 `-` 或 `idle`，不写 `offline` 或 `NeedsLogin`） |
| `status` 中的 `wms-demo` | 存在，且**不是** `offline` |
| `ip -4` | 输出形如 `100.x.y.z` |
| `ping 100.96.125.38` | 出现 `pong from wms-demo ...`。`via DERP(...)` 也可接受，只是绕中继、延迟高一些 |

### 2.2 常见误判：普通 ping

```cmd
ping 100.96.125.38
```

**这条不通是正常的**，不能作为故障依据。Windows 默认拦截入站 ICMP，本机没有放行 ICMP 的必要，也不打算放行。判定链路只认 `tailscale ping` 的 `pong`，以及 TCP 端口能否连上。

### 2.3 `tailscale ping` 失败的分支

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| `wms-demo` 显示 `offline` | 本机休眠、Tailscale 服务停摆，或本机刚重启未登录 | **交回组长**：本机需确认 Tailscale 在运行 |
| 所有 peer 都 ping 不通，但 `status` 显示 `Running` | 本机 tailscaled 数据面僵死（已知发生过的现象：`Self.Online=False`、peer 收发计数为 0） | **交回组长**：管理员执行 `net stop Tailscale && net start Tailscale`，比 `tailscale down/up` 有效 |
| 只有 `wms-demo` 不通，其他 peer 通 | 本机侧问题，同上 | 交回组长 |
| `netcheck` 显示 `UDP: blocked`、DERP 全部不可达 | 组员机所在网络限制 UDP 出站 | 尝试 `tailscale set --netfilter-mode=off` 无效时，改用 **第 7 节兜底** |
| `status` 显示 `NeedsLogin` | 登录态丢失 | 用组长的 auth key 重新 `tailscale up`，见 `docs/tailscale-authkey-troubleshooting.md` |

### 2.4 判断是否走了中继

```cmd
"%ProgramFiles%\Tailscale\tailscale.exe" ping --until-direct=false 100.96.125.38
```

出现 `via DERP(sin)` 之类表示走新加坡中继。能通即算合格，只影响速度。33100 是纯 TCP 转发，中继下仍可用，只是首字延迟会到几百毫秒。

---

## 3. 排除系统代理（最高频原因）

`100.64.0.0/10` 是 Tailscale 私有网段，而 Clash、V2Ray 一类软件的「绕过局域网」默认列表里通常**没有**这个网段。结果就是请求被丢给公网代理，代理拿着一个公网上不存在的地址去回源，一直等到超时——表现正是 `000`。

### 3.1 确认代理是否生效

```cmd
netsh winhttp show proxy
echo HTTP_PROXY=%HTTP_PROXY%
echo HTTPS_PROXY=%HTTPS_PROXY%
echo NO_PROXY=%NO_PROXY%
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings" /v ProxyEnable
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings" /v ProxyServer
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings" /v ProxyOverride
```

`ProxyEnable` 为 `0x1` 说明系统代理开着。`ProxyOverride` 里若没有 `100.*` 或 `100.64.0.0/10`，就是命中本问题。

### 3.2 直连与走代理对照

```cmd
curl.exe -s -o NUL -w "noproxy=%{http_code}\n" --noproxy "*" -m 8 http://100.96.125.38:33100/v1/parameters
curl.exe -s -o NUL -w "viaproxy=%{http_code}\n" -x http://127.0.0.1:7890 -m 8 http://100.96.125.38:33100/v1/parameters
```

第二条的 `7890` 换成代理软件实际端口（Clash 常为 7890，V2Ray 常为 10809）。

判定：`noproxy=401` 而 `viaproxy=000`（或 502）→ **代理就是元凶**。

### 3.3 处理（三选一，优先第一条）

1. 代理软件规则里加：`IP-CIDR,100.64.0.0/10,DIRECT`，以及 `DOMAIN-SUFFIX,ts.net,DIRECT`；
2. Windows：设置 → 网络和 Internet → 代理 → 手动设置代理 → 「请勿对以下列条目开头的地址使用代理服务器」追加 `100.*;*.ts.net`；
3. 演示期间直接关掉系统代理，最省事。

改完**必须完全退出浏览器/终端再重开**，只刷新不生效——代理配置是进程启动时读取的。

### 3.4 curl 通了、`check_env` 仍报 unreachable

这是曾经发生过的真实故障，现已从代码层修掉。原理值得知道，因为组员机器上若还是旧代码，就会遇到。

`curl --noproxy` 只影响 curl 自己。旧版的 `scripts/check_env.py` 与 `backend/app/services/dify.py` 都使用默认的 `urllib.request.urlopen`，它会读取 `HTTP_PROXY` / `HTTPS_PROXY`，把发往 `100.64/10` 的请求交给公网代理，于是报 `unreachable`——**而 TCP 层其实是通的**。

当前仓库里这两个文件都已改为 `build_opener(ProxyHandler({}))`，强制绕过代理。先确认自己拿到的是新版：

```cmd
findstr /C:"ProxyHandler" scripts\check_env.py backend\app\services\dify.py
```

两个文件都应命中。没有命中就先 `git pull`，再重跑自检。

若已是最新版本仍然失败，说明代理设置来自代码之外，按下面兜底：

有值就清掉当前窗口的代理变量，再重测：

```cmd
python -c "import os;print('HTTP_PROXY=',os.environ.get('HTTP_PROXY'));print('HTTPS_PROXY=',os.environ.get('HTTPS_PROXY'));print('NO_PROXY=',os.environ.get('NO_PROXY'))"
```

有值就清掉当前窗口的代理变量，再重测：

```cmd
set HTTP_PROXY=
set HTTPS_PROXY=
set ALL_PROXY=
set NO_PROXY=100.96.125.38,100.64.0.0/10,localhost,127.0.0.1
python scripts/check_env.py --require-dify
```

若这样能过，说明代理来自用户级环境变量。永久修好需要删掉用户变量（系统属性 → 环境变量），或在 `NO_PROXY` 里长期保留 `100.64.0.0/10`。

---

## 4. 4173 通、33100 不通 → 本机入站问题

到这一步，组员机侧已经证明是好的，问题在本机。组员侧**不要继续改任何配置**，把下面信息回传组长。

### 4.1 组员侧先补两条信息（用于确认不是假象）

```cmd
curl.exe -v --noproxy "*" -m 8 http://100.96.125.38:33100/v1/parameters
```

把 `curl -v` 的 `Trying 100.96.125.38:33100...` 之后那几行原文抄下来。三种结果指向不同原因：

| 输出 | 含义 |
| --- | --- |
| `Connection timed out` | 包被丢弃：入站规则未真正生效，或被更高优先级的阻止规则覆盖 |
| `Connection refused` | 包到了，但端口没有进程监听：转发进程已退出 |
| `No route to host` | 路由层面不通：tailnet 数据面问题，回到第 2 节 |

### 4.2 交给组长的处置（组长在**本机管理员 cmd**执行）

先确认转发进程活着、端口仍监听：

```cmd
netstat -ano | findstr :33100
```

没有 `LISTENING` 行，说明转发进程已经退出，在本机单开一个窗口重跑：

```cmd
node scripts/dify-relay.mjs
```

若端口在监听但仍超时，按「由宽到窄」二分：

```cmd
REM 第一步：按网段放行，排除端口规则写错的可能
netsh advfirewall firewall add rule name="TS-100.64" dir=in action=allow protocol=any remoteip=100.64.0.0/10

REM 第二步：仍未通，临时关闭防火墙定位（定位完立刻开回来）
netsh advfirewall set allprofiles state off
REM ……组员重测……
netsh advfirewall set allprofiles state on
```

`set allprofiles state off` 期间组员能通、开回来就断，就锁定为防火墙策略覆盖，需检查是否有第三方安全软件（360、火绒、企业 EDR）接管了过滤驱动——这类软件不读 Windows 防火墙规则库，必须在其自身界面里放行。

---

## 5. 链路已通之后的收尾

`401` 说明通了。按顺序做两件事，确认到应用层。

### 5.1 带 key 请求，期望 200

```cmd
curl.exe -s -o NUL -w "%{http_code}\n" --noproxy "*" -H "Authorization: Bearer <DIFY_API_KEY>" http://100.96.125.38:33100/v1/parameters
```

`<DIFY_API_KEY>` 用 `backend/.env` 里 `DIFY_API_KEY` 的值，形如 `app-` 开头。**不要把这个值写进任何文档、聊天记录或提交。**

返回 `200` = 整条链路（含 Dify 鉴权）完全打通。
返回 `401` = 端口通了但 key 不对，核对 `.env` 的值与组长发的值是否一致（注意首尾空格）。
返回 `404` = 端口上跑的不是 Dify 转发，可能是别的进程占了这个端口，回传组长。

### 5.2 跑正式自检

```cmd
cd /d D:\opt\wms-project
python scripts/check_env.py --require-dify
```

期望三项全过：

```
DIFY_BASE   http://100.96.125.38:33100
DIFY_REACH  ok
DIFY_KEY    ok
```

| 自检结果 | 原因 | 处理 |
| --- | --- | --- |
| `DIFY_REACH unreachable`，但 5.1 返回 200 | 拉到的是旧代码，自检仍走代理 | 先看第 **3.4 节**确认版本；已是新版则说明 TCP 层不通，回第 **4 节** |
| `DIFY_BASE` 显示 `192.1.80.109` | `.env` 没改 | 改成 `http://100.96.125.38:33100`，不要用 `109` 直连 |
| `DIFY_KEY` 为空 / FAIL | `.env` 里 `DIFY_API_KEY` 没填 | 填入组长单独发的 key |
| 找不到 `.env` | 路径不对 | 必须在 `backend/.env`，不是项目根目录 |

---

## 6. 一次性信息收集（卡住时整段执行，把输出回传）

```cmd
echo ===== 1. 我是谁 =====
"%ProgramFiles%\Tailscale\tailscale.exe" status
"%ProgramFiles%\Tailscale\tailscale.exe" ip -4

echo ===== 2. 数据面 =====
"%ProgramFiles%\Tailscale\tailscale.exe" ping 100.96.125.38

echo ===== 3. 对照端口 =====
curl.exe -s -o NUL -w "4173  =%{http_code}\n" --noproxy "*" -m 8 http://100.96.125.38:4173/
curl.exe -s -o NUL -w "33100 =%{http_code}\n" --noproxy "*" -m 8 http://100.96.125.38:33100/v1/parameters

echo ===== 4. 详细握手 =====
curl.exe -v --noproxy "*" -m 8 http://100.96.125.38:33100/v1/parameters

echo ===== 5. 代理 =====
netsh winhttp show proxy
echo HTTP_PROXY=%HTTP_PROXY%
echo NO_PROXY=%NO_PROXY%
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings" /v ProxyOverride

echo ===== 6. 配置 =====
python scripts/check_env.py --require-dify
```

回传时保留原始输出，不要概括。

---

## 7. 全部走不通时的兜底

如果第 2 节 `netcheck` 显示组员机所在网络封了 UDP 出站、DERP 也不可达，属于网络策略限制，组员侧无解。按优先级：

1. **屏幕共享**：组长本机演示，组员只看画面。零配置，路演最稳；
2. **本机起 4173 让学员访问页面、Dify 问答由组长代操作**：页面的只读功能不依赖 Dify，问答演示集中在一台机器上完成；
3. **临时内网穿透**：组长在本机开一条隧道生成 https 链接，组员浏览器直接打开，无需装客户端。暴露面变大，用完立即关闭。

---

## 8. 明确不要做的事

| 不要做 | 原因 |
| --- | --- |
| 把 `DIFY_BASE_URL` 改成 `http://192.1.80.109:33100` | 组员机没有 VPN，该地址不可路由，只会从「超时」变成「更久的超时」 |
| 用 `ping 100.96.125.38` 判定链路 | Windows 默认拦入站 ICMP，不通是正常的 |
| 在 PowerShell 里直接敲 `curl` | 是 `Invoke-WebRequest` 别名，参数被误解析，结果不可信。用 `curl.exe` 或 cmd |
| 把 `401` 当失败 | 401 恰恰证明链路是通的 |
| 组员侧改动本机转发进程或防火墙 | 属组长侧职责，越权改动会让问题无法复现 |
| 把 API key 写进文档、提交或聊天 | key 等同凭证，泄漏等于开放内部 Dify |
| 反复重启 Tailscale 期待自愈 | 数据面僵死重启服务有效，但路由/代理问题重启无效，先定位再动手 |

---

## 9. 判定总表（速查）

| 现象 | 定位 | 处理节 |
| --- | --- | --- |
| `33100=401` | 链路已通 | 第 5 节 |
| `33100=000`，`4173=200` | 本机入站 | 第 4 节 |
| 两者都 `000` | 组员机出向 | 第 2、3 节 |
| 超时 / `502` | 代理劫持 | 第 3 节 |
| `tailscale ping` 有 pong，端口仍 `000` | 防火墙或代理 | 第 3.2、第 4 节 |
| `tailscale ping` 无 pong | tailnet 数据面 | 第 2.3 节 |
| `curl` 通、`check_env` 不通 | 旧版自检走了代理 | 第 3.4 节 |
| `curl -v` 报 `refused` | 转发进程退出 | 第 4.2 节 |
