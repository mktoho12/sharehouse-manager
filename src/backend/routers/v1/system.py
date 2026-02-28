"""
routers/v1/system.py — システム設定・監査ログ・バックアップ API

エンドポイント:
  GET  /api/v1/system/configs          システム設定取得
  PUT  /api/v1/system/configs          システム設定更新
  GET  /api/v1/system/audit-logs       監査ログ一覧
  POST /api/v1/system/backup           DBバックアップ実行
  POST /api/v1/system/init-admin       管理者パスワード初期化（初回セットアップ用）
"""

import json
import logging
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from passlib.context import CryptContext
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import AdminUser, AuditLog, SystemConfig
from src.backend.routers.v1.deps import get_client_ip, get_current_user
from src.backend.schemas import (
    AuditLogListResponse,
    AuditLogResponse,
    MessageResponse,
    SystemConfigUpdate,
    SystemConfigsResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/system", tags=["system"])

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# バックアップ保存先
_BASE_DIR = Path(__file__).parent.parent.parent.parent.parent
_DATA_DIR = _BASE_DIR / "data"
_BACKUP_DIR = _DATA_DIR / "backups"


def _write_audit(
    db: Session,
    action_type: str,
    entity_type: str,
    entity_id: Optional[int],
    ip: str,
    old_values: Optional[dict] = None,
    new_values: Optional[dict] = None,
) -> None:
    log = AuditLog(
        action_type=action_type,
        entity_type=entity_type,
        entity_id=entity_id,
        old_values=json.dumps(old_values, ensure_ascii=False, default=str) if old_values else None,
        new_values=json.dumps(new_values, ensure_ascii=False, default=str) if new_values else None,
        ip_address=ip,
    )
    db.add(log)
    db.commit()


# ============================================================
#  GET /api/v1/system/configs
# ============================================================
@router.get(
    "/configs",
    response_model=SystemConfigsResponse,
    summary="システム設定取得",
)
def get_system_configs(
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> SystemConfigsResponse:
    """現在のシステム設定・DB情報を返す"""
    configs_rows = db.query(SystemConfig).all()
    configs = {row.config_key: row.config_value for row in configs_rows}

    # 監査ログ件数
    audit_log_count = db.query(func.count(AuditLog.id)).scalar() or 0

    # 最終バックアップ日時（バックアップディレクトリのファイル一覧から）
    last_backup_at = None
    if _BACKUP_DIR.exists():
        backup_files = sorted(_BACKUP_DIR.glob("sharehouse_*.db"), reverse=True)
        if backup_files:
            last_backup_at = datetime.fromtimestamp(backup_files[0].stat().st_mtime)

    # DB ファイルサイズ
    db_file = _DATA_DIR / "sharehouse.db"
    db_size_mb = 0.0
    if db_file.exists():
        db_size_mb = round(db_file.stat().st_size / (1024 * 1024), 2)

    return SystemConfigsResponse(
        configs=configs,
        last_backup_at=last_backup_at,
        db_file_size_mb=db_size_mb,
        audit_log_count=audit_log_count,
    )


# ============================================================
#  PUT /api/v1/system/configs
# ============================================================
@router.put(
    "/configs",
    response_model=MessageResponse,
    summary="システム設定更新",
)
def update_system_configs(
    request: Request,
    body: SystemConfigUpdate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> MessageResponse:
    """
    システム設定を更新する。

    - rent_due_day: 家賃支払い期限日（1〜28）
    - alert_overdue_days: 期限超過アラート日数
    - session_timeout_minutes: セッションタイムアウト（分）
    - backup_reminder_days: バックアップ促進通知間隔（日）
    - fiscal_year_start_month: 会計年度開始月
    """
    ip = get_client_ip(request)

    updates = {
        "rent_due_day": str(body.rent_due_day),
        "alert_overdue_days": str(body.alert_overdue_days),
        "session_timeout_minutes": str(body.session_timeout_minutes),
        "backup_reminder_days": str(body.backup_reminder_days),
        "fiscal_year_start_month": str(body.fiscal_year_start_month),
    }

    old_values = {}
    for key, value in updates.items():
        config = db.query(SystemConfig).filter_by(config_key=key).first()
        if config:
            old_values[key] = config.config_value
            config.config_value = value
        else:
            db.add(SystemConfig(config_key=key, config_value=value))

    db.commit()

    _write_audit(
        db, "update", "SystemConfig", None, ip,
        old_values=old_values,
        new_values=updates,
    )
    logger.info("システム設定更新: %s", updates)

    return MessageResponse(message="システム設定を更新しました")


# ============================================================
#  GET /api/v1/system/audit-logs
# ============================================================
@router.get(
    "/audit-logs",
    response_model=AuditLogListResponse,
    summary="監査ログ一覧取得",
)
def list_audit_logs(
    entity_type: Optional[str] = Query(None, description="エンティティ種別でフィルタ"),
    action_type: Optional[str] = Query(None, description="操作種別でフィルタ"),
    page: int = Query(1, ge=1, description="ページ番号"),
    per_page: int = Query(50, ge=1, le=200, description="1ページあたり件数"),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> AuditLogListResponse:
    """
    監査ログを降順（最新優先）で返す。

    - 個人情報保護法に基づく5年間保持
    - エンティティ種別・操作種別でフィルタ可能
    """
    query = db.query(AuditLog)
    if entity_type:
        query = query.filter(AuditLog.entity_type == entity_type)
    if action_type:
        query = query.filter(AuditLog.action_type == action_type)

    total = query.count()
    logs = (
        query.order_by(AuditLog.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    return AuditLogListResponse(
        logs=[AuditLogResponse.model_validate(log) for log in logs],
        total=total,
        page=page,
        per_page=per_page,
    )


# ============================================================
#  POST /api/v1/system/backup
# ============================================================
@router.post(
    "/backup",
    response_model=MessageResponse,
    summary="DBバックアップ実行",
)
def create_backup(
    request: Request,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> MessageResponse:
    """
    SQLite DBファイルをタイムスタンプ付きでバックアップディレクトリにコピーする。

    - バックアップ先: data/backups/sharehouse_YYYYMMDD_HHMMSS.db
    - 最大 30 件を保持（古い順に削除）
    - 監査ログにバックアップ操作を記録
    """
    ip = get_client_ip(request)

    db_file = _DATA_DIR / "sharehouse.db"
    if not db_file.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="データベースファイルが見つかりません",
        )

    _BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = _BACKUP_DIR / f"sharehouse_{timestamp}.db"

    try:
        shutil.copy2(db_file, backup_file)
    except OSError as e:
        logger.error("バックアップ失敗: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"バックアップ作成に失敗しました: {e}",
        )

    # 古いバックアップを削除（30件超過時）
    MAX_BACKUPS = 30
    backup_files = sorted(_BACKUP_DIR.glob("sharehouse_*.db"))
    if len(backup_files) > MAX_BACKUPS:
        for old_file in backup_files[:len(backup_files) - MAX_BACKUPS]:
            old_file.unlink(missing_ok=True)
            logger.info("古いバックアップ削除: %s", old_file.name)

    size_mb = round(backup_file.stat().st_size / (1024 * 1024), 2)

    _write_audit(
        db, "create", "SystemBackup", None, ip,
        new_values={"filename": backup_file.name, "size_mb": size_mb},
    )
    logger.info("DBバックアップ完了: %s (%.2f MB)", backup_file.name, size_mb)

    return MessageResponse(
        message=f"バックアップを作成しました: {backup_file.name} ({size_mb} MB)"
    )


# ============================================================
#  POST /api/v1/system/init-admin
#  ※ 初回セットアップ専用。AdminUser が存在しない場合のみ実行可能
# ============================================================
@router.post(
    "/init-admin",
    response_model=MessageResponse,
    summary="管理者アカウント初期化（初回セットアップ専用）",
    responses={
        201: {"description": "管理者アカウント作成成功"},
        409: {"description": "既に管理者アカウントが存在する"},
    },
    status_code=status.HTTP_201_CREATED,
)
def init_admin(
    request: Request,
    username: str = Query(..., min_length=3, max_length=50, description="管理者ユーザー名"),
    password: str = Query(..., min_length=8, description="初期パスワード（8文字以上）"),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """
    管理者アカウントを初期化する（初回セットアップ専用）。

    - AdminUser テーブルが空の場合のみ実行可能
    - 本番環境では初期設定後に無効化を推奨
    - パスワードは英数字混在 8 文字以上が必要
    """
    ip = get_client_ip(request)

    # 既存チェック
    existing = db.query(AdminUser).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="管理者アカウントは既に存在します。パスワード変更は /api/v1/auth/password を使用してください。",
        )

    # パスワード強度チェック
    has_alpha = any(c.isalpha() for c in password)
    has_digit = any(c.isdigit() for c in password)
    if not (has_alpha and has_digit):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="パスワードは英字と数字を混在させてください（8文字以上）",
        )

    password_hash = _pwd_context.hash(password)
    admin = AdminUser(
        id=1,
        username=username,
        password_hash=password_hash,
        failed_login_count=0,
    )
    db.add(admin)
    db.commit()

    _write_audit(
        db, "create", "AdminUser", 1, ip,
        new_values={"username": username, "action": "init_admin"},
    )
    logger.info("管理者アカウント初期化: username=%r ip=%s", username, ip)

    return MessageResponse(message=f"管理者アカウント「{username}」を作成しました。")
