"""
routers/v1/rent.py — 家賃管理 API

エンドポイント:
  GET  /api/v1/rent/billings              家賃請求一覧（年月・ステータスフィルタ）
  POST /api/v1/rent/billings/generate     月次家賃請求一括生成
  GET  /api/v1/rent/billings/{id}         請求詳細
  POST /api/v1/rent/billings/{id}/payments 入金登録
  GET  /api/v1/rent/billings/{id}/payments 入金履歴取得
  POST /api/v1/rent/payments/{id}/cancel  入金取消（論理削除）
"""

import json
import logging
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import (
    AdminUser,
    AuditLog,
    Lease,
    Property,
    RentBilling,
    RentPayment,
    Room,
    Tenant,
)
from src.backend.routers.v1.deps import get_client_ip, get_current_user, get_rent_due_day
from src.backend.schemas import (
    BillingDetailItem,
    BillingHistoryItem,
    GenerateBillingRequest,
    GenerateBillingResponse,
    MessageResponse,
    RentBillingListResponse,
    RentBillingResponse,
    RentPaymentCreate,
    RentPaymentResponse,
    RentSummary,
    TenantPaymentHistoryResponse,
    TenantResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/rent", tags=["rent"])


# ============================================================
#  ユーティリティ
# ============================================================

def _calc_prorate(monthly_rent: float, days_in_month: int, target_days: int) -> int:
    """日割り計算（円未満切り捨て）"""
    return int(Decimal(str(monthly_rent)) * Decimal(target_days) / Decimal(days_in_month))


def _write_audit(
    db: Session,
    action_type: str,
    entity_type: str,
    entity_id: int | None,
    ip: str,
    old_values: dict | None = None,
    new_values: dict | None = None,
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


def _billing_to_detail_item(
    billing: RentBilling,
    tenant_name: str,
    room_number: str,
    property_name: str,
) -> BillingDetailItem:
    """RentBilling ORM を BillingDetailItem スキーマに変換"""
    today = date.today()
    paid_amount = int(billing.paid_amount)
    billing_amount = int(billing.billing_amount)
    remaining = billing_amount - paid_amount

    is_overdue = billing.status != "paid" and today > billing.due_date
    overdue_days = (today - billing.due_date).days if is_overdue else 0

    active_payments = [p for p in billing.payments if not p.is_cancelled]

    return BillingDetailItem(
        billing_id=billing.id,
        tenant_name=tenant_name,
        room_number=room_number,
        property_name=property_name,
        billing_amount=billing_amount,
        paid_amount=paid_amount,
        remaining=max(0, remaining),
        status=billing.status,
        due_date=billing.due_date,
        is_overdue=is_overdue,
        overdue_days=overdue_days,
        is_prorated=billing.is_prorated,
        payments=[
            RentPaymentResponse(
                id=p.id,
                billing_id=p.billing_id,
                payment_date=p.payment_date,
                amount=int(p.amount),
                payment_method=p.payment_method,
                transfer_name=p.transfer_name,
                memo=p.memo,
                is_cancelled=p.is_cancelled,
                created_at=p.created_at,
            )
            for p in active_payments
        ],
    )


# ============================================================
#  GET /api/v1/rent/billings
# ============================================================
@router.get(
    "/billings",
    response_model=RentBillingListResponse,
    summary="家賃請求一覧取得",
)
def list_billings(
    year: Optional[int] = Query(None, ge=2000, le=2100, description="対象年（未指定=当年）"),
    month: Optional[int] = Query(None, ge=1, le=12, description="対象月（未指定=当月）"),
    property_id: Optional[int] = Query(None, description="物件IDで絞り込み"),
    billing_status: Optional[str] = Query(None, alias="status", description="unpaid / partial / paid"),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> RentBillingListResponse:
    """指定年月の家賃請求一覧を返す（未指定は当年当月）"""
    today = date.today()
    target_year = year or today.year
    target_month = month or today.month

    # RentBilling を Lease → Room → Property → Tenant と JOIN
    query = (
        db.query(RentBilling, Lease, Room, Property, Tenant)
        .join(Lease, RentBilling.lease_id == Lease.id)
        .join(Room, Lease.room_id == Room.id)
        .join(Property, Room.property_id == Property.id)
        .join(Tenant, Lease.tenant_id == Tenant.id)
        .filter(
            RentBilling.billing_year == target_year,
            RentBilling.billing_month == target_month,
        )
    )

    if property_id:
        query = query.filter(Property.id == property_id)
    if billing_status in ("unpaid", "partial", "paid"):
        query = query.filter(RentBilling.status == billing_status)

    rows = query.order_by(Property.name, Room.room_number).all()

    billing_items = []
    total_billing = 0
    total_paid = 0
    paid_count = 0
    unpaid_count = 0
    partial_count = 0

    for billing, lease, room, prop, tenant in rows:
        billing_items.append(
            _billing_to_detail_item(
                billing,
                tenant_name=tenant.full_name,
                room_number=room.room_number,
                property_name=prop.name,
            )
        )
        ba = int(billing.billing_amount)
        pa = int(billing.paid_amount)
        total_billing += ba
        total_paid += pa
        if billing.status == "paid":
            paid_count += 1
        elif billing.status == "partial":
            partial_count += 1
        else:
            unpaid_count += 1

    return RentBillingListResponse(
        year=target_year,
        month=target_month,
        billings=billing_items,
        summary=RentSummary(
            total_billing=total_billing,
            total_paid=total_paid,
            paid_count=paid_count,
            unpaid_count=unpaid_count,
            partial_count=partial_count,
        ),
    )


# ============================================================
#  POST /api/v1/rent/billings/generate
# ============================================================
@router.post(
    "/billings/generate",
    response_model=GenerateBillingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="月次家賃請求一括生成",
)
def generate_billings(
    request: Request,
    body: GenerateBillingRequest,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> GenerateBillingResponse:
    """
    指定年月の全アクティブ賃貸契約に対して家賃請求を生成する。

    - 既存の請求がある場合はスキップ（冪等性保証）
    - 入居月途中の場合は日割り計算
    - 退去月の場合は退去日までの日割り計算
    """
    ip = get_client_ip(request)
    due_day = get_rent_due_day(db)
    target_year = body.year
    target_month = body.month

    # 支払い期限日
    try:
        due_date = date(target_year, target_month, min(due_day, 28))
    except ValueError:
        due_date = date(target_year, target_month, 28)

    days_in_month = monthrange(target_year, target_month)[1]
    month_start = date(target_year, target_month, 1)
    month_end = date(target_year, target_month, days_in_month)

    # 対象期間に有効だったリース（退去済みも含む）を取得
    active_leases = (
        db.query(Lease)
        .filter(
            Lease.move_in_date <= month_end,
            (Lease.move_out_date == None) | (Lease.move_out_date >= month_start),  # noqa: E711
        )
        .all()
    )

    generated_count = 0
    skipped_count = 0

    for lease in active_leases:
        # 既存チェック（冪等性）
        existing = (
            db.query(RentBilling)
            .filter_by(
                lease_id=lease.id,
                billing_year=target_year,
                billing_month=target_month,
            )
            .first()
        )
        if existing:
            skipped_count += 1
            continue

        # 日割り計算が必要かどうか判定
        is_prorated = False
        prorate_days = days_in_month

        # 入居日が月途中
        if lease.move_in_date > month_start:
            is_prorated = True
            prorate_days = (month_end - lease.move_in_date).days + 1

        # 退去日が月途中
        if lease.move_out_date and lease.move_out_date < month_end:
            is_prorated = True
            end_day = lease.move_out_date
            start_day = max(month_start, lease.move_in_date)
            prorate_days = (end_day - start_day).days + 1

        # 両方該当する場合（入居月=退去月）
        if lease.move_in_date > month_start and lease.move_out_date and lease.move_out_date < month_end:
            start_day = lease.move_in_date
            end_day = lease.move_out_date
            prorate_days = (end_day - start_day).days + 1

        if is_prorated:
            billing_amount = _calc_prorate(lease.monthly_rent, days_in_month, prorate_days)
        else:
            billing_amount = int(lease.monthly_rent)

        billing = RentBilling(
            lease_id=lease.id,
            billing_year=target_year,
            billing_month=target_month,
            billing_amount=billing_amount,
            is_prorated=is_prorated,
            prorate_days=prorate_days if is_prorated else None,
            due_date=due_date,
            status="unpaid",
            paid_amount=0,
        )
        db.add(billing)
        generated_count += 1

    db.commit()

    _write_audit(
        db, "create", "RentBilling", None, ip,
        new_values={"year": target_year, "month": target_month, "generated": generated_count},
    )
    logger.info(
        "家賃請求生成: %d年%d月 生成=%d件 スキップ=%d件",
        target_year, target_month, generated_count, skipped_count,
    )

    return GenerateBillingResponse(
        generated_count=generated_count,
        skipped_count=skipped_count,
        message=f"{target_year}年{target_month}月の家賃請求を{generated_count}件生成しました（スキップ: {skipped_count}件）",
    )


# ============================================================
#  GET /api/v1/rent/billings/{billing_id}
# ============================================================
@router.get(
    "/billings/{billing_id}",
    response_model=RentBillingResponse,
    summary="家賃請求詳細取得",
)
def get_billing(
    billing_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> RentBillingResponse:
    """家賃請求の詳細情報を返す"""
    billing = db.query(RentBilling).filter_by(id=billing_id).first()
    if not billing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="請求が見つかりません")

    return RentBillingResponse(
        id=billing.id,
        lease_id=billing.lease_id,
        billing_year=billing.billing_year,
        billing_month=billing.billing_month,
        billing_amount=int(billing.billing_amount),
        is_prorated=billing.is_prorated,
        prorate_days=billing.prorate_days,
        due_date=billing.due_date,
        status=billing.status,
        paid_amount=int(billing.paid_amount),
        remaining_amount=int(billing.billing_amount) - int(billing.paid_amount),
        is_overdue=billing.is_overdue,
        created_at=billing.created_at,
        updated_at=billing.updated_at,
    )


# ============================================================
#  POST /api/v1/rent/billings/{billing_id}/payments
# ============================================================
@router.post(
    "/billings/{billing_id}/payments",
    response_model=RentPaymentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="入金登録",
)
def create_payment(
    billing_id: int,
    request: Request,
    body: RentPaymentCreate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> RentPaymentResponse:
    """
    指定した請求に対して入金を登録する。

    - paid_amount が billing_amount に達した場合は status='paid'
    - 一部入金の場合は status='partial'
    - 分割入金（複数回）に対応
    """
    ip = get_client_ip(request)
    billing = db.query(RentBilling).filter_by(id=billing_id).first()
    if not billing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="請求が見つかりません")

    if billing.status == "paid":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="この請求は既に入金済みです",
        )

    payment = RentPayment(
        billing_id=billing_id,
        payment_date=body.payment_date,
        amount=body.amount,
        payment_method=body.payment_method,
        transfer_name=body.transfer_name,
        memo=body.memo,
        is_cancelled=False,
    )
    db.add(payment)
    db.flush()  # payment.id を確定

    # paid_amount と status を再集計（DBトリガーにも依存するが、アプリ層でも更新）
    total_paid = (
        db.query(func.coalesce(func.sum(RentPayment.amount), 0))
        .filter(
            RentPayment.billing_id == billing_id,
            RentPayment.is_cancelled == False,  # noqa: E712
        )
        .scalar() or 0
    )
    billing.paid_amount = int(total_paid)
    if billing.paid_amount >= int(billing.billing_amount):
        billing.status = "paid"
    elif billing.paid_amount > 0:
        billing.status = "partial"
    else:
        billing.status = "unpaid"

    db.commit()
    db.refresh(payment)

    _write_audit(
        db, "create", "RentPayment", payment.id, ip,
        new_values={
            "billing_id": billing_id,
            "amount": body.amount,
            "method": body.payment_method,
        },
    )
    logger.info("入金登録: billing_id=%d amount=%d", billing_id, body.amount)

    return RentPaymentResponse(
        id=payment.id,
        billing_id=payment.billing_id,
        payment_date=payment.payment_date,
        amount=int(payment.amount),
        payment_method=payment.payment_method,
        transfer_name=payment.transfer_name,
        memo=payment.memo,
        is_cancelled=payment.is_cancelled,
        created_at=payment.created_at,
    )


# ============================================================
#  GET /api/v1/rent/billings/{billing_id}/payments
# ============================================================
@router.get(
    "/billings/{billing_id}/payments",
    response_model=List[RentPaymentResponse],
    summary="入金履歴取得",
)
def list_payments(
    billing_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> List[RentPaymentResponse]:
    """指定した請求の入金履歴（取消済み含む）を返す"""
    billing = db.query(RentBilling).filter_by(id=billing_id).first()
    if not billing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="請求が見つかりません")

    payments = (
        db.query(RentPayment)
        .filter_by(billing_id=billing_id)
        .order_by(RentPayment.payment_date, RentPayment.created_at)
        .all()
    )
    return [
        RentPaymentResponse(
            id=p.id,
            billing_id=p.billing_id,
            payment_date=p.payment_date,
            amount=int(p.amount),
            payment_method=p.payment_method,
            transfer_name=p.transfer_name,
            memo=p.memo,
            is_cancelled=p.is_cancelled,
            created_at=p.created_at,
        )
        for p in payments
    ]


# ============================================================
#  POST /api/v1/rent/payments/{payment_id}/cancel
# ============================================================
@router.post(
    "/payments/{payment_id}/cancel",
    response_model=MessageResponse,
    summary="入金取消",
)
def cancel_payment(
    payment_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> MessageResponse:
    """
    入金を論理削除（is_cancelled=True）し、請求の paid_amount と status を再計算する。

    - 所得税法上の帳簿書類保存義務（7 年）のため物理削除は行わない
    - 監査ログに取消操作を記録する
    """
    ip = get_client_ip(request)
    payment = db.query(RentPayment).filter_by(id=payment_id).first()
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="入金レコードが見つかりません")

    if payment.is_cancelled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="この入金は既に取消済みです",
        )

    old_amount = int(payment.amount)
    payment.is_cancelled = True

    # billing の paid_amount を再集計
    billing = db.query(RentBilling).filter_by(id=payment.billing_id).first()
    if billing:
        total_paid = (
            db.query(func.coalesce(func.sum(RentPayment.amount), 0))
            .filter(
                RentPayment.billing_id == billing.id,
                RentPayment.is_cancelled == False,  # noqa: E712
                RentPayment.id != payment_id,  # 取消対象を除く
            )
            .scalar() or 0
        )
        billing.paid_amount = int(total_paid)
        if billing.paid_amount >= int(billing.billing_amount):
            billing.status = "paid"
        elif billing.paid_amount > 0:
            billing.status = "partial"
        else:
            billing.status = "unpaid"

    db.commit()

    _write_audit(
        db, "delete", "RentPayment", payment_id, ip,
        old_values={"amount": old_amount, "billing_id": payment.billing_id},
        new_values={"is_cancelled": True},
    )
    logger.info("入金取消: payment_id=%d billing_id=%d", payment_id, payment.billing_id)

    return MessageResponse(message=f"入金（{old_amount:,}円）を取消しました")


# ============================================================
#  GET /api/v1/tenants/{tenant_id}/payments  （住人別入金履歴）
#  ※ tenants router に統合しているため、ここではサブ関数として提供
# ============================================================
def get_tenant_payment_history(
    tenant_id: int,
    year: Optional[int],
    db: Session,
    ip: str,
) -> TenantPaymentHistoryResponse:
    """住人別の入金履歴（テナントルーターから呼び出す）"""
    tenant = db.query(Tenant).filter_by(id=tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="住人が見つかりません")

    # Lease → RentBilling を年でフィルタ
    billing_query = (
        db.query(RentBilling)
        .join(Lease, RentBilling.lease_id == Lease.id)
        .filter(Lease.tenant_id == tenant_id)
        .order_by(RentBilling.billing_year.desc(), RentBilling.billing_month.desc())
    )
    if year:
        billing_query = billing_query.filter(RentBilling.billing_year == year)

    billings = billing_query.all()

    history: List[BillingHistoryItem] = []
    total_paid = 0
    overdue_count = 0

    for b in billings:
        active_payments = [p for p in b.payments if not p.is_cancelled]
        paid = int(b.paid_amount)
        total_paid += paid
        if b.status != "paid" and b.is_overdue:
            overdue_count += 1

        history.append(
            BillingHistoryItem(
                year=b.billing_year,
                month=b.billing_month,
                billing_amount=int(b.billing_amount),
                paid_amount=paid,
                status=b.status,
                payments=[
                    RentPaymentResponse(
                        id=p.id,
                        billing_id=p.billing_id,
                        payment_date=p.payment_date,
                        amount=int(p.amount),
                        payment_method=p.payment_method,
                        transfer_name=p.transfer_name,
                        memo=p.memo,
                        is_cancelled=p.is_cancelled,
                        created_at=p.created_at,
                    )
                    for p in active_payments
                ],
            )
        )

    # 監査ログ（PII 閲覧）
    audit = AuditLog(
        action_type="view",
        entity_type="Tenant",
        entity_id=tenant_id,
        ip_address=ip,
    )
    db.add(audit)
    db.commit()

    return TenantPaymentHistoryResponse(
        tenant=TenantResponse.model_validate(tenant),
        billing_history=history,
        total_paid=total_paid,
        overdue_count=overdue_count,
    )
