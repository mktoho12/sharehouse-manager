"""
routers/finance.py — 財務・税務管理ルーター

エンドポイント:
  GET  /finance/summary               収支サマリー
  GET  /finance/expenses              経費一覧
  GET  /finance/expenses/new          経費登録フォーム
  POST /finance/expenses              経費登録実行
  GET  /finance/expenses/{id}/edit    経費編集フォーム
  POST /finance/expenses/{id}/edit    経費更新実行
  POST /finance/expenses/{id}/delete  経費論理削除
  GET  /finance/depreciation          減価償却スケジュール
  GET  /finance/export/csv            確定申告 CSV 出力
  POST /finance/depreciation/auto-book 減価償却自動計上
"""

import calendar
import csv
import io
import json
import logging
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import (
    AdminUser, AuditLog, DepreciationSchedule, Expense, Lease,
    Property, RentBilling, Room
)
from src.backend.routers.deps import (
    get_current_user, get_flash, get_templates, set_flash, clear_flash, _verify_csrf
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/finance", tags=["finance"])

EXPENSE_CATEGORIES = {
    "depreciation":   "減価償却費",
    "repair":         "修繕費",
    "management_fee": "管理費",
    "insurance":      "損害保険料",
    "property_tax":   "租税公課（固定資産税）",
    "utilities":      "水道光熱費",
    "advertising":    "広告宣伝費",
    "loan_interest":  "借入金利子",
    "lease_cost":     "地代家賃（支払家賃）",
    "misc":           "雑費",
}


def _audit(db, action, entity_id, ip, old_val=None, new_val=None):
    db.add(AuditLog(
        action_type=action, entity_type="Expense", entity_id=entity_id,
        old_values=json.dumps(old_val, ensure_ascii=False, default=str) if old_val else None,
        new_values=json.dumps(new_val, ensure_ascii=False, default=str) if new_val else None,
        ip_address=ip,
    ))


# ============================================================
#  GET /finance/summary — 収支サマリー
# ============================================================
@router.get("/summary", response_class=HTMLResponse)
def finance_summary(
    request: Request,
    year: Optional[int] = None,
    property_id: Optional[int] = None,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    today = date.today()
    year = year or today.year

    # 月別サマリー（1〜12月）
    monthly_summary = []
    annual_rent = Decimal("0")
    annual_expense = Decimal("0")
    annual_depreciation = Decimal("0")

    for m in range(1, 13):
        # 家賃収入（入金済み）
        rent_q = (
            db.query(func.coalesce(func.sum(RentBilling.paid_amount), 0))
            .join(Lease, RentBilling.lease_id == Lease.id)
            .join(Room, Lease.room_id == Room.id)
            .filter(RentBilling.billing_year == year, RentBilling.billing_month == m)
        )
        if property_id:
            rent_q = rent_q.filter(Room.property_id == property_id)
        rent_income = Decimal(str(rent_q.scalar() or 0))

        # 経費合計
        exp_q = (
            db.query(func.coalesce(func.sum(Expense.amount), 0))
            .filter(
                Expense.fiscal_year == year,
                Expense.is_active == True,
                func.strftime("%m", Expense.expense_date) == f"{m:02d}",
            )
        )
        if property_id:
            exp_q = exp_q.filter(Expense.property_id == property_id)
        expense_total = Decimal(str(exp_q.scalar() or 0))

        # 減価償却費（経費に含まれているが別途表示）
        dep_q = (
            db.query(func.coalesce(func.sum(Expense.amount), 0))
            .filter(
                Expense.fiscal_year == year,
                Expense.category == "depreciation",
                Expense.is_active == True,
                func.strftime("%m", Expense.expense_date) == f"{m:02d}",
            )
        )
        if property_id:
            dep_q = dep_q.filter(Expense.property_id == property_id)
        depreciation = Decimal(str(dep_q.scalar() or 0))

        profit = rent_income - expense_total
        annual_rent += rent_income
        annual_expense += expense_total
        annual_depreciation += depreciation

        monthly_summary.append({
            "month": m,
            "rent_income": rent_income,
            "expense_total": expense_total,
            "depreciation": depreciation,
            "profit": profit,
        })

    # カテゴリ別経費内訳
    expense_by_category = {}
    for cat_key in EXPENSE_CATEGORIES:
        cat_q = (
            db.query(func.coalesce(func.sum(Expense.amount), 0))
            .filter(
                Expense.fiscal_year == year,
                Expense.category == cat_key,
                Expense.is_active == True,
            )
        )
        if property_id:
            cat_q = cat_q.filter(Expense.property_id == property_id)
        expense_by_category[cat_key] = Decimal(str(cat_q.scalar() or 0))

    annual_summary = {
        "total_rent_income": annual_rent,
        "total_expense": annual_expense,
        "total_depreciation": annual_depreciation,
        "real_estate_income": annual_rent - annual_expense,
    }

    # 物件別内訳
    properties = db.query(Property).filter_by(is_active=True).order_by(Property.name).all()
    property_breakdown = []
    for prop in properties:
        p_rent = Decimal(str(
            db.query(func.coalesce(func.sum(RentBilling.paid_amount), 0))
            .join(Lease).join(Room, Lease.room_id == Room.id)
            .filter(RentBilling.billing_year == year, Room.property_id == prop.id)
            .scalar() or 0
        ))
        p_exp = Decimal(str(
            db.query(func.coalesce(func.sum(Expense.amount), 0))
            .filter(Expense.fiscal_year == year, Expense.property_id == prop.id, Expense.is_active == True)
            .scalar() or 0
        ))
        property_breakdown.append({
            "property_id": prop.id,
            "property_name": prop.name,
            "rent_income": p_rent,
            "expense": p_exp,
            "profit": p_rent - p_exp,
        })

    flash = get_flash(request)
    response = templates.TemplateResponse(
        "finance/summary.html",
        {
            "request": request,
            "current_user": current_user,
            "year": year,
            "monthly_summary": monthly_summary,
            "annual_summary": annual_summary,
            "expense_by_category": expense_by_category,
            "property_breakdown": property_breakdown,
            "properties": properties,
            "property_id": property_id,
            "expense_categories": EXPENSE_CATEGORIES,
            "csrf_token": request.cookies.get("csrf_token", ""),
            "flash": flash,
        },
    )
    if flash:
        clear_flash(response)
    return response


# ============================================================
#  GET /finance/expenses — 経費一覧
# ============================================================
@router.get("/expenses", response_class=HTMLResponse)
def list_expenses(
    request: Request,
    year: Optional[int] = None,
    property_id: Optional[int] = None,
    category: Optional[str] = None,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    today = date.today()
    year = year or today.year

    query = (
        db.query(Expense)
        .filter(Expense.fiscal_year == year, Expense.is_active == True)
    )
    if property_id:
        query = query.filter(Expense.property_id == property_id)
    if category:
        query = query.filter(Expense.category == category)

    expenses = query.order_by(Expense.expense_date.desc()).all()

    total_amount = sum(Decimal(str(e.amount)) for e in expenses)
    properties = db.query(Property).filter_by(is_active=True).order_by(Property.name).all()

    flash = get_flash(request)
    response = templates.TemplateResponse(
        "finance/expense_list.html",
        {
            "request": request,
            "current_user": current_user,
            "expenses": expenses,
            "total_amount": total_amount,
            "year": year,
            "property_id": property_id,
            "category": category,
            "properties": properties,
            "expense_categories": EXPENSE_CATEGORIES,
            "csrf_token": request.cookies.get("csrf_token", ""),
            "flash": flash,
        },
    )
    if flash:
        clear_flash(response)
    return response


# ============================================================
#  GET /finance/expenses/new — 経費登録フォーム
# ============================================================
@router.get("/expenses/new", response_class=HTMLResponse)
def new_expense_form(
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    properties = db.query(Property).filter_by(is_active=True).order_by(Property.name).all()
    return templates.TemplateResponse(
        "finance/expense_form.html",
        {
            "request": request,
            "current_user": current_user,
            "csrf_token": request.cookies.get("csrf_token", ""),
            "mode": "new",
            "expense": None,
            "properties": properties,
            "expense_categories": EXPENSE_CATEGORIES,
            "errors": {},
            "today": date.today(),
        },
    )


# ============================================================
#  POST /finance/expenses — 経費登録実行
# ============================================================
@router.post("/expenses")
async def create_expense(
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
    property_id: Optional[int] = Form(None),
    expense_date: date = Form(...),
    category: str = Form(...),
    amount: float = Form(...),
    description: Optional[str] = Form(None),
    fiscal_year: Optional[int] = Form(None),
    csrf_token: str = Form(...),
):
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    errors = _validate_expense(category, amount, expense_date)
    if errors:
        properties = db.query(Property).filter_by(is_active=True).order_by(Property.name).all()
        return templates.TemplateResponse(
            "finance/expense_form.html",
            {
                "request": request, "current_user": current_user,
                "csrf_token": csrf_token, "mode": "new",
                "expense": None, "properties": properties,
                "expense_categories": EXPENSE_CATEGORIES, "errors": errors,
                "today": date.today(),
            },
        )

    fy = fiscal_year or expense_date.year
    expense = Expense(
        property_id=property_id or None,
        expense_date=expense_date,
        category=category,
        amount=amount,
        description=description,
        is_depreciation=False,
        fiscal_year=fy,
        is_active=True,
    )
    db.add(expense)
    db.flush()
    _audit(db, "create", expense.id, ip,
           new_val={"category": category, "amount": amount, "fiscal_year": fy})
    db.commit()

    logger.info("経費登録: id=%d category=%s amount=%s ip=%s", expense.id, category, amount, ip)
    response = RedirectResponse(url=f"/finance/expenses?year={fy}", status_code=status.HTTP_302_FOUND)
    set_flash(response, f"経費「{EXPENSE_CATEGORIES.get(category, category)}」¥{int(amount):,} を登録しました。")
    return response


# ============================================================
#  GET /finance/expenses/{id}/edit — 経費編集フォーム
# ============================================================
@router.get("/expenses/{expense_id}/edit", response_class=HTMLResponse)
def edit_expense_form(
    expense_id: int,
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    expense = db.query(Expense).filter_by(id=expense_id, is_active=True).first()
    if not expense:
        raise HTTPException(status_code=404, detail="経費が見つかりません。")
    if expense.is_depreciation:
        raise HTTPException(status_code=400, detail="自動計上の減価償却費は編集できません。")

    properties = db.query(Property).filter_by(is_active=True).order_by(Property.name).all()
    return templates.TemplateResponse(
        "finance/expense_form.html",
        {
            "request": request,
            "current_user": current_user,
            "csrf_token": request.cookies.get("csrf_token", ""),
            "mode": "edit",
            "expense": expense,
            "properties": properties,
            "expense_categories": EXPENSE_CATEGORIES,
            "errors": {},
        },
    )


# ============================================================
#  POST /finance/expenses/{id}/edit — 経費更新実行
# ============================================================
@router.post("/expenses/{expense_id}/edit")
async def update_expense(
    expense_id: int,
    request: Request,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
    property_id: Optional[int] = Form(None),
    expense_date: date = Form(...),
    category: str = Form(...),
    amount: float = Form(...),
    description: Optional[str] = Form(None),
    fiscal_year: Optional[int] = Form(None),
    csrf_token: str = Form(...),
):
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    expense = db.query(Expense).filter_by(id=expense_id, is_active=True).first()
    if not expense:
        raise HTTPException(status_code=404, detail="経費が見つかりません。")
    if expense.is_depreciation:
        raise HTTPException(status_code=400, detail="自動計上の減価償却費は編集できません。")

    errors = _validate_expense(category, amount, expense_date)
    if errors:
        properties = db.query(Property).filter_by(is_active=True).order_by(Property.name).all()
        return templates.TemplateResponse(
            "finance/expense_form.html",
            {
                "request": request, "current_user": current_user,
                "csrf_token": csrf_token, "mode": "edit",
                "expense": expense, "properties": properties,
                "expense_categories": EXPENSE_CATEGORIES, "errors": errors,
            },
        )

    old_val = {"category": expense.category, "amount": float(expense.amount)}
    fy = fiscal_year or expense_date.year
    expense.property_id = property_id or None
    expense.expense_date = expense_date
    expense.category = category
    expense.amount = amount
    expense.description = description
    expense.fiscal_year = fy

    _audit(db, "update", expense_id, ip,
           old_val=old_val, new_val={"category": category, "amount": amount})
    db.commit()

    response = RedirectResponse(url=f"/finance/expenses?year={fy}", status_code=status.HTTP_302_FOUND)
    set_flash(response, "経費を更新しました。")
    return response


# ============================================================
#  POST /finance/expenses/{id}/delete — 経費論理削除
# ============================================================
@router.post("/expenses/{expense_id}/delete")
async def delete_expense(
    expense_id: int,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    expense = db.query(Expense).filter_by(id=expense_id, is_active=True).first()
    if not expense:
        raise HTTPException(status_code=404, detail="経費が見つかりません。")
    if expense.is_depreciation:
        raise HTTPException(status_code=400, detail="自動計上の減価償却費は削除できません。")

    fy = expense.fiscal_year
    expense.is_active = False
    _audit(db, "delete", expense_id, ip)
    db.commit()

    response = RedirectResponse(url=f"/finance/expenses?year={fy}", status_code=status.HTTP_302_FOUND)
    set_flash(response, "経費を削除しました。", "warning")
    return response


# ============================================================
#  GET /finance/depreciation — 減価償却スケジュール
# ============================================================
@router.get("/depreciation", response_class=HTMLResponse)
def depreciation_schedule(
    request: Request,
    property_id: Optional[int] = None,
    db: Session = Depends(get_db),
    templates=Depends(get_templates),
    current_user: AdminUser = Depends(get_current_user),
):
    owned_properties = (
        db.query(Property)
        .filter_by(property_type="owned", is_active=True)
        .order_by(Property.name)
        .all()
    )

    selected_property = None
    schedule = []
    calculation_basis = {}

    if property_id:
        selected_property = db.query(Property).filter_by(id=property_id, property_type="owned").first()
        if selected_property:
            schedule = (
                db.query(DepreciationSchedule)
                .filter_by(property_id=property_id)
                .order_by(DepreciationSchedule.fiscal_year)
                .all()
            )
            if selected_property.purchase_price and selected_property.useful_life_years:
                depreciable = (
                    Decimal(str(selected_property.purchase_price)) -
                    Decimal(str(selected_property.land_price or 0))
                )
                rate = round(1 / selected_property.useful_life_years, 3)
                annual = depreciable * Decimal(str(rate))
                remaining = sum(1 for s in schedule if not s.is_final_year and
                                s.fiscal_year >= date.today().year)
                calculation_basis = {
                    "depreciable_cost": depreciable,
                    "rate": rate,
                    "annual_amount": annual,
                    "remaining_years": remaining,
                }
    elif owned_properties:
        # デフォルトで最初の物件を選択
        return RedirectResponse(
            url=f"/finance/depreciation?property_id={owned_properties[0].id}",
            status_code=status.HTTP_302_FOUND,
        )

    return templates.TemplateResponse(
        "finance/depreciation.html",
        {
            "request": request,
            "current_user": current_user,
            "properties": owned_properties,
            "selected_property": selected_property,
            "schedule": schedule,
            "calculation_basis": calculation_basis,
            "today": date.today(),
        },
    )


# ============================================================
#  GET /finance/export/csv — 確定申告 CSV 出力
# ============================================================
@router.get("/export/csv")
def export_csv(
    request: Request,
    year: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    ip = request.client.host if request.client else "unknown"

    # 収支データ取得
    properties = db.query(Property).filter_by(is_active=True).order_by(Property.name).all()

    output = io.StringIO()
    writer = csv.writer(output)

    # ==================== シート1: 収支内訳書 ====================
    writer.writerow([f"# {year}年 不動産所得 収支内訳（確定申告用）"])
    writer.writerow([])
    writer.writerow([
        "物件名", "所在地", "構造", "取得日", "取得価格（円）", "耐用年数",
        "賃料収入合計", "修繕費", "管理費", "損害保険料", "租税公課",
        "減価償却費", "借入金利子", "地代家賃", "水道光熱費", "広告宣伝費",
        "雑費", "経費合計", "不動産所得"
    ])

    for prop in properties:
        rent_total = db.query(func.coalesce(func.sum(RentBilling.paid_amount), 0)).join(
            Lease).join(Room, Lease.room_id == Room.id).filter(
            RentBilling.billing_year == year, Room.property_id == prop.id).scalar() or 0

        def get_cat(cat):
            return db.query(func.coalesce(func.sum(Expense.amount), 0)).filter(
                Expense.fiscal_year == year, Expense.property_id == prop.id,
                Expense.category == cat, Expense.is_active == True).scalar() or 0

        repair = get_cat("repair")
        management = get_cat("management_fee")
        insurance = get_cat("insurance")
        tax = get_cat("property_tax")
        depreciation = get_cat("depreciation")
        interest = get_cat("loan_interest")
        lease_cost = get_cat("lease_cost")
        utilities = get_cat("utilities")
        advertising = get_cat("advertising")
        misc = get_cat("misc")

        total_expense = repair + management + insurance + tax + depreciation + interest + lease_cost + utilities + advertising + misc
        income = int(rent_total) - int(total_expense)

        writer.writerow([
            prop.name, prop.address,
            prop.structure or "",
            str(prop.purchase_date) if prop.purchase_date else "",
            int(prop.purchase_price or 0),
            prop.useful_life_years or "",
            int(rent_total), int(repair), int(management), int(insurance), int(tax),
            int(depreciation), int(interest), int(lease_cost), int(utilities),
            int(advertising), int(misc), int(total_expense), income
        ])

    writer.writerow([])

    # ==================== シート2: 入金明細 ====================
    writer.writerow(["# 入金明細"])
    writer.writerow(["年月", "住人名", "部屋番号", "物件名", "請求額", "入金額", "入金日", "入金方法"])

    from src.backend.models import RentPayment
    payments_data = (
        db.query(RentPayment, RentBilling, Lease, Tenant, Room, Property)
        .join(RentBilling, RentPayment.billing_id == RentBilling.id)
        .join(Lease, RentBilling.lease_id == Lease.id)
        .join(Tenant, Lease.tenant_id == Tenant.id)
        .join(Room, Lease.room_id == Room.id)
        .join(Property, Room.property_id == Property.id)
        .filter(
            RentBilling.billing_year == year,
            RentPayment.is_cancelled == False,
        )
        .order_by(RentBilling.billing_month, Property.name)
        .all()
    )

    for payment, billing, lease, tenant, room, prop in payments_data:
        writer.writerow([
            f"{billing.billing_year}年{billing.billing_month}月",
            tenant.full_name,
            room.room_number,
            prop.name,
            int(billing.billing_amount),
            int(payment.amount),
            str(payment.payment_date),
            {"transfer": "振込", "cash": "現金", "other": "その他"}.get(payment.payment_method, payment.payment_method),
        ])

    writer.writerow([])

    # ==================== シート3: 経費明細 ====================
    writer.writerow(["# 経費明細"])
    writer.writerow(["年月日", "物件名", "費目", "金額", "摘要"])

    expenses = (
        db.query(Expense)
        .filter(Expense.fiscal_year == year, Expense.is_active == True)
        .order_by(Expense.expense_date, Expense.property_id)
        .all()
    )
    for exp in expenses:
        prop_name = exp.property.name if exp.property else "（共通）"
        writer.writerow([
            str(exp.expense_date),
            prop_name,
            EXPENSE_CATEGORIES.get(exp.category, exp.category),
            int(exp.amount),
            exp.description or "",
        ])

    # 監査ログ記録
    db.add(AuditLog(
        action_type="export", entity_type="Finance",
        entity_id=None,
        new_values=json.dumps({"year": year}, default=str),
        ip_address=ip,
    ))
    db.commit()

    logger.info("確定申告CSV出力: year=%d ip=%s", year, ip)

    # UTF-8 BOM 付き（Excel 対応）
    csv_bytes = ("\ufeff" + output.getvalue()).encode("utf-8")
    filename = f"real_estate_income_{year}.csv"

    return StreamingResponse(
        io.BytesIO(csv_bytes),
        media_type="text/csv; charset=utf-8-sig",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ============================================================
#  POST /finance/depreciation/auto-book — 減価償却自動計上
# ============================================================
@router.post("/depreciation/auto-book")
async def auto_book_depreciation(
    request: Request,
    fiscal_year: int = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
):
    """
    各購入物件の DepreciationSchedule から年間償却費を取得し、
    Expense レコードを is_depreciation=True で自動登録。
    冪等性: 既に計上済みの場合はスキップ。
    """
    _verify_csrf(request, csrf_token)
    ip = request.client.host if request.client else "unknown"

    booked_count = 0
    schedules = (
        db.query(DepreciationSchedule)
        .join(Property, DepreciationSchedule.property_id == Property.id)
        .filter(
            DepreciationSchedule.fiscal_year == fiscal_year,
            Property.property_type == "owned",
            Property.is_active == True,
        )
        .all()
    )

    for sched in schedules:
        # 既計上チェック
        existing = (
            db.query(Expense)
            .filter_by(
                property_id=sched.property_id,
                category="depreciation",
                fiscal_year=fiscal_year,
                is_depreciation=True,
                is_active=True,
            )
            .first()
        )
        if existing:
            continue

        if sched.depreciation_amount <= 0:
            continue

        expense = Expense(
            property_id=sched.property_id,
            expense_date=date(fiscal_year, 12, 31),  # 年末日で計上
            category="depreciation",
            amount=float(sched.depreciation_amount),
            description=f"{fiscal_year}年 減価償却費（自動計上）",
            is_depreciation=True,
            fiscal_year=fiscal_year,
            is_active=True,
        )
        db.add(expense)
        booked_count += 1

    if booked_count > 0:
        db.commit()

    logger.info("減価償却自動計上: fiscal_year=%d 件数=%d ip=%s", fiscal_year, booked_count, ip)
    response = RedirectResponse(
        url=f"/finance/summary?year={fiscal_year}", status_code=status.HTTP_302_FOUND
    )
    set_flash(response, f"{fiscal_year}年の減価償却費を {booked_count} 件自動計上しました。")
    return response


# ============================================================
#  バリデーション
# ============================================================
def _validate_expense(category: str, amount: float, expense_date: date) -> dict:
    errors = {}
    if category not in EXPENSE_CATEGORIES:
        errors["category"] = "有効な費目コードを選択してください。"
    if not amount or amount <= 0:
        errors["amount"] = "金額は 0 より大きい値を入力してください。"
    if not expense_date:
        errors["expense_date"] = "日付は必須です。"
    return errors
