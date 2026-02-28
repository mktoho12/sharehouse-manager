"""
routers/v1/auth.py — 認証 API ルーター

エンドポイント:
  POST /api/v1/auth/login       ログイン（Bearer Token 発行）
  POST /api/v1/auth/logout      ログアウト（監査ログ記録）
  POST /api/v1/auth/refresh     トークンリフレッシュ
  POST /api/v1/auth/password    パスワード変更
  GET  /api/v1/auth/me          ログインユーザー情報取得

セキュリティ:
  - bcrypt によるパスワードハッシュ検証
  - JWT HS256 トークン（有効期限: JWT_EXPIRE_MINUTES 環境変数）
  - ブルートフォース対策: 5 回失敗でアカウントロック（30 分）
  - 全ログイン試行を監査ログに記録
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from jose import jwt
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import AdminUser
from src.backend.routers.v1.deps import (
    JWT_ALGORITHM,
    JWT_EXPIRE_MINUTES,
    JWT_SECRET_KEY,
    get_client_ip,
    get_current_admin,
    record_audit_log,
)
from src.backend.schemas import (
    LoginRequest,
    MessageResponse,
    PasswordChangeRequest,
    TokenResponse,
)
from src.backend.utils.security import hash_password, verify_password

router = APIRouter()

# ブルートフォース対策設定
_MAX_FAILED_ATTEMPTS = 5
_LOCKOUT_MINUTES = 30


def _create_access_token(user_id: int) -> tuple[str, int]:
    """JWT アクセストークンを生成する"""
    now = datetime.now(tz=timezone.utc)
    expire = now + timedelta(minutes=JWT_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": expire,
        "type": "access",
    }
    token = jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    return token, JWT_EXPIRE_MINUTES * 60


@router.post(
    "/auth/login",
    response_model=TokenResponse,
    summary="ログイン（Bearer Token 発行）",
    status_code=status.HTTP_200_OK,
)
async def login(
    body: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """
    管理者ユーザー名とパスワードで認証し、JWT Bearer Token を発行します。

    - 5 回連続失敗でアカウントが 30 分ロックされます
    - 全ログイン試行は監査ログに記録されます
    """
    ip = get_client_ip(request)

    # ユーザー検索
    admin: AdminUser | None = (
        db.query(AdminUser).filter(AdminUser.username == body.username).first()
    )

    # アカウント不存在 / パスワード不一致（タイミング攻撃対策: 存在確認エラーと統一）
    if admin is None:
        record_audit_log(
            db, "login_failed", "admin_user",
            new_values={"username": body.username, "reason": "user_not_found"},
            ip_address=ip,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ユーザー名またはパスワードが正しくありません",
        )

    # アカウントロックチェック
    now_naive = datetime.now(tz=timezone.utc).replace(tzinfo=None)
    if admin.locked_until and admin.locked_until > now_naive:
        remaining = int((admin.locked_until - now_naive).total_seconds() / 60) + 1
        record_audit_log(
            db, "login_failed", "admin_user", entity_id=admin.id,
            new_values={"reason": "account_locked", "locked_until": str(admin.locked_until)},
            ip_address=ip,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"アカウントがロックされています。あと {remaining} 分後に再試行してください。",
        )

    # パスワード検証
    if not verify_password(body.password, admin.password_hash):
        admin.failed_login_count += 1
        if admin.failed_login_count >= _MAX_FAILED_ATTEMPTS:
            admin.locked_until = now_naive + timedelta(minutes=_LOCKOUT_MINUTES)
            record_audit_log(
                db, "login_failed", "admin_user", entity_id=admin.id,
                new_values={
                    "reason": "password_mismatch",
                    "failed_count": admin.failed_login_count,
                    "action": "account_locked",
                },
                ip_address=ip,
            )
        else:
            record_audit_log(
                db, "login_failed", "admin_user", entity_id=admin.id,
                new_values={
                    "reason": "password_mismatch",
                    "failed_count": admin.failed_login_count,
                    "remaining_attempts": _MAX_FAILED_ATTEMPTS - admin.failed_login_count,
                },
                ip_address=ip,
            )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ユーザー名またはパスワードが正しくありません",
        )

    # ログイン成功 — カウンターリセット
    admin.failed_login_count = 0
    admin.locked_until = None
    admin.last_login_at = now_naive
    db.commit()

    token, expires_in = _create_access_token(admin.id)

    record_audit_log(
        db, "login", "admin_user", entity_id=admin.id,
        new_values={"username": admin.username},
        ip_address=ip,
    )
    db.commit()

    return TokenResponse(access_token=token, expires_in=expires_in)


@router.post(
    "/auth/logout",
    response_model=MessageResponse,
    summary="ログアウト",
    status_code=status.HTTP_200_OK,
)
async def logout(
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
) -> MessageResponse:
    """
    ログアウト（監査ログ記録のみ）。

    JWT はステートレスなため、クライアント側でトークンを破棄してください。
    """
    ip = get_client_ip(request)
    record_audit_log(
        db, "logout", "admin_user", entity_id=current_admin.id,
        ip_address=ip,
    )
    db.commit()
    return MessageResponse(message="ログアウトしました")


@router.post(
    "/auth/refresh",
    response_model=TokenResponse,
    summary="トークンリフレッシュ",
    status_code=status.HTTP_200_OK,
)
async def refresh_token(
    current_admin: AdminUser = Depends(get_current_admin),
) -> TokenResponse:
    """
    現在有効なトークンを使用して新しいトークンを発行します。
    有効期限が切れる前に呼び出してください。
    """
    token, expires_in = _create_access_token(current_admin.id)
    return TokenResponse(access_token=token, expires_in=expires_in)


@router.post(
    "/auth/password",
    response_model=MessageResponse,
    summary="パスワード変更",
    status_code=status.HTTP_200_OK,
)
async def change_password(
    body: PasswordChangeRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_admin: AdminUser = Depends(get_current_admin),
) -> MessageResponse:
    """
    現在のパスワードを確認した上で新しいパスワードに変更します。

    - 新しいパスワードは 8 文字以上 128 文字以下
    - 現在のパスワードと同じパスワードへの変更は禁止
    """
    ip = get_client_ip(request)

    if not verify_password(body.current_password, current_admin.password_hash):
        record_audit_log(
            db, "password_change_failed", "admin_user", entity_id=current_admin.id,
            new_values={"reason": "current_password_mismatch"},
            ip_address=ip,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="現在のパスワードが正しくありません",
        )

    if body.current_password == body.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="新しいパスワードは現在のパスワードと異なる必要があります",
        )

    current_admin.password_hash = hash_password(body.new_password)
    record_audit_log(
        db, "password_change", "admin_user", entity_id=current_admin.id,
        ip_address=ip,
    )
    db.commit()

    return MessageResponse(message="パスワードを変更しました。再ログインしてください。")


@router.get(
    "/auth/me",
    response_model=dict,
    summary="ログインユーザー情報取得",
    status_code=status.HTTP_200_OK,
)
async def get_me(
    current_admin: AdminUser = Depends(get_current_admin),
) -> dict[str, Any]:
    """現在ログインしている管理者の基本情報を返します"""
    return {
        "id": current_admin.id,
        "username": current_admin.username,
        "last_login_at": current_admin.last_login_at.isoformat() if current_admin.last_login_at else None,
    }
