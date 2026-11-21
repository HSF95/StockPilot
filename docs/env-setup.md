# 开发环境搭建指南

面向两类读者：**组员**（只需要把一段话发给自己的 AI 助手）和 **Agent**（照着步骤执行即可）。

每一步都有判定标准。判定不通过就停下，不要继续往下走——上一步没通，后面所有现象都是它的后果，继续排查只会浪费时间。

---

## 0. 怎么用这份文档

**组员**：把下面这段话复制给你的 AI 助手。

> 请读取 `docs/env-setup.md`，按里面的步骤在我的 Windows 电脑上搭建这个项目的开发环境。每完成一步，把该步的判定结果告诉我；判定不通过就停下，不要跳过。涉及需要我本人操作的地方（粘贴 SSH 公钥、在浏览器登录）请明确提示我。

**Agent**：从第 1 节开始顺序执行。遇到"人工介入"标记的步骤，停下来等人确认。

整个流程约 25~40 分钟，其中依赖下载占大部分时间。

---

## 1. 前置条件

| 项目 | 要求 | 不满足怎么办 |
| --- | --- | --- |
| 操作系统 | Windows 10 / 11 x64 | 本指南只覆盖 Windows；macOS 见文末 |
| 磁盘空间 | 剩余 2 GB 以上 | 前端依赖约 400 MB，虚拟环境约 100 MB |
| 网络 | 能访问 `registry.npmjs.org` 与 `pypi.org` | 见第 2 节自检与第 11 节兜底 |
| GitHub | 已被邀请为仓库协作者 | 找组长确认，账号没被邀请会 `403` |
| 权限 | 安装软件时能点 UAC 的"是" | 装 Node、Python 需要管理员权限 |

**不需要**：PostgreSQL、MySQL、Docker、Visual Studio、任何数据库客户端。

> 开发阶段数据库用 SQLite，随 Python 自带，**无需安装任何数据库服务**。对外技术方案写的是 PostgreSQL，但那只在正式部署时用，切换只需改一行 `DATABASE_URL`，本地开发完全不涉及。

---

## 2. 第 0 步：网络自检

先确认依赖源可达。这一步 30 秒，能省掉后面 20 分钟的困惑。

```powershell
$ok = $true
foreach ($u in @(
    'https://registry.npmjs.org/vue',
    'https://pypi.org/simple/fastapi/'
)) {
    try {
        $r = Invoke-WebRequest -Uri $u -UseBasicParsing -TimeoutSec 10 -Method Head
        Write-Output ("[OK]   {0}  HTTP {1}" -f $u, $r.StatusCode)
    } catch {
        Write-Output ("[FAIL] {0}" -f $u)
        $ok = $false
    }
}
Write-Output $(if ($ok) { 'SELF-CHECK: PASS' } else { 'SELF-CHECK: FAIL' })
```

**判定**：最后一行是 `SELF-CHECK: PASS`。

**不通过**：

1. 先检查是不是开着代理或 VPN。有些代理会把 `pypi.org` 也劫持掉，试着临时关闭系统代理再测一次；
2. 若只是访问慢，可以走国内镜像（第 6 步的脚本会自动回退到镜像）；
3. 完全不通时，让组长提供离线依赖包（见第 11 节）。

---

## 3. 第 1 步：安装三件套

版本要求是硬性的，低版本会在启动时报语法错误或依赖不兼容。

| 工具 | 版本要求 | 已验证版本 |
| --- | --- | --- |
| Git | 任意较新版本 | 2.56 |
| Node.js | **20.19 及以上**（推荐 22 LTS） | 22.22 |
| Python | **3.10 及以上**（推荐 3.12 / 3.13） | 3.13 / 3.14 |

### 3.1 Git

下载：<https://git-scm.com/download/win>（一路默认即可，保持 "Git from the command line and also from 3rd-party software"）。

### 3.2 Node.js

下载：<https://nodejs.org/zh-cn> 选 **LTS** 版。

