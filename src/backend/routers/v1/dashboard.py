"""
routers/v1/dashboard.py — ダッシュボード API

エンドポイント:
  GET /api/v1/dashboard    稼働率・当月家賃・滞納・収支トレンド
"""

import logging
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import AdminUser, Expense, Lease, Property, RentBilling, Room, Tenant
from src.backend.routers.v1.deps import get_current_user
from src.backend.schemas import (
    DashboardResponse,
    MonthlyTrendItem,
    MonthlyTrendResponse,
    OccupancySummary,
    OverdueBillingItem,
    RentMonthlySummary,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _calc_month_offset(today: date, offset: int) -> tuple[int, int]:
    """offset ヶ月前の (year, month) を返す"""
    total = today.year * 12 + today.month - 1 - offset
    return total // 12, total % 12 + 1


# ============================================================
#  GET /api/v1/dashboard
# ============================================================
@router.get(
    "",
    response_model=DashboardResponse,
    summary="ダッシュボード情報取得",
)
def get_dashboard(
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> DashboardResponse:
    """
    ダッシュボードに表示する全集計データを返す。

    - 稼働率サマリー（全物件合計）
    - 当月家賃請求サマリー
    - 期限超過請求一覧
    - 直近 6 ヶ月の収支トレンド
    """
    today = date.today()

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
    occupancy_rate = (occupied_rooms / total_rooms * 100) if total_rooms > 0 else 0.0

    occupancy = OccupancySummary(
        total_rooms=total_rooms,
        occupied_rooms=occupied_rooms,
        vacant_rooms=vacant_rooms,
        occupancy_rate=round(occupancy_rate, 1),
    )

    # ============================================================
    #  当月家賃サマリー
    # ============================================================
    curr_year, curr_month = today.year, today.month

    billings_this_month = (
        db.query(RentBilling)
        .filter(
            RentBilling.billing_year == curr_year,
            RentBilling.billing_month == curr_month,
        )
        .all()
    )

    paid_count = sum(1 for b in billings_this_month if b.status == "paid")
    unpaid_count = sum(1 for b in billings_this_month if b.status == "unpaid")
    partial_count = sum(1 for b in billings_this_month if b.status == "partial")
    total_billing = sum(int(b.billing_amount) for b in billings_this_month)
    total_paid = sum(int(b.paid_amount) for b in billings_this_month)
    total_unpaid = total_billing - total_paid

    rent_summary = RentMonthlySummary(
        year=curr_year,
        month=curr_month,
        total_count=len(billings_this_month),
        paid_count=paid_count,
        unpaid_count=unpaid_count,
        partial_count=partial_count,
        total_billing=total_billing,
        total_paid=total_paid,
        total_unpaid=total_unpaid,
    )

    # ============================================================
    #  期限超過請求一覧（未入金 or 一部入金 で due_date 超過）
    # ============================================================
    overdue_rows = (
        db.query(RentBilling, Lease, Room, Property, Tenant)
        .join(Lease, RentBilling.lease_id == Lease.id)
        .join(Room, Lease.room_id == Room.id)
        .join(Property, Room.property_id == Property.id)
        .join(Tenant, Lease.tenant_id == Tenant.id)
        .filter(
            RentBilling.status.in_(["unpaid", "partial"]),
            RentBilling.due_date < today,
        )
        .order_by(RentBilling.due_date)
        .limit(20)
        .all()
    )

    overdue_billings = []
    for billing, lease, room, prop, tenant in overdue_rows:
        overdue_months = (
            (today.year * 12 + today.month)
            - (billing.billing_year * 12 + billing.billing_month)
        )
        overdue_billings.append(
            OverdueBillingItem(
                billing_id=billing.id,
                tenant_name=tenant.full_name,
                room_number=room.room_number,
                property_name=prop.name,
                billing_month=f"{billing.billing_year}年{billing.billing_month}月",
                billing_amount=int(billing.billing_amount),
                paid_amount=int(billing.paid_amount),
                overdue_months=max(0, overdue_months),
                due_date=billing.due_date,
            )
        )

    # ============================================================
    #  直近 6 ヶ月の収支トレンド
    # ============================================================
    monthly_trends = []
    for i in range(5, -1, -1):
        t_year, t_month = _calc_month_offset(today, i)

        rent_income = int(
            db.query(func.coalesce(func.sum(RentBilling.paid_amount), 0))
            .filter(
                RentBilling.billing_year == t_year,
                RentBilling.billing_month == t_month,
            )
            .scalar() or 0
        )

        expense_total = int(
            db.query(func.coalesce(func.sum(Expense.amount), 0))
            .filter(
                Expense.fiscal_year == t_year,
                func.strftime("%m", Expense.expense_date) == f"{t_month:02d}",
                Expense.is_active == True,
            )
            .scalar() or 0
        )

        monthly_trends.append(
            MonthlyTrendItem(
                year=t_year,
                month=t_month,
                income=rent_income,
                expense=expense_total,
                profit=rent_income - expense_total,
            )
        )

    return DashboardResponse(
        occupancy=occupancy,
        rent_summary=rent_summary,
        overdue_billings=overdue_billings,
        monthly_trends=monthly_trends,
    )


# ============================================================
#  GET /api/v1/dashboard/monthly-trend
# ============================================================
@router.get(
    "/monthly-trend",
    response_model=MonthlyTrendResponse,
    summary="月次収支トレンド取得（Chart.js 用）",
)
def get_monthly_trend(
    months: int = Query(default=6, ge=1, le=24, description="直近 N ヶ月（最大 24）"),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> MonthlyTrendResponse:
    """直近 N ヶ月の収支データを Chart.js 用フォーマットで返す"""
    today = date.today()
    labels, income_list, expense_list, profit_list = [], [], [], []

    for i in range(months - 1, -1, -1):
        t_year, t_month = _calc_month_offset(today, i)
        labels.append(f"{t_year}年{t_month}月")

        rent_income = int(
            db.query(func.coalesce(func.sum(RentBilling.paid_amount), 0))
            .filter(
                RentBilling.billing_year == t_year,
                RentBilling.billing_month == t_month,
            )
            .scalar() or 0
        )
        expense_total = int(
            db.query(func.coalesce(func.sum(Expense.amount), 0))
            .filter(
                Expense.fiscal_year == t_year,
                func.strftime("%m", Expense.expense_date) == f"{t_month:02d}",
                Expense.is_active == True,
            )
            .scalar() or 0
        )

        income_list.append(rent_income)
        expense_list.append(expense_total)
        profit_list.append(rent_income - expense_total)

    return MonthlyTrendResponse(
        labels=labels,
        income=income_list,
        expense=expense_list,
        profit=profit_list,
    )
