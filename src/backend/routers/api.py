"""
routers/api.py — JSON API ルーター（非同期通信・ダウンロード専用）

エンドポイント:
  GET /api/rooms/vacant             空室一覧取得（入居登録フォーム用）
  GET /api/finance/monthly-trend    収支トレンド取得（ダッシュボード Chart.js 用）
  GET /api/properties/useful-life   耐用年数デフォルト取得（物件登録フォーム連動用）
"""

import logging
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import AdminUser, Expense, Lease, Property, RentBilling, Room
from src.backend.routers.deps import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["api"])

# 構造種別 → 法定耐用年数（所得税法施行令別表第一）
USEFUL_LIFE_TABLE = {
    "wood":           22,  # 木造
    "light_steel_s":  19,  # 軽量鉄骨（3mm 以下）
    "light_steel_m":  27,  # 軽量鉄骨（3mm 超 4mm 以下）
    "steel":          34,  # 重量鉄骨造
    "rc":             47,  # 鉄筋コンクリート造
    "src":            47,  # 鉄骨鉄筋コンクリート造
}

DEPRECIATION_RATE_TABLE = {k: round(1 / v, 3) for k, v in USEFUL_LIFE_TABLE.items()}


# ============================================================
#  GET /api/rooms/vacant — 空室一覧取得
# ============================================================
@router.get("/rooms/vacant")
def get_vacant_rooms(
    request: Request,
    property_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    """入居登録フォーム用の空室一覧を JSON で返す"""
    query = (
        db.query(Room, Property)
        .join(Property, Room.property_id == Property.id)
        .filter(Room.is_active == True, Room.status == "vacant")
    )
    if property_id:
        query = query.filter(Room.property_id == property_id)

    results = query.order_by(Property.name, Room.room_number).all()

    rooms = [
        {
            "id": room.id,
            "room_number": room.room_number,
            "property_name": prop.name,
            "property_id": prop.id,
            "standard_rent": int(room.standard_rent),
            "status": room.status,
        }
        for room, prop in results
    ]
    return JSONResponse(content=rooms)


# ============================================================
#  GET /api/finance/monthly-trend — 収支トレンド取得
# ============================================================
@router.get("/finance/monthly-trend")
def get_monthly_trend(
    request: Request,
    months: int = 6,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    """直近 N ヶ月の収支データを Chart.js 用 JSON で返す"""
    if not (1 <= months <= 24):
        raise HTTPException(status_code=400, detail="months は 1〜24 の範囲で指定してください。")

    today = date.today()
    labels = []
    income_list = []
    expense_list = []
    profit_list = []

    for i in range(months - 1, -1, -1):
        # i ヶ月前を計算
        total_months = today.year * 12 + today.month - 1 - i
        t_year = total_months // 12
        t_month = total_months % 12 + 1

        labels.append(f"{t_year}年{t_month}月")

        # 家賃収入（入金済み）
        rent_income = (
            db.query(func.coalesce(func.sum(RentBilling.paid_amount), 0))
            .filter(
                RentBilling.billing_year == t_year,
                RentBilling.billing_month == t_month,
            )
            .scalar() or 0
        )

        # 経費合計
        expense_total = (
            db.query(func.coalesce(func.sum(Expense.amount), 0))
            .filter(
                Expense.fiscal_year == t_year,
                func.strftime("%m", Expense.expense_date) == f"{t_month:02d}",
                Expense.is_active == True,
            )
            .scalar() or 0
        )

        income_list.append(int(rent_income))
        expense_list.append(int(expense_total))
        profit_list.append(int(rent_income) - int(expense_total))

    return JSONResponse(content={
        "labels": labels,
        "income": income_list,
        "expense": expense_list,
        "profit": profit_list,
    })


# ============================================================
#  GET /api/properties/useful-life — 耐用年数デフォルト取得
# ============================================================
@router.get("/properties/useful-life")
def get_useful_life(
    structure: str,
    current_user: AdminUser = Depends(get_current_user),
):
    """物件登録フォームの構造種別選択に連動して法定耐用年数を返す"""
    if structure not in USEFUL_LIFE_TABLE:
        raise HTTPException(
            status_code=400,
            detail=f"有効な構造種別: {', '.join(USEFUL_LIFE_TABLE.keys())}",
        )
    useful_life = USEFUL_LIFE_TABLE[structure]
    rate = DEPRECIATION_RATE_TABLE[structure]

    return JSONResponse(content={
        "structure": structure,
        "useful_life_years": useful_life,
        "depreciation_rate": rate,
    })
