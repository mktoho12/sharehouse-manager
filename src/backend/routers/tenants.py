"""
routers/tenants.py — 住人管理ルーター

エンドポイント:
  GET  /tenants                   住人一覧（検索・フィルター対応）
  GET  /tenants/new               住人登録フォーム（入居手続き）
  POST /tenants                   住人登録実行
  GET  /tenants/{id}              住人詳細
  GET  /tenants/{id}/edit         住人情報編集フォーム
  POST /tenants/{id}/edit         住人情報更新実行
  GET  /tenants/{id}/move-out     退去処理フォーム
  POST /tenants/{id}/move-out     退去処理実行
  GET  /tenants/{id}/payments     住人別入金履歴

セキュリティ:
  - 個人情報（[PII]）へのアクセスは全て AuditLog に記録
  - 鍵番号はマスキング表示
"""

import calendar
import json
import logging
import re
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from src.backend.database import get_db
from src.backend.models import (
    AdminUser, AuditLog, Lease, Property, RentBilling, RentPayment, Room, Tenant
)
from src.backend.routers.deps import (
    get_current_user, get_flash, get_templates, set_flash, clear_flash,
    _verify_csrf, get_rent_due_day
)
from src.backend.utils.prorate import calculate_prorated_rent

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/tenants", tags=["tenants"])
PER_PAGE = 50


def _audit(db, action, entity_id, ip, old_val=None, new_val=None, changed=None):
    """住人（個人情報）操作の監査ログ記録"""
    db.add(AuditLog(
        action_type=action, entity_type="Tenant", entity_id=entity_id,
        changed_fields=json.dumps(changed, ensure_ascii=False) if changed else None,
        old_values=json.dumps(old_val, ensure_ascii=False, default=str) if old_val else None,
        new_values=json.dumps(new_val, ensure_ascii=False, default=str) if new_val else None,
        ip_address=ip,
    ))


