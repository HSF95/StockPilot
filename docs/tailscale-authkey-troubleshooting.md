# Tailscale 预授权密钥接入失败 · 排查记录

> 面向对象：组长及其排查 Agent
> 记录人：组员（wms-huangyun 本机）
> 记录时间：2026-11-21 09:50 (GMT+8)
> 用途：定位"新生成的预授权 key 全部无法接入 tailnet"的根因

---

## 一、问题概述

| 项 | 内容 |
| --- | --- |
| 目标 | 在本机用组长提供的预授权 key 接入 Tailscale tailnet，访问 WMS 演示环境 |
| 演示环境 | `http://100.96.125.38:5173`（MagicDNS：`wms-demo.tailea5826.ts.net`） |
| 期望设备名 | `wms-huangyun` |
| **当前现象** | **接入失败，本机停在 `NeedsLogin` / `NoState`，拿不到 `100.x` 地址** |
| **核心事实** | **组长今天新生成的 3 把 key，全部被服务端判定 `invalid key`** |

时间线：
- **2026-11-20**：用第一把 key（`kcAKpLNVZd11CNTRL…`）接入**成功**，节点 `wms-huangyun`，地址 `100.117.134.10`，演示站点 HTTP 200，一切正常。
- **2026-11-21 上午**：组长 "remove 掉昨天的组网链接，生成了新的 key"。此后用新 key 接入**全部失败**。

---

## 二、关键证据：服务端明确拒绝 key

三把新 key 在 `logout` 后执行 `tailscale up --auth-key=...`，服务端均返回：

```
backend error: invalid key: API key k439Bg3fCw11CNTRL not valid
backend error: invalid key: API key kdLNDGi4JF11CNTRL not valid
backend error: invalid key: API key kNoibSgwWx11CNTRL not valid
```

| # | key ID（服务端报错返回段） | 完整 key 长度 | 服务端判定 |
| --- | --- | --- | --- |
| 1 | `k439Bg3fCw11CNTRL` | 62 | `invalid key` |
| 2 | `kdLNDGi4JF11CNTRL` | 62 | `invalid key` |
| 3 | `kNoibSgwWx11CNTRL` | 61 | `invalid key` |

> 注：完整明文 key 未写入本文档。表中 ID 段是服务端错误信息原样返回的部分，可直接在管理后台用该 ID 定位对应 key。
> 第 3 把长度少 1 位，但已逐字符核对无空白/隐藏字符；且服务端返回的是 `invalid key` 而非格式解析错误，说明 key 格式已被正确解析，长度差异不是根因。

`status --json` 关键字段（接入失败后）：

```json
{
  "Version": "1.104.7-tfb3b9b296-g0651cc45e",
  "BackendState": "NeedsLogin",
  "HaveNodeKey": true,
  "AuthURL": "",
  "TailscaleIPs": null,
  "Self": {
    "HostName": "LAPTOP-RNNVISPP",
    "NodeID": 0,
    "TailscaleIPs": null,
    "Relay": "sin"
  }
}
```

`HaveNodeKey: true` 但 `NodeID: 0`、`TailscaleIPs: null`：本机已生成节点密钥，但**认证握手从未完成**，始终没拿到组网身份。

另有一个反常现象：`up --json` 会瞬时返回 `{"BackendState":"Running"}`，但 8–18 秒后必然退回 `NoState` / `NeedsLogin`。说明客户端与服务端有过短暂交互，但认证最终失败。

---

## 三、本机侧已排查并排除的因素

| 排查项 | 实测结果 | 结论 |
| --- | --- | --- |
| key 字符串完整性 | 逐字符核对（od -c），无空白、无隐藏字符，与组长提供的完全一致 | ✅ 排除复制错误 |
| key 来源 | 组长确认在 **Tailscale 官网**生成，非自建 headscale | ✅ 排除控制面不匹配 |
| 控制面连通性 | `https://controlplane.tailscale.com/` → HTTP 302，2.68s | ✅ 排除网络不通 |
| 自定义控制面 | 环境变量中无 `TAILSCALE_LOGIN_SERVER` 等设置 | ✅ 排除指向错误控制面 |
| 客户端版本 | Tailscale 1.104.7（`fb3b9b2964ace04490fbd65d4f26a0eaf362131f`） | ✅ 正常 |
| tailscaled 服务 | Running；进程曾僵死（PID 7756/9008），已重启（现 10936/23248） | ✅ 已恢复 |
| 系统时间 | 2026-11-21 09:47:35 GMT+8，正常 | ✅ 排除时间偏差导致 key 过期 |
| 本机登录态 | 已 `logout` 清理为干净的 `NeedsLogin` | ✅ 无旧状态干扰 |

