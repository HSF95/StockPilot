from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db import get_db
from ...models import User
from ...schemas import LoginIn, LoginOut, UserOut
from ..deps import create_token, get_current_user, verify_password
from ..errors import ApiError

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/login", response_model=LoginOut, summary="账号密码登录")
def login(payload: LoginIn, db: Session = Depends(get_db)):
    user = db.execute(select(User).where(User.username == payload.username)).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        # 不区分「账号不存在」与「密码错误」，避免被枚举账号
        raise ApiError("账号或密码不正确", code=40104, status_code=401)
    if user.status != 1:
        raise ApiError("该账号已停用，请联系管理员", code=40301, status_code=403)

    token, expires_in = create_token(user)
    return {"token": token, "token_type": "Bearer", "expires_in": expires_in, "user": user}


@router.get("/me", response_model=UserOut, summary="当前登录用户")
def me(user: User = Depends(get_current_user)):
    return user
