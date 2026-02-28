"""
routers/v1/consumables.py — 消耗品管理 API

エンドポイント（管理者向け）:
  GET    /api/v1/consumables                  消耗品マスタ一覧
  POST   /api/v1/consumables                  消耗品マスタ登録
  GET    /api/v1/consumables/{id}             消耗品詳細
  PUT    /api/v1/consumables/{id}             消耗品更新
  DELETE /api/v1/consumables/{id}             消耗品論理削除
  GET    /api/v1/consumables/{id}/analytics   消耗品消費ペース分析

エンドポイント（住人向け購入報告）:
  GET    /api/v1/consumables/reports           購入報告一覧
  POST   /api/v1/consumables/reports           購入報告登録（住人が記録）
  PUT    /api/v1/consumables/reports/{id}      報告承認/却下（管理者）

エンドポイント（住人向け補充リクエスト）:
  GET    /api/v1/consumables/requests          補充リクエスト一覧
  POST   /api/v1/consumables/requests          補充リクエスト作成（住人）
  PUT    /api/v1/consumables/requests/{id}     リクエスト状態更新（管理者）

エンドポイント（電気代）:
  GET    /api/v1/consumables/electricity       電気代一覧
  POST   /api/v1/consumables/electricity       電気代記録
  PUT    /api/v1/consumables/electricity/{id}  電気代更新
  DELETE /api/v1/consumables/electricity/{id}  電気代削除
  GET    /api/v1/consumables/electricity/analytics  電気代分析
"""

