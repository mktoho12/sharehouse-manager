"""
routers/v1/finance.py — 財務・税務管理 API

エンドポイント:
  GET  /api/v1/finance/summary                  収支サマリー（確定申告用）
  GET  /api/v1/finance/expenses                 経費一覧
  POST /api/v1/finance/expenses                 経費登録
  GET  /api/v1/finance/expenses/{id}            経費詳細
  PUT  /api/v1/finance/expenses/{id}            経費更新
  DELETE /api/v1/finance/expenses/{id}          経費論理削除
  GET  /api/v1/finance/depreciation             減価償却スケジュール
  POST /api/v1/finance/depreciation/auto-book   減価償却自動計上
  GET  /api/v1/finance/export/csv               確定申告 CSV 出力
"""

import csv
import io
import json
import logging
from datetime import date
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import (
    AdminUser,
    AuditLog,
    DepreciationSchedule,
    Expense,
    Lease,
    Property,
    RentBilling,
    RentPayment,
    Room,
)
from src.backend.routers.v1.deps import get_client_ip, get_current_user
from src.backend.schemas import (
    AnnualSummary,
    AutoBookDepreciationRequest,
    AutoBookDepreciationResponse,
    DepreciationCalculationBasis,
    DepreciationDetailResponse,
    DepreciationScheduleResponse,
    ExpenseByCategory,
    ExpenseCreate,
    ExpenseListResponse,
    ExpenseResponse,
    ExpenseUpdate,
    FinanceSummaryResponse,
    MessageResponse,
    MonthlySummaryItem,
    PropertyBreakdownItem,
    PropertyResponse,
    CATEGORY_LABELS,
    VALID_EXPENSE_CATEGORIES,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/finance", tags=["finance"])


# ============================================================
#  ユーティリティ
# ============================================================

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


def _expense_to_response(exp: Expense) -> ExpenseResponse:
    return ExpenseResponse(
        id=exp.id,
        property_id=exp.property_id,
        expense_date=exp.expense_date,
        category=exp.category,
        category_label=exp.category_label,
        amount=int(exp.amount),
        description=exp.description,
        is_depreciation=exp.is_depreciation,
        fiscal_year=exp.fiscal_year,
        is_active=exp.is_active,
        created_at=exp.created_at,
        updated_at=exp.updated_at,
    )


# ============================================================
#  GET /api/v1/finance/summary
# ============================================================
@router.get(
    "/summary",
    response_model=FinanceSummaryResponse,
    summary="収支サマリー取得（確定申告用）",
)
def get_finance_summary(
    year: Optional[int] = Query(None, ge=2000, le=2100, description="集計年度（未指定=当年）"),
    property_id: Optional[int] = Query(None, description="物件IDで絞り込み（未指定=全物件合計）"),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> FinanceSummaryResponse:
    """
    年度別の収支サマリーを返す。

    - 月次収支（家賃収入・経費・減価償却・利益）
    - 年次サマリー（不動産所得計算）
    - 費目別経費内訳
    - 物件別収支内訳
    """
    today = date.today()
    target_year = year or today.year

    # ============================================================
    #  月次収支
    # ============================================================
    monthly_summary = []
    total_rent_income = 0
    total_expense_sum = 0
    total_depreciation = 0

    for month in range(1, 13):
        # 家賃収入（入金済み）
        rent_query = (
            db.query(func.coalesce(func.sum(RentBilling.paid_amount), 0))
            .filter(
                RentBilling.billing_year == target_year,
                RentBilling.billing_month == month,
            )
        )
        if property_id:
            rent_query = rent_query.join(Lease, RentBilling.lease_id == Lease.id).join(
                Room, Lease.room_id == Room.id
            ).filter(Room.property_id == property_id)
        rent_income = int(rent_query.scalar() or 0)

        # 経費合計
        expense_query = (
            db.query(func.coalesce(func.sum(Expense.amount), 0))
            .filter(
                Expense.fiscal_year == target_year,
                func.strftime("%m", Expense.expense_date) == f"{month:02d}",
                Expense.is_active == True,
            )
        )
        if property_id:
            expense_query = expense_query.filter(Expense.property_id == property_id)
        expense_total = int(expense_query.scalar() or 0)

        # 減価償却費（その月に計上した depreciation カテゴリの経費）
        depr_query = (
            db.query(func.coalesce(func.sum(Expense.amount), 0))
            .filter(
                Expense.fiscal_year == target_year,
                func.strftime("%m", Expense.expense_date) == f"{month:02d}",
                Expense.is_active == True,
                Expense.category == "depreciation",
            )
        )
        if property_id:
            depr_query = depr_query.filter(Expense.property_id == property_id)
        depreciation = int(depr_query.scalar() or 0)

        profit = rent_income - expense_total
        total_rent_income += rent_income
        total_expense_sum += expense_total
        total_depreciation += depreciation

        monthly_summary.append(
            MonthlySummaryItem(
                month=month,
                rent_income=rent_income,
                expense_total=expense_total,
                depreciation=depreciation,
                profit=profit,
            )
        )

    # 不動産所得 = 家賃収入 − 経費合計
    real_estate_income = total_rent_income - total_expense_sum

    annual_summary = AnnualSummary(
        total_rent_income=total_rent_income,
        total_expense=total_expense_sum,
        total_depreciation=total_depreciation,
        real_estate_income=real_estate_income,
    )

    # ============================================================
    #  費目別経費内訳
    # ============================================================
    expense_by_cat_query = (
        db.query(Expense.category, func.sum(Expense.amount))
        .filter(
            Expense.fiscal_year == target_year,
            Expense.is_active == True,
        )
        .group_by(Expense.category)
    )
    if property_id:
        expense_by_cat_query = expense_by_cat_query.filter(Expense.property_id == property_id)

    cat_totals = {row[0]: int(row[1]) for row in expense_by_cat_query.all()}

    expense_by_category = ExpenseByCategory(
        depreciation=cat_totals.get("depreciation", 0),
        repair=cat_totals.get("repair", 0),
        management_fee=cat_totals.get("management_fee", 0),
        insurance=cat_totals.get("insurance", 0),
        property_tax=cat_totals.get("property_tax", 0),
        utilities=cat_totals.get("utilities", 0),
        advertising=cat_totals.get("advertising", 0),
        loan_interest=cat_totals.get("loan_interest", 0),
        lease_cost=cat_totals.get("lease_cost", 0),
        misc=cat_totals.get("misc", 0),
    )

    # ============================================================
    #  物件別収支内訳
    # ============================================================
    props = (
        db.query(Property)
        .filter(Property.is_active == True)
        .order_by(Property.name)
        .all()
    )
    if property_id:
        props = [p for p in props if p.id == property_id]

    property_breakdown = []
    for prop in props:
        prop_rent = int(
            db.query(func.coalesce(func.sum(RentBilling.paid_amount), 0))
            .join(Lease, RentBilling.lease_id == Lease.id)
            .join(Room, Lease.room_id == Room.id)
            .filter(
                Room.property_id == prop.id,
                RentBilling.billing_year == target_year,
            )
            .scalar() or 0
        )
        prop_expense = int(
            db.query(func.coalesce(func.sum(Expense.amount), 0))
            .filter(
                Expense.property_id == prop.id,
                Expense.fiscal_year == target_year,
                Expense.is_active == True,
            )
            .scalar() or 0
        )
        property_breakdown.append(
            PropertyBreakdownItem(
                property_id=prop.id,
                property_name=prop.name,
                rent_income=prop_rent,
                expense=prop_expense,
                profit=prop_rent - prop_expense,
            )
        )

    return FinanceSummaryResponse(
        year=target_year,
        monthly_summary=monthly_summary,
        annual_summary=annual_summary,
        expense_by_category=expense_by_category,
        property_breakdown=property_breakdown,
    )


# ============================================================
#  GET /api/v1/finance/expenses
# ============================================================
@router.get(
    "/expenses",
    response_model=ExpenseListResponse,
    summary="経費一覧取得",
)
def list_expenses(
    year: Optional[int] = Query(None, ge=2000, le=2100, description="会計年度（未指定=当年）"),
    property_id: Optional[int] = Query(None, description="物件IDで絞り込み"),
    category: Optional[str] = Query(None, description="費目コードで絞り込み"),
    include_depreciation: bool = Query(True, description="自動計上の減価償却費を含む"),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ExpenseListResponse:
    """経費一覧を返す"""
    today = date.today()
    target_year = year or today.year

    query = db.query(Expense).filter(
        Expense.fiscal_year == target_year,
        Expense.is_active == True,
    )
    if property_id:
        query = query.filter(Expense.property_id == property_id)
    if category and category in VALID_EXPENSE_CATEGORIES:
        query = query.filter(Expense.category == category)
    if not include_depreciation:
        query = query.filter(Expense.is_depreciation == False)

    expenses = query.order_by(Expense.expense_date.desc()).all()
    total_amount = sum(int(e.amount) for e in expenses)

    return ExpenseListResponse(
        expenses=[_expense_to_response(e) for e in expenses],
        total=len(expenses),
        total_amount=total_amount,
    )


# ============================================================
#  POST /api/v1/finance/expenses
# ============================================================
@router.post(
    "/expenses",
    response_model=ExpenseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="経費登録",
)
def create_expense(
    request: Request,
    body: ExpenseCreate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ExpenseResponse:
    """
    経費を登録する。

    - `category='depreciation'` は自動計上のみ使用推奨（手動登録も可）
    - `property_id=null` は複数物件共通経費として扱う
    - `fiscal_year` 未指定時は `expense_date` の年を使用
    """
    ip = get_client_ip(request)

    # 物件存在チェック
    if body.property_id is not None:
        prop = db.query(Property).filter_by(id=body.property_id, is_active=True).first()
        if not prop:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="物件が見つかりません",
            )

    fiscal_year = body.fiscal_year or body.expense_date.year

    expense = Expense(
        property_id=body.property_id,
        expense_date=body.expense_date,
        category=body.category,
        amount=body.amount,
        description=body.description,
        is_depreciation=(body.category == "depreciation"),
        fiscal_year=fiscal_year,
        is_active=True,
    )
    db.add(expense)
    db.commit()
    db.refresh(expense)

    _write_audit(
        db, "create", "Expense", expense.id, ip,
        new_values={
            "category": body.category,
            "amount": body.amount,
            "fiscal_year": fiscal_year,
        },
    )
    logger.info("経費登録: id=%d category=%s amount=%d", expense.id, expense.category, expense.amount)

    return _expense_to_response(expense)


# ============================================================
#  GET /api/v1/finance/expenses/{expense_id}
# ============================================================
@router.get(
    "/expenses/{expense_id}",
    response_model=ExpenseResponse,
    summary="経費詳細取得",
)
def get_expense(
    expense_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ExpenseResponse:
    """経費の詳細を返す"""
    expense = db.query(Expense).filter_by(id=expense_id, is_active=True).first()
    if not expense:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="経費が見つかりません")
    return _expense_to_response(expense)


# ============================================================
#  PUT /api/v1/finance/expenses/{expense_id}
# ============================================================
@router.put(
    "/expenses/{expense_id}",
    response_model=ExpenseResponse,
    summary="経費更新",
)
def update_expense(
    expense_id: int,
    request: Request,
    body: ExpenseUpdate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ExpenseResponse:
    """
    経費を更新する。

    - `is_depreciation=True`（自動計上の減価償却費）は編集不可
    """
    ip = get_client_ip(request)

    expense = db.query(Expense).filter_by(id=expense_id, is_active=True).first()
    if not expense:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="経費が見つかりません")

    if expense.is_depreciation:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="自動計上の減価償却費は編集できません。減価償却スケジュールから再計上してください。",
        )

    old_values = {
        "category": expense.category,
        "amount": int(expense.amount),
        "expense_date": str(expense.expense_date),
    }

    update_data = body.model_dump(exclude_unset=True, exclude_none=False)
    for field, value in update_data.items():
        if value is not None:
            setattr(expense, field, value)

    db.commit()
    db.refresh(expense)

    _write_audit(db, "update", "Expense", expense.id, ip, old_values=old_values,
                 new_values={"category": expense.category, "amount": int(expense.amount)})
    logger.info("経費更新: id=%d", expense.id)

    return _expense_to_response(expense)


# ============================================================
#  DELETE /api/v1/finance/expenses/{expense_id}
# ============================================================
@router.delete(
    "/expenses/{expense_id}",
    response_model=MessageResponse,
    summary="経費論理削除",
)
def delete_expense(
    expense_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> MessageResponse:
    """
    経費を論理削除（is_active=False）する。

    - `is_depreciation=True`（自動計上の減価償却費）は削除不可
    - 所得税法上の帳簿類保存義務（7年）のため物理削除は行わない
    """
    ip = get_client_ip(request)

    expense = db.query(Expense).filter_by(id=expense_id, is_active=True).first()
    if not expense:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="経費が見つかりません")

    if expense.is_depreciation:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="自動計上の減価償却費は削除できません。",
        )

    expense.is_active = False
    db.commit()

    _write_audit(db, "delete", "Expense", expense.id, ip,
                 old_values={"is_active": True, "amount": int(expense.amount)},
                 new_values={"is_active": False})
    logger.info("経費論理削除: id=%d", expense.id)

    return MessageResponse(message="経費を削除しました")


# ============================================================
#  GET /api/v1/finance/depreciation
# ============================================================
@router.get(
    "/depreciation",
    response_model=DepreciationDetailResponse,
    summary="減価償却スケジュール取得",
)
def get_depreciation(
    property_id: int = Query(..., description="物件 ID（owned のみ）"),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> DepreciationDetailResponse:
    """
    物件の減価償却スケジュールと計算根拠を返す。

    - `property_type='owned'` 物件のみ対応
    - 年度別の帳簿価額・償却額一覧
    """
    prop = db.query(Property).filter_by(id=property_id, is_active=True).first()
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="物件が見つかりません")

    if prop.property_type != "owned":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="減価償却スケジュールは購入物件（owned）のみ参照できます",
        )

    schedules = (
        db.query(DepreciationSchedule)
        .filter_by(property_id=property_id)
        .order_by(DepreciationSchedule.fiscal_year)
        .all()
    )

    # 計算根拠
    depreciable_cost = int(
        Decimal(str(prop.purchase_price or 0)) - Decimal(str(prop.land_price or 0))
    )
    useful_life = prop.useful_life_years or 1
    rate = round(1 / useful_life, 3)
    annual_amount = int(Decimal(str(depreciable_cost)) * Decimal(str(rate)))

    # 残り償却年数（現在年以降の未完了スケジュール）
    today = date.today()
    remaining_years = sum(
        1 for s in schedules
        if s.fiscal_year >= today.year and not s.is_final_year
    )

    return DepreciationDetailResponse(
        property=PropertyResponse.model_validate(prop),
        schedule=[DepreciationScheduleResponse.model_validate(s) for s in schedules],
        calculation_basis=DepreciationCalculationBasis(
            depreciable_cost=depreciable_cost,
            rate=rate,
            annual_amount=annual_amount,
            remaining_years=remaining_years,
        ),
    )


