"""开发环境自检。

用法（backend 目录下，或由 setup-dev.ps1 调用）：
    .venv\\Scripts\\python.exe ..\\scripts\\check_env.py [--require-dify]

检查五项：依赖能否导入、数据库表与账号是否齐全、账实是否一致、前端依赖是否在位、
智能体后端（Dify）是否可达且密钥有效。
前四项任一失败即 FAIL；Dify 默认只告警（本机没连 VPN 是正常的），
加上 --require-dify 后不可达也算失败——多人演示前用这个参数确认。

只读，不修改任何数据。
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import urllib.error
import urllib.request

# 与 backend/app/services/dify.py 保持一致：Dify 可能挂在 Tailscale 的 100.64/10
# 内网地址上。若被 HTTP_PROXY 这类公网代理接管，请求会拿着内网地址去公网回源，
# 表现为 unreachable——而实际 TCP 是通的。自检必须和运行时同一条路径，否则会误报。
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))

require_dify = "--require-dify" in sys.argv
args = [a for a in sys.argv[1:] if not a.startswith("--")]
backend = os.path.abspath(args[0] if args else os.getcwd())
sys.path.insert(0, backend)

ok = True


def line(key: str, value) -> None:
    print(f"{key} {value}")


# 1. 依赖与应用导入
try:
    import bcrypt  # noqa: F401
    import fastapi  # noqa: F401
    import jwt  # noqa: F401
    import pydantic_settings  # noqa: F401
    import sqlalchemy  # noqa: F401

    import app.main  # noqa: F401

    line("IMPORT", "ok")
except Exception as exc:  # pragma: no cover - 环境问题
    line("IMPORT", "fail")
    print(f"  {type(exc).__name__}: {exc}")
    print("FAIL")
    sys.exit(1)

# 2. 数据库
db_path = os.path.join(backend, "wms.db")
if not os.path.exists(db_path):
    line("DB", f"missing ({db_path})")
    print("FAIL")
    sys.exit(2)

conn = sqlite3.connect(db_path)
tables = conn.execute(
    "select count(*) from sqlite_master where type='table' and name not like 'sqlite_%'"
).fetchone()[0]
users = conn.execute("select count(*) from sys_user").fetchone()[0]
materials = conn.execute("select count(*) from material").fetchone()[0]

line("TABLES", tables)
line("USERS", users)
line("MATERIALS", materials)

if tables < 18:
    ok = False
if users < 1:
    ok = False
if materials < 1:
    ok = False

# 3. 账实一致性：库存应等于该材料该仓库的流水累计
mismatch = conn.execute(
    """
    select count(*) from (
        select i.id
        from inventory i
        left join stock_ledger l
               on l.material_id = i.material_id
              and l.warehouse_id = i.warehouse_id
        group by i.id
        having abs(i.qty - coalesce(sum(l.qty_change), 0)) > 0.001
    )
    """
).fetchone()[0]
line("LEDGER_MISMATCH", mismatch)
if mismatch:
    ok = False

conn.close()

# 4. 前端：源码环境看 node_modules，演示包里没有 node_modules，只有构建产物 dist
repo_root = os.path.dirname(backend)
node_ok = any(
    os.path.isdir(p)
    for p in (os.path.join(repo_root, "frontend", "node_modules", "vite"),
              os.path.join(backend, "frontend", "node_modules", "vite"))
)
dist_ok = os.path.isfile(os.path.join(repo_root, "frontend", "dist", "index.html"))
if node_ok:
    line("FRONTEND_DEPS", "ok")
elif dist_ok:
    line("FRONTEND_DEPS", "ok (dist only)")
else:
    line("FRONTEND_DEPS", "missing")
    ok = False

# 5. 智能体链路：Dify 是否可达、密钥是否有效
#    多人演示时后端若跑在别人的机器上，这一项是唯一容易在开场前才暴露的坑：
#    那台机器没有 VPN，直连 192.1.80.109 必然超时（TCP 挂死，表现为助手一直转圈）。
env = {}
env_path = os.path.join(backend, ".env")
if os.path.exists(env_path):
    with open(env_path, encoding="utf-8") as fh:
        for raw in fh:
            raw = raw.strip()
            if not raw or raw.startswith("#") or "=" not in raw:
                continue
            k, v = raw.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")

dify_base = (
    os.environ.get("DIFY_BASE_URL")
    or env.get("DIFY_BASE_URL")
    or "http://192.1.80.109:33100"
).rstrip("/")
dify_key = os.environ.get("DIFY_API_KEY") or env.get("DIFY_API_KEY") or ""
line("DIFY_BASE", dify_base)

reachable = False
try:
    with _OPENER.open(dify_base + "/", timeout=5) as resp:
        reachable = resp.status in (200, 301, 302, 307, 308)
except urllib.error.HTTPError as exc:
    # 根路径重定向到 /apps 时 urlopen 会跟到登录页，落到 4xx 也算网关活着
    reachable = exc.code < 500
except Exception:
    reachable = False
line("DIFY_REACH", "ok" if reachable else "unreachable")
if not reachable:
    print("  连不上 Dify。本机没连 VPN 时正常；演示前必须解决，见 docs/demo-runbook.md")

if reachable and dify_key:
    try:
        req = urllib.request.Request(
            dify_base + "/v1/parameters", headers={"Authorization": "Bearer %s" % dify_key}
        )
        with _OPENER.open(req, timeout=8) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            line("DIFY_KEY", "ok" if isinstance(body, dict) else "unexpected")
    except urllib.error.HTTPError as exc:
        line("DIFY_KEY", "bad (%s)" % exc.code)
        if require_dify:
            ok = False
    except Exception as exc:
        line("DIFY_KEY", "error (%s)" % type(exc).__name__)
        if require_dify:
            ok = False
else:
    line("DIFY_KEY", "skipped")

if require_dify and not reachable:
    ok = False

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 3)