> 不要装 Current 版，也不要装 18 以下的版本。Vite 8 要求 20.19+，低版本会在 `npm run dev` 时直接报错。

### 3.3 Python

下载：<https://www.python.org/downloads/>，安装第一屏**务必勾选 `Add python.exe to PATH`**。

这一步漏勾是最高频的返工原因——装完 `python` 命令仍然找不到。

### 3.4 验证安装

**这一步必须新开一个终端**（PATH 变更只对新进程生效）。

```powershell
git --version
node -v
npm -v
python -V
```

**判定**：四条都输出版本号，且 Node ≥ v20.19、Python ≥ 3.10。

若某条提示"不是内部或外部命令"：

- 刚装完 → 关掉终端重开；
- 仍然不行 → 该工具没进 PATH。初始化脚本会去常见安装目录探测，一般能兜住；若脚本也找不到，重装并注意勾选加入 PATH 的选项。

---

## 4. 第 2 步：配置 Git 身份与 SSH 密钥

### 4.1 身份

```powershell
git config --global user.name  "你的真实姓名"
git config --global user.email "你的GitHub邮箱"
git config --global core.autocrlf true
```

姓名用真实姓名，提交记录里要能对上人。

### 4.2 生成密钥（已有则跳过）

```powershell
if (-not (Test-Path "$env:USERPROFILE\.ssh\id_ed25519")) {
    ssh-keygen -t ed25519 -C "你的GitHub邮箱" -f "$env:USERPROFILE\.ssh\id_ed25519" -N '""'
}
Get-Content "$env:USERPROFILE\.ssh\id_ed25519.pub"
```

### 4.3 固定走 443 端口（国内网络必做）

GitHub 的 22 端口在很多网络下会被重置，表现为 `Connection reset by ...` 或一直卡住。改用 443 端口可以绕开：

```powershell
$cfg = "$env:USERPROFILE\.ssh\config"
if (-not (Test-Path $cfg)) { New-Item -ItemType File -Path $cfg -Force | Out-Null }
$content = Get-Content $cfg -Raw -ErrorAction SilentlyContinue
if ($content -notmatch 'ssh\.github\.com') {
    Add-Content $cfg "`nHost github.com`n  HostName ssh.github.com`n  Port 443`n  User git`n"
    Write-Output "已写入 SSH 配置"
} else {
    Write-Output "SSH 配置已存在，跳过"
}
```

### 4.4 人工介入：粘贴公钥

1. 把 4.2 最后输出的内容整行复制（以 `ssh-ed25519` 开头）；
2. 浏览器打开 <https://github.com/settings/keys> → **New SSH key** → 标题随意 → 粘贴 → Add SSH key。

### 4.5 验证

```powershell
ssh -T git@github.com
```

**判定**：输出 `Hi <你的用户名>! You've successfully authenticated, but GitHub does not provide shell access.`

首次连接会问 `Are you sure you want to continue connecting?`，输入 `yes` 回车。

- 报 `Permission denied (publickey)` → 公钥没粘上或粘错行，重新执行 4.2 取公钥；
- 报 `Connection reset` → 4.3 的配置没生效，检查 `~/.ssh/config` 内容。

---

## 5. 第 3 步：克隆仓库

```powershell
cd $env:USERPROFILE\Desktop
git clone git@github.com:HSF95/StockPilot.git wms-project
cd wms-project
```

**判定**：

```powershell
git log --oneline -1     # 能看到一条提交记录
Test-Path docs\PRD.md    # True
```

若报 `Repository not found`：当前 SSH 身份没有这个私有仓库的权限，找组长把你的 GitHub 账号加为协作者。

---

