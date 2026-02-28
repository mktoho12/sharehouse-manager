"""
routers/auth.py — 認証ルーター

エンドポイント:
  GET  /auth/login       ログイン画面表示
  POST /auth/login       ログイン処理
  POST /auth/logout      ログアウト処理
  GET  /auth/password    パスワード変更画面
  POST /auth/password    パスワード変更処理

セキュリティ:
  - bcrypt によるパスワード検証
  - 失敗 5 回でアカウントロック（30 分）
  - セッション固定化対策（ログイン成功後に ID 再生成）
  - HttpOnly + SameSite=Strict Cookie
  - 全 POST で CSRF トークン検証
"""

import logging
import secrets
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import AdminUser, AuditLog
from src.backend.routers.deps import (
    get_templates,
    get_current_user_optional,
    SESSION_COOKIE_NAME,
    SESSION_TIMEOUT_MINUTES,
    _session_store,
    _create_session,
    _delete_session,
    _verify_csrf,
)
from src.backend.utils.security import hash_password, verify_password

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

# アカウントロック設定
MAX_FAILED_ATTEMPTS = 5
LOCK_DURATION_MINUTES = 30


def _record_audit(db: Session, action: str, ip: str, entity_id: Optional[int] = None):
    """認証系の監査ログを記録"""
    log = AuditLog(
        action_type=action,
        entity_type="AdminUser",
        entity_id=entity_id,
        ip_address=ip,
    )
    db.add(log)
    db.commit()


# ============================================================
#  GET /auth/login — ログイン画面表示
# ============================================================
@router.get("/login", response_class=HTMLResponse)
async def login_page(
    request: Request,
    next: str = "/",
    templates=Depends(get_templates),
    current_user=Depends(get_current_user_optional),
):
    """ログイン画面。認証済みの場合はダッシュボードへリダイレクト。"""
    if current_user:
        return RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)

    csrf_token = request.cookies.get("csrf_token")
    new_cookie = False
    if not csrf_token:
        csrf_token = secrets.token_hex(32)
        new_cookie = True

    response = templates.TemplateResponse(
        "auth/login.html",
        {
            "request": request,
            "next": next,
            "csrf_token": csrf_token,
            "error": request.query_params.get("error"),
        },
    )
    if new_cookie:
        response.set_cookie(
            key="csrf_token", value=csrf_token,
            httponly=False, samesite="strict", secure=False, max_age=3600,
        )
    return response


# ============================================================
#  POST /auth/login — ログイン処理
# ============================================================
@router.post("/login")
async def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
    next: str = Form(default="/"),
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
):
    """
    ログイン処理。
    - CSRF トークン検証
    - bcrypt パスワード検証
    - アカウントロック制御
    - セッション生成（固定化対策）
    """
    ip = request.client.host if request.client else "unknown"

    # CSRF 検証
    token_cookie = request.cookies.get("csrf_token")
    if not token_cookie or token_cookie != csrf_token:
        logger.warning("ログイン CSRF 検証失敗: ip=%s", ip)
        return templates.TemplateResponse(
            "auth/login.html",
            {"request": request, "csrf_token": csrf_token, "error": "不正なリクエストです。"},
            status_code=status.HTTP_403_FORBIDDEN,
        )

    # ユーザー取得
    user: Optional[AdminUser] = db.query(AdminUser).filter_by(username=username).first()

    # アカウントが存在しない場合（タイミング攻撃対策: 常に bcrypt 検証）
    if not user:
        # ダミー検証でタイミング攻撃を防止
        verify_password("dummy", "$2b$12$dummyhashfortimingattackprevention1234567890")
        logger.warning("存在しないユーザーでのログイン試行: username=%r ip=%s", username, ip)
        csrf_token_new = secrets.token_hex(32)
        return templates.TemplateResponse(
            "auth/login.html",
            {"request": request, "csrf_token": csrf_token_new,
             "error": "ユーザー名またはパスワードが正しくありません。"},
            status_code=status.HTTP_200_OK,
        )

    # アカウントロック確認
    if user.is_locked:
        remaining = (user.locked_until - datetime.utcnow()).seconds // 60 + 1
        csrf_token_new = secrets.token_hex(32)
        return templates.TemplateResponse(
            "auth/login.html",
            {
                "request": request,
                "csrf_token": csrf_token_new,
                "error": f"アカウントがロックされています。あと約 {remaining} 分後に解除されます。",
            },
            status_code=status.HTTP_423_LOCKED,
        )

    # パスワード検証
    if not verify_password(password, user.password_hash):
        user.failed_login_count += 1
        if user.failed_login_count >= MAX_FAILED_ATTEMPTS:
            user.locked_until = datetime.utcnow() + timedelta(minutes=LOCK_DURATION_MINUTES)
            logger.warning(
                "アカウントロック: username=%r failed=%d ip=%s",
                username, user.failed_login_count, ip
            )
            db.commit()
            csrf_token_new = secrets.token_hex(32)
            return templates.TemplateResponse(
                "auth/login.html",
                {
                    "request": request,
                    "csrf_token": csrf_token_new,
                    "error": f"ログイン失敗が {MAX_FAILED_ATTEMPTS} 回に達しました。"
                             f"{LOCK_DURATION_MINUTES} 分間ロックされます。",
                },
                status_code=status.HTTP_200_OK,
            )
        db.commit()
        remaining_attempts = MAX_FAILED_ATTEMPTS - user.failed_login_count
        csrf_token_new = secrets.token_hex(32)
        return templates.TemplateResponse(
            "auth/login.html",
            {
                "request": request,
                "csrf_token": csrf_token_new,
                "error": f"ユーザー名またはパスワードが正しくありません。"
                         f"（残り {remaining_attempts} 回でロック）",
            },
            status_code=status.HTTP_200_OK,
        )

    # ===== 認証成功 =====
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = datetime.utcnow()
    db.commit()

    # セッション生成（固定化対策: 新規 ID を発行）
    session_id = _create_session(user.id)

    # 監査ログ記録
    _record_audit(db, "login", ip, user.id)
    logger.info("ログイン成功: username=%r ip=%s", username, ip)

    # リダイレクト先の検証（オープンリダイレクト対策）
    safe_next = next if next.startswith("/") else "/"

    response = RedirectResponse(url=safe_next, status_code=status.HTTP_302_FOUND)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_id,
        httponly=True,
        samesite="strict",
        secure=False,    # 本番環境では True に変更
        max_age=SESSION_TIMEOUT_MINUTES * 60,
    )
    # 新しい CSRF トークンを発行
    new_csrf = secrets.token_hex(32)
    response.set_cookie(
        key="csrf_token",
        value=new_csrf,
        httponly=False,
        samesite="strict",
        secure=False,
        max_age=SESSION_TIMEOUT_MINUTES * 60,
    )
    return response


