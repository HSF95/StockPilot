# 开发环境搭建指南

本文面向一台**空白 Windows 笔记本**：装完这份清单，它既能自己写代码、跑服务，也能让同一局域网内的其他人直接访问。

## 一、装机总览

按顺序装，不要跳。总量约 600 MB，网络顺畅时 40 分钟能全部完成。

| 序号 | 软件 | 版本 | 用途 | 必需性 | 安装包 | 耗时 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Git for Windows | 2.4x | 拉取与提交代码 | 必需 | 60 MB | 5 分钟 |
| 2 | Node.js | 20 LTS 或更高 | 前端构建与运行 | 前端必需 | 30 MB | 5 分钟 |
| 3 | Python | 3.11 | 后端运行 | 后端必需 | 28 MB | 5 分钟 |
| 4 | PostgreSQL | 16 | 数据库 | 必需 | 350 MB | 10 分钟 |
| 5 | VS Code | 最新 | 编辑器与终端 | 强烈建议 | 110 MB | 5 分钟 |
| 6 | Windows Terminal | 最新 | 多标签终端 | 可选 | 15 MB | 2 分钟 |
| 7 | DBeaver | 最新 | 图形化看库 | 可选 | 130 MB | 3 分钟 |
| 8 | 7-Zip | 最新 | 解压安装包 | 可选 | 2 MB | 1 分钟 |

一个判断原则：**每个人都要装全套，不要按分工裁剪**。前端同事不装 Python、后端同事不装 Node，看起来省事，实际结果是任何人拉下代码都跑不起来，一晚上会耗在互相截图排错上。

## 二、逐项安装

### 2.1 用 winget 批量装（推荐）

Windows 10 1809 以后自带 winget。打开 PowerShell，逐行执行：

```powershell
winget install --id Git.Git -e
winget install --id OpenJS.NodeJS.LTS -e
winget install --id Python.Python.3.11 -e
winget install --id PostgreSQL.PostgreSQL.16 -e
winget install --id Microsoft.VisualStudioCode -e
winget install --id 7zip.7zip -e
```

安装 PostgreSQL 时会弹出一个命令行交互界面，要求设置 `postgres` 超级用户的密码。**这个密码必须记住**，后面建库要用。

如果 winget 报 `无法将"winget"项识别为 cmdlet`，说明系统版本较老或应用安装程序被移除，改用 2.2 的手动方式。

### 2.2 手动下载

各软件官网地址：

| 软件 | 下载页 |
| --- | --- |
| Git | https://git-scm.com/download/win |
| Node.js | https://nodejs.org/zh-cn/download （选 LTS 版） |
| Python | https://www.python.org/downloads/windows/ （选 3.11.x） |
| PostgreSQL | https://www.postgresql.org/download/windows/ （选 Interactive Installer） |
| VS Code | https://code.visualstudio.com/ |

两个必须注意的勾选项：

- 安装 Python 时，第一个界面的 **Add python.exe to PATH** 必须勾上。漏勾的话，后面所有 `python` 命令都会提示找不到。
- 安装 Git 时，一路默认即可，只有一步叫 Adjusting your PATH environment，保持默认的 Git from the command line and also from 3rd-party software。

### 2.3 配国内镜像源

不配的话，`npm install` 可能要跑十几分钟甚至中途超时。

```powershell
npm config set registry https://registry.npmmirror.com
pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple
```

验证：

```powershell
npm config get registry
pip config get global.index-url
```

### 2.4 配 Git 身份与 SSH

```powershell
git config --global user.name "你的名字"
git config --global user.email "你的邮箱"
git config --global core.autocrlf true
ssh-keygen -t ed25519 -C "你的邮箱" -f $env:USERPROFILE\.ssh\id_ed25519 -N '""'
Get-Content $env:USERPROFILE\.ssh\id_ed25519.pub
```

最后一条会打印公钥，整段复制，粘到 GitHub 的 Settings → SSH and GPG keys。具体流程见 `docs/github-onboarding.md`，这里不重复。

### 2.5 建数据库

装完 PostgreSQL，用自带的管理工具建业务库。打开 SQL Shell（psql），按提示输入密码后执行：

```sql
CREATE USER wms WITH PASSWORD '换成你自己的密码';
CREATE DATABASE wms OWNER wms;
```

两行就够。不要用 `postgres` 超级用户跑业务，后面换环境时会踩权限坑。

连接串记下来，写进后端的 `.env`：

```text
DATABASE_URL=postgresql://wms:密码@127.0.0.1:5432/wms
```

### 2.6 装 VS Code 扩展

打开 VS Code，在扩展面板搜下面五个装上：

| 扩展 | 作用 |
| --- | --- |
| Chinese (Simplified) Language Pack | 中文界面 |
| Python | 后端语法与调试 |
| Vue - Official | Vue 3 单文件组件支持 |
| ESLint | 前端代码检查 |
| PostgreSQL | 在编辑器里直接看表 |

