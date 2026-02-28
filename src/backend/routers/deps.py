"""
routers/deps.py — 共通依存性注入モジュール

提供するもの:
  - セッション管理（インメモリ + タイムアウト）
  - 認証ガード（get_current_user）
  - CSRF 検証ユーティリティ
  - テンプレートエンジン取得
  - フラッシュメッセージ
"""

import logging
import secrets
from datetime import datetime, timedelta
from threading import Lock
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import AdminUser, SystemConfig

logger = logging.getLogger(__name__)

# ============================================================
#  セッション設定
# ============================================================
SESSION_COOKIE_NAME = "session_id"
SESSION_TIMEOUT_MINUTES = 30  # デフォルト値（DB の system_configs から上書き）

# インメモリセッションストア（本番環境では Redis 等に変更可）
# {session_id: {"user_id": int, "expires_at": datetime, "csrf_token": str}}
_session_store: dict = {}
_session_lock = Lock()


def _create_session(user_id: int) -> str:
    """新規セッション ID を生成してストアに保存"""
    session_id = secrets.token_hex(32)
    expires_at = datetime.utcnow() + timedelta(minutes=SESSION_TIMEOUT_MINUTES)
    with _session_lock:
        _session_store[session_id] = {
            "user_id": user_id,
            "expires_at": expires_at,
        }
    return session_id


def _get_session(session_id: str) -> Optional[dict]:
    """セッション取得（期限切れは自動削除）"""
    with _session_lock:
        session = _session_store.get(session_id)
        if not session:
            return None
        if datetime.utcnow() > session["expires_at"]:
            del _session_store[session_id]
            return None
        # アクセス毎にタイムアウトをリセット
        session["expires_at"] = datetime.utcnow() + timedelta(minutes=SESSION_TIMEOUT_MINUTES)
        return session


def _delete_session(session_id: str) -> None:
    """セッション削除"""
    with _session_lock:
        _session_store.pop(session_id, None)


def _cleanup_expired_sessions() -> None:
    """期限切れセッションを一括削除（定期実行用）"""
    now = datetime.utcnow()
    with _session_lock:
        expired = [sid for sid, s in _session_store.items() if now > s["expires_at"]]
        for sid in expired:
            del _session_store[sid]


# ============================================================
#  認証ガード
# ============================================================
def get_current_user_optional(
    request: Request,
    db: Session = Depends(get_db),
) -> Optional[AdminUser]:
    """
    現在のセッションユーザーを返す（未認証の場合 None）。
    認証オプショナルな画面（ログイン画面等）で使用。
    """
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if not session_id:
        return None

    session = _get_session(session_id)
    if not session:
        return None

    user = db.query(AdminUser).filter_by(id=session["user_id"]).first()
    return user


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> AdminUser:
    """
    現在のセッションユーザーを返す（未認証の場合 401 例外）。
    認証必須な全ルートで使用。

    使用例::

        @router.get("/properties")
        def list_properties(current_user: AdminUser = Depends(get_current_user)):
            ...
    """
    user = get_current_user_optional(request, db)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="セッションが切れました。再度ログインしてください。",
        )
    return user


# ============================================================
#  CSRF 検証ユーティリティ
# ============================================================
def _verify_csrf(request: Request, csrf_token: str) -> None:
    """
    CSRF トークンを検証する。不一致の場合 403 例外を送出。
    ルーターの POST ハンドラーで Form データと合わせて呼び出す。
    """
    token_cookie = request.cookies.get("csrf_token")
    if not token_cookie or token_cookie != csrf_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF トークンが無効です。",
        )


# ============================================================
#  テンプレートエンジン取得
# ============================================================
def get_templates(request: Request):
    """FastAPI app.state からテンプレートエンジンを取得"""
    return request.app.state.templates


# ============================================================
#  フラッシュメッセージ（Cookie ベース）
# ============================================================
FLASH_COOKIE_NAME = "flash_message"


def set_flash(response, message: str, category: str = "success") -> None:
    """レスポンスにフラッシュメッセージ Cookie をセット"""
    import json
    import urllib.parse
    data = json.dumps({"message": message, "category": category})
    response.set_cookie(
        key=FLASH_COOKIE_NAME,
        value=urllib.parse.quote(data),
        httponly=True,
        samesite="strict",
        max_age=30,  # 30 秒で自動削除
    )


def get_flash(request: Request) -> Optional[dict]:
    """リクエストからフラッシュメッセージを取得"""
    import json
    import urllib.parse
    raw = request.cookies.get(FLASH_COOKIE_NAME)
    if not raw:
        return None
    try:
        return json.loads(urllib.parse.unquote(raw))
    except Exception:
        return None


def clear_flash(response) -> None:
    """フラッシュメッセージ Cookie を削除"""
    response.delete_cookie(FLASH_COOKIE_NAME)


# ============================================================
#  システム設定取得ユーティリティ
# ============================================================
def get_system_config(db: Session, key: str, default: str = "") -> str:
    """system_configs テーブルから設定値を取得"""
    config = db.query(SystemConfig).filter_by(config_key=key).first()
    return config.config_value if config else default


def get_rent_due_day(db: Session) -> int:
    """家賃支払期限日を取得"""
    return int(get_system_config(db, "rent_due_day", "27"))
