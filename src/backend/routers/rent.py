"""
routers/rent.py — 家賃管理ルーター

エンドポイント:
  GET  /rent                        家賃入金状況（当月）
  GET  /rent/{year}/{month}         家賃入金状況（指定月）
  POST /rent/generate               月次家賃請求生成（バッチ）
  POST /rent/billings/{id}/payments 入金登録
  POST /rent/payments/{id}/cancel   入金取消
"""

import calendar
import json
import logging
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func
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
router = APIRouter(prefix="/rent", tags=["rent"])


def _audit(db, action, entity_id, ip, old_val=None, new_val=None):
    db.add(AuditLog(
        action_type=action, entity_type="RentBilling", entity_id=entity_id,
        old_values=json.dumps(old_val, ensure_ascii=False, default=str) if old_val else None,
        new_values=json.dumps(new_val, ensure_ascii=False, default=str) if new_val else None,
        ip_address=ip,
    ))


def _prev_next_month(year: int, month: int):
    """前月・翌月の年月を返す"""
    if month == 1:
        prev = {"year": year - 1, "month": 12}
    else:
        prev = {"year": year, "month": month - 1}
    if month == 12:
        next_ = {"year": year + 1, "month": 1}
    else:
        next_ = {"year": year, "month": month + 1}
    return prev, next_


# ============================================================
#  GET /rent — 家賃入金状況（当月リダイレクト）
# ============================================================
@router.get("", response_class=HTMLResponse)
def rent_current_month(request: Request):
    today = date.today()
    return RedirectResponse(
        url=f"/rent/{today.year}/{today.month}",
        status_code=status.HTTP_302_FOUND,
    )


