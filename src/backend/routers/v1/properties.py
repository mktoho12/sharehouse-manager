"""
routers/v1/properties.py — 物件管理 API

エンドポイント:
  GET    /api/v1/properties              物件一覧
  POST   /api/v1/properties              物件登録
  GET    /api/v1/properties/{id}         物件詳細
  PUT    /api/v1/properties/{id}         物件更新（全フィールド）
  PATCH  /api/v1/properties/{id}         物件部分更新
  DELETE /api/v1/properties/{id}         物件論理削除

  GET    /api/v1/properties/{id}/rooms   物件内の部屋一覧

設計:
  - 購入物件（owned）と賃貸転貸物件（leased）を property_type で区別
  - is_active=False で論理削除（物理削除なし、所得税法 7 年保持）
  - 稼働率・月次収入を集計してレスポンスに付加
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import Lease, Property, Room
from src.backend.routers.v1.deps import (
    get_client_ip,
    get_current_admin,
    record_audit_log,
)
from src.backend.schemas import (
    MessageResponse,
    PropertyCreate,
    PropertyListResponse,
    PropertyResponse,
    PropertySummary,
    PropertyUpdate,
    PaginationMeta,
    RoomSummary,
)

router = APIRouter()


def _build_property_response(prop: Property, db: Session) -> PropertyResponse:
    """Property ORM → PropertyResponse（集計フィールド付き）"""
    # アクティブな部屋数
    rooms = db.query(Room).filter(
        Room.property_id == prop.id,
        Room.is_active == True,
    ).all()
    total_rooms = len(rooms)
    occupied_rooms = sum(1 for r in rooms if r.status in ("occupied", "partial"))

    occupancy_rate = (occupied_rooms / total_rooms * 100) if total_rooms > 0 else 0.0

    # 今月の月次収入（アクティブな Lease の monthly_rent 合計）
    active_lease_incomes = (
        db.query(func.sum(Lease.monthly_rent))
        .join(Room, Lease.room_id == Room.id)
        .filter(
            Room.property_id == prop.id,
            Lease.is_active == True,
        )
        .scalar()
    ) or 0.0

    response = PropertyResponse(
        id=prop.id,
        name=prop.name,
        address=prop.address,
        property_type=prop.property_type,
        structure=prop.structure,
        built_year=prop.built_year,
        total_floor_area=float(prop.total_floor_area) if prop.total_floor_area else None,
        purchase_price=float(prop.purchase_price) if prop.purchase_price else None,
        land_price=float(prop.land_price) if prop.land_price else None,
        purchase_date=prop.purchase_date,
        useful_life_years=prop.useful_life_years,
        fixed_asset_tax_annual=float(prop.fixed_asset_tax_annual) if prop.fixed_asset_tax_annual else None,
        monthly_rent_cost=float(prop.monthly_rent_cost) if prop.monthly_rent_cost else None,
        lease_start_date=prop.lease_start_date,
        lease_end_date=prop.lease_end_date,
        memo=prop.memo,
        is_active=prop.is_active,
        created_at=prop.created_at,
        updated_at=prop.updated_at,
        total_rooms=total_rooms,
        occupied_rooms=occupied_rooms,
        occupancy_rate=round(occupancy_rate, 1),
        monthly_income=float(active_lease_incomes),
    )
    return response


@router.get(
    "/properties",
    response_model=PropertyListResponse,
    summary="物件一覧取得",
)
async def list_properties(
    page: int = Query(1, ge=1, description="ページ番号"),
    per_page: int = Query(20, ge=1, le=100, description="1ページあたりの件数"),
    property_type: Optional[str] = Query(None, description="物件種別フィルター (owned/leased)"),
    is_active: Optional[bool] = Query(None, description="稼働中のみ"),
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
) -> PropertyListResponse:
    """
    物件一覧を取得します。

    - ページネーション対応
    - property_type でフィルタリング可能
    - 稼働率・月次収入を集計して返します
    """
    query = db.query(Property)
    if property_type:
        query = query.filter(Property.property_type == property_type)
    if is_active is not None:
        query = query.filter(Property.is_active == is_active)

    total = query.count()
    properties = query.offset((page - 1) * per_page).limit(per_page).all()

    items = [_build_property_response(p, db) for p in properties]
    return PropertyListResponse(
        meta=PaginationMeta(
            total=total,
            page=page,
            per_page=per_page,
            total_pages=(total + per_page - 1) // per_page,
        ),
        items=items,
    )


@router.post(
    "/properties",
    response_model=PropertyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="物件登録",
)
async def create_property(
    body: PropertyCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
) -> PropertyResponse:
    """
    新しい物件を登録します。

    - owned: 購入物件（purchase_price, useful_life_years が必要）
    - leased: 賃貸転貸物件（monthly_rent_cost が必要）
    """
    prop = Property(**body.model_dump(exclude_none=False))
    db.add(prop)
    db.flush()  # ID 確定

    record_audit_log(
        db, "create", "property", entity_id=prop.id,
        new_values=body.model_dump(exclude_none=True),
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(prop)
    return _build_property_response(prop, db)


@router.get(
    "/properties/{property_id}",
    response_model=PropertyResponse,
    summary="物件詳細取得",
)
async def get_property(
    property_id: int,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
) -> PropertyResponse:
    """指定した物件の詳細を取得します"""
    prop = db.get(Property, property_id)
    if not prop:
        raise HTTPException(status_code=404, detail="物件が見つかりません")
    return _build_property_response(prop, db)


@router.put(
    "/properties/{property_id}",
    response_model=PropertyResponse,
    summary="物件更新（全フィールド）",
)
async def update_property_full(
    property_id: int,
    body: PropertyCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
) -> PropertyResponse:
    """物件情報を全フィールド更新します（PUT）"""
    prop = db.get(Property, property_id)
    if not prop:
        raise HTTPException(status_code=404, detail="物件が見つかりません")

    old_values = {c.name: getattr(prop, c.name) for c in Property.__table__.columns}
    for key, value in body.model_dump().items():
        if hasattr(prop, key):
            setattr(prop, key, value)

    record_audit_log(
        db, "update", "property", entity_id=prop.id,
        changed_fields=list(body.model_dump().keys()),
        old_values=old_values,
        new_values=body.model_dump(),
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(prop)
    return _build_property_response(prop, db)


@router.patch(
    "/properties/{property_id}",
    response_model=PropertyResponse,
    summary="物件部分更新",
)
async def update_property_partial(
    property_id: int,
    body: PropertyUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
) -> PropertyResponse:
    """物件情報を部分更新します（PATCH）"""
    prop = db.get(Property, property_id)
    if not prop:
        raise HTTPException(status_code=404, detail="物件が見つかりません")

    update_data = body.model_dump(exclude_none=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="更新フィールドが指定されていません")

    old_values = {k: getattr(prop, k) for k in update_data}
    for key, value in update_data.items():
        if hasattr(prop, key):
            setattr(prop, key, value)

    record_audit_log(
        db, "update", "property", entity_id=prop.id,
        changed_fields=list(update_data.keys()),
        old_values=old_values,
        new_values=update_data,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(prop)
    return _build_property_response(prop, db)


@router.delete(
    "/properties/{property_id}",
    response_model=MessageResponse,
    summary="物件論理削除",
)
async def delete_property(
    property_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
) -> MessageResponse:
    """
    物件を論理削除します（is_active=False に設定）。

    入居中の住人がいる場合は削除できません。
    """
    prop = db.get(Property, property_id)
    if not prop:
        raise HTTPException(status_code=404, detail="物件が見つかりません")

    # 入居中住人チェック
    active_leases = (
        db.query(Lease)
        .join(Room, Lease.room_id == Room.id)
        .filter(Room.property_id == property_id, Lease.is_active == True)
        .count()
    )
    if active_leases > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"入居中の住人が {active_leases} 名います。先に退去処理を行ってください。",
        )

    prop.is_active = False
    record_audit_log(
        db, "delete", "property", entity_id=prop.id,
        old_values={"is_active": True},
        new_values={"is_active": False},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return MessageResponse(message=f"物件「{prop.name}」を無効化しました")


@router.get(
    "/properties/{property_id}/rooms",
    response_model=List[RoomSummary],
    summary="物件内の部屋一覧",
)
async def list_property_rooms(
    property_id: int,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
) -> List[RoomSummary]:
    """指定した物件に属する部屋一覧を返します"""
    prop = db.get(Property, property_id)
    if not prop:
        raise HTTPException(status_code=404, detail="物件が見つかりません")

    rooms = (
        db.query(Room)
        .filter(Room.property_id == property_id, Room.is_active == True)
        .order_by(Room.room_number)
        .all()
    )

    result = []
    for room in rooms:
        occupied_beds = None
        if room.room_type == "dormitory":
            occupied_beds = sum(1 for b in room.dormitory_beds if b.status == "occupied")

        result.append(RoomSummary(
            id=room.id,
            property_id=room.property_id,
            room_number=room.room_number,
            room_type=room.room_type,
            standard_rent=float(room.standard_rent),
            status=room.status,
            bed_count=room.bed_count,
            occupied_bed_count=occupied_beds,
        ))
    return result