# ============================================================
#  GET /tenants — 住人一覧
# ============================================================
@router.get("", response_class=HTMLResponse)
def list_tenants(
    request: Request,
    status_filter: str = "active",
    q: Optional[str] = None,
    property_id: Optional[int] = None,
    page: int = 1,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    ip = request.client.host if request.client else "unknown"

    # ベースクエリ（住人 + 有効な契約 + 部屋 + 物件）
    query = (
        db.query(Tenant, Lease, Room, Property)
        .outerjoin(Lease, (Lease.tenant_id == Tenant.id) & (Lease.is_active == True))
        .outerjoin(Room, Lease.room_id == Room.id)
        .outerjoin(Property, Room.property_id == Property.id)
    )

    # フィルター
    if status_filter == "active":
        query = query.filter(Tenant.status == "active")
    elif status_filter == "moved_out":
        query = query.filter(Tenant.status == "moved_out")
    # "all" は全件

    if q:
        like_q = f"%{q}%"
        query = query.filter(
            (Tenant.full_name.like(like_q)) | (Tenant.full_name_kana.like(like_q))
        )
    if property_id:
        query = query.filter(Room.property_id == property_id)

    total = query.count()
    offset = (page - 1) * PER_PAGE
    results = query.order_by(Tenant.full_name_kana).offset(offset).limit(PER_PAGE).all()

    today = date.today()
    tenant_data = []
    for tenant, lease, room, prop in results:
        # 当月の入金状況
        rent_status = "—"
        overdue_months = 0
        if lease:
            billing = (
                db.query(RentBilling)
                .filter_by(lease_id=lease.id, billing_year=today.year, billing_month=today.month)
                .first()
            )
            if billing:
                rent_status = billing.status
                if billing.status in ("unpaid", "partial") and billing.due_date < today:
                    overdue_months = (today - billing.due_date).days // 30 + 1

        tenant_data.append({
            "id": tenant.id,
            "full_name": tenant.full_name,
            "full_name_kana": tenant.full_name_kana,
            "room_number": room.room_number if room else "—",
            "property_name": prop.name if prop else "—",
            "move_in_date": lease.move_in_date if lease else None,
            "monthly_rent": Decimal(str(lease.monthly_rent)) if lease else None,
            "status": tenant.status,
            "rent_status": rent_status,
            "overdue_months": overdue_months,
        })

    # 住人一覧閲覧の監査ログ（個人情報アクセス記録）
    _audit(db, "view", None, ip, new_val={"filter": status_filter, "query": q})
    db.commit()

    properties = db.query(Property).filter_by(is_active=True).order_by(Property.name).all()
    flash = get_flash(request)
    response = templates.TemplateResponse(
        "tenants/list.html",
        {
            "request": request,
            "current_user": current_user,
            "tenants": tenant_data,
            "total": total,
            "page": page,
            "per_page": PER_PAGE,
            "total_pages": (total + PER_PAGE - 1) // PER_PAGE,
            "status_filter": status_filter,
            "q": q or "",
            "property_id": property_id,
            "properties": properties,
            "flash": flash,
        },
    )
    if flash:
        clear_flash(response)
    return response


# ============================================================
#  GET /tenants/new — 住人登録フォーム
# ============================================================
@router.get("/new", response_class=HTMLResponse)
def new_tenant_form(
    request: Request,
    room_id: Optional[int] = None,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    # 空室の部屋一覧
    vacant_rooms = (
        db.query(Room, Property)
        .join(Property, Room.property_id == Property.id)
        .filter(Room.is_active == True, Room.status == "vacant")
        .order_by(Property.name, Room.room_number)
        .all()
    )
    preselected_room = None
    if room_id:
        preselected_room = db.query(Room).filter_by(id=room_id, is_active=True).first()

    return templates.TemplateResponse(
        "tenants/form.html",
        {
            "request": request,
            "current_user": current_user,
            "csrf_token": request.cookies.get("csrf_token", ""),
            "mode": "new",
            "tenant": None,
            "vacant_rooms": vacant_rooms,
            "preselected_room": preselected_room,
            "errors": {},
            "today": date.today(),
        },
    )


# ============================================================
#  POST /tenants — 住人登録実行（入居手続き）
# ============================================================
@router.post("")
async def create_tenant(
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
    # 個人情報フィールド
    full_name: str = Form(...),
    full_name_kana: str = Form(...),
    birth_date: Optional[date] = Form(None),
    gender: Optional[str] = Form(None),
    nationality: str = Form(default="日本"),
    phone: Optional[str] = Form(None),
    email: Optional[str] = Form(None),
    emergency_contact_name: Optional[str] = Form(None),
    emergency_contact_relation: Optional[str] = Form(None),
    emergency_contact_phone: Optional[str] = Form(None),
    memo: Optional[str] = Form(None),
    # 契約情報フィールド
    room_id: int = Form(...),
    move_in_date: date = Form(...),
    monthly_rent: float = Form(...),
    deposit: float = Form(default=0),
    key_money: float = Form(default=0),
    csrf_token: str = Form(...),
):
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    errors = _validate_tenant(
        full_name, full_name_kana, birth_date, phone, email, monthly_rent, move_in_date
    )

    # 対象部屋チェック
    room = db.query(Room).filter_by(id=room_id, is_active=True).first()
    if not room:
        errors["room_id"] = "指定した部屋が存在しません。"
    elif room.status == "occupied":
        errors["room_id"] = "この部屋は既に入居中です。"

    if errors:
        vacant_rooms = (
            db.query(Room, Property)
            .join(Property, Room.property_id == Property.id)
            .filter(Room.is_active == True, Room.status == "vacant")
            .order_by(Property.name, Room.room_number)
            .all()
        )
        return templates.TemplateResponse(
            "tenants/form.html",
            {
                "request": request, "current_user": current_user,
                "csrf_token": csrf_token, "mode": "new",
                "tenant": None, "vacant_rooms": vacant_rooms,
                "errors": errors, "today": date.today(),
            },
        )

    try:
        # トランザクション: Tenant → Lease → Room 更新 → 初月 RentBilling
        tenant = Tenant(
            full_name=full_name, full_name_kana=full_name_kana,
            birth_date=birth_date, gender=gender, nationality=nationality,
            phone=phone, email=email,
            emergency_contact_name=emergency_contact_name,
            emergency_contact_relation=emergency_contact_relation,
            emergency_contact_phone=emergency_contact_phone,
            memo=memo, status="active",
        )
        db.add(tenant)
        db.flush()

        lease = Lease(
            tenant_id=tenant.id, room_id=room_id,
            move_in_date=move_in_date,
            monthly_rent=monthly_rent,
            deposit=deposit, key_money=key_money,
            is_active=True,
        )
        db.add(lease)
        db.flush()

        # 部屋ステータスを occupied に更新
        room.status = "occupied"

        # 初月の家賃請求生成（日割り対応）
        due_day = get_rent_due_day(db)
        billing = _create_initial_billing(lease, move_in_date, due_day, db)
        if billing:
            db.add(billing)

        _audit(db, "create", tenant.id, ip,
               new_val={"full_name": full_name, "room_id": room_id, "move_in_date": str(move_in_date)})
        db.commit()

    except IntegrityError as e:
        db.rollback()
        logger.error("住人登録エラー: %s", e)
        raise HTTPException(status_code=409, detail="この部屋は既に入居中です。")

    logger.info("住人登録: tenant_id=%d room_id=%d ip=%s", tenant.id, room_id, ip)
    response = RedirectResponse(url=f"/tenants/{tenant.id}", status_code=status.HTTP_302_FOUND)
    set_flash(response, f"住人「{full_name}」を登録し、入居手続きを完了しました。")
    return response


# ============================================================
#  GET /tenants/{tenant_id} — 住人詳細
# ============================================================
@router.get("/{tenant_id}", response_class=HTMLResponse)
def tenant_detail(
    tenant_id: int,
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    ip = request.client.host if request.client else "unknown"

    tenant = db.query(Tenant).filter_by(id=tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="住人が見つかりません。")

    current_lease = db.query(Lease).filter_by(tenant_id=tenant_id, is_active=True).first()
    room = current_lease.room if current_lease else None
    prop = room.property if room else None

    # 直近 12 ヶ月の家賃入金履歴
    rent_billing_history = []
    total_paid = Decimal("0")
    overdue_count = 0

    if current_lease:
        billings = (
            db.query(RentBilling)
            .filter_by(lease_id=current_lease.id)
            .order_by(RentBilling.billing_year.desc(), RentBilling.billing_month.desc())
            .limit(12)
            .all()
        )
        for billing in billings:
            active_payments = [p for p in billing.payments if not p.is_cancelled]
            paid_sum = sum(Decimal(str(p.amount)) for p in active_payments)
            total_paid += paid_sum
            if billing.status in ("unpaid", "partial") and billing.due_date < date.today():
                overdue_count += 1
            rent_billing_history.append({
                "billing": billing,
                "payments": active_payments,
            })

    # 個人情報閲覧の監査ログ
    _audit(db, "view", tenant_id, ip)
    db.commit()

    flash = get_flash(request)
    response = templates.TemplateResponse(
        "tenants/detail.html",
        {
            "request": request,
            "current_user": current_user,
            "tenant": tenant,
            "current_lease": current_lease,
            "room": room,
            "property": prop,
            "rent_billing_history": rent_billing_history,
            "total_paid": total_paid,
            "overdue_count": overdue_count,
            "csrf_token": request.cookies.get("csrf_token", ""),
            "flash": flash,
            "today": date.today(),
        },
    )
    if flash:
        clear_flash(response)
    return response


# ============================================================
#  GET /tenants/{tenant_id}/edit — 住人情報編集フォーム
# ============================================================
@router.get("/{tenant_id}/edit", response_class=HTMLResponse)
def edit_tenant_form(
    tenant_id: int,
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    tenant = db.query(Tenant).filter_by(id=tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="住人が見つかりません。")

    return templates.TemplateResponse(
        "tenants/form.html",
        {
            "request": request,
            "current_user": current_user,
            "csrf_token": request.cookies.get("csrf_token", ""),
            "mode": "edit",
            "tenant": tenant,
            "errors": {},
        },
    )


# ============================================================
#  POST /tenants/{tenant_id}/edit — 住人情報更新実行
# ============================================================
@router.post("/{tenant_id}/edit")
async def update_tenant(
    tenant_id: int,
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
    full_name: str = Form(...),
    full_name_kana: str = Form(...),
    birth_date: Optional[date] = Form(None),
    gender: Optional[str] = Form(None),
    nationality: str = Form(default="日本"),
    phone: Optional[str] = Form(None),
    email: Optional[str] = Form(None),
    emergency_contact_name: Optional[str] = Form(None),
    emergency_contact_relation: Optional[str] = Form(None),
    emergency_contact_phone: Optional[str] = Form(None),
    memo: Optional[str] = Form(None),
    csrf_token: str = Form(...),
):
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    tenant = db.query(Tenant).filter_by(id=tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="住人が見つかりません。")

    errors = _validate_tenant(full_name, full_name_kana, birth_date, phone, email)
    if errors:
        return templates.TemplateResponse(
            "tenants/form.html",
            {
                "request": request, "current_user": current_user,
                "csrf_token": csrf_token, "mode": "edit",
                "tenant": tenant, "errors": errors,
            },
        )

    # 変更前値（監査ログ用）— パスワード相当フィールドは除外
    old_val = {"full_name": tenant.full_name, "phone": tenant.phone, "email": tenant.email}
    changed_fields = []
    if tenant.full_name != full_name:
        changed_fields.append("full_name")
    if tenant.phone != phone:
        changed_fields.append("phone")
    if tenant.email != email:
        changed_fields.append("email")

    tenant.full_name = full_name
    tenant.full_name_kana = full_name_kana
    tenant.birth_date = birth_date
    tenant.gender = gender
    tenant.nationality = nationality
    tenant.phone = phone
    tenant.email = email
    tenant.emergency_contact_name = emergency_contact_name
    tenant.emergency_contact_relation = emergency_contact_relation
    tenant.emergency_contact_phone = emergency_contact_phone
    tenant.memo = memo

    new_val = {"full_name": full_name, "phone": phone, "email": email}
    _audit(db, "update", tenant_id, ip, old_val=old_val, new_val=new_val, changed=changed_fields)
    db.commit()

    logger.info("住人更新: tenant_id=%d ip=%s", tenant_id, ip)
    response = RedirectResponse(url=f"/tenants/{tenant_id}", status_code=status.HTTP_302_FOUND)
    set_flash(response, "住人情報を更新しました。")
    return response


# ============================================================
#  GET /tenants/{tenant_id}/move-out — 退去処理フォーム
# ============================================================
@router.get("/{tenant_id}/move-out", response_class=HTMLResponse)
def move_out_form(
    tenant_id: int,
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    tenant = db.query(Tenant).filter_by(id=tenant_id, status="active").first()
    if not tenant:
        raise HTTPException(status_code=404, detail="入居中の住人が見つかりません。")

    current_lease = db.query(Lease).filter_by(tenant_id=tenant_id, is_active=True).first()
    if not current_lease:
        raise HTTPException(status_code=404, detail="有効な契約が見つかりません。")

    return templates.TemplateResponse(
        "tenants/move_out.html",
        {
            "request": request,
            "current_user": current_user,
            "csrf_token": request.cookies.get("csrf_token", ""),
            "tenant": tenant,
            "lease": current_lease,
            "room": current_lease.room,
            "errors": {},
            "today": date.today(),
        },
    )


# ============================================================
#  POST /tenants/{tenant_id}/move-out — 退去処理実行
# ============================================================
@router.post("/{tenant_id}/move-out")
async def process_move_out(
    tenant_id: int,
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
    move_out_date: date = Form(...),
    deposit_returned: float = Form(default=0),
    deposit_deduction: float = Form(default=0),
    deposit_deduction_reason: Optional[str] = Form(None),
    csrf_token: str = Form(...),
):
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    tenant = db.query(Tenant).filter_by(id=tenant_id, status="active").first()
    if not tenant:
        raise HTTPException(status_code=404, detail="入居中の住人が見つかりません。")

    lease = db.query(Lease).filter_by(tenant_id=tenant_id, is_active=True).first()
    if not lease:
        raise HTTPException(status_code=404, detail="有効な契約が見つかりません。")

    errors = {}
    if move_out_date <= lease.move_in_date:
        errors["move_out_date"] = "退去日は入居日より後の日付を指定してください。"
    if deposit_deduction > 0 and not deposit_deduction_reason:
        errors["deposit_deduction_reason"] = "敷金差引がある場合は理由を入力してください。"

    if errors:
        return templates.TemplateResponse(
            "tenants/move_out.html",
            {
                "request": request, "current_user": current_user,
                "csrf_token": csrf_token, "tenant": tenant,
                "lease": lease, "room": lease.room, "errors": errors,
                "today": date.today(),
            },
        )

    try:
        # トランザクション: Lease → Room → Tenant → 退去月日割り請求
        lease.move_out_date = move_out_date
        lease.deposit_returned = deposit_returned
        lease.deposit_deduction = deposit_deduction
        lease.deposit_deduction_reason = deposit_deduction_reason
        lease.is_active = False

        room = lease.room
        room.status = "vacant"

        tenant.status = "moved_out"

        # 退去月が月途中の場合: 日割り再計算
        due_day = get_rent_due_day(db)
        _adjust_final_billing(lease, move_out_date, due_day, db)

        _audit(db, "update", tenant_id, ip,
               new_val={"move_out_date": str(move_out_date), "status": "moved_out"})
        db.commit()

    except Exception as e:
        db.rollback()
        logger.error("退去処理エラー: tenant_id=%d %s", tenant_id, e)
        raise HTTPException(status_code=500, detail="退去処理中にエラーが発生しました。")

    logger.info("退去処理完了: tenant_id=%d move_out=%s ip=%s", tenant_id, move_out_date, ip)
    response = RedirectResponse(url=f"/tenants/{tenant_id}", status_code=status.HTTP_302_FOUND)
    set_flash(response, f"住人「{tenant.full_name}」の退去処理を完了しました。", "warning")
    return response


# ============================================================
#  GET /tenants/{tenant_id}/payments — 住人別入金履歴
# ============================================================
@router.get("/{tenant_id}/payments", response_class=HTMLResponse)
def tenant_payment_history(
    tenant_id: int,
    request: Request,
    year: Optional[int] = None,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    ip = request.client.host if request.client else "unknown"

    tenant = db.query(Tenant).filter_by(id=tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="住人が見つかりません。")

    # 全契約の家賃請求取得
    query = (
        db.query(RentBilling)
        .join(Lease, RentBilling.lease_id == Lease.id)
        .filter(Lease.tenant_id == tenant_id)
    )
    if year:
        query = query.filter(RentBilling.billing_year == year)

    billings = query.order_by(RentBilling.billing_year.desc(), RentBilling.billing_month.desc()).all()

    billing_history = []
    total_paid = Decimal("0")
    overdue_count = 0
    for billing in billings:
        active_payments = [p for p in billing.payments if not p.is_cancelled]
        paid_sum = sum(Decimal(str(p.amount)) for p in active_payments)
        total_paid += paid_sum
        if billing.status in ("unpaid", "partial") and billing.due_date < date.today():
            overdue_count += 1
        billing_history.append({
            "year": billing.billing_year,
            "month": billing.billing_month,
            "billing_amount": Decimal(str(billing.billing_amount)),
            "paid_amount": paid_sum,
            "status": billing.status,
            "payments": active_payments,
        })

    _audit(db, "view", tenant_id, ip)
    db.commit()

    return templates.TemplateResponse(
        "tenants/payments.html",
        {
            "request": request,
            "current_user": current_user,
            "tenant": tenant,
            "billing_history": billing_history,
            "total_paid": total_paid,
            "overdue_count": overdue_count,
            "year": year,
            "today": date.today(),
        },
    )


# ============================================================
#  内部ユーティリティ
# ============================================================
def _create_initial_billing(
    lease: Lease, move_in_date: date, due_day: int, db: Session
) -> Optional[RentBilling]:
    """入居月の家賃請求を生成（日割り対応）"""
    year, month = move_in_date.year, move_in_date.month
    days_in_month = calendar.monthrange(year, month)[1]

    # 入居日が月初でない場合は日割り
    if move_in_date.day > 1:
        target_days = days_in_month - move_in_date.day + 1
        amount = calculate_prorated_rent(
            monthly_rent=Decimal(str(lease.monthly_rent)),
            days_in_month=days_in_month,
            target_days=target_days,
        )
        is_prorated = True
        prorate_days = target_days
    else:
        amount = Decimal(str(lease.monthly_rent))
        is_prorated = False
        prorate_days = None

    due_date_day = min(due_day, days_in_month)
    due_date = date(year, month, due_date_day)

    return RentBilling(
        lease_id=lease.id,
        billing_year=year,
        billing_month=month,
        billing_amount=float(amount),
        is_prorated=is_prorated,
        prorate_days=prorate_days,
        due_date=due_date,
        status="unpaid",
        paid_amount=0,
    )


def _adjust_final_billing(lease: Lease, move_out_date: date, due_day: int, db: Session):
    """退去月の家賃請求を日割り再計算"""
    year, month = move_out_date.year, move_out_date.month
    days_in_month = calendar.monthrange(year, month)[1]

    existing = (
        db.query(RentBilling)
        .filter_by(lease_id=lease.id, billing_year=year, billing_month=month)
        .first()
    )

    target_days = move_out_date.day
    new_amount = calculate_prorated_rent(
        monthly_rent=Decimal(str(lease.monthly_rent)),
        days_in_month=days_in_month,
        target_days=target_days,
    )
    due_date_day = min(due_day, days_in_month)
    due_date = date(year, month, due_date_day)

    if existing:
        existing.billing_amount = float(new_amount)
        existing.is_prorated = True
        existing.prorate_days = target_days
        # paid_amount が新しい billing_amount を超える場合は status を paid に
        if existing.paid_amount >= float(new_amount):
            existing.status = "paid"
        elif existing.paid_amount > 0:
            existing.status = "partial"
    else:
        db.add(RentBilling(
            lease_id=lease.id,
            billing_year=year, billing_month=month,
            billing_amount=float(new_amount),
            is_prorated=True, prorate_days=target_days,
            due_date=due_date, status="unpaid", paid_amount=0,
        ))


def _validate_tenant(
    full_name, full_name_kana, birth_date, phone, email, monthly_rent=None, move_in_date=None
) -> dict:
    errors = {}
    if not full_name or len(full_name.strip()) < 1:
        errors["full_name"] = "氏名は必須です。"
    elif len(full_name) > 100:
        errors["full_name"] = "氏名は 100 文字以内で入力してください。"

    if not full_name_kana or len(full_name_kana.strip()) < 1:
        errors["full_name_kana"] = "氏名（フリガナ）は必須です。"
    elif len(full_name_kana) > 100:
        errors["full_name_kana"] = "氏名（フリガナ）は 100 文字以内で入力してください。"

    if phone and not re.match(r"^[\d\-\+\(\)\s]{7,20}$", phone):
        errors["phone"] = "電話番号の形式が不正です。"

    if email and not re.match(r"^[^@]+@[^@]+\.[^@]+$", email):
        errors["email"] = "メールアドレスの形式が不正です。"

    if birth_date and birth_date >= date.today():
        errors["birth_date"] = "生年月日は過去の日付を指定してください。"

    if monthly_rent is not None and monthly_rent <= 0:
        errors["monthly_rent"] = "月額家賃は 0 より大きい値を入力してください。"

    if move_in_date and move_in_date > date.today() + __import__("datetime").timedelta(days=365):
        errors["move_in_date"] = "入居日が遠すぎます。"

    return errors