## 6. 第 4 步：一键初始化

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup-dev.ps1
```

脚本做六件事，全程约 3~8 分钟（取决于网速）：

| 步骤 | 内容 | 失败时常见原因 |
| --- | --- | --- |
| 1/6 | 检查 git / node / npm / python 及版本 | 版本过低、装了没进 PATH |
| 2/6 | 创建 `backend/.venv` | 磁盘满、Python 缺 venv 模块 |
| 3/6 | 装后端依赖（失败自动换清华镜像） | 网络阻断 |
| 4/6 | 装前端依赖（失败自动换 npmmirror） | 网络阻断、旧 `node_modules` 残留 |
| 5/6 | 生成 `backend/.env` | 无 |
| 6/6 | 建库灌数 + 自检 | 见下 |

**判定**：最后两行是

```
  [OK]   自检通过
PASS: 开发环境就绪
```

自检的六项输出应当全部正常：

```
IMPORT ok                 依赖装好且应用能启动
TABLES 18                 18 张表建齐
USERS 2                   两个演示账号
MATERIALS 24              种子数据已灌入
LEDGER_MISMATCH 0         账实一致（库存 = 流水累计）
FRONTEND_DEPS ok          前端依赖在位
```

**这一步是幂等的**，可以重复执行：已存在的虚拟环境、依赖、数据库都会跳过，不会覆盖你的数据。

重置演示数据（会清空本地改动）：

```powershell
cd backend
.venv\Scripts\python.exe seed.py --reset
```

---

## 7. 第 5 步：启动与验收

```powershell
cd $env:USERPROFILE\Desktop\wms-project
powershell -ExecutionPolicy Bypass -File scripts\start-dev.ps1
```

脚本会拉起后端 8000 与前端 5173，并**轮询确认两者真正可用**（不是"进程起来了"就算成功）。

**判定**：

```
PASS: 开发环境已启动
  本机访问    http://localhost:5173
```

若提示"端口 8000 已被占用"，说明已经有实例在跑，先关掉旧进程再启动。

### 浏览器验收

1. 打开 <http://localhost:5173>；
2. 用 `admin / admin123` 登录（管理员，全权限）；另一个账号 `clerk / user123` 是普通仓管，做不了基础配置的写操作；
3. 进入驾驶舱，应能看到指标卡片与图表，而不是空白；
4. 左侧点"库存查询"，应有 27 条库存记录。

**四项都对，环境就通了。**

### 停止服务

关掉脚本弹出的两个终端窗口即可，或在任务管理器结束 `python` 与 `node` 进程。

---

## 8. 第 6 步：日常协作节奏

环境搭好后，每天的动作只有三个：

```powershell
# 1. 开工前先拉最新
git pull origin main

# 2. 从最新 main 开一条短分支（活不过一天）
git switch -c feat/你的任务名

# 3. 改完提交并推送
git add -A
git commit -m "feat(模块): 一句话说明做了什么" -m "为什么这么做、怎么验证的"
git push -u origin feat/你的任务名
```

推完后到 GitHub 页面发 Pull Request，由组长合并。

流程图与冲突处理见 `docs/collaboration.md`；第一次用 GitHub 的完整步骤见 `docs/github-onboarding.md`。

---

## 9. 一次性执行清单

以下可以直接整体粘贴到 PowerShell。分三段，段与段之间有一次人工确认。

### 段 A：环境探测与克隆（全自动）

```powershell
$ErrorActionPreference = 'Continue'
Write-Output "=== [1] 工具版本 ==="
foreach ($c in 'git','node','npm','python') {
    $cmd = Get-Command $c -ErrorAction SilentlyContinue
    if ($cmd) { Write-Output ("  {0,-7} {1}" -f $c, (& $c --version 2>&1 | Select-Object -First 1)) }
    else      { Write-Output ("  {0,-7} 缺失" -f $c) }
}

Write-Output "=== [2] 依赖源可达性 ==="
foreach ($u in 'https://registry.npmjs.org/vue','https://pypi.org/simple/fastapi/') {
    try { $r = Invoke-WebRequest $u -UseBasicParsing -Method Head -TimeoutSec 10
          Write-Output ("  OK   {0} {1}" -f $r.StatusCode, $u) }
    catch { Write-Output ("  FAIL {0}" -f $u) }
}