# ============================================================
#  POST /api/v1/finance/depreciation/auto-book
# ============================================================
@router.post(
    "/depreciation/auto-book",
    response_model=AutoBookDepreciationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="減価償却自動計上",
)
def auto_book_depreciation(
    request: Request,
    body: AutoBookDepreciationRequest,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> AutoBookDepreciationResponse:
    """
    指定年度の全 owned 物件の減価償却費を自動計上する。

    - DepreciationSchedule から年間償却額を取得し Expense に登録
    - 既に計上済みの場合はスキップ（冪等性保証）
    - 計上日は指定年度の 12/31（年末計上）
    """
    ip = get_client_ip(request)
    fiscal_year = body.fiscal_year
    booking_date = date(fiscal_year, 12, 31)

    owned_props = db.query(Property).filter(
        Property.property_type == "owned",
        Property.is_active == True,
    ).all()

    booked_count = 0
    skipped_count = 0

    for prop in owned_props:
        schedule = (
            db.query(DepreciationSchedule)
            .filter_by(property_id=prop.id, fiscal_year=fiscal_year)
            .first()
        )
        if not schedule:
            skipped_count += 1
            continue

        # 既存計上チェック（冪等性）
        existing = (
            db.query(Expense)
            .filter(
                Expense.property_id == prop.id,
                Expense.fiscal_year == fiscal_year,
                Expense.category == "depreciation",
                Expense.is_depreciation == True,
                Expense.is_active == True,
            )
            .first()
        )
        if existing:
            skipped_count += 1
            continue

        depr_amount = int(schedule.depreciation_amount)
        if depr_amount <= 0:
            skipped_count += 1
            continue

        expense = Expense(
            property_id=prop.id,
            expense_date=booking_date,
            category="depreciation",
            amount=depr_amount,
            description=f"{fiscal_year}年度 減価償却費（定額法）",
            is_depreciation=True,
            fiscal_year=fiscal_year,
            is_active=True,
        )
        db.add(expense)
        booked_count += 1

    db.commit()

    _write_audit(
        db, "create", "Expense", None, ip,
        new_values={
            "action": "auto_book_depreciation",
            "fiscal_year": fiscal_year,
            "booked": booked_count,
        },
    )
    logger.info("減価償却自動計上: %d年度 計上=%d件 スキップ=%d件", fiscal_year, booked_count, skipped_count)

    return AutoBookDepreciationResponse(
        booked_count=booked_count,
        skipped_count=skipped_count,
        message=f"{fiscal_year}年度の減価償却費を{booked_count}件計上しました（スキップ: {skipped_count}件）",
    )


# ============================================================
#  GET /api/v1/finance/export/csv
# ============================================================
@router.get(
    "/export/csv",
    summary="確定申告 CSV 出力",
    responses={
        200: {
            "content": {"text/csv": {}},
            "description": "確定申告用 CSV ファイル（UTF-8 BOM）",
        }
    },
)
def export_csv(
    request: Request,
    year: int = Query(..., ge=2000, le=2100, description="申告対象年"),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> Response:
    """
    確定申告用のCSVデータを出力する（3シート相当）。

    - シート1: 収支内訳書（物件別）
    - シート2: 入金明細（全物件）
    - シート3: 経費明細（全物件）

    UTF-8 BOM付きで Excel 対応。
    """
    ip = get_client_ip(request)

    # UTF-8 BOM 付き
    output = io.StringIO()
    writer = csv.writer(output)

    # ============================================================
    #  シート1: 収支内訳書
    # ============================================================
    writer.writerow(["## 収支内訳書", f"{year}年度"])
    writer.writerow([
        "物件名", "所在地", "構造", "取得日", "取得価格", "耐用年数",
        "賃料収入合計", "修繕費", "管理費", "損害保険料", "租税公課",
        "減価償却費", "借入金利子", "地代家賃", "水道光熱費", "広告宣伝費",
        "雑費", "経費合計", "不動産所得",
    ])

    owned_props = (
        db.query(Property)
        .filter(Property.property_type == "owned", Property.is_active == True)
        .all()
    )
    leased_props = (
        db.query(Property)
        .filter(Property.property_type == "leased", Property.is_active == True)
        .all()
    )
    all_props = owned_props + leased_props

    for prop in all_props:
        rent_income = int(
            db.query(func.coalesce(func.sum(RentBilling.paid_amount), 0))
            .join(Lease, RentBilling.lease_id == Lease.id)
            .join(Room, Lease.room_id == Room.id)
            .filter(
                Room.property_id == prop.id,
                RentBilling.billing_year == year,
            )
            .scalar() or 0
        )

        cat_amounts = {}
        for cat in VALID_EXPENSE_CATEGORIES:
            cat_amounts[cat] = int(
                db.query(func.coalesce(func.sum(Expense.amount), 0))
                .filter(
                    Expense.property_id == prop.id,
                    Expense.fiscal_year == year,
                    Expense.category == cat,
                    Expense.is_active == True,
                )
                .scalar() or 0
            )

        total_expense = sum(cat_amounts.values())
        net_income = rent_income - total_expense

        writer.writerow([
            prop.name,
            prop.address,
            prop.structure or "",
            str(prop.purchase_date) if prop.purchase_date else "",
            prop.purchase_price or "",
            prop.useful_life_years or "",
            rent_income,
            cat_amounts.get("repair", 0),
            cat_amounts.get("management_fee", 0),
            cat_amounts.get("insurance", 0),
            cat_amounts.get("property_tax", 0),
            cat_amounts.get("depreciation", 0),
            cat_amounts.get("loan_interest", 0),
            cat_amounts.get("lease_cost", 0),
            cat_amounts.get("utilities", 0),
            cat_amounts.get("advertising", 0),
            cat_amounts.get("misc", 0),
            total_expense,
            net_income,
        ])

    writer.writerow([])

    # ============================================================
    #  シート2: 入金明細
    # ============================================================
    writer.writerow(["## 入金明細", f"{year}年度"])
    writer.writerow([
        "年月", "住人名", "部屋番号", "物件名",
        "請求額", "入金額", "入金日", "入金方法",
    ])

    payment_rows = (
        db.query(RentPayment, RentBilling, Lease, Room, Property)
        .join(RentBilling, RentPayment.billing_id == RentBilling.id)
        .join(Lease, RentBilling.lease_id == Lease.id)
        .join(Room, Lease.room_id == Room.id)
        .join(Property, Room.property_id == Property.id)
        .filter(
            RentBilling.billing_year == year,
            RentPayment.is_cancelled == False,
        )
        .order_by(
            RentBilling.billing_year,
            RentBilling.billing_month,
            Property.name,
            Room.room_number,
        )
        .all()
    )

    for payment, billing, lease, room, prop in payment_rows:
        tenant = lease.tenant
        writer.writerow([
            f"{billing.billing_year}年{billing.billing_month}月",
            tenant.full_name if tenant else "",
            room.room_number,
            prop.name,
            int(billing.billing_amount),
            int(payment.amount),
            str(payment.payment_date),
            payment.payment_method,
        ])

    writer.writerow([])

    # ============================================================
    #  シート3: 経費明細
    # ============================================================
    writer.writerow(["## 経費明細", f"{year}年度"])
    writer.writerow([
        "年月日", "物件名", "費目", "金額", "摘要",
    ])

    expense_rows = (
        db.query(Expense)
        .filter(
            Expense.fiscal_year == year,
            Expense.is_active == True,
        )
        .order_by(Expense.expense_date)
        .all()
    )

    for exp in expense_rows:
        prop_name = ""
        if exp.property_id:
            p = db.query(Property).filter_by(id=exp.property_id).first()
            prop_name = p.name if p else ""

        writer.writerow([
            str(exp.expense_date),
            prop_name,
            exp.category_label,
            int(exp.amount),
            exp.description or "",
        ])

    # 監査ログ（CSV ダウンロード操作を記録）
    audit = AuditLog(
        action_type="export",
        entity_type="FinanceSummary",
        entity_id=None,
        new_values=json.dumps({"year": year, "format": "csv"}, ensure_ascii=False),
        ip_address=ip,
    )
    db.add(audit)
    db.commit()
    logger.info("CSV出力: %d年度 ip=%s", year, ip)

    csv_content = "\ufeff" + output.getvalue()  # BOM 付き
    filename = f"real_estate_income_{year}.csv"

    return Response(
        content=csv_content.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
