"""
routers/dashboard.py — ダッシュボードルーター

エンドポイント:
  GET / — ダッシュボード表示

表示情報:
  - 稼働率サマリー（全部屋数・入居中・空室・稼働率）
  - 当月家賃サマリー（請求件数・入金済み・未入金・金額）
  - 未入金アラート（期限超過）
  - 直近 6 ヶ月収支トレンド
"""

import logging
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import AdminUser, Lease, RentBilling, RentPayment, Room, Tenant, Expense, DepreciationSchedule
from src.backend.routers.deps import get_current_user, get_flash, get_templates, clear_flash

logger = logging.getLogger(__name__)
router = APIRouter(tags=["dashboard"])


@router.get("/", response_class=HTMLResponse)
def dashboard(
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    """ダッシュボード — 稼働率・家賃サマリー・アラート・収支トレンドを表示"""
    today = date.today()
    year, month = today.year, today.month

    # ============================================================
    #  稼働率サマリー
    # ============================================================
    total_rooms = (
        db.query(func.count(Room.id))
        .filter(Room.is_active == True)
        .scalar() or 0
    )
    occupied_rooms = (
        db.query(func.count(Room.id))
        .filter(Room.is_active == True, Room.status == "occupied")
        .scalar() or 0
    )
    vacant_rooms = total_rooms - occupied_rooms
    occupancy_rate = round(occupied_rooms / total_rooms * 100, 1) if total_rooms > 0 else 0.0

    # ============================================================
    #  当月家賃サマリー
    # ============================================================
    billings_this_month = (
        db.query(RentBilling)
        .filter(
            RentBilling.billing_year == year,
            RentBilling.billing_month == month,
        )
        .all()
    )
    total_count = len(billings_this_month)
    paid_count = sum(1 for b in billings_this_month if b.status == "paid")
    unpaid_count = sum(1 for b in billings_this_month if b.status == "unpaid")
    partial_count = sum(1 for b in billings_this_month if b.status == "partial")
    total_billing = sum(Decimal(str(b.billing_amount)) for b in billings_this_month)
    total_paid = sum(Decimal(str(b.paid_amount)) for b in billings_this_month)
    total_unpaid = total_billing - total_paid

    rent_summary = {
        "year": year,
        "month": month,
        "total_count": total_count,
        "paid_count": paid_count,
        "unpaid_count": unpaid_count,
        "partial_count": partial_count,
        "total_billing": total_billing,
        "total_paid": total_paid,
        "total_unpaid": total_unpaid,
    }

    # ============================================================
    #  未入金アラート（期限超過）
    # ============================================================
    overdue_billings_raw = (
        db.query(RentBilling, Lease, Tenant, Room)
        .join(Lease, RentBilling.lease_id == Lease.id)
        .join(Tenant, Lease.tenant_id == Tenant.id)
        .join(Room, Lease.room_id == Room.id)
        .filter(
            RentBilling.status.in_(["unpaid", "partial"]),
            RentBilling.due_date < today,
        )
        .order_by(RentBilling.due_date)
        .limit(20)
        .all()
    )

    overdue_billings = []
    for billing, lease, tenant, room in overdue_billings_raw:
        overdue_days = (today - billing.due_date).days
        overdue_months = overdue_days // 30
        overdue_billings.append({
            "billing_id": billing.id,
            "tenant_name": tenant.full_name,
            "room_number": room.room_number,
            "property_name": room.property.name if room.property else "—",
            "billing_month": f"{billing.billing_year}年{billing.billing_month}月",
            "billing_amount": Decimal(str(billing.billing_amount)),
            "paid_amount": Decimal(str(billing.paid_amount)),
            "overdue_months": overdue_months,
            "due_date": billing.due_date,
        })

    # ============================================================
    #  直近 6 ヶ月収支トレンド
    # ============================================================
    monthly_trends = []
    for i in range(5, -1, -1):
        # i ヶ月前の年月を計算
        target = date(year, month, 1) - timedelta(days=i * 30)
        t_year, t_month = target.year, target.month

        # 家賃収入（入金済み金額の合計）
        rent_income = (
            db.query(func.coalesce(func.sum(RentBilling.paid_amount), 0))
            .filter(
                RentBilling.billing_year == t_year,
                RentBilling.billing_month == t_month,
            )
            .scalar() or 0
        )

        # 経費合計（当月発生分）
        expense_total = (
            db.query(func.coalesce(func.sum(Expense.amount), 0))
            .filter(
                Expense.fiscal_year == t_year,
                func.strftime("%m", Expense.expense_date) == f"{t_month:02d}",
                Expense.is_active == True,
            )
            .scalar() or 0
        )

        profit = Decimal(str(rent_income)) - Decimal(str(expense_total))
        monthly_trends.append({
            "year": t_year,
            "month": t_month,
            "income": Decimal(str(rent_income)),
            "expense": Decimal(str(expense_total)),
            "profit": profit,
        })

    # フラッシュメッセージ取得
    flash = get_flash(request)

    response = templates.TemplateResponse(
        "dashboard/index.html",
        {
            "request": request,
            "current_user": current_user,
            "occupancy": {
                "total_rooms": total_rooms,
                "occupied_rooms": occupied_rooms,
                "vacant_rooms": vacant_rooms,
                "occupancy_rate": occupancy_rate,
            },
            "rent_summary": rent_summary,
            "overdue_billings": overdue_billings,
            "monthly_trends": monthly_trends,
            "flash": flash,
            "today": today,
        },
    )

    if flash:
        clear_flash(response)
    return response