Write-Output "=== [3] SSH 连通性 ==="
$out = ssh -o StrictHostKeyChecking=accept-new -T git@github.com 2>&1
Write-Output ("  " + $out)

Write-Output "=== [4] 克隆 ==="
Set-Location $env:USERPROFILE\Desktop
if (Test-Path .\wms-project) { Write-Output "  已存在，跳过克隆" }
else { git clone git@github.com:HSF95/StockPilot.git wms-project }
Set-Location .\wms-project
git log --oneline -1
```

**人工确认点**：第 [3] 项输出 `Hi <用户名>!` 才继续；否则先完成第 4 节的 SSH 密钥配置。

### 段 B：初始化与启动（全自动，3~8 分钟）

```powershell
Set-Location $env:USERPROFILE\Desktop\wms-project
powershell -ExecutionPolicy Bypass -File scripts\setup-dev.ps1
if ($LASTEXITCODE -ne 0) { Write-Output "初始化失败，按上方 FAIL 提示处理，不要继续"; return }
powershell -ExecutionPolicy Bypass -File scripts\start-dev.ps1
```

**人工确认点**：脚本最后一行是 `PASS: 开发环境已启动`。

### 段 C：接口层自检（可选，服务运行中执行）

```powershell
Set-Location $env:USERPROFILE\Desktop\wms-project\backend
.venv\Scripts\python.exe smoke_test.py http://127.0.0.1:8000
```

**判定**：输出全部通过、无 `FAIL`。这一条能证明前后端契约没被改坏。

---

## 10. 故障表

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| `python` 不是内部或外部命令 | 安装时没勾 Add to PATH | 重装勾选；或直接跑 `setup-dev.ps1`（脚本会自动探测常见目录） |
| `node -v` 显示 v18 或更低 | 装了旧版 | 卸载后装 Node 22 LTS |
| `setup-dev.ps1` 报"无法加载文件，未对文件进行数字签名" | 执行策略限制 | 用 `powershell -ExecutionPolicy Bypass -File scripts\setup-dev.ps1` 启动 |
| 脚本输出中文乱码或报"字符串缺少终止符" | 脚本被编辑器另存为无 BOM 的 UTF-8 | 从仓库重新拉取脚本，不要用记事本另存 |
| `pip install` 卡住或超时 | 网络阻断 | 脚本会自动换清华源；仍失败则找组长要离线包 |
| `npm install` 报 `ERESOLVE` | 依赖版本冲突 | 删除 `frontend\node_modules` 与 `package-lock.json` 后重跑 |
| `npm install` 很慢 | 默认源在国外 | 脚本会回退 npmmirror；也可手动 `npm config set registry https://registry.npmmirror.com` |
| `ssh -T git@github.com` 报 `Connection reset` | 22 端口被拦 | 按 4.3 配置 `ssh.github.com:443` |
| `Permission denied (publickey)` | 公钥没粘或粘错 | 重取公钥，粘贴整行（以 `ssh-ed25519` 开头） |
| `git clone` 报 `Repository not found` | 账号不是协作者 | 找组长添加，注意是给你**当前这个** GitHub 账号 |
| 启动报"端口 8000 已被占用" | 已有实例在跑 | 关掉旧进程，或确认是否已经在用 |
| 页面空白、控制台 `/api` 请求失败 | 后端没起来 | 单独执行 `cd backend; .venv\Scripts\python.exe -m uvicorn app.main:app --port 8000` 看报错 |
| 登录提示用户名或密码错误 | 数据库是旧数据或没灌种子 | `cd backend; .venv\Scripts\python.exe seed.py --reset` |
| 浏览器打开 5173 一直转圈 | 系统代理劫持了 localhost | 代理绕过列表加 `localhost;127.0.0.1`，或临时关闭代理 |
| 自检 `IMPORT fail` | 依赖残缺 | 删 `backend\.venv` 后重跑 `setup-dev.ps1` |
| `LEDGER_MISMATCH` 不为 0 | 本地数据被手工改过 | `seed.py --reset` 重置；若是改代码导致，回头查 `StockService` 是否被绕过 |