# ============================================================
#  POST /auth/logout — ログアウト処理
# ============================================================
@router.post("/logout")
async def logout(
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
):
    """ログアウト処理。サーバーサイドセッション削除、Cookie クリア。"""
    ip = request.client.host if request.client else "unknown"

    # CSRF 検証
    token_cookie = request.cookies.get("csrf_token")
    if not token_cookie or token_cookie != csrf_token:
        return RedirectResponse(url="/auth/login", status_code=status.HTTP_302_FOUND)

    # セッション削除
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if session_id:
        _delete_session(session_id)

    _record_audit(db, "logout", ip)
    logger.info("ログアウト: ip=%s", ip)

    response = RedirectResponse(url="/auth/login", status_code=status.HTTP_302_FOUND)
    response.delete_cookie(SESSION_COOKIE_NAME)
    response.delete_cookie("csrf_token")
    return response


# ============================================================
#  GET /auth/password — パスワード変更画面
# ============================================================
@router.get("/password", response_class=HTMLResponse)
async def password_change_page(
    request: Request,
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user_optional),
):
    """パスワード変更フォーム表示"""
    if not current_user:
        return RedirectResponse(url="/auth/login", status_code=status.HTTP_302_FOUND)

    csrf_token = request.cookies.get("csrf_token", secrets.token_hex(32))
    return templates.TemplateResponse(
        "auth/password.html",
        {"request": request, "csrf_token": csrf_token},
    )


# ============================================================
#  POST /auth/password — パスワード変更処理
# ============================================================
@router.post("/password")
async def password_change(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    new_password_confirm: str = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: Optional[AdminUser] = Depends(get_current_user_optional),
):
    """
    パスワード変更処理。
    バリデーション: 8 文字以上、英数字混在、確認一致
    成功後: 自動ログアウト → ログイン画面へリダイレクト
    """
    if not current_user:
        return RedirectResponse(url="/auth/login", status_code=status.HTTP_302_FOUND)

    ip = request.client.host if request.client else "unknown"
    csrf_token_new = secrets.token_hex(32)

    # CSRF 検証
    token_cookie = request.cookies.get("csrf_token")
    if not token_cookie or token_cookie != csrf_token:
        return templates.TemplateResponse(
            "auth/password.html",
            {"request": request, "csrf_token": csrf_token_new, "error": "不正なリクエストです。"},
            status_code=status.HTTP_403_FORBIDDEN,
        )

    # 現在パスワード検証
    if not verify_password(current_password, current_user.password_hash):
        return templates.TemplateResponse(
            "auth/password.html",
            {"request": request, "csrf_token": csrf_token_new,
             "error": "現在のパスワードが正しくありません。"},
        )

    # 新パスワードバリデーション
    errors = []
    if len(new_password) < 8:
        errors.append("パスワードは 8 文字以上必要です。")
    if not any(c.isdigit() for c in new_password):
        errors.append("パスワードには数字を含める必要があります。")
    if not any(c.isalpha() for c in new_password):
        errors.append("パスワードには英字を含める必要があります。")
    if new_password != new_password_confirm:
        errors.append("新しいパスワードと確認用パスワードが一致しません。")

    if errors:
        return templates.TemplateResponse(
            "auth/password.html",
            {"request": request, "csrf_token": csrf_token_new, "errors": errors},
        )

    # パスワード更新
    user = db.query(AdminUser).filter_by(id=current_user.id).first()
    user.password_hash = hash_password(new_password)
    db.commit()

    # セッション削除（自動ログアウト）
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if session_id:
        _delete_session(session_id)

    _record_audit(db, "update", ip, current_user.id)
    logger.info("パスワード変更成功: user_id=%d ip=%s", current_user.id, ip)

    response = RedirectResponse(
        url="/auth/login?changed=1", status_code=status.HTTP_302_FOUND
    )
    response.delete_cookie(SESSION_COOKIE_NAME)
    return response
