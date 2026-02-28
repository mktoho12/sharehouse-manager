"""
routers/properties.py — 物件管理ルーター

エンドポイント:
  GET  /properties              物件一覧
  GET  /properties/new          物件登録フォーム
  POST /properties              物件登録実行
  GET  /properties/{id}         物件詳細
  GET  /properties/{id}/edit    物件編集フォーム
  POST /properties/{id}/edit    物件更新実行
  POST /properties/{id}/deactivate  物件論理削除
"""

import json
import logging
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import (
    AdminUser, AuditLog, DepreciationSchedule, Expense, Lease,
    Property, Room, RentBilling
)
from src.backend.routers.deps import (
    get_current_user, get_flash, get_templates, set_flash, clear_flash, _verify_csrf
)
from src.backend.utils.depreciation import calculate_depreciation_schedule

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/properties", tags=["properties"])


def _audit(db: Session, action: str, entity_id: int, ip: str,
           old_values: dict = None, new_values: dict = None):
    """物件操作の監査ログ記録"""
    log = AuditLog(
        action_type=action,
        entity_type="Property",
        entity_id=entity_id,
        old_values=json.dumps(old_values, ensure_ascii=False, default=str) if old_values else None,
        new_values=json.dumps(new_values, ensure_ascii=False, default=str) if new_values else None,
        ip_address=ip,
    )
    db.add(log)