**结论：本机侧所有已知因素均已排除。服务端每次都明确返回 `invalid key`，问题在 key 本身或其所属 tailnet 的状态。**

---

## 四、本机已尝试的操作（均未成功）

1. `tailscale up --auth-key=<key> --hostname=wms-huangyun --reset` → 返回 0 但状态不变
2. 提权（管理员）执行同样的 `up` → 同样无效
3. `tailscale down` 再 `up` → 状态机无响应
4. 重启 tailscaled 服务 → 进程 PID 已更换，但接入仍失败
5. `logout` 后 `up` → **关键突破**：暴露出明确的 `invalid key` 错误

---

## 五、请组长 Agent 重点排查的方向

### 方向 1（最可能）：key 生成在"已删除/已重建"的 tailnet 下
组长提到 "remove 掉昨天的组网链接"。请核查：
- 管理后台右上角当前选中的是哪个 tailnet？是否与昨天（`tailea5826.ts.net`）是**同一个**？
- 如果旧 tailnet 被删除/重建，而组长是在**仍旧缓存的后台页面**里生成新 key，生成的 key 会属于一个已不存在的网络，从而立即无效。
- 请确认新 key 所属 tailnet 的 **MagicDNS 后缀**是否仍是 `tailea5826.ts.net`。若已变化，需要重新确认演示主机的新地址。

### 方向 2：key 状态异常
在 **Settings → Keys** 页面，用上表的 key ID 定位这 3 把 key，确认：
- 状态是否为 **Active / Unused**？
- 是否生成后立刻变成 **Used / Revoked / Expired**？
- 是否为**一次性 key** 且已在其他设备上被消费过？

### 方向 3：交叉验证（最快定位）
让组长用**自己的电脑**拿其中一把 key 执行一次：
```
tailscale up --auth-key=<key> --hostname=test-verify
```
- 若组长机器也报 `invalid key` → **100% 确认是 key/服务端问题，与组员电脑无关**。
- 若组长机器能成功 → 请回传其 `tailscale status --json` 和客户端版本，重点比对登录服务器地址差异。

### 方向 4：tailnet 是否处于试用/过期状态
若该 tailnet 是试用型，删除重建或过期可能导致签发 key 失效，需要重新激活或升级。

---

## 六、拿到有效 key 后的接入方式（本机已就绪）

本机当前为干净的 `NeedsLogin` 状态，无需再做清理。拿到确认 Active 的 key 后，一条命令即可：

```
tailscale up --auth-key=<有效key> --hostname=wms-huangyun --accept-dns=false --accept-routes=false --reset
```

验证：
```
tailscale status
tailscale ping wms-demo
```

判定成功标准：`BackendState: Running`、节点 `wms-huangyun`、地址 `100.x`、能 ping 通 `wms-demo`。

---

## 七、补充说明

- 期间的排查日志、临时脚本均已清理，未在系统留下含明文密钥的文件。
- 本机 WMS 本地服务（后端 8000 / 前端 5173）与本次 Tailscale 问题无关；后台任务曾提示其进程被环境回收，如需可单独重启。

---

## 八、组长侧核对结果与处置（2026-11-21 09:55）

### 8.1 从 `wms-demo` 本机读到的事实

| 项 | 实测值 | 说明 |
| --- | --- | --- |
| 本机状态 | `BackendState: Running` | 控制面、DERP、DNS 都正常 |
| tailnet | `Name: hsf95.github`，`StableID: TRB8iDkHJ821CNTRL` | 网络本身健康，没被删除或重建 |
| MagicDNS | `tailea5826.ts.net` | 与昨天一致，后缀没变 |
| 成员 | 1 个用户 `HSF95@github`，4 台设备 | 免费额度 3 用户 / 100 设备，**远未触顶** |
| `wms-huangyun` | `100.117.134.10`，离线（6 分钟前还有心跳） | **设备记录仍在列表里** |
| 33100 转发 | 经 `100.96.125.38:33100` 访问 `/v1/parameters` → 200，72 ms | 组长侧通道就绪，等人接进来 |

由此可以定两件事：**不是网络问题，也不是名额问题**；`remove` 那次操作没有真正删掉这台设备（它还在设备列表里，只是离线）。旧 key `kcAKpLNVZd11CNTRL` 与新 key `k439Bg3fCw11CNTRL` 的 ID 后缀同为 `11CNTRL`，说明两批 key 来自**同一个控制面**，"控制面不一致"这条也排除了。

### 8.2 `invalid key` 只剩三种可能

服务端说的是 `not valid`，不是格式错误，所以 key 被正确解析了，只是查不到有效记录。可能原因是：

