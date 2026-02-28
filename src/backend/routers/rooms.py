"""
routers/rooms.py — 部屋管理ルーター

エンドポイント:
  GET  /properties/{property_id}/rooms/new  部屋登録フォーム
  POST /properties/{property_id}/rooms      部屋登録実行
  GET  /rooms/{room_id}                     部屋詳細
  GET  /rooms/{room_id}/edit                部屋編集フォーム
  POST /rooms/{room_id}/edit                部屋更新実行
  POST /rooms/{room_id}/deactivate          部屋論理削除
  POST /rooms/{room_id}/status              部屋ステータス更新
"""

import json
import logging
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from src.backend.database import get_db
from src.backend.models import AdminUser, AuditLog, Lease, Property, Room, Tenant
from src.backend.routers.deps import (
    get_current_user, get_flash, get_templates, set_flash, clear_flash, _verify_csrf
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["rooms"])


def _audit(db, action, entity_id, ip, old_val=None, new_val=None):
    db.add(AuditLog(
        action_type=action, entity_type="Room", entity_id=entity_id,
        old_values=json.dumps(old_val, ensure_ascii=False, default=str) if old_val else None,
        new_values=json.dumps(new_val, ensure_ascii=False, default=str) if new_val else None,
        ip_address=ip,
    ))