import json
import logging
from calendar import monthrange
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import (
    AdminUser,
    AuditLog,
    ConsumableItem,
    ConsumableReport,
    ConsumableRequest,
    ElectricityBill,
    Property,
    Tenant,
)
from src.backend.routers.v1.deps import get_client_ip, get_current_user
from src.backend.schemas import (
    ConsumableAnalyticsResponse,
    ConsumableItemCreate,
    ConsumableItemResponse,
    ConsumableItemUpdate,
    ConsumableListResponse,
    ConsumableReportCreate,
    ConsumableReportResponse,
    ConsumableReportUpdate,
    ConsumableRequestCreate,
    ConsumableRequestResponse,
    ConsumableRequestUpdate,
    ConsumableTrendItem,
    ElectricityAnalyticsResponse,
    ElectricityBillCreate,
    ElectricityBillResponse,
    ElectricityBillUpdate,
    ElectricityMonthlyItem,
    MessageResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/consumables", tags=["consumables"])


# ============================================================
#  ユーティリティ
# ============================================================

def _write_audit(db, action, entity_type, entity_id, ip, old=None, new=None):
    log = AuditLog(
        action_type=action,
        entity_type=entity_type,
        entity_id=entity_id,
        old_values=json.dumps(old, ensure_ascii=False, default=str) if old else None,
        new_values=json.dumps(new, ensure_ascii=False, default=str) if new else None,
        ip_address=ip,
    )
    db.add(log)
    db.commit()


def _item_to_response(item: ConsumableItem) -> ConsumableItemResponse:
    needs_reorder = False
    if item.reorder_point is not None:
        needs_reorder = item.current_stock <= item.reorder_point
    return ConsumableItemResponse(
        id=item.id,
        property_id=item.property_id,
        name=item.name,
        category=item.category,
        unit=item.unit,
        reorder_point=item.reorder_point,
        current_stock=item.current_stock,
        memo=item.memo,
        is_active=item.is_active,
        needs_reorder=needs_reorder,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _report_to_response(report: ConsumableReport) -> ConsumableReportResponse:
    return ConsumableReportResponse(
        id=report.id,
        item_id=report.item_id,
        item_name=report.item.name if report.item else "",
        tenant_id=report.tenant_id,
        tenant_name=report.tenant.full_name if report.tenant else "",
        quantity=report.quantity,
        unit_price=int(report.unit_price),
        total_price=int(report.total_price),
        purchase_date=report.purchase_date,
        status=report.status,
        memo=report.memo,
        receipt_note=report.receipt_note,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


def _request_to_response(req: ConsumableRequest) -> ConsumableRequestResponse:
    return ConsumableRequestResponse(
        id=req.id,
        item_id=req.item_id,
        item_name=req.item.name if req.item else "",
        tenant_id=req.tenant_id,
        tenant_name=req.tenant.full_name if req.tenant else "",
        urgency=req.urgency,
        status=req.status,
        memo=req.memo,
        created_at=req.created_at,
        updated_at=req.updated_at,
    )


def _calc_month_offset(today: date, offset: int):
    total = today.year * 12 + today.month - 1 - offset
    return total // 12, total % 12 + 1


# ============================================================
#  GET /api/v1/consumables
# ============================================================
@router.get(
    "",
    response_model=ConsumableListResponse,
    summary="消耗品マスタ一覧取得",
)
def list_consumables(
    property_id: Optional[int] = Query(None, description="物件 ID でフィルタ"),
    category: Optional[str] = Query(None, description="カテゴリでフィルタ"),
    needs_reorder: Optional[bool] = Query(None, description="補充が必要なもののみ"),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ConsumableListResponse:
    """消耗品マスタ一覧を返す"""
    query = db.query(ConsumableItem).filter(ConsumableItem.is_active == True)

    if property_id:
        query = query.filter(ConsumableItem.property_id == property_id)
    if category:
        query = query.filter(ConsumableItem.category == category)

    items = query.order_by(ConsumableItem.property_id, ConsumableItem.name).all()

    if needs_reorder is True:
        items = [i for i in items if i.reorder_point is not None and i.current_stock <= i.reorder_point]

    needs_reorder_count = sum(
        1 for i in items
        if i.reorder_point is not None and i.current_stock <= i.reorder_point
    )

    return ConsumableListResponse(
        items=[_item_to_response(i) for i in items],
        total=len(items),
        needs_reorder_count=needs_reorder_count,
    )


# ============================================================
#  POST /api/v1/consumables
# ============================================================
@router.post(
    "",
    response_model=ConsumableItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="消耗品マスタ登録",
)
def create_consumable(
    request: Request,
    body: ConsumableItemCreate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ConsumableItemResponse:
    """消耗品マスタに新しいアイテムを登録する"""
    ip = get_client_ip(request)

    prop = db.query(Property).filter_by(id=body.property_id, is_active=True).first()
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="物件が見つかりません")

    item = ConsumableItem(
        property_id=body.property_id,
        name=body.name,
        category=body.category,
        unit=body.unit,
        reorder_point=body.reorder_point,
        current_stock=body.current_stock,
        memo=body.memo,
        is_active=True,
    )
    db.add(item)
    db.commit()
    db.refresh(item)

    _write_audit(db, "create", "ConsumableItem", item.id, ip,
                 new_values={"name": item.name, "property_id": item.property_id})
    logger.info("消耗品登録: id=%d name=%r", item.id, item.name)
    return _item_to_response(item)


# ============================================================
#  GET /api/v1/consumables/{item_id}
# ============================================================
@router.get(
    "/{item_id}",
    response_model=ConsumableItemResponse,
    summary="消耗品詳細取得",
)
def get_consumable(
    item_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ConsumableItemResponse:
    item = db.query(ConsumableItem).filter_by(id=item_id, is_active=True).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="消耗品が見つかりません")
    return _item_to_response(item)


# ============================================================
#  PUT /api/v1/consumables/{item_id}
# ============================================================
@router.put(
    "/{item_id}",
    response_model=ConsumableItemResponse,
    summary="消耗品更新",
)
def update_consumable(
    item_id: int,
    request: Request,
    body: ConsumableItemUpdate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ConsumableItemResponse:
    """消耗品マスタを更新する（在庫数の手動補正も可能）"""
    ip = get_client_ip(request)
    item = db.query(ConsumableItem).filter_by(id=item_id, is_active=True).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="消耗品が見つかりません")

    old_stock = item.current_stock
    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if value is not None:
            setattr(item, field, value)

    db.commit()
    db.refresh(item)

    _write_audit(db, "update", "ConsumableItem", item.id, ip,
                 old_values={"current_stock": old_stock},
                 new_values={"current_stock": item.current_stock})
    return _item_to_response(item)


# ============================================================
#  DELETE /api/v1/consumables/{item_id}
# ============================================================
@router.delete(
    "/{item_id}",
    response_model=MessageResponse,
    summary="消耗品論理削除",
)
def delete_consumable(
    item_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> MessageResponse:
    ip = get_client_ip(request)
    item = db.query(ConsumableItem).filter_by(id=item_id, is_active=True).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="消耗品が見つかりません")

    item.is_active = False
    db.commit()

    _write_audit(db, "delete", "ConsumableItem", item.id, ip,
                 new_values={"is_active": False})
    return MessageResponse(message=f"消耗品「{item.name}」を削除しました")


# ============================================================
#  GET /api/v1/consumables/{item_id}/analytics
# ============================================================
@router.get(
    "/{item_id}/analytics",
    response_model=ConsumableAnalyticsResponse,
    summary="消耗品消費ペース分析",
)
def get_consumable_analytics(
    item_id: int,
    months: int = Query(default=12, ge=1, le=24, description="分析期間（月数）"),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ConsumableAnalyticsResponse:
    """
    消耗品の消費ペース分析レポートを返す。

    - 月次購入量・コスト推移
    - 月平均消費量・月平均コスト
    - 補充予測日（現在の在庫 / 月平均消費量）
    - 直近 N ヶ月の合計コスト
    """
    item = db.query(ConsumableItem).filter_by(id=item_id, is_active=True).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="消耗品が見つかりません")

    today = date.today()
    monthly_trend = []
    total_qty = 0
    total_cost = 0

    for i in range(months - 1, -1, -1):
        t_year, t_month = _calc_month_offset(today, i)
        _, days_in_month = monthrange(t_year, t_month)
        month_start = date(t_year, t_month, 1)
        month_end = date(t_year, t_month, days_in_month)

        result = db.query(
            func.coalesce(func.sum(ConsumableReport.quantity), 0),
            func.coalesce(func.sum(ConsumableReport.total_price), 0),
        ).filter(
            ConsumableReport.item_id == item_id,
            ConsumableReport.status == "approved",
            ConsumableReport.purchase_date >= month_start,
            ConsumableReport.purchase_date <= month_end,
        ).first()

        qty = int(result[0]) if result else 0
        cost = int(result[1]) if result else 0
        total_qty += qty
        total_cost += cost

        monthly_trend.append(
            ConsumableTrendItem(
                year=t_year,
                month=t_month,
                quantity_purchased=qty,
                total_cost=cost,
            )
        )

    avg_monthly_consumption = total_qty / months if months > 0 else 0.0
    avg_monthly_cost = total_cost / months if months > 0 else 0.0

    # 補充予測日
    estimated_restock_date = None
    if avg_monthly_consumption > 0 and item.current_stock >= 0:
        days_until_empty = int(item.current_stock / avg_monthly_consumption * 30)
        from datetime import timedelta
        estimated_restock_date = today + timedelta(days=days_until_empty)

    return ConsumableAnalyticsResponse(
        item=_item_to_response(item),
        monthly_trend=monthly_trend,
        avg_monthly_consumption=round(avg_monthly_consumption, 2),
        avg_monthly_cost=round(avg_monthly_cost, 2),
        estimated_restock_date=estimated_restock_date,
        total_12months_cost=total_cost,
    )


# ============================================================
#  GET /api/v1/consumables/reports
# ============================================================
@router.get(
    "/reports",
    response_model=List[ConsumableReportResponse],
    summary="購入報告一覧取得",
)
def list_reports(
    property_id: Optional[int] = Query(None, description="物件 ID でフィルタ"),
    report_status: Optional[str] = Query(None, alias="status", description="pending/approved/rejected"),
    tenant_id: Optional[int] = Query(None, description="住人 ID でフィルタ"),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> List[ConsumableReportResponse]:
    """消耗品購入報告一覧を返す"""
    query = db.query(ConsumableReport)

    if property_id:
        query = query.join(ConsumableItem, ConsumableReport.item_id == ConsumableItem.id).filter(
            ConsumableItem.property_id == property_id
        )
    if report_status in ("pending", "approved", "rejected"):
        query = query.filter(ConsumableReport.status == report_status)
    if tenant_id:
        query = query.filter(ConsumableReport.tenant_id == tenant_id)

    reports = query.order_by(ConsumableReport.created_at.desc()).all()
    return [_report_to_response(r) for r in reports]


# ============================================================
#  POST /api/v1/consumables/reports
# ============================================================
@router.post(
    "/reports",
    response_model=ConsumableReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="購入報告登録（住人が記録）",
)
def create_report(
    request: Request,
    body: ConsumableReportCreate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ConsumableReportResponse:
    """
    住人が消耗品を購入した際に報告する。

    - 管理者が承認（approved）すると在庫数が加算される
    - 合計金額は quantity × unit_price で自動計算
    """
    ip = get_client_ip(request)

    item = db.query(ConsumableItem).filter_by(id=body.item_id, is_active=True).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="消耗品が見つかりません")

    tenant = db.query(Tenant).filter_by(id=body.tenant_id, is_active=True).first()
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="住人が見つかりません")

    total_price = body.quantity * body.unit_price

    report = ConsumableReport(
        item_id=body.item_id,
        tenant_id=body.tenant_id,
        quantity=body.quantity,
        unit_price=body.unit_price,
        total_price=total_price,
        purchase_date=body.purchase_date,
        status="pending",
        memo=body.memo,
        receipt_note=body.receipt_note,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    _write_audit(db, "create", "ConsumableReport", report.id, ip,
                 new_values={"item_id": body.item_id, "quantity": body.quantity, "total_price": total_price})
    logger.info("消耗品購入報告: id=%d item=%r tenant=%r qty=%d", report.id, item.name, tenant.full_name, body.quantity)
    return _report_to_response(report)


# ============================================================
#  PUT /api/v1/consumables/reports/{report_id}
# ============================================================
@router.put(
    "/reports/{report_id}",
    response_model=ConsumableReportResponse,
    summary="購入報告承認/却下（管理者）",
)
def update_report(
    report_id: int,
    request: Request,
    body: ConsumableReportUpdate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ConsumableReportResponse:
    """
    購入報告を承認または却下する。

    - 承認（approved）: 消耗品の current_stock を quantity 分加算
    - 却下（rejected）: 在庫変更なし
    """
    ip = get_client_ip(request)
    report = db.query(ConsumableReport).filter_by(id=report_id).first()
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="報告が見つかりません")

    if report.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"この報告は既に {report.status} 状態です",
        )

    old_status = report.status
    report.status = body.status
    if body.memo:
        report.memo = body.memo

    # 承認時は在庫加算
    if body.status == "approved":
        item = report.item
        if item:
            item.current_stock += report.quantity
            logger.info("在庫加算: item=%r +%d -> %d", item.name, report.quantity, item.current_stock)

    db.commit()
    db.refresh(report)

    _write_audit(db, "update", "ConsumableReport", report.id, ip,
                 old_values={"status": old_status}, new_values={"status": body.status})
    return _report_to_response(report)


# ============================================================
#  GET /api/v1/consumables/requests
# ============================================================
@router.get(
    "/requests",
    response_model=List[ConsumableRequestResponse],
    summary="補充リクエスト一覧取得",
)
def list_requests(
    property_id: Optional[int] = Query(None, description="物件 ID でフィルタ"),
    request_status: Optional[str] = Query(None, alias="status", description="open/acknowledged/resolved"),
    urgency: Optional[str] = Query(None, description="urgent/normal"),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> List[ConsumableRequestResponse]:
    """補充リクエスト一覧（緊急度順）を返す"""
    query = db.query(ConsumableRequest)

    if property_id:
        query = query.join(ConsumableItem, ConsumableRequest.item_id == ConsumableItem.id).filter(
            ConsumableItem.property_id == property_id
        )
    if request_status in ("open", "acknowledged", "resolved"):
        query = query.filter(ConsumableRequest.status == request_status)
    if urgency in ("urgent", "normal"):
        query = query.filter(ConsumableRequest.urgency == urgency)

    # 緊急度: urgent → normal、作成日時の新しい順
    reqs = (
        query.order_by(
            ConsumableRequest.urgency.desc(),
            ConsumableRequest.created_at.desc(),
        )
        .all()
    )
    return [_request_to_response(r) for r in reqs]


# ============================================================
#  POST /api/v1/consumables/requests
# ============================================================
@router.post(
    "/requests",
    response_model=ConsumableRequestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="補充リクエスト作成（住人）",
)
def create_request(
    request: Request,
    body: ConsumableRequestCreate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ConsumableRequestResponse:
    """住人が消耗品の補充をリクエストする"""
    ip = get_client_ip(request)

    item = db.query(ConsumableItem).filter_by(id=body.item_id, is_active=True).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="消耗品が見つかりません")

    tenant = db.query(Tenant).filter_by(id=body.tenant_id, is_active=True).first()
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="住人が見つかりません")

    # 同じアイテムで未解決のリクエストがある場合は重複チェック
    existing_open = db.query(ConsumableRequest).filter_by(
        item_id=body.item_id,
        tenant_id=body.tenant_id,
        status="open",
    ).first()
    if existing_open:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="同じ消耗品への未解決のリクエストが既に存在します",
        )

    req = ConsumableRequest(
        item_id=body.item_id,
        tenant_id=body.tenant_id,
        urgency=body.urgency,
        status="open",
        memo=body.memo,
    )
    db.add(req)
    db.commit()
    db.refresh(req)

    _write_audit(db, "create", "ConsumableRequest", req.id, ip,
                 new_values={"item_id": body.item_id, "urgency": body.urgency})
    logger.info("補充リクエスト: id=%d item=%r urgency=%s", req.id, item.name, body.urgency)
    return _request_to_response(req)


# ============================================================
#  PUT /api/v1/consumables/requests/{request_id}
# ============================================================
@router.put(
    "/requests/{request_id}",
    response_model=ConsumableRequestResponse,
    summary="補充リクエスト状態更新（管理者）",
)
def update_request(
    request_id: int,
    request: Request,
    body: ConsumableRequestUpdate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ConsumableRequestResponse:
    """補充リクエストのステータスを更新する（対応中/解決済み）"""
    ip = get_client_ip(request)
    req = db.query(ConsumableRequest).filter_by(id=request_id).first()
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="リクエストが見つかりません")

    if req.status == "resolved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="このリクエストは既に解決済みです",
        )

    old_status = req.status
    req.status = body.status
    db.commit()
    db.refresh(req)

    _write_audit(db, "update", "ConsumableRequest", req.id, ip,
                 old_values={"status": old_status}, new_values={"status": body.status})
    return _request_to_response(req)


# ============================================================
#  GET /api/v1/consumables/electricity
# ============================================================
@router.get(
    "/electricity",
    response_model=List[ElectricityBillResponse],
    summary="電気代一覧取得",
    tags=["electricity"],
)
def list_electricity(
    property_id: Optional[int] = Query(None, description="物件 ID でフィルタ"),
    year: Optional[int] = Query(None, ge=2000, le=2100, description="年でフィルタ"),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> List[ElectricityBillResponse]:
    """電気代記録一覧を返す"""
    query = db.query(ElectricityBill)
    if property_id:
        query = query.filter(ElectricityBill.property_id == property_id)
    if year:
        query = query.filter(ElectricityBill.billing_year == year)

    bills = query.order_by(
        ElectricityBill.property_id,
        ElectricityBill.billing_year.desc(),
        ElectricityBill.billing_month.desc(),
    ).all()

    return [_bill_to_response(b) for b in bills]


def _bill_to_response(bill: ElectricityBill) -> ElectricityBillResponse:
    cost_per_tenant = None
    if bill.tenant_count and bill.tenant_count > 0:
        cost_per_tenant = round(int(bill.amount) / bill.tenant_count, 2)
    return ElectricityBillResponse(
        id=bill.id,
        property_id=bill.property_id,
        billing_year=bill.billing_year,
        billing_month=bill.billing_month,
        amount=int(bill.amount),
        kwh=float(bill.kwh) if bill.kwh else None,
        tenant_count=bill.tenant_count,
        cost_per_tenant=cost_per_tenant,
        memo=bill.memo,
        created_at=bill.created_at,
        updated_at=bill.updated_at,
    )


# ============================================================
#  POST /api/v1/consumables/electricity
# ============================================================
@router.post(
    "/electricity",
    response_model=ElectricityBillResponse,
    status_code=status.HTTP_201_CREATED,
    summary="電気代記録登録",
    tags=["electricity"],
)
def create_electricity(
    request: Request,
    body: ElectricityBillCreate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ElectricityBillResponse:
    """物件の電気代を記録する"""
    ip = get_client_ip(request)

    prop = db.query(Property).filter_by(id=body.property_id, is_active=True).first()
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="物件が見つかりません")

    # 重複チェック
    existing = db.query(ElectricityBill).filter_by(
        property_id=body.property_id,
        billing_year=body.billing_year,
        billing_month=body.billing_month,
    ).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"{body.billing_year}年{body.billing_month}月の電気代は既に登録されています",
        )

    bill = ElectricityBill(
        property_id=body.property_id,
        billing_year=body.billing_year,
        billing_month=body.billing_month,
        amount=body.amount,
        kwh=body.kwh,
        tenant_count=body.tenant_count,
        memo=body.memo,
    )
    db.add(bill)
    db.commit()
    db.refresh(bill)

    _write_audit(db, "create", "ElectricityBill", bill.id, ip,
                 new_values={"property_id": body.property_id, "amount": body.amount,
                             "year": body.billing_year, "month": body.billing_month})
    return _bill_to_response(bill)


# ============================================================
#  PUT /api/v1/consumables/electricity/{bill_id}
# ============================================================
@router.put(
    "/electricity/{bill_id}",
    response_model=ElectricityBillResponse,
    summary="電気代更新",
    tags=["electricity"],
)
def update_electricity(
    bill_id: int,
    request: Request,
    body: ElectricityBillUpdate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ElectricityBillResponse:
    ip = get_client_ip(request)
    bill = db.query(ElectricityBill).filter_by(id=bill_id).first()
    if not bill:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="電気代記録が見つかりません")

    old_amount = int(bill.amount)
    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if value is not None:
            setattr(bill, field, value)

    db.commit()
    db.refresh(bill)

    _write_audit(db, "update", "ElectricityBill", bill.id, ip,
                 old_values={"amount": old_amount}, new_values={"amount": int(bill.amount)})
    return _bill_to_response(bill)


# ============================================================
#  DELETE /api/v1/consumables/electricity/{bill_id}
# ============================================================
@router.delete(
    "/electricity/{bill_id}",
    response_model=MessageResponse,
    summary="電気代削除",
    tags=["electricity"],
)
def delete_electricity(
    bill_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> MessageResponse:
    ip = get_client_ip(request)
    bill = db.query(ElectricityBill).filter_by(id=bill_id).first()
    if not bill:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="電気代記録が見つかりません")

    year = bill.billing_year
    month = bill.billing_month
    db.delete(bill)
    db.commit()

    _write_audit(db, "delete", "ElectricityBill", bill_id, ip)
    return MessageResponse(message=f"{year}年{month}月の電気代記録を削除しました")


# ============================================================
#  GET /api/v1/consumables/electricity/analytics
# ============================================================
@router.get(
    "/electricity/analytics",
    response_model=ElectricityAnalyticsResponse,
    summary="電気代分析（前年比・住人あたりコスト）",
    tags=["electricity"],
)
def get_electricity_analytics(
    property_id: int = Query(..., description="物件 ID"),
    months: int = Query(default=12, ge=1, le=36, description="分析期間（月数）"),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> ElectricityAnalyticsResponse:
    """
    物件ごとの電気代分析を返す。

    - 月次電気代推移
    - 前年比（同月比較）
    - 住人一人あたりコスト推移
    - 直近 N ヶ月の平均・合計
    """
    prop = db.query(Property).filter_by(id=property_id, is_active=True).first()
    if not prop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="物件が見つかりません")

    today = date.today()
    monthly_data = []
    total_amount = 0
    total_kwh = 0.0
    kwh_count = 0
    cost_per_tenant_list = []

    for i in range(months - 1, -1, -1):
        t_year, t_month = _calc_month_offset(today, i)
        bill = db.query(ElectricityBill).filter_by(
            property_id=property_id,
            billing_year=t_year,
            billing_month=t_month,
        ).first()

        if bill:
            amount = int(bill.amount)
            kwh = float(bill.kwh) if bill.kwh else None
            tc = bill.tenant_count
            cpt = round(amount / tc, 2) if tc and tc > 0 else None

            total_amount += amount
            if kwh:
                total_kwh += kwh
                kwh_count += 1
            if cpt:
                cost_per_tenant_list.append(cpt)

            # 前年比（同月前年のデータと比較）
            prev_year_bill = db.query(ElectricityBill).filter_by(
                property_id=property_id,
                billing_year=t_year - 1,
                billing_month=t_month,
            ).first()
            yoy_change_rate = None
            if prev_year_bill and int(prev_year_bill.amount) > 0:
                yoy_change_rate = round(
                    (amount - int(prev_year_bill.amount)) / int(prev_year_bill.amount) * 100, 1
                )

            monthly_data.append(
                ElectricityMonthlyItem(
                    year=t_year,
                    month=t_month,
                    amount=amount,
                    kwh=kwh,
                    tenant_count=tc,
                    cost_per_tenant=cpt,
                    yoy_change_rate=yoy_change_rate,
                )
            )
        else:
            monthly_data.append(
                ElectricityMonthlyItem(
                    year=t_year,
                    month=t_month,
                    amount=0,
                    kwh=None,
                    tenant_count=None,
                    cost_per_tenant=None,
                    yoy_change_rate=None,
                )
            )

    avg_monthly_amount = total_amount / months if months > 0 else 0.0
    avg_monthly_kwh = total_kwh / kwh_count if kwh_count > 0 else None
    avg_cost_per_tenant = (
        sum(cost_per_tenant_list) / len(cost_per_tenant_list)
        if cost_per_tenant_list else None
    )

    return ElectricityAnalyticsResponse(
        property_id=property_id,
        property_name=prop.name,
        monthly_data=monthly_data,
        avg_monthly_amount=round(avg_monthly_amount, 2),
        avg_monthly_kwh=round(avg_monthly_kwh, 2) if avg_monthly_kwh else None,
        avg_cost_per_tenant=round(avg_cost_per_tenant, 2) if avg_cost_per_tenant else None,
        total_12months=total_amount,
    )