## 三、局域网访问配置

这一节是这台笔记本作为服务主机必须做的，只自己用可以跳过。

### 3.1 查本机地址

```powershell
ipconfig
```

找无线网卡下的 **IPv4 地址**，形如 `192.168.1.23`。这个地址就是要发给组员的地址。

### 3.2 服务必须监听全部网卡

默认情况下，开发服务器只监听 `127.0.0.1`，也就是说只有本机能访问，别人打开链接必然是「无法访问此网站」。这是局域网协作最常见的卡点。

启动时显式指定：

```bash
# 后端
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# 前端
npm run dev -- --host 0.0.0.0
```

`0.0.0.0` 的意思是「接受任何来源的连接」。Vite 启动后终端会多出一行 `Network: http://192.168.1.23:5173`，出现这行才算真的对外开放了。

### 3.3 放行防火墙端口

Windows 防火墙默认拦截入站。首次启动服务时会弹窗，务必勾选**专用网络**。如果当时点了取消，手动补规则：

```powershell
New-NetFirewallRule -DisplayName "WMS-后端-8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
New-NetFirewallRule -DisplayName "WMS-前端-5173" -Direction Inbound -Protocol TCP -LocalPort 5173 -Action Allow -Profile Private
```

只放行 Private。加 Public 等于在咖啡厅的公共网络上开门。

### 3.4 前端的接口地址

这是第二个常见卡点。前端代码里写死 `http://localhost:8000`，别人打开你的页面时，`localhost` 指的是**他自己的电脑**，接口自然请求不到。

正确做法是在 `vite.config.ts` 里配代理：

```ts
server: {
  host: '0.0.0.0',
  proxy: {
    '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true }
  }
}
```

这样前端只写相对路径 `/api/materials`，代理会在本机把它转到后端。组员用任何地址访问都对，不用改配置。

### 3.5 数据库不要开放给组员

PostgreSQL 默认只允许本机连接（`pg_hba.conf` 里是 `127.0.0.1/32`），**保持默认，不要改**。

四个人同时连一个库开发，会带来一串麻烦：有人跑测试清了表、有人改了字段结构没同步、有人插入脏数据导致别人的页面报错。代价远大于收益。各自本地建库、靠仓库里的初始化脚本保持数据一致，是更省事的做法。

确实需要共享数据时，导出为 SQL 文件走 git，比开放端口安全得多。

### 3.6 验证能不能通

在**另一台电脑**上执行：

```powershell
ping 192.168.1.23
Test-NetConnection 192.168.1.23 -Port 8000
```

`ping` 通但端口不通，是防火墙问题；两者都不通，是网络隔离问题，看下一节。

### 3.7 局域网四个陷阱

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 同一 Wi-Fi 但互相 ping 不通 | 路由器开了 AP 隔离（客户端隔离），常见于访客网络和公司 Wi-Fi | 换手机热点，或改用随身路由器 |
| 上午能访问，下午地址变了 | DHCP 租约到期换了 IP | 在路由器里给这台机器绑定 MAC，或每次重新告知地址 |
| 别人能连，过一会儿又断 | 笔记本睡眠或休眠 | 电源选项改成「永不睡眠」，合盖不动作 |
| 网络被标成「公用」 | Windows 对新网络默认判定为公用，`-Profile Private` 规则不生效 | 设置 → 网络 → 属性 → 改为「专用网络」 |

最稳的组合是：**笔记本连自己的手机热点，组员也连同一个热点**。完全独立于现场网络，不受路由器策略影响，代价是消耗流量（开发调试每天约 500 MB，够用）。

## 四、装完自检

新建一个 PowerShell 窗口，逐条执行，每条都要有版本号输出：

```powershell
git --version
node -v
npm -v
python --version
pip --version
psql --version
```

再验证数据库能连上：

```powershell
psql -U wms -d wms -c "select version();"
```

最后跑一遍完整链路：克隆仓库、装依赖、启动服务，用手机连同一局域网打开 `http://笔记本IP:5173`，能看到页面即通过。

## 五、让四台机器的环境保持一致

各自本地跑，代价是四套环境会缓慢走偏。以下五条是防止走偏的最低成本手段，缺一条就会在联调时暴露。

**一、依赖锁版本，不用浮动版本号**

```text
# requirements.txt —— 错误写法，版本随时间漂移
fastapi
sqlalchemy

# 正确写法，每个人的环境装出同一套
fastapi==0.115.6
sqlalchemy==2.0.36
psycopg[binary]==3.2.3
```

前端同理，`package-lock.json` 必须提交进仓库，且不能被 `.gitignore` 排除。它记录的是完整的依赖树，缺了它，`npm install` 每次装出来的次版本可能不同。

**二、Python 只用虚拟环境**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