# ============================================================
#  GET /rent/{year}/{month} — 家賃入金状況
# ============================================================
@router.get("/{year}/{month}", response_class=HTMLResponse)
def rent_billing_list(
    year: int,
    month: int,
    request: Request,
    property_id: Optional[int] = None,
    status_filter: str = "all",
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    if not (1 <= month <= 12):
        raise HTTPException(status_code=400, detail="月は 1〜12 で指定してください。")

    today = date.today()

    # 請求データ取得（JOIN で住人・部屋・物件情報を一括取得）
    query = (
        db.query(RentBilling, Lease, Tenant, Room, Property)
        .join(Lease, RentBilling.lease_id == Lease.id)
        .join(Tenant, Lease.tenant_id == Tenant.id)
        .join(Room, Lease.room_id == Room.id)
        .join(Property, Room.property_id == Property.id)
        .filter(
            RentBilling.billing_year == year,
            RentBilling.billing_month == month,
        )
    )

    if property_id:
        query = query.filter(Room.property_id == property_id)
    if status_filter != "all":
        query = query.filter(RentBilling.status == status_filter)

    results = query.order_by(Property.name, Room.room_number).all()

    billings = []
    for billing, lease, tenant, room, prop in results:
        active_payments = [p for p in billing.payments if not p.is_cancelled]
        overdue_days = max(0, (today - billing.due_date).days) if billing.status != "paid" else 0
        billings.append({
            "billing_id": billing.id,
            "billing": billing,
            "tenant_name": tenant.full_name,
            "tenant_id": tenant.id,
            "room_number": room.room_number,
            "property_name": prop.name,
            "billing_amount": Decimal(str(billing.billing_amount)),
            "paid_amount": Decimal(str(billing.paid_amount)),
            "remaining": Decimal(str(billing.billing_amount)) - Decimal(str(billing.paid_amount)),
            "status": billing.status,
            "due_date": billing.due_date,
            "is_overdue": billing.due_date < today and billing.status != "paid",
            "overdue_days": overdue_days,
            "is_prorated": billing.is_prorated,
            "payments": active_payments,
        })

    # サマリー集計
    all_billings_this_month = (
        db.query(RentBilling)
        .join(Lease)
        .join(Room, Lease.room_id == Room.id)
        .filter(
            RentBilling.billing_year == year,
            RentBilling.billing_month == month,
        )
    )
    if property_id:
        all_billings_this_month = all_billings_this_month.filter(Room.property_id == property_id)
    all_billings = all_billings_this_month.all()

    summary = {
        "total_billing": sum(Decimal(str(b.billing_amount)) for b in all_billings),
        "total_paid": sum(Decimal(str(b.paid_amount)) for b in all_billings),
        "paid_count": sum(1 for b in all_billings if b.status == "paid"),
        "unpaid_count": sum(1 for b in all_billings if b.status == "unpaid"),
        "partial_count": sum(1 for b in all_billings if b.status == "partial"),
    }

    properties = db.query(Property).filter_by(is_active=True).order_by(Property.name).all()
    prev_month, next_month = _prev_next_month(year, month)

    flash = get_flash(request)
    response = templates.TemplateResponse(
        "rent/billing_list.html",
        {
            "request": request,
            "current_user": current_user,
            "year": year,
            "month": month,
            "billings": billings,
            "summary": summary,
            "properties": properties,
            "property_id": property_id,
            "status_filter": status_filter,
            "prev_month": prev_month,
            "next_month": next_month,
            "csrf_token": request.cookies.get("csrf_token", ""),
            "flash": flash,
            "today": today,
        },
    )
    if flash:
        clear_flash(response)
    return response


# ============================================================
#  POST /rent/generate — 月次家賃請求生成（バッチ）
# ============================================================
@router.post("/generate")
async def generate_billings(
    request: Request,
    year: int = Form(...),
    month: int = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    """
    指定月の全有効契約に対して家賃請求を生成する（冪等性保証）。
    既に同月の RentBilling が存在する Lease はスキップ。
    """
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    if not (1 <= month <= 12):
        raise HTTPException(status_code=400, detail="月は 1〜12 で指定してください。")

    due_day = get_rent_due_day(db)
    days_in_month = calendar.monthrange(year, month)[1]
    due_date = date(year, month, min(due_day, days_in_month))

    # 対象月に is_active=True の全契約を取得
    active_leases = db.query(Lease).filter_by(is_active=True).all()
    generated_count = 0

    for lease in active_leases:
        # 冪等性: 既存の請求があればスキップ
        existing = (
            db.query(RentBilling)
            .filter_by(lease_id=lease.id, billing_year=year, billing_month=month)
            .first()
        )
        if existing:
            continue

        # 入居日が対象月より後の場合はスキップ
        move_in = lease.move_in_date
        if move_in.year > year or (move_in.year == year and move_in.month > month):
            continue

        # 入居月途中の場合は日割り計算
        is_prorated = False
        prorate_days = None
        if move_in.year == year and move_in.month == month and move_in.day > 1:
            target_days = days_in_month - move_in.day + 1
            amount = calculate_prorated_rent(
                Decimal(str(lease.monthly_rent)), days_in_month, target_days
            )
            is_prorated = True
            prorate_days = target_days
        else:
            amount = Decimal(str(lease.monthly_rent))

        billing = RentBilling(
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
        db.add(billing)
        generated_count += 1

    if generated_count > 0:
        db.commit()

    logger.info("家賃請求生成: %d年%d月 %d件 ip=%s", year, month, generated_count, ip)
    response = RedirectResponse(url=f"/rent/{year}/{month}", status_code=status.HTTP_302_FOUND)
    set_flash(response, f"{year}年{month}月の家賃請求を {generated_count} 件生成しました。")
    return response


# ============================================================
#  POST /rent/billings/{billing_id}/payments — 入金登録
# ============================================================
@router.post("/billings/{billing_id}/payments")
async def record_payment(
    billing_id: int,
    request: Request,
    payment_date: date = Form(...),
    amount: float = Form(...),
    payment_method: str = Form(...),
    transfer_name: Optional[str] = Form(None),
    memo: Optional[str] = Form(None),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    billing = db.query(RentBilling).filter_by(id=billing_id).first()
    if not billing:
        raise HTTPException(status_code=404, detail="請求が見つかりません。")

    if billing.status == "paid":
        raise HTTPException(status_code=400, detail="既に入金済みの請求です。")

    # バリデーション
    if amount <= 0:
        raise HTTPException(status_code=400, detail="入金額は 0 より大きい値を入力してください。")

    if payment_method not in ("transfer", "cash", "other"):
        raise HTTPException(status_code=400, detail="入金方法が不正です。")

    # 入金レコード作成
    payment = RentPayment(
        billing_id=billing_id,
        payment_date=payment_date,
        amount=amount,
        payment_method=payment_method,
        transfer_name=transfer_name or None,
        memo=memo,
        is_cancelled=False,
    )
    db.add(payment)
    db.flush()

    # paid_amount を再集計して status を更新
    total_paid = (
        db.query(func.coalesce(func.sum(RentPayment.amount), 0))
        .filter_by(billing_id=billing_id, is_cancelled=False)
        .scalar() or 0
    )
    billing.paid_amount = total_paid
    if total_paid >= billing.billing_amount:
        billing.status = "paid"
    elif total_paid > 0:
        billing.status = "partial"
    else:
        billing.status = "unpaid"

    _audit(db, "create", billing_id, ip,
           new_val={"amount": amount, "payment_method": payment_method, "payment_date": str(payment_date)})
    db.commit()

    logger.info("入金登録: billing_id=%d amount=%s ip=%s", billing_id, amount, ip)

    # 請求の属する年月にリダイレクト
    response = RedirectResponse(
        url=f"/rent/{billing.billing_year}/{billing.billing_month}",
        status_code=status.HTTP_302_FOUND,
    )
    set_flash(response, f"入金 ¥{int(amount):,} を登録しました。")
    return response


# ============================================================
#  POST /rent/payments/{payment_id}/cancel — 入金取消
# ============================================================
@router.post("/payments/{payment_id}/cancel")
async def cancel_payment(
    payment_id: int,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    payment = db.query(RentPayment).filter_by(id=payment_id).first()
    if not payment:
        raise HTTPException(status_code=404, detail="入金記録が見つかりません。")

    if payment.is_cancelled:
        raise HTTPException(status_code=400, detail="既に取消済みの入金です。")

    billing = payment.billing

    # 論理削除（is_cancelled=True）
    payment.is_cancelled = True

    # paid_amount を再集計
    total_paid = (
        db.query(func.coalesce(func.sum(RentPayment.amount), 0))
        .filter_by(billing_id=billing.id, is_cancelled=False)
        .scalar() or 0
    )
    billing.paid_amount = total_paid
    if total_paid >= billing.billing_amount:
        billing.status = "paid"
    elif total_paid > 0:
        billing.status = "partial"
    else:
        billing.status = "unpaid"

    # 取消操作の監査ログ（金融データ変更）
    db.add(AuditLog(
        action_type="delete",
        entity_type="RentPayment",
        entity_id=payment_id,
        old_values=json.dumps({"amount": payment.amount, "is_cancelled": False}, default=str),
        new_values=json.dumps({"is_cancelled": True}, default=str),
        ip_address=ip,
    ))
    db.commit()

    logger.info("入金取消: payment_id=%d ip=%s", payment_id, ip)
    response = RedirectResponse(
        url=f"/rent/{billing.billing_year}/{billing.billing_month}",
        status_code=status.HTTP_302_FOUND,
    )
    set_flash(response, "入金を取消しました。", "warning")
    return response
