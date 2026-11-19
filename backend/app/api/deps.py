"""公共依赖：数据库会话、当前登录用户、管理员校验、分页参数。"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import User
from .errors import ApiError

bearer_scheme = HTTPBearer(auto_error=False)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(rounds=10)).decode("utf-8")


def create_token(user: User) -> tuple[str, int]:
    """签发 JWT，返回 (token, 有效秒数)。"""
    expire_seconds = settings.jwt_expire_minutes * 60
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
        "exp": datetime.now(timezone.utc) + timedelta(seconds=expire_seconds),
        "iat": datetime.now(timezone.utc),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, expire_seconds


def _demo_user(db: Session) -> User:
    """AUTH_ENABLED=false 时用于本地演示的兜底账号。"""
    user = db.execute(select(User).order_by(User.id)).scalars().first()
    if user is None:
        raise ApiError("尚未初始化账号，请先执行 seed.py", code=50001, status_code=500)
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not settings.auth_enabled:
        return _demo_user(db)
    if credentials is None or not credentials.credentials:
        raise ApiError("未登录或登录已过期", code=40100, status_code=401)

    try:
        payload = jwt.decode(credentials.credentials, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError:
        raise ApiError("登录已过期，请重新登录", code=40101, status_code=401)
    except jwt.PyJWTError:
        raise ApiError("登录凭证无效", code=40102, status_code=401)

    user = db.get(User, int(payload.get("sub", 0) or 0))
    if user is None or user.status != 1:
        raise ApiError("账号不存在或已停用", code=40103, status_code=401)
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise ApiError("当前账号无权限执行该操作", code=40300, status_code=403)
    return user


def operator_name(user: User) -> str:
    """写入单据 created_by / 流水 operator 的展示名。"""
    return user.display_name or user.username


@dataclass
class PageParams:
    page: int = 1
    page_size: int = 20

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def page_params(page: int = 1, page_size: int = 20) -> PageParams:
    page = max(1, page)
    page_size = min(max(1, page_size), 200)
    return PageParams(page=page, page_size=page_size)