1. **key 属于另一个 tailnet**——后台当时选中的不是 `hsf95.github`（用别的账号登录过，或浏览器会话停在另一个网络）。
2. **key 已失效**——生成后被撤销、删除，或有效期设成了当天已过的时间。
3. **字符串在传递中损坏**——注意三把长度是 62 / 62 / 61，同一批生成的 key 长度应当完全一致，**长度不一致本身就说明至少有一把少了或多了一个字符**，可能是聊天工具换行、复制时被截断。

### 8.3 只有组长能做的核对（两分钟）

1. 打开管理后台，**左上角必须显示 `hsf95.github`**。不是的话，先把 tailnet 切回来，再生成 key。
2. `Settings → Keys`，用 `k439Bg3fCw11CNTRL`、`kdLNDGi4JF11CNTRL`、`kNoibSgwWx11CNTRL` 三个 ID 逐个搜：
   - **一个都搜不到** → 落在别的 tailnet 了，这就是根因；
   - 搜到但状态是 `Revoked` / `Expired` → 直接重生成；
   - 搜到且是 `Active` / `Unused` → 字符串损坏，重生成后**用右侧 Copy 按钮**复制，走不会自动换行的渠道（文件、网盘、邮件）传。
3. 新 key 的参数：`Reusable` 开、`Ephemeral` 关、有效期 1 天（`Pre-approved` 只在开启设备审批时才出现，没有该项属正常）。

### 8.4 不必用 key 的备用路线（推荐先试这条）

key 这条路 5 分钟内不通就直接走浏览器授权，完全绕开 key：

```
tailscale login --hostname=wms-huangyun
```

它会打印一个 `https://login.tailscale.com/a/...` 链接，**由组长在自己的浏览器里打开并授权**（组长就是 `HSF95@github`，同一用户，不占新的用户席位）。组员机随即变成 `Running` 并拿到 `100.x` 地址。

### 8.5 接入成功后的收尾

1. 设备列表里若出现两条 `wms-huangyun`，删掉离线的那条（`100.117.134.10`），避免后面认错节点。
2. 组员机验证：`tailscale ping wms-demo` 能通。
3. 再验真正的目标：`backend` 目录下执行 `.venv\Scripts\python.exe ..\scripts\check_env.py . --require-dify`，末行 `PASS`、`DIFY_REACH ok`。
4. 说明：接入 tailnet 的用途**只有一个**——让组员机后端能访问 `100.96.125.38:33100` 的 Dify 转发。演示站点仍跑在组员机本机，学员访问的是组员机的局域网地址，与 tailnet 无关。

### 8.6 09:59 后台截图修正了 8.2 的推断

组长提供了管理后台两页截图，事实变成这样：

`Settings → Keys` 页面顶部写着 **"You don't have any valid auth keys"**，下面列出 **6 recently invalidated auth keys**。其中今天生成的三把（`k439Bg3fCw11CNTRL`、`kdLNDGi4JF11CNTRL`、`kNoibSgwWx11CNTRL`）创建于 Nov 21、到期 Feb 19 2027，**类型全部是 `Single-use`，且已进入"最近失效"**。

这条事实推翻了 8.2 的第 3 条（字符串损坏）：字符串如果被截断，服务端根本不会留下"已使用"的记录。**一次性 key 只有被用掉才会失效**，说明这三次 `tailscale up` 其实都成功发起了注册，随后才掉线。这也解释了那个反常现象——`up --json` 瞬时返回 `Running`，8~18 秒后退回 `NoState` / `NeedsLogin`：认证是过了的，是**过了之后没站住**，等到客户端重试时，那把一次性 key 已经被消费，于是报 `invalid key`。三把 key 对应三次尝试，一把不剩。

再对照 `Machines` 页：`wms-huangyun` 仍在列表里，地址 `100.117.134.10`，**Last seen 9:56**（截图时 9:59），状态是灰点。既没有出现"待批准"的节点，也没有出现第二个 `wms-huangyun`，说明它每次都是**以原节点身份**短暂连上再掉。设备审批（device approval）这条可以排除。

所以真正要查的不是 key，而是**为什么认证成功后连接维持不住**。已知的高概率诱因：排查过程中反复 `tailscale logout` / 重启 tailscaled 服务，把刚完成认证的状态又清掉了；每清一次就要重认证一次，一次性 key 因此被逐个烧掉。

### 8.7 修正后的操作顺序

**第 0 步：先删掉离线节点。** `Machines` 页找到 `wms-huangyun`（`100.117.134.10`，灰点）→ 行末菜单 → `Remove`。避免重新加入后出现两条同名记录。

