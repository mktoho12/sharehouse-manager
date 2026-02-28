"""
routers/system.py — システム管理ルーター

エンドポイント:
  GET  /system/settings     設定画面表示
  POST /system/settings     設定更新
  GET  /system/backup       DB バックアップダウンロード
  GET  /system/audit-log    監査ログ閲覧
"""

import io
import json
import logging
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from sqlalchemy.orm import Session

from src.backend.database import get_db, DATABASE_URL
from src.backend.models import AdminUser, AuditLog, SystemConfig
from src.backend.routers.deps import (
    get_current_user, get_flash, get_templates, set_flash, clear_flash, _verify_csrf
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/system", tags=["system"])

PER_PAGE = 100


# ============================================================
#  GET /system/settings — 設定画面表示
# ============================================================
@router.get("/settings", response_class=HTMLResponse)
def settings_page(
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    # 全設定を辞書化
    configs_raw = db.query(SystemConfig).all()
    configs = {c.config_key: c.config_value for c in configs_raw}

    # DB ファイルサイズ取得
    db_path = _get_db_path()
    db_size_mb = round(os.path.getsize(db_path) / 1024 / 1024, 2) if db_path and db_path.exists() else 0

    # 最終バックアップ日時
    last_backup = configs.get("last_backup_at")

    # 監査ログ件数
    audit_count = db.query(AuditLog).count()

    flash = get_flash(request)
    response = templates.TemplateResponse(
        "system/settings.html",
        {
            "request": request,
            "current_user": current_user,
            "configs": {
                "rent_due_day": int(configs.get("rent_due_day", "27")),
                "alert_overdue_days": int(configs.get("alert_overdue_days", "3")),
                "session_timeout_minutes": int(configs.get("session_timeout_minutes", "30")),
                "backup_reminder_days": int(configs.get("backup_reminder_days", "30")),
                "fiscal_year_start_month": int(configs.get("fiscal_year_start_month", "1")),
            },
            "last_backup_at": last_backup,
            "db_file_size_mb": db_size_mb,
            "audit_log_count": audit_count,
            "csrf_token": request.cookies.get("csrf_token", ""),
            "flash": flash,
        },
    )
    if flash:
        clear_flash(response)
    return response


# ============================================================
#  POST /system/settings — 設定更新
# ============================================================
@router.post("/settings")
async def update_settings(
    request: Request,
    rent_due_day: int = Form(...),
    alert_overdue_days: int = Form(...),
    session_timeout_minutes: int = Form(...),
    backup_reminder_days: int = Form(...),
    fiscal_year_start_month: int = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
    templates=Depends(get_templates),
):
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    # バリデーション
    errors = {}
    if not (1 <= rent_due_day <= 28):
        errors["rent_due_day"] = "家賃支払期限日は 1〜28 で指定してください。"
    if not (0 <= alert_overdue_days <= 30):
        errors["alert_overdue_days"] = "アラート日数は 0〜30 で指定してください。"
    if not (5 <= session_timeout_minutes <= 480):
        errors["session_timeout_minutes"] = "セッションタイムアウトは 5〜480 分で指定してください。"
    if not (1 <= backup_reminder_days <= 90):
        errors["backup_reminder_days"] = "バックアップ促進間隔は 1〜90 日で指定してください。"
    if not (1 <= fiscal_year_start_month <= 12):
        errors["fiscal_year_start_month"] = "会計年度開始月は 1〜12 で指定してください。"

    if errors:
        configs_raw = db.query(SystemConfig).all()
        configs = {c.config_key: c.config_value for c in configs_raw}
        db_path = _get_db_path()
        db_size_mb = round(os.path.getsize(db_path) / 1024 / 1024, 2) if db_path and db_path.exists() else 0
        return templates.TemplateResponse(
            "system/settings.html",
            {
                "request": request, "current_user": current_user,
                "csrf_token": csrf_token, "errors": errors,
                "configs": {
                    "rent_due_day": rent_due_day,
                    "alert_overdue_days": alert_overdue_days,
                    "session_timeout_minutes": session_timeout_minutes,
                    "backup_reminder_days": backup_reminder_days,
                    "fiscal_year_start_month": fiscal_year_start_month,
                },
                "db_file_size_mb": db_size_mb,
                "audit_log_count": db.query(AuditLog).count(),
            },
        )

    # 設定保存
    settings_map = {
        "rent_due_day": str(rent_due_day),
        "alert_overdue_days": str(alert_overdue_days),
        "session_timeout_minutes": str(session_timeout_minutes),
        "backup_reminder_days": str(backup_reminder_days),
        "fiscal_year_start_month": str(fiscal_year_start_month),
    }
    for key, value in settings_map.items():
        config = db.query(SystemConfig).filter_by(config_key=key).first()
        if config:
            config.config_value = value
        else:
            db.add(SystemConfig(config_key=key, config_value=value))

    db.add(AuditLog(
        action_type="update", entity_type="SystemConfig",
        entity_id=None, ip_address=ip,
        new_values=json.dumps(settings_map, ensure_ascii=False),
    ))
    db.commit()

    logger.info("システム設定更新: ip=%s", ip)
    response = RedirectResponse(url="/system/settings", status_code=status.HTTP_302_FOUND)
    set_flash(response, "設定を更新しました。")
    return response


# ============================================================
#  GET /system/backup — DB バックアップダウンロード
# ============================================================
@router.get("/backup")
def download_backup(
    request: Request,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    """
    SQLite DB ファイルをそのままバイナリでダウンロード提供。
    WAL モードの場合は checkpoint 後にコピーする。
    """
    ip = request.client.host if request.client else "unknown"
    db_path = _get_db_path()

    if not db_path or not db_path.exists():
        raise HTTPException(status_code=500, detail="データベースファイルが見つかりません。")

    # WAL チェックポイント（書き込みデータを DB ファイルに確定）
    try:
        db.execute(__import__("sqlalchemy").text("PRAGMA wal_checkpoint(TRUNCATE)"))
    except Exception as e:
        logger.warning("WAL チェックポイント失敗: %s", e)

    # ファイルを読み込んでストリーミング配信
    db_bytes = db_path.read_bytes()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"sharehouse_backup_{timestamp}.db"

    # バックアップ実施日時を設定に記録
    last_backup_config = db.query(SystemConfig).filter_by(config_key="last_backup_at").first()
    if last_backup_config:
        last_backup_config.config_value = datetime.now().isoformat()
    else:
        db.add(SystemConfig(
            config_key="last_backup_at",
            config_value=datetime.now().isoformat(),
            description="最終バックアップ日時",
        ))

    db.add(AuditLog(
        action_type="export", entity_type="Database",
        entity_id=None, ip_address=ip,
        new_values=json.dumps({"filename": filename}, ensure_ascii=False),
    ))
    db.commit()

    logger.info("DB バックアップダウンロード: filename=%s ip=%s", filename, ip)

    return StreamingResponse(
        io.BytesIO(db_bytes),
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ============================================================
#  GET /system/audit-log — 監査ログ閲覧
# ============================================================
@router.get("/audit-log", response_class=HTMLResponse)
def audit_log_list(
    request: Request,
    entity_type: Optional[str] = None,
    action_type: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    page: int = 1,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    ip = request.client.host if request.client else "unknown"
    query = db.query(AuditLog)

    if entity_type:
        query = query.filter(AuditLog.entity_type == entity_type)
    if action_type:
        query = query.filter(AuditLog.action_type == action_type)
    if from_date:
        query = query.filter(AuditLog.created_at >= from_date)
    if to_date:
        query = query.filter(AuditLog.created_at <= to_date + " 23:59:59")

    total = query.count()
    offset = (page - 1) * PER_PAGE
    logs = query.order_by(AuditLog.created_at.desc()).offset(offset).limit(PER_PAGE).all()

    # 監査ログ閲覧自体もログに記録
    db.add(AuditLog(
        action_type="view", entity_type="AuditLog",
        entity_id=None, ip_address=ip,
        new_values=json.dumps({"page": page, "filter": entity_type}, ensure_ascii=False),
    ))
    db.commit()

    return templates.TemplateResponse(
        "system/audit_log.html",
        {
            "request": request,
            "current_user": current_user,
            "logs": logs,
            "total": total,
            "page": page,
            "per_page": PER_PAGE,
            "total_pages": (total + PER_PAGE - 1) // PER_PAGE,
            "entity_type": entity_type,
            "action_type": action_type,
            "from_date": from_date,
            "to_date": to_date,
            "action_types": ["view", "create", "update", "delete", "login", "logout", "export"],
            "entity_types": ["AdminUser", "Property", "Room", "Tenant", "Lease",
                             "RentBilling", "RentPayment", "Expense", "Database", "Finance"],
        },
    )


# ============================================================
#  内部ユーティリティ
# ============================================================
def _get_db_path() -> Optional[Path]:
    """DATABASE_URL から SQLite ファイルパスを取得"""
    if DATABASE_URL.startswith("sqlite:///"):
        path_str = DATABASE_URL.replace("sqlite:///", "")
        return Path(path_str).resolve()
    return None