# ============================================================
#  GET /properties — 物件一覧
# ============================================================
@router.get("", response_class=HTMLResponse)
def list_properties(
    request: Request,
    type: str = "all",
    active: bool = True,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    query = db.query(Property)
    if active:
        query = query.filter(Property.is_active == True)
    if type in ("owned", "leased"):
        query = query.filter(Property.property_type == type)

    properties = query.order_by(Property.name).all()

    # 各物件の稼働率・当月収入を計算
    today = date.today()
    property_data = []
    for prop in properties:
        rooms = [r for r in prop.rooms if r.is_active]
        total = len(rooms)
        occupied = sum(1 for r in rooms if r.status == "occupied")
        rate = round(occupied / total * 100, 1) if total > 0 else 0.0

        monthly_income = (
            db.query(func.coalesce(func.sum(RentBilling.paid_amount), 0))
            .join(Lease, RentBilling.lease_id == Lease.id)
            .join(Room, Lease.room_id == Room.id)
            .filter(
                Room.property_id == prop.id,
                RentBilling.billing_year == today.year,
                RentBilling.billing_month == today.month,
            )
            .scalar() or 0
        )

        property_data.append({
            "id": prop.id,
            "name": prop.name,
            "address": prop.address,
            "property_type": prop.property_type,
            "total_rooms": total,
            "occupied_rooms": occupied,
            "occupancy_rate": rate,
            "monthly_income": Decimal(str(monthly_income)),
            "is_active": prop.is_active,
        })

    flash = get_flash(request)
    response = templates.TemplateResponse(
        "properties/list.html",
        {
            "request": request,
            "current_user": current_user,
            "properties": property_data,
            "filter_type": type,
            "filter_active": active,
            "flash": flash,
        },
    )
    if flash:
        clear_flash(response)
    return response


# ============================================================
#  GET /properties/new — 物件登録フォーム
# ============================================================
@router.get("/new", response_class=HTMLResponse)
def new_property_form(
    request: Request,
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    csrf_token = request.cookies.get("csrf_token", "")
    return templates.TemplateResponse(
        "properties/form.html",
        {
            "request": request,
            "current_user": current_user,
            "csrf_token": csrf_token,
            "mode": "new",
            "property": None,
            "errors": {},
        },
    )


# ============================================================
#  POST /properties — 物件登録実行
# ============================================================
@router.post("")
async def create_property(
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
    # フォームフィールド
    name: str = Form(...),
    address: str = Form(...),
    property_type: str = Form(...),
    structure: Optional[str] = Form(None),
    built_year: Optional[int] = Form(None),
    total_floor_area: Optional[float] = Form(None),
    purchase_price: Optional[float] = Form(None),
    purchase_date: Optional[date] = Form(None),
    useful_life_years: Optional[int] = Form(None),
    land_price: Optional[float] = Form(None),
    monthly_rent_cost: Optional[float] = Form(None),
    lease_start_date: Optional[date] = Form(None),
    lease_end_date: Optional[date] = Form(None),
    fixed_asset_tax_annual: Optional[float] = Form(None),
    memo: Optional[str] = Form(None),
    csrf_token: str = Form(...),
):
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"
    errors = _validate_property(
        name, address, property_type, purchase_price, purchase_date,
        useful_life_years, monthly_rent_cost, lease_start_date, lease_end_date
    )

    if errors:
        return templates.TemplateResponse(
            "properties/form.html",
            {
                "request": request,
                "current_user": current_user,
                "csrf_token": csrf_token,
                "mode": "new",
                "property": None,
                "errors": errors,
                "form_data": await request.form(),
            },
        )

    # 物件レコード作成
    prop = Property(
        name=name, address=address, property_type=property_type,
        structure=structure or None, built_year=built_year,
        total_floor_area=total_floor_area, purchase_price=purchase_price,
        purchase_date=purchase_date, useful_life_years=useful_life_years,
        land_price=land_price or 0, monthly_rent_cost=monthly_rent_cost,
        lease_start_date=lease_start_date, lease_end_date=lease_end_date,
        fixed_asset_tax_annual=fixed_asset_tax_annual, memo=memo,
        is_active=True,
    )
    db.add(prop)
    db.flush()  # ID を取得するため

    # 購入物件の場合: 減価償却スケジュールを自動生成
    if property_type == "owned" and purchase_price and purchase_date and useful_life_years:
        schedules = calculate_depreciation_schedule(
            purchase_price=Decimal(str(purchase_price)),
            land_price=Decimal(str(land_price or 0)),
            useful_life_years=useful_life_years,
            purchase_date=purchase_date,
        )
        for sched in schedules:
            ds = DepreciationSchedule(
                property_id=prop.id,
                fiscal_year=sched["fiscal_year"],
                depreciation_amount=float(sched["depreciation_amount"]),
                book_value_start=float(sched["book_value_start"]),
                book_value_end=float(sched["book_value_end"]),
                is_final_year=sched["is_final_year"],
            )
            db.add(ds)

    db.flush()
    _audit(db, "create", prop.id, ip, new_values={"name": name, "property_type": property_type})
    db.commit()

    logger.info("物件登録: id=%d name=%r ip=%s", prop.id, name, ip)
    response = RedirectResponse(
        url=f"/properties/{prop.id}", status_code=status.HTTP_302_FOUND
    )
    set_flash(response, f"物件「{name}」を登録しました。")
    return response


# ============================================================
#  GET /properties/{property_id} — 物件詳細
# ============================================================
@router.get("/{property_id}", response_class=HTMLResponse)
def property_detail(
    property_id: int,
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    prop = db.query(Property).filter_by(id=property_id).first()
    if not prop:
        raise HTTPException(status_code=404, detail="物件が見つかりません。")

    today = date.today()
    rooms = db.query(Room).filter_by(property_id=property_id, is_active=True).order_by(Room.room_number).all()

    # 部屋ごとの現在の入居者情報を付与
    room_data = []
    for room in rooms:
        active_lease = db.query(Lease).filter_by(room_id=room.id, is_active=True).first()
        room_data.append({
            "room": room,
            "current_tenant": active_lease.tenant if active_lease else None,
            "current_lease": active_lease,
        })

    occupied = sum(1 for r in rooms if r.status == "occupied")
    total = len(rooms)
    occupancy_rate = round(occupied / total * 100, 1) if total > 0 else 0.0

    # 当月収入
    current_month_income = (
        db.query(func.coalesce(func.sum(RentBilling.paid_amount), 0))
        .join(Lease, RentBilling.lease_id == Lease.id)
        .join(Room, Lease.room_id == Room.id)
        .filter(
            Room.property_id == property_id,
            RentBilling.billing_year == today.year,
            RentBilling.billing_month == today.month,
        )
        .scalar() or 0
    )

    # 今年度累計収入
    ytd_income = (
        db.query(func.coalesce(func.sum(RentBilling.paid_amount), 0))
        .join(Lease, RentBilling.lease_id == Lease.id)
        .join(Room, Lease.room_id == Room.id)
        .filter(
            Room.property_id == property_id,
            RentBilling.billing_year == today.year,
        )
        .scalar() or 0
    )

    # 今年度累計経費
    ytd_expense = (
        db.query(func.coalesce(func.sum(Expense.amount), 0))
        .filter(
            Expense.property_id == property_id,
            Expense.fiscal_year == today.year,
            Expense.is_active == True,
        )
        .scalar() or 0
    )

    # 現在の帳簿価額
    current_book_value = None
    if prop.property_type == "owned":
        latest_sched = (
            db.query(DepreciationSchedule)
            .filter_by(property_id=property_id)
            .filter(DepreciationSchedule.fiscal_year <= today.year)
            .order_by(DepreciationSchedule.fiscal_year.desc())
            .first()
        )
        if latest_sched:
            current_book_value = Decimal(str(latest_sched.book_value_end))

    # 直近 10 件の経費
    recent_expenses = (
        db.query(Expense)
        .filter_by(property_id=property_id, is_active=True)
        .order_by(Expense.expense_date.desc())
        .limit(10)
        .all()
    )

    flash = get_flash(request)
    response = templates.TemplateResponse(
        "properties/detail.html",
        {
            "request": request,
            "current_user": current_user,
            "property": prop,
            "rooms": room_data,
            "occupancy_rate": occupancy_rate,
            "current_month_income": Decimal(str(current_month_income)),
            "ytd_income": Decimal(str(ytd_income)),
            "ytd_expense": Decimal(str(ytd_expense)),
            "depreciation_schedule": prop.depreciation_schedules,
            "current_book_value": current_book_value,
            "recent_expenses": recent_expenses,
            "csrf_token": request.cookies.get("csrf_token", ""),
            "flash": flash,
            "today": today,
        },
    )
    if flash:
        clear_flash(response)
    return response


# ============================================================
#  GET /properties/{property_id}/edit — 物件編集フォーム
# ============================================================
@router.get("/{property_id}/edit", response_class=HTMLResponse)
def edit_property_form(
    property_id: int,
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    prop = db.query(Property).filter_by(id=property_id).first()
    if not prop:
        raise HTTPException(status_code=404, detail="物件が見つかりません。")

    return templates.TemplateResponse(
        "properties/form.html",
        {
            "request": request,
            "current_user": current_user,
            "csrf_token": request.cookies.get("csrf_token", ""),
            "mode": "edit",
            "property": prop,
            "errors": {},
        },
    )


# ============================================================
#  POST /properties/{property_id}/edit — 物件更新実行
# ============================================================
@router.post("/{property_id}/edit")
async def update_property(
    property_id: int,
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
    name: str = Form(...),
    address: str = Form(...),
    property_type: str = Form(...),
    structure: Optional[str] = Form(None),
    built_year: Optional[int] = Form(None),
    total_floor_area: Optional[float] = Form(None),
    purchase_price: Optional[float] = Form(None),
    purchase_date: Optional[date] = Form(None),
    useful_life_years: Optional[int] = Form(None),
    land_price: Optional[float] = Form(None),
    monthly_rent_cost: Optional[float] = Form(None),
    lease_start_date: Optional[date] = Form(None),
    lease_end_date: Optional[date] = Form(None),
    fixed_asset_tax_annual: Optional[float] = Form(None),
    memo: Optional[str] = Form(None),
    csrf_token: str = Form(...),
):
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    prop = db.query(Property).filter_by(id=property_id).first()
    if not prop:
        raise HTTPException(status_code=404, detail="物件が見つかりません。")

    errors = _validate_property(
        name, address, property_type, purchase_price, purchase_date,
        useful_life_years, monthly_rent_cost, lease_start_date, lease_end_date
    )
    if errors:
        return templates.TemplateResponse(
            "properties/form.html",
            {
                "request": request,
                "current_user": current_user,
                "csrf_token": csrf_token,
                "mode": "edit",
                "property": prop,
                "errors": errors,
            },
        )

    # 変更前の値を記録（監査ログ用）
    old_values = {
        "name": prop.name,
        "purchase_price": prop.purchase_price,
        "useful_life_years": prop.useful_life_years,
    }

    # 更新
    prop.name = name
    prop.address = address
    prop.property_type = property_type
    prop.structure = structure or None
    prop.built_year = built_year
    prop.total_floor_area = total_floor_area
    prop.purchase_price = purchase_price
    prop.purchase_date = purchase_date
    prop.useful_life_years = useful_life_years
    prop.land_price = land_price or 0
    prop.monthly_rent_cost = monthly_rent_cost
    prop.lease_start_date = lease_start_date
    prop.lease_end_date = lease_end_date
    prop.fixed_asset_tax_annual = fixed_asset_tax_annual
    prop.memo = memo

    # 減価償却情報変更時は再計算
    depreciation_changed = (
        old_values["purchase_price"] != purchase_price or
        old_values["useful_life_years"] != useful_life_years
    )
    if property_type == "owned" and depreciation_changed and purchase_price and purchase_date and useful_life_years:
        # 既存スケジュール削除
        db.query(DepreciationSchedule).filter_by(property_id=property_id).delete()
        # 再計算
        schedules = calculate_depreciation_schedule(
            purchase_price=Decimal(str(purchase_price)),
            land_price=Decimal(str(land_price or 0)),
            useful_life_years=useful_life_years,
            purchase_date=purchase_date,
        )
        for sched in schedules:
            db.add(DepreciationSchedule(
                property_id=prop.id,
                fiscal_year=sched["fiscal_year"],
                depreciation_amount=float(sched["depreciation_amount"]),
                book_value_start=float(sched["book_value_start"]),
                book_value_end=float(sched["book_value_end"]),
                is_final_year=sched["is_final_year"],
            ))

    new_values = {"name": name, "purchase_price": purchase_price, "useful_life_years": useful_life_years}
    _audit(db, "update", property_id, ip, old_values=old_values, new_values=new_values)
    db.commit()

    logger.info("物件更新: id=%d name=%r ip=%s", property_id, name, ip)
    response = RedirectResponse(
        url=f"/properties/{property_id}", status_code=status.HTTP_302_FOUND
    )
    set_flash(response, f"物件「{name}」を更新しました。")
    return response


# ============================================================
#  POST /properties/{property_id}/deactivate — 物件論理削除
# ============================================================
@router.post("/{property_id}/deactivate")
async def deactivate_property(
    property_id: int,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    prop = db.query(Property).filter_by(id=property_id).first()
    if not prop:
        raise HTTPException(status_code=404, detail="物件が見つかりません。")

    # 入居中の住人がいる場合は拒否
    active_leases = (
        db.query(Lease)
        .join(Room, Lease.room_id == Room.id)
        .filter(Room.property_id == property_id, Lease.is_active == True)
        .count()
    )
    if active_leases > 0:
        raise HTTPException(
            status_code=409,
            detail=f"入居中の住人が {active_leases} 名います。退去処理後に無効化してください。",
        )

    prop.is_active = False
    _audit(db, "delete", property_id, ip, old_values={"is_active": True}, new_values={"is_active": False})
    db.commit()

    logger.info("物件無効化: id=%d ip=%s", property_id, ip)
    response = RedirectResponse(url="/properties", status_code=status.HTTP_302_FOUND)
    set_flash(response, f"物件「{prop.name}」を無効化しました。", "warning")
    return response


# ============================================================
#  バリデーションユーティリティ
# ============================================================
def _validate_property(
    name, address, property_type,
    purchase_price, purchase_date, useful_life_years,
    monthly_rent_cost, lease_start_date, lease_end_date
) -> dict:
    """物件フォームのバリデーション。エラー辞書を返す。"""
    errors = {}
    if not name or len(name.strip()) < 1:
        errors["name"] = "物件名は必須です。"
    elif len(name) > 100:
        errors["name"] = "物件名は 100 文字以内で入力してください。"

    if not address or len(address.strip()) < 1:
        errors["address"] = "所在地は必須です。"

    if property_type not in ("owned", "leased"):
        errors["property_type"] = "物件種別が不正です。"
    elif property_type == "owned":
        if not purchase_price or purchase_price <= 0:
            errors["purchase_price"] = "取得価格は必須です（購入物件の場合）。"
        if not purchase_date:
            errors["purchase_date"] = "取得日は必須です（購入物件の場合）。"
        if not useful_life_years or useful_life_years <= 0:
            errors["useful_life_years"] = "耐用年数は必須です（購入物件の場合）。"
    elif property_type == "leased":
        if not monthly_rent_cost or monthly_rent_cost <= 0:
            errors["monthly_rent_cost"] = "支払家賃は必須です（賃貸転貸物件の場合）。"
        if not lease_start_date:
            errors["lease_start_date"] = "賃貸借開始日は必須です（賃貸転貸物件の場合）。"
        if lease_end_date and lease_start_date and lease_end_date <= lease_start_date:
            errors["lease_end_date"] = "賃貸借終了日は開始日より後の日付を指定してください。"

    return errors