---

## 11. 网络受限时的兜底

若第 0 步自检就失败，说明这台机器装不了在线依赖。按优先级：

1. **换网络**：手机热点通常能绕过公司/校园网的出站限制，是最快的验证方式；
2. **用镜像**：`setup-dev.ps1` 已内置自动回退；也可手动指定
   `pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt`；
3. **离线包**：请组长在有网机器上执行

   ```powershell
   cd backend
   .venv\Scripts\python.exe -m pip download -d ..\offline-wheels -r requirements.txt
   ```

   把 `offline-wheels` 目录发给你，然后

   ```powershell
   .venv\Scripts\python.exe -m pip install --no-index --find-links=..\offline-wheels -r requirements.txt
   ```

   前端同理，可整个复制 `node_modules` 目录（Node 大版本相同即可用）。

---

## 12. 验收清单

全部勾上才算环境就绪：

- [ ] `git`、`node`（≥20.19）、`npm`、`python`（≥3.10）四条命令都有版本输出
- [ ] `ssh -T git@github.com` 返回 `Hi <用户名>!`
- [ ] 仓库已克隆到本地，`git log` 有记录
- [ ] `setup-dev.ps1` 最后一行是 `PASS: 开发环境就绪`
- [ ] 自检六项：`IMPORT ok`、`TABLES 18`、`USERS 2`、`MATERIALS 24`、`LEDGER_MISMATCH 0`、`FRONTEND_DEPS ok`
- [ ] `start-dev.ps1` 最后一行是 `PASS: 开发环境已启动`
- [ ] 浏览器能用 `admin / admin123` 登录，驾驶舱有图表，库存查询有数据
- [ ] （可选）`smoke_test.py` 全部通过

---

## 13. 与演示环境的关系

两套东西不要混：

| | 本地开发环境 | 演示环境 |
| --- | --- | --- |
| 地址 | `http://localhost:5173` | `http://100.96.125.38:4173` |
| 谁在用 | 你自己，边改边看 | 组员、评审，只看不改 |
| 数据 | 各自的 `backend/wms.db` | 组长机器上的那一份 |
| 改动是否自动生效 | 是（热更新） | 否，需要重新构建 |

本地怎么改都不影响演示环境——**这是刻意的设计**，每人一套库、只通过 Git 交换代码。要看别人的改动，走 `git pull` 与 PR，不要试图去连别人的数据库。

演示环境的接入方法见 `docs/remote-access.md`（那份同样是写给 Agent 执行的）。

---

## 14. 不需要安装的东西

明确列出来，避免多装、装错：

| 不装 | 原因 |
| --- | --- |
| PostgreSQL / MySQL | 开发用 SQLite，无需数据库服务 |
| Navicat / DBeaver | 需要看数据时用 `sqlite3` 或 Python 脚本即可 |
| Docker | 本项目不涉及容器 |
| 全局 Vue CLI / Vite | 依赖在项目内，用 `npm run` 调用 |
| 全局 TypeScript、ESLint | 同为项目内依赖 |
| Python 的 poetry / conda | 用 `venv` + `requirements.txt` 即可 |

需要但可选：VS Code（或任意编辑器）+ 扩展 `Vue - Official`、`Python`、`SQLite Viewer`。

---

## 附：macOS

思路一致，差异只在安装方式：

```bash
brew install git node python@3.12
python3 -m venv backend/.venv
source backend/.venv/bin/activate
```

`scripts/*.ps1` 是 PowerShell 脚本，macOS 上不适用；建库与自检可以直接用 Python：

```bash
cd backend
python seed.py
python ../scripts/check_env.py .
```
