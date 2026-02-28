"""
routers/v1/rooms.py — 部屋管理 API（ドミトリー対応）

エンドポイント:
  GET    /api/v1/rooms                      部屋一覧
  POST   /api/v1/rooms                      部屋登録
  GET    /api/v1/rooms/{id}                 部屋詳細
  PATCH  /api/v1/rooms/{id}                 部屋更新
  DELETE /api/v1/rooms/{id}                 部屋論理削除

  GET    /api/v1/rooms/{id}/beds            ドミトリーベッド一覧
  POST   /api/v1/rooms/{id}/beds            ドミトリーベッド追加
  PATCH  /api/v1/rooms/{id}/beds/{bed_id}   ベッド更新
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import DormitoryBed, Lease, Property, Room, Tenant
from src.backend.routers.v1.deps import (
    get_client_ip,
    get_current_admin,
    record_audit_log,
)
from src.backend.schemas import (
    DormitoryBedCreate,
    DormitoryBedResponse,
    DormitoryBedUpdate,
    MessageResponse,
    RoomCreate,
    RoomListResponse,
    RoomResponse,
    RoomUpdate,
    PaginationMeta,
)

router = APIRouter()


def _build_room_response(room: Room, db: Session) -> RoomResponse:
    """Room ORM → RoomResponse（入居者情報付き）"""
    # 現在の入居者名（個室）
    current_tenant_name = None
    if room.room_type == "private":
        active_lease = next((l for l in room.leases if l.is_active), None)
        if active_lease:
            tenant = db.get(Tenant, active_lease.tenant_id)
            if tenant:
                current_tenant_name = tenant.full_name

    # ドミトリー: 使用中ベッド数
    occupied_bed_count = None
    if room.room_type == "dormitory":
        occupied_bed_count = sum(1 for b in room.dormitory_beds if b.status == "occupied")

    return RoomResponse(
        id=room.id,
        property_id=room.property_id,
        room_number=room.room_number,
        room_name=room.room_name,
        room_type=room.room_type,
        bed_count=room.bed_count,
        capacity=room.capacity,
        floor_area=float(room.floor_area) if room.floor_area else None,
        standard_rent=float(room.standard_rent),
        status=room.status,
        memo=room.memo,
        is_active=room.is_active,
        created_at=room.created_at,
        updated_at=room.updated_at,
        current_tenant_name=current_tenant_name,
        occupied_bed_count=occupied_bed_count,
    )


def _update_room_status(room: Room) -> None:
    """Lease 状態に基づいて room.status を自動更新する"""
    if room.room_type == "private":
        has_active = any(l.is_active for l in room.leases)
        room.status = "occupied" if has_active else "vacant"
    elif room.room_type == "dormitory":
        occupied = sum(1 for b in room.dormitory_beds if b.status == "occupied")
        total = room.bed_count or len(room.dormitory_beds)
        if total == 0:
            room.status = "vacant"
        elif occupied == 0:
            room.status = "vacant"
        elif occupied >= total:
            room.status = "occupied"
        else:
            room.status = "partial"


@router.get(
    "/rooms",
    response_model=RoomListResponse,
    summary="部屋一覧取得",
)
async def list_rooms(
    property_id: Optional[int] = Query(None, description="物件IDフィルター"),
    room_type: Optional[str] = Query(None, description="部屋タイプ (private/dormitory)"),
    status: Optional[str] = Query(None, description="入居状況フィルター (vacant/occupied/partial/maintenance)"),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
) -> RoomListResponse:
    """部屋一覧を取得します。物件ID・部屋タイプ・入居状況でフィルタリング可能です。"""
    query = db.query(Room).filter(Room.is_active == True)
    if property_id:
        query = query.filter(Room.property_id == property_id)
    if room_type:
        query = query.filter(Room.room_type == room_type)
    if status:
        query = query.filter(Room.status == status)

    total = query.count()
    rooms = query.order_by(Room.property_id, Room.room_number).offset((page - 1) * per_page).limit(per_page).all()

    return RoomListResponse(
        meta=PaginationMeta(
            total=total,
            page=page,
            per_page=per_page,
            total_pages=(total + per_page - 1) // per_page,
        ),
        items=[_build_room_response(r, db) for r in rooms],
    )


@router.post(
    "/rooms",
    response_model=RoomResponse,
    status_code=status.HTTP_201_CREATED,
    summary="部屋登録",
)
async def create_room(
    body: RoomCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
) -> RoomResponse:
    """新しい部屋を登録します。ドミトリー部屋の場合は bed_count が必要です。"""
    # 物件存在確認
    prop = db.get(Property, body.property_id)
    if not prop or not prop.is_active:
        raise HTTPException(status_code=404, detail="物件が見つかりません")

    # 同一物件内の部屋番号重複チェック
    existing = (
        db.query(Room)
        .filter(
            Room.property_id == body.property_id,
            Room.room_number == body.room_number,
            Room.is_active == True,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"部屋番号「{body.room_number}」はすでに存在します",
        )

    room_data = body.model_dump()
    room = Room(**room_data)
    db.add(room)
    db.flush()

    # ドミトリー: ベッドを自動生成
    if room.room_type == "dormitory" and room.bed_count:
        for i in range(room.bed_count):
            bed_num = chr(ord("A") + i) if i < 26 else str(i + 1)
            bed = DormitoryBed(room_id=room.id, bed_number=bed_num)
            db.add(bed)

    record_audit_log(
        db, "create", "room", entity_id=room.id,
        new_values=body.model_dump(),
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(room)
    return _build_room_response(room, db)


@router.get(
    "/rooms/{room_id}",
    response_model=RoomResponse,
    summary="部屋詳細取得",
)
async def get_room(
    room_id: int,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
) -> RoomResponse:
    """指定した部屋の詳細を取得します"""
    room = db.get(Room, room_id)
    if not room or not room.is_active:
        raise HTTPException(status_code=404, detail="部屋が見つかりません")
    return _build_room_response(room, db)


@router.patch(
    "/rooms/{room_id}",
    response_model=RoomResponse,
    summary="部屋更新",
)
async def update_room(
    room_id: int,
    body: RoomUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
) -> RoomResponse:
    """部屋情報を部分更新します"""
    room = db.get(Room, room_id)
    if not room or not room.is_active:
        raise HTTPException(status_code=404, detail="部屋が見つかりません")

    update_data = body.model_dump(exclude_none=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="更新フィールドが指定されていません")

    old_values = {k: getattr(room, k) for k in update_data}

    # 部屋番号変更時の重複チェック
    if "room_number" in update_data and update_data["room_number"] != room.room_number:
        existing = (
            db.query(Room)
            .filter(
                Room.property_id == room.property_id,
                Room.room_number == update_data["room_number"],
                Room.is_active == True,
                Room.id != room.id,
            )
            .first()
        )
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"部屋番号「{update_data['room_number']}」はすでに存在します",
            )

    for key, value in update_data.items():
        if hasattr(room, key):
            setattr(room, key, value)

    record_audit_log(
        db, "update", "room", entity_id=room.id,
        changed_fields=list(update_data.keys()),
        old_values=old_values,
        new_values=update_data,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(room)
    return _build_room_response(room, db)


@router.delete(
    "/rooms/{room_id}",
    response_model=MessageResponse,
    summary="部屋論理削除",
)
async def delete_room(
    room_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
) -> MessageResponse:
    """部屋を論理削除します。入居中の住人がいる場合は削除できません。"""
    room = db.get(Room, room_id)
    if not room or not room.is_active:
        raise HTTPException(status_code=404, detail="部屋が見つかりません")

    active_leases = db.query(Lease).filter(
        Lease.room_id == room_id, Lease.is_active == True
    ).count()
    if active_leases > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="入居中の住人がいます。先に退去処理を行ってください。",
        )

    room.is_active = False
    record_audit_log(
        db, "delete", "room", entity_id=room.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return MessageResponse(message=f"部屋「{room.room_number}」を無効化しました")


# ============================================================
#  ドミトリーベッド管理
# ============================================================

@router.get(
    "/rooms/{room_id}/beds",
    response_model=List[DormitoryBedResponse],
    summary="ドミトリーベッド一覧",
)
async def list_beds(
    room_id: int,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
) -> List[DormitoryBedResponse]:
    """指定したドミトリー部屋のベッド一覧を返します"""
    room = db.get(Room, room_id)
    if not room or not room.is_active:
        raise HTTPException(status_code=404, detail="部屋が見つかりません")
    if room.room_type != "dormitory":
        raise HTTPException(status_code=400, detail="この部屋はドミトリータイプではありません")

    beds = (
        db.query(DormitoryBed)
        .filter(DormitoryBed.room_id == room_id)
        .order_by(DormitoryBed.bed_number)
        .all()
    )

    result = []
    for bed in beds:
        # 使用中ベッドの住人名
        tenant_name = None
        if bed.status == "occupied":
            active_lease = (
                db.query(Lease)
                .filter(Lease.bed_id == bed.id, Lease.is_active == True)
                .first()
            )
            if active_lease:
                tenant = db.get(Tenant, active_lease.tenant_id)
                if tenant:
                    tenant_name = tenant.full_name

        result.append(DormitoryBedResponse(
            id=bed.id,
            room_id=bed.room_id,
            bed_number=bed.bed_number,
            status=bed.status,
            memo=bed.memo,
            created_at=bed.created_at,
            updated_at=bed.updated_at,
            current_tenant_name=tenant_name,
        ))
    return result


@router.post(
    "/rooms/{room_id}/beds",
    response_model=DormitoryBedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="ドミトリーベッド追加",
)
async def add_bed(
    room_id: int,
    body: DormitoryBedCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
) -> DormitoryBedResponse:
    """ドミトリー部屋にベッドを追加します"""
    room = db.get(Room, room_id)
    if not room or not room.is_active:
        raise HTTPException(status_code=404, detail="部屋が見つかりません")
    if room.room_type != "dormitory":
        raise HTTPException(status_code=400, detail="この部屋はドミトリータイプではありません")

    # ベッド番号重複チェック
    existing = (
        db.query(DormitoryBed)
        .filter(DormitoryBed.room_id == room_id, DormitoryBed.bed_number == body.bed_number)
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"ベッド番号「{body.bed_number}」はすでに存在します",
        )

    bed = DormitoryBed(room_id=room_id, bed_number=body.bed_number, memo=body.memo)
    db.add(bed)

    # room.bed_count 更新
    room.bed_count = (room.bed_count or 0) + 1

    record_audit_log(
        db, "create", "dormitory_bed", entity_id=room_id,
        new_values={"room_id": room_id, "bed_number": body.bed_number},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(bed)

    return DormitoryBedResponse(
        id=bed.id,
        room_id=bed.room_id,
        bed_number=bed.bed_number,
        status=bed.status,
        memo=bed.memo,
        created_at=bed.created_at,
        updated_at=bed.updated_at,
    )


@router.patch(
    "/rooms/{room_id}/beds/{bed_id}",
    response_model=DormitoryBedResponse,
    summary="ドミトリーベッド更新",
)
async def update_bed(
    room_id: int,
    bed_id: int,
    body: DormitoryBedUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
) -> DormitoryBedResponse:
    """ドミトリーベッドのステータスを更新します"""
    bed = db.get(DormitoryBed, bed_id)
    if not bed or bed.room_id != room_id:
        raise HTTPException(status_code=404, detail="ベッドが見つかりません")

    update_data = body.model_dump(exclude_none=True)
    for key, value in update_data.items():
        if hasattr(bed, key):
            setattr(bed, key, value)

    # 部屋の status を再計算
    room = db.get(Room, room_id)
    if room:
        _update_room_status(room)

    record_audit_log(
        db, "update", "dormitory_bed", entity_id=bed_id,
        changed_fields=list(update_data.keys()),
        new_values=update_data,
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(bed)

    return DormitoryBedResponse(
        id=bed.id,
        room_id=bed.room_id,
        bed_number=bed.bed_number,
        status=bed.status,
        memo=bed.memo,
        created_at=bed.created_at,
        updated_at=bed.updated_at,
    )
