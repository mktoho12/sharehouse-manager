"""
routers/v1/deps.py — 共通依存性注入モジュール（JSON API 版）

提供するもの:
  - Bearer Token 検証（JWT HS256）
  - DB セッション注入
  - 監査ログ記録ヘルパー
  - PII マスキングヘルパー

認証フロー:
  1. POST /api/v1/auth/login でユーザー名+パスワードを送信
  2. JWT アクセストークンを取得
  3. 以降のリクエストは Authorization: Bearer <token> ヘッダーに付与
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import AdminUser, AuditLog

logger = logging.getLogger("sharehouse.auth")

# ============================================================
#  JWT 設定
# ============================================================
JWT_SECRET_KEY: str = os.getenv(
    "JWT_SECRET_KEY",
    "CHANGE_ME_IN_PRODUCTION_SHAREHOUSE_SECRET_KEY_2024",
)
JWT_ALGORITHM: str = "HS256"
JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))  # デフォルト 8 時間

# ============================================================
#  Bearer スキーマ（auto_error=False で 401 を自前ハンドリング）
# ============================================================
_bearer_scheme = HTTPBearer(auto_error=False)


# ============================================================
#  JWT 検証 Depends
# ============================================================
def get_current_admin(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> AdminUser:
    """
    Bearer Token を検証して AdminUser を返す依存関数。
    全保護エンドポイントで Depends(get_current_admin) を使用する。
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="認証トークンが必要です",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        user_id: Optional[int] = payload.get("sub")
        if user_id is None:
            raise JWTError("sub not found")
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="無効または期限切れの認証トークンです",
            headers={"WWW-Authenticate": "Bearer"},
        )

    admin = db.get(AdminUser, int(user_id))
    if admin is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="管理者アカウントが見つかりません",
        )

    # アカウントロックチェック
    if admin.locked_until and admin.locked_until > datetime.now(tz=timezone.utc).replace(tzinfo=None):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="アカウントがロックされています。しばらく後に再試行してください。",
        )

    return admin


# ============================================================
#  監査ログ記録ヘルパー
# ============================================================
def record_audit_log(
    db: Session,
    action_type: str,
    entity_type: str,
    entity_id: Optional[int] = None,
    changed_fields: Optional[list[str]] = None,
    old_values: Optional[Dict[str, Any]] = None,
    new_values: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
) -> None:
    """
    監査ログを追記する（更新・削除不可の不変ログ）。

    Args:
        action_type:    view|create|update|delete|export|login|logout
        entity_type:    エンティティ名（例: "property", "tenant", "rent_payment"）
        entity_id:      対象レコードの ID
        changed_fields: 変更されたフィールド名のリスト
        old_values:     変更前の値（PII 除外済み）
        new_values:     変更後の値（PII 除外済み）
        ip_address:     クライアント IP
    """
    # PII フィールドは監査ログから除外
    _PII_FIELDS = {"phone", "emergency_contact_phone", "birth_date", "password_hash"}

    def _sanitize(d: Optional[Dict]) -> Optional[str]:
        if d is None:
            return None
        sanitized = {k: v for k, v in d.items() if k not in _PII_FIELDS}
        return json.dumps(sanitized, ensure_ascii=False, default=str)

    log = AuditLog(
        action_type=action_type,
        entity_type=entity_type,
        entity_id=entity_id,
        changed_fields=json.dumps(changed_fields, ensure_ascii=False) if changed_fields else None,
        old_values=_sanitize(old_values),
        new_values=_sanitize(new_values),
        ip_address=ip_address,
    )
    db.add(log)
    # コミットは呼び出し元のトランザクションに委ねる（ロールバック時に一緒に消える）


def get_client_ip(request: Request) -> str:
    """クライアント IP アドレスを取得（プロキシ対応）"""
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


# ============================================================
#  PII マスキングヘルパー
# ============================================================
def mask_phone(phone: Optional[str]) -> Optional[str]:
    """電話番号を末尾4桁のみ表示（例: 090-1234-5678 → ****-****-5678）"""
    if not phone:
        return None
    digits = "".join(c for c in phone if c.isdigit())
    if len(digits) >= 4:
        return "****" + digits[-4:]
    return "****"


def mask_email(email: Optional[str]) -> Optional[str]:
    """メールアドレスをドメイン部分のみ表示（必要に応じて）"""
    if not email:
        return None
    # メールはマスキングしない（連絡目的のため）
    return email