激活成功后命令行前面会出现 `(.venv)`。不激活就装包，包会进全局环境，两个人的版本必然冲突，而且症状是「明明装了却导入失败」。

**三、表结构变更走迁移脚本，禁止手工改表**

这一条最关键。四个人四个库，如果各自用图形工具点几下加字段，第二天就会发现某个人的库里少一列，报错信息还指向业务代码。

约定：所有 DDL 变更写成迁移脚本提交进仓库，其他人拉取代码后执行一条命令升级自己的库。推荐用 Alembic：

```bash
alembic revision --autogenerate -m "add project_material table"
alembic upgrade head          # 其他人拉代码后执行这一条
```

配套纪律：建库时用迁移脚本从零建起，不要先手工建表再补脚本。手工建出来的库和脚本描述的结构一定不一致，而系统不会报错，只会在某天写入失败时暴露。

**四、配置走环境变量，仓库只放示例**

仓库里提交 `.env.example`：

```text
DATABASE_URL=postgresql://wms:password@127.0.0.1:5432/wms
JWT_SECRET=change_me
```

各人复制为 `.env` 后填自己的密码，`.env` 不入库。这样代码里没有硬编码凭据，换人换机器只改一个文件。

**五、加一条 CI 当哨兵**

`.github/workflows/ci.yml` 做三件事：装依赖、启动服务、请求健康检查接口。它每次推送都跑一遍，跑通说明代码在干净环境下确实能装起来。

这条的价值在于：本机能跑不代表别人能跑，因为你的环境里可能残留着从没写进 `requirements.txt` 的包。CI 是唯一能自动发现这个问题的机制。

## 六、常见报错

| 报错原文 | 原因 | 处理 |
| --- | --- | --- |
| `'python' 不是内部或外部命令` | 装 Python 时没勾 PATH | 重新运行安装包，选 Modify，勾上 Add to PATH |
| `python` 打开的是微软商店 | 系统应用执行别名抢占了命令 | 设置 → 应用 → 高级应用设置 → 应用执行别名，关掉 python.exe 两项 |
| `无法加载文件 npm.ps1，因为在此系统上禁止运行脚本` | PowerShell 执行策略限制 | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`，输 Y |
| `psql` 找不到 | PostgreSQL 的 bin 目录没进 PATH | 用完整路径 `C:\Program Files\PostgreSQL\16\bin\psql.exe`，或手动加 PATH |
| `端口 5432 已被占用` | 装了多个 PostgreSQL 或旧服务残留 | 用 `netstat -ano` 加管道过滤 5432 查进程号，再 `taskkill /PID 号 /F` |
| `ECONNREFUSED 127.0.0.1:8000` | 后端没起，或起了但崩了 | 看后端终端有没有报错，端口是否被改 |
| 别人打不开你的页面 | 服务只监听 127.0.0.1，或防火墙拦截 | 见 3.2 和 3.3 |
| `npm install` 卡住不动 | 未配镜像源，直连官方源超时 | 见 2.3 |
| 装依赖时杀毒软件报警并删除文件 | 安全软件误判 node_modules 或 venv 内的可执行文件 | 把项目目录加入白名单 |

**一个容易被忽略的前置问题**：项目不要放在中文路径或带空格的目录下。部分构建工具对中文路径处理有缺陷，报错信息还很难懂。建议统一放在 `C:\dev\项目名`。

## 七、不必安装的东西

| 软件 | 为什么不需要 |
| --- | --- |
| Docker Desktop | 适合用容器跑数据库。但它要装 WSL2、占 1.5 GB、启动慢，本项目为它付出的成本高于收益 |
| Redis / RabbitMQ | 本期没有缓存和异步任务需求，装了只是多一个会挂的服务 |
| Nginx | 开发阶段直接用 Vite 和 Uvicorn 即可，部署时才需要 |
| Java / JDK | 技术栈里没有 JVM 组件 |
| Navicat | 商业软件需授权。DBeaver 或 pgAdmin 免费够用 |
| MySQL | 选型已定 PostgreSQL，多装一个只是增加混淆 |

## 八、收尾检查清单

装机完成后逐项打勾：

- [ ] 六条版本命令全部有输出，无一条报错
- [ ] `psql -U wms -d wms` 能进入业务库
- [ ] GitHub 公钥已提交，`ssh -T git@github.com` 返回 `Hi 用户名!`
- [ ] 仓库能克隆下来，`npm install` 与 `pip install -r requirements.txt` 都能跑完
- [ ] 服务加 `--host 0.0.0.0` 启动后，另一台设备能打开页面
- [ ] 防火墙两条入站规则已存在
- [ ] 电源计划已改为永不睡眠
- [ ] 项目目录不在中文路径下
- [ ] `requirements.txt` 每条都带版本号，`package-lock.json` 已提交进仓库
- [ ] 库是由迁移脚本建起来的，没有手工改过表