**第 1 步：改用 Reusable key，别再烧一次性 key。** `Keys` 页 → `Generate auth key…`：

- `Reusable`：**开**（一次性 key 在中途失败时只能重生成，现场太贵）
- `Ephemeral`：关
- `Tags`：关。打标签会改写设备的访问身份，默认 ACL 下打过标签的节点与用户设备之间不一定互通，演示环境不要动
- `Expiry`：1 day
- `Pre-approved`：**这个弹窗里没有是对的**——它只在 tailnet 开启了"手动审批设备"时才出现。没有这一项说明设备审批是关的，新设备自动批准，也就等于这一点已被排除（与 8.6 的判断一致）

**第 2 步：一次执行，别中途打断。** 组员机 cmd（管理员）：

```bat
tailscale logout
tailscale up --auth-key=<新key> --hostname=wms-huangyun --accept-routes=false --reset
```

执行完**等 30 秒以上，期间不要重启服务、不要重复执行 up、不要点客户端的登录按钮**。客户端在认证后有一步是写状态并同步节点列表，这段时间里被别的命令打断，就会回到 `NoState`。

**第 3 步：不加 key 的等价路线。** 若第 2 步仍掉线，改用浏览器授权，完全不碰 key：

```bat
tailscale login --hostname=wms-huangyun
```

它会打印 `https://login.tailscale.com/a/...`，由**组长在自己的浏览器里打开并点 Connect**（组长即 `HSF95@github`，同一用户，不新增席位）。链接一次性、约十分钟有效。

**第 4 步：掉线时回传这两段。** 若还是连不上，让组员执行 `tailscale status --json`，回传 `BackendState`、`Health`、`Self.NodeID`、`Self.TailscaleIPs` 四项。`Health` 里会直接写出掉线原因（如 `login-state`、`want-running`），比猜快。

### 8.8 10:14 的关键发现：认证一直是通的

组长侧节点列表变成这样：

```
100.96.125.38   wms-demo         在线    ← 组长机
100.68.71.15    laptop-rnnvispp  离线（4 分钟前还在）   ← 组员机
100.103.185.78  wms-lxq          在线
100.107.38.62   wms-lan          离线（41 分钟前）
```

两点：

1. `laptop-rnnvispp` 就是组员那台（主机名与 8.1 里的 `HostName: LAPTOP-RNNVISPP` 一致），**它拿到了 `100.68.71.15`，说明注册、认证、地址分配全部成功**，key 与浏览器授权都不是问题。
2. `wms-huangyun` 已从列表消失，说明第 0 步的 Remove 生效了；新节点之所以没叫 `wms-huangyun`，是 `--hostname` 那条没落到这次注册上（浏览器授权那条路线不带该参数）。名字不影响连通性。

因此真正的问题收窄成一句话：**那台机器连上之后待不住，几十秒到几分钟就掉线**。这与 8.1 记录的"tailscaled 进程曾僵死、多次重启"是同一个症状，指向客户端本身不稳定，而不是凭据问题。

### 8.9 现在该做的三件事（按推荐顺序）

**A. 修客户端（首选，约 10 分钟）**

Windows 上 tailscaled 反复挂死的标准治法是把状态目录一起清掉重装：

1. 设置 → 应用 → 卸载 Tailscale
2. 管理员 cmd：`rmdir /s /q "C:\ProgramData\Tailscale"`
3. 重新安装（tailscale.com/download/windows），装完托盘登录一次
4. 登录后**等 1 分钟不做任何操作**，看托盘是否稳定显示 Connected

**B. 邀请他做独立用户（治身份，不治掉线）**

管理后台 → `Users` → `Invite`，填他的邮箱。免费版 3 个用户，当前用 1 个，还够。他被邀请后用自己的账号登录，不再共享组长的 GitHub 凭据，也不会再消耗 auth key。

但要说清楚：**邀请只换身份，治不了掉线**。若他的客户端本身在崩，换成自己的账号照样会掉。

**C. 兜底：换机或改通道**

- `wms-lxq`（`100.103.185.78`）现在在线且已在网内，临时换它做演示机最省事。
- 若不想换机，也可以在组长机开 Funnel，把 33100 变成公网 https 地址，组员那台**完全不需要 Tailscale**；代价是该端口对公网可见，需组长确认可接受。

**判定掉线原因的一句话**：组员执行完 `up` 后 30 秒内跑 `sc query Tailscale`。若服务是 `STOPPED`，是客户端在崩；若仍是 `RUNNING` 但 `status` 退回 `NeedsLogin`，是状态被清，查 `status --json` 的 `Health` 字段。
