"""开发环境自检。

用法（backend 目录下，或由 setup-dev.ps1 调用）：
    .venv\\Scripts\\python.exe ..\\scripts\\check_env.py

检查四项：依赖能否导入、数据库表与账号是否齐全、账实是否一致、前端依赖是否在位。
全部通过时最后一行打印 PASS，退出码 0；任一项失败打印 FAIL 并给出非零退出码。

只读，不修改任何数据。
"""

from __future__ import annotations

import os
import sqlite3
import sys

backend = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.getcwd())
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

# 4. 前端依赖：常见布局是 <repo>/backend 与 <repo>/frontend，也兼容 frontend 在 backend 同级或下一级
candidates = [
    os.path.join(os.path.dirname(backend), "frontend", "node_modules", "vite"),
    os.path.join(backend, "frontend", "node_modules", "vite"),
]
frontend_ok = any(os.path.isdir(p) for p in candidates)
line("FRONTEND_DEPS", "ok" if frontend_ok else "missing")
if not frontend_ok:
    ok = False

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 3)
