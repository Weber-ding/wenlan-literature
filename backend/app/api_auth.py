from fastapi import APIRouter, Depends, HTTPException

from .db import db, now_iso
from .schemas import LoginIn, RegisterIn
from .security import create_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register")
def register(payload: RegisterIn):
    username = payload.username.strip()
    if len(username) < 2:
        raise HTTPException(status_code=400, detail="用户名至少需要 2 个字符")

    with db() as conn:
        exists = conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone()
        if exists:
            raise HTTPException(status_code=400, detail="该用户名已被注册")
        cursor = conn.execute(
            "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
            (username, hash_password(payload.password), now_iso()),
        )
        user_id = cursor.lastrowid

    return {"id": user_id, "username": username, "token": create_token(user_id)}


@router.post("/login")
def login(payload: LoginIn):
    username = payload.username.strip()
    with db() as conn:
        row = conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?", (username,)
        ).fetchone()

    if row is None or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=400, detail="用户名或密码错误")

    return {"id": row["id"], "username": row["username"], "token": create_token(row["id"])}


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    return user