# ============================================================
#  GET /properties/{property_id}/rooms/new — 部屋登録フォーム
# ============================================================
@router.get("/properties/{property_id}/rooms/new", response_class=HTMLResponse)
def new_room_form(
    property_id: int,
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    prop = db.query(Property).filter_by(id=property_id, is_active=True).first()
    if not prop:
        raise HTTPException(status_code=404, detail="物件が見つかりません。")

    return templates.TemplateResponse(
        "rooms/form.html",
        {
            "request": request,
            "current_user": current_user,
            "csrf_token": request.cookies.get("csrf_token", ""),
            "mode": "new",
            "property": prop,
            "room": None,
            "errors": {},
        },
    )


# ============================================================
#  POST /properties/{property_id}/rooms — 部屋登録実行
# ============================================================
@router.post("/properties/{property_id}/rooms")
async def create_room(
    property_id: int,
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
    room_number: str = Form(...),
    room_name: Optional[str] = Form(None),
    floor_area: Optional[float] = Form(None),
    standard_rent: float = Form(...),
    key_number: Optional[str] = Form(None),
    memo: Optional[str] = Form(None),
    csrf_token: str = Form(...),
):
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    prop = db.query(Property).filter_by(id=property_id, is_active=True).first()
    if not prop:
        raise HTTPException(status_code=404, detail="物件が見つかりません。")

    errors = _validate_room(room_number, standard_rent)
    if errors:
        return templates.TemplateResponse(
            "rooms/form.html",
            {
                "request": request, "current_user": current_user,
                "csrf_token": csrf_token, "mode": "new",
                "property": prop, "room": None, "errors": errors,
            },
        )

    try:
        room = Room(
            property_id=property_id,
            room_number=room_number.strip(),
            room_name=room_name or None,
            floor_area=floor_area,
            standard_rent=standard_rent,
            key_number=key_number or None,
            memo=memo,
            status="vacant",
            is_active=True,
        )
        db.add(room)
        db.flush()
        _audit(db, "create", room.id, ip, new_val={"room_number": room_number, "standard_rent": standard_rent})
        db.commit()
    except IntegrityError:
        db.rollback()
        errors["room_number"] = f"部屋番号「{room_number}」は既に使用されています。"
        return templates.TemplateResponse(
            "rooms/form.html",
            {
                "request": request, "current_user": current_user,
                "csrf_token": csrf_token, "mode": "new",
                "property": prop, "room": None, "errors": errors,
            },
            status_code=status.HTTP_409_CONFLICT,
        )

    logger.info("部屋登録: property_id=%d room_number=%r ip=%s", property_id, room_number, ip)
    response = RedirectResponse(url=f"/properties/{property_id}", status_code=status.HTTP_302_FOUND)
    set_flash(response, f"部屋「{room_number}」を登録しました。")
    return response


# ============================================================
#  GET /rooms/{room_id} — 部屋詳細
# ============================================================
@router.get("/rooms/{room_id}", response_class=HTMLResponse)
def room_detail(
    room_id: int,
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    room = db.query(Room).filter_by(id=room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="部屋が見つかりません。")

    current_lease = db.query(Lease).filter_by(room_id=room_id, is_active=True).first()
    current_tenant = current_lease.tenant if current_lease else None

    # 入退去履歴（is_active=False の契約も含む）
    lease_history = (
        db.query(Lease)
        .filter_by(room_id=room_id)
        .filter(Lease.is_active == False)
        .order_by(Lease.move_in_date.desc())
        .all()
    )

    flash = get_flash(request)
    response = templates.TemplateResponse(
        "rooms/detail.html",
        {
            "request": request,
            "current_user": current_user,
            "room": room,
            "property": room.property,
            "current_lease": current_lease,
            "current_tenant": current_tenant,
            "lease_history": lease_history,
            "csrf_token": request.cookies.get("csrf_token", ""),
            "flash": flash,
        },
    )
    if flash:
        clear_flash(response)
    return response


# ============================================================
#  GET /rooms/{room_id}/edit — 部屋編集フォーム
# ============================================================
@router.get("/rooms/{room_id}/edit", response_class=HTMLResponse)
def edit_room_form(
    room_id: int,
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    room = db.query(Room).filter_by(id=room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="部屋が見つかりません。")

    return templates.TemplateResponse(
        "rooms/form.html",
        {
            "request": request,
            "current_user": current_user,
            "csrf_token": request.cookies.get("csrf_token", ""),
            "mode": "edit",
            "property": room.property,
            "room": room,
            "errors": {},
        },
    )


# ============================================================
#  POST /rooms/{room_id}/edit — 部屋更新実行
# ============================================================
@router.post("/rooms/{room_id}/edit")
async def update_room(
    room_id: int,
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
    room_number: str = Form(...),
    room_name: Optional[str] = Form(None),
    floor_area: Optional[float] = Form(None),
    standard_rent: float = Form(...),
    key_number: Optional[str] = Form(None),
    memo: Optional[str] = Form(None),
    confirm_rent_change: Optional[str] = Form(None),
    csrf_token: str = Form(...),
):
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    room = db.query(Room).filter_by(id=room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="部屋が見つかりません。")

    errors = _validate_room(room_number, standard_rent)

    # 家賃変更時の確認フラグ
    rent_changed = room.standard_rent != standard_rent
    active_lease = db.query(Lease).filter_by(room_id=room_id, is_active=True).first()
    if rent_changed and active_lease and confirm_rent_change != "true":
        errors["standard_rent"] = (
            "入居中の住人がいます。家賃変更後も既存契約の月額家賃は変更されません。"
            "変更する場合は「変更を確認する」にチェックして再送信してください。"
        )

    if errors:
        return templates.TemplateResponse(
            "rooms/form.html",
            {
                "request": request, "current_user": current_user,
                "csrf_token": csrf_token, "mode": "edit",
                "property": room.property, "room": room, "errors": errors,
                "show_confirm_rent": rent_changed and active_lease,
            },
        )

    old_val = {"room_number": room.room_number, "standard_rent": float(room.standard_rent)}
    room.room_number = room_number.strip()
    room.room_name = room_name or None
    room.floor_area = floor_area
    room.standard_rent = standard_rent
    room.key_number = key_number or None
    room.memo = memo

    _audit(db, "update", room_id, ip, old_val=old_val,
           new_val={"room_number": room_number, "standard_rent": standard_rent})
    db.commit()

    logger.info("部屋更新: id=%d ip=%s", room_id, ip)
    response = RedirectResponse(url=f"/rooms/{room_id}", status_code=status.HTTP_302_FOUND)
    set_flash(response, "部屋情報を更新しました。")
    return response


# ============================================================
#  POST /rooms/{room_id}/deactivate — 部屋論理削除
# ============================================================
@router.post("/rooms/{room_id}/deactivate")
async def deactivate_room(
    room_id: int,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    room = db.query(Room).filter_by(id=room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="部屋が見つかりません。")

    if room.status == "occupied":
        raise HTTPException(status_code=409, detail="入居中の部屋は無効化できません。退去処理を先に行ってください。")

    property_id = room.property_id
    room.is_active = False
    _audit(db, "delete", room_id, ip)
    db.commit()

    response = RedirectResponse(url=f"/properties/{property_id}", status_code=status.HTTP_302_FOUND)
    set_flash(response, f"部屋「{room.room_number}」を無効化しました。", "warning")
    return response


# ============================================================
#  POST /rooms/{room_id}/status — 部屋ステータス更新
# ============================================================
@router.post("/rooms/{room_id}/status")
async def update_room_status(
    room_id: int,
    request: Request,
    status_value: str = Form(..., alias="status"),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    _verify_csrf(request, csrf_token)

    room = db.query(Room).filter_by(id=room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="部屋が見つかりません。")

    # 'occupied' への変更は入居手続き（Lease 作成）経由のみ
    if status_value == "occupied":
        raise HTTPException(status_code=400, detail="入居中ステータスは入居手続きから変更してください。")

    if status_value not in ("vacant", "maintenance"):
        raise HTTPException(status_code=400, detail="無効なステータスです。")

    room.status = status_value
    db.commit()

    response = RedirectResponse(url=f"/rooms/{room_id}", status_code=status.HTTP_302_FOUND)
    set_flash(response, f"部屋ステータスを「{status_value}」に変更しました。")
    return response


# ============================================================
#  バリデーションユーティリティ
# ============================================================
def _validate_room(room_number: str, standard_rent: float) -> dict:
    errors = {}
    if not room_number or len(room_number.strip()) < 1:
        errors["room_number"] = "部屋番号は必須です。"
    elif len(room_number) > 20:
        errors["room_number"] = "部屋番号は 20 文字以内で入力してください。"

    if standard_rent is None or standard_rent < 0:
        errors["standard_rent"] = "標準家賃は 0 以上の値を入力してください。"

    return errors
