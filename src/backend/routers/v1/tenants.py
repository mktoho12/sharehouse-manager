"""
routers/v1/tenants.py — 住人管理 API

エンドポイント:
  GET    /api/v1/tenants                    住人一覧（ページネーション・フィルタ）
  POST   /api/v1/tenants                    住人登録（入居手続き同時実行）
  GET    /api/v1/tenants/{id}               住人詳細
  PUT    /api/v1/tenants/{id}               住人情報更新
  POST   /api/v1/tenants/{id}/move-out      退去手続き
  GET    /api/v1/tenants/{id}/payments      入金履歴取得
  PATCH  /api/v1/tenants/{id}/lease         契約家賃変更
"""

import json
import logging
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from src.backend.database import get_db
from src.backend.models import (
    AdminUser,
    AuditLog,
    DormitoryBed,
    Lease,
    Property,
    RentBilling,
    Room,
    Tenant,
)
from src.backend.routers.v1.deps import get_client_ip, get_current_user
from src.backend.routers.v1.rent import get_tenant_payment_history
from src.backend.schemas import (
    DormitoryBedResponse,
    LeaseResponse,
    LeaseUpdateRequest,
    MessageResponse,
    MoveOutRequest,
    PropertyResponse,
    RoomResponse,
    TenantCreate,
    TenantDetailResponse,
    TenantListResponse,
    TenantPaymentHistoryResponse,
    TenantResponse,
    TenantUpdate,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/tenants", tags=["tenants"])


# ============================================================
#  ユーティリティ
# ============================================================

def _write_audit(
    db: Session, action: str, entity_id: Optional[int], ip: str,
    old=None, new=None, entity_type="Tenant"
) -> None:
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


def _mask_phone(phone: Optional[str]) -> Optional[str]:
    """電話番号を末尾4桁のみ表示"""
    if phone and len(phone) > 4:
        return "****-****-" + phone[-4:]
    return phone


def _tenant_to_response(tenant: Tenant) -> TenantResponse:
    """Tenant ORM → TenantResponse（電話番号マスキング）"""
    return TenantResponse(
        id=tenant.id,
        full_name=tenant.full_name,
        full_name_kana=tenant.full_name_kana,
        email=tenant.email,
        phone=_mask_phone(tenant.phone),
        emergency_contact_name=tenant.emergency_contact_name,
        emergency_contact_phone=_mask_phone(tenant.emergency_contact_phone),
        emergency_contact_relation=tenant.emergency_contact_relation,
        birth_date=tenant.birth_date,
        occupation=tenant.occupation,
        memo=tenant.memo,
        is_active=tenant.is_active,
        created_at=tenant.created_at,
        updated_at=tenant.updated_at,
    )


# ============================================================
#  GET /api/v1/tenants
# ============================================================
@router.get(
    "",
    response_model=TenantListResponse,
    summary="住人一覧取得",
)
def list_tenants(
    property_id: Optional[int] = Query(None, description="物件 ID でフィルタ"),
    status: Optional[str] = Query(None, description="active（在籍）/ inactive（退去済み）"),
    q: Optional[str] = Query(None, max_length=100, description="氏名・フリガナで検索"),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> TenantListResponse:
    """住人一覧を返す（個人情報はマスキング済み）"""
    query = db.query(Tenant)

    if status == "active":
        query = query.filter(Tenant.is_active == True)
    elif status == "inactive":
        query = query.filter(Tenant.is_active == False)

    if q:
        like = f"%{q}%"
        query = query.filter(
            (Tenant.full_name.like(like)) | (Tenant.full_name_kana.like(like))
        )

    if property_id:
        # 物件に入居中の住人のみ
        query = query.join(Lease, Tenant.id == Lease.tenant_id).join(
            Room, Lease.room_id == Room.id
        ).filter(
            Room.property_id == property_id,
            Tenant.is_active == True,
        )

    total = query.count()
    tenants = (
        query.order_by(Tenant.full_name)
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    return TenantListResponse(
        tenants=[_tenant_to_response(t) for t in tenants],
        total=total,
    )


# ============================================================
#  POST /api/v1/tenants
# ============================================================
@router.post(
    "",
    response_model=TenantDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="住人登録（入居手続き）",
)
def create_tenant(
    request: Request,
    body: TenantCreate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> TenantDetailResponse:
    """
    住人情報を登録し、同時に入居手続き（Lease 作成）を実行する。

    ドミトリー部屋の場合:
    - bed_id が必須（空きベッドを指定）
    - ベッドのステータスを occupied に変更
    - 部屋の全ベッドが埋まった場合は部屋ステータスも occupied に変更

    通常部屋の場合:
    - 部屋ステータスを occupied に変更
    """
    ip = get_client_ip(request)

    # 部屋の存在確認
    room = db.query(Room).filter_by(id=body.room_id, is_active=True).first()
    if not room:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="部屋が見つかりません")

    bed = None
    if room.room_type == "dormitory":
        # ドミトリー: bed_id 必須
        if not body.bed_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ドミトリー部屋への入居には bed_id が必要です",
            )
        bed = db.query(DormitoryBed).filter_by(id=body.bed_id, room_id=body.room_id).first()
        if not bed:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ベッドが見つかりません")
        if bed.status != "vacant":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"ベッド {bed.bed_number} は既に使用中です（status: {bed.status}）",
            )
    else:
        # 通常部屋: 空室チェック
        if room.status != "vacant":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"部屋 {room.room_number} は現在 {room.status} 状態です",
            )

    # 入居日バリデーション
    if body.move_in_date > date.today():
        # 未来日も許容（事前登録）
        pass

    # 住人登録
    tenant = Tenant(
        full_name=body.full_name,
        full_name_kana=body.full_name_kana,
        email=str(body.email) if body.email else None,
        phone=body.phone,
        emergency_contact_name=body.emergency_contact_name,
        emergency_contact_phone=body.emergency_contact_phone,
        emergency_contact_relation=body.emergency_contact_relation,
        birth_date=body.birth_date,
        occupation=body.occupation,
        memo=body.memo,
        is_active=True,
    )
    db.add(tenant)
    db.flush()  # tenant.id 確定

    # 賃貸契約登録
    lease = Lease(
        tenant_id=tenant.id,
        room_id=body.room_id,
        bed_id=body.bed_id,
        move_in_date=body.move_in_date,
        monthly_rent=body.monthly_rent,
        deposit=body.deposit,
        key_money=body.key_money,
        contract_type=body.contract_type,
        contract_years=body.contract_years,
        memo=body.memo,
    )
    db.add(lease)

    # ステータス更新
    if room.room_type == "dormitory" and bed:
        bed.status = "occupied"
        # 全ベッドが入居中なら部屋も occupied
        all_beds = db.query(DormitoryBed).filter_by(room_id=room.id).all()
        # 今回 occupied にしたベッドを含む
        occupied_count = sum(1 for b in all_beds if b.status == "occupied") + 1
        if occupied_count >= room.capacity:
            room.status = "occupied"
    else:
        room.status = "occupied"

    db.commit()
    db.refresh(tenant)
    db.refresh(lease)

    _write_audit(db, "create", tenant.id, ip,
                 new_values={
                     "full_name": tenant.full_name,
                     "room_id": body.room_id,
                     "bed_id": body.bed_id,
                     "move_in_date": str(body.move_in_date),
                 })
    logger.info("住人登録: id=%d name=%r room_id=%d", tenant.id, tenant.full_name, body.room_id)

    prop = room.property
    bed_resp = None
    if bed:
        db.refresh(bed)
        from src.backend.schemas import DormitoryBedResponse
        bed_resp = DormitoryBedResponse(
            id=bed.id, room_id=bed.room_id, bed_number=bed.bed_number,
            status=bed.status, memo=bed.memo,
            current_tenant_name=tenant.full_name,
            current_tenant_id=tenant.id,
            monthly_rent=int(lease.monthly_rent),
            created_at=bed.created_at, updated_at=bed.updated_at,
        )

    return TenantDetailResponse(
        tenant=_tenant_to_response(tenant),
        current_lease=LeaseResponse.model_validate(lease),
        current_room=RoomResponse.model_validate(room),
        current_property=PropertyResponse.model_validate(prop),
        current_bed=bed_resp,
        lease_history=[LeaseResponse.model_validate(lease)],
    )


# ============================================================
#  GET /api/v1/tenants/{tenant_id}
# ============================================================
@router.get(
    "/{tenant_id}",
    response_model=TenantDetailResponse,
    summary="住人詳細取得",
)
def get_tenant(
    tenant_id: int,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> TenantDetailResponse:
    """住人詳細（現在の部屋・契約・ベッド情報・入居履歴）を返す"""
    tenant = db.query(Tenant).filter_by(id=tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="住人が見つかりません")

    active_lease = tenant.current_lease
    current_room = None
    current_property = None
    current_bed = None

    if active_lease:
        current_room = active_lease.room
        current_property = current_room.property_rel if current_room else None
        if active_lease.bed_id:
            bed = db.query(DormitoryBed).filter_by(id=active_lease.bed_id).first()
            if bed:
                from src.backend.schemas import DormitoryBedResponse
                current_bed = DormitoryBedResponse(
                    id=bed.id, room_id=bed.room_id, bed_number=bed.bed_number,
                    status=bed.status, memo=bed.memo,
                    current_tenant_name=tenant.full_name,
                    current_tenant_id=tenant.id,
                    monthly_rent=int(active_lease.monthly_rent),
                    created_at=bed.created_at, updated_at=bed.updated_at,
                )

    return TenantDetailResponse(
        tenant=_tenant_to_response(tenant),
        current_lease=LeaseResponse.model_validate(active_lease) if active_lease else None,
        current_room=RoomResponse.model_validate(current_room) if current_room else None,
        current_property=PropertyResponse.model_validate(current_property) if current_property else None,
        current_bed=current_bed,
        lease_history=[LeaseResponse.model_validate(l) for l in tenant.leases],
    )


# ============================================================
#  PUT /api/v1/tenants/{tenant_id}
# ============================================================
@router.put(
    "/{tenant_id}",
    response_model=TenantResponse,
    summary="住人情報更新",
)
def update_tenant(
    tenant_id: int,
    request: Request,
    body: TenantUpdate,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> TenantResponse:
    """住人の基本情報（氏名・連絡先等）を更新する"""
    ip = get_client_ip(request)
    tenant = db.query(Tenant).filter_by(id=tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="住人が見つかりません")

    old_values = {"full_name": tenant.full_name}
    update_data = body.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        if field == "email" and value is not None:
            setattr(tenant, field, str(value))
        elif value is not None:
            setattr(tenant, field, value)

    db.commit()
    db.refresh(tenant)

    _write_audit(db, "update", tenant.id, ip, old_values=old_values,
                 new_values={"full_name": tenant.full_name})
    logger.info("住人情報更新: id=%d", tenant_id)
    return _tenant_to_response(tenant)


# ============================================================
#  POST /api/v1/tenants/{tenant_id}/move-out
# ============================================================
@router.post(
    "/{tenant_id}/move-out",
    response_model=MessageResponse,
    summary="退去手続き",
)
def move_out(
    tenant_id: int,
    request: Request,
    body: MoveOutRequest,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> MessageResponse:
    """
    退去手続きを実行する。

    - Lease の move_out_date を設定
    - 部屋ステータスを vacant に変更
    - ドミトリーの場合はベッドステータスを vacant に変更
    - 住人の is_active を False に変更
    - 未入金の家賃請求は残存（別途対応）
    """
    ip = get_client_ip(request)
    tenant = db.query(Tenant).filter_by(id=tenant_id, is_active=True).first()
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="住人が見つかりません")

    active_lease = tenant.current_lease
    if not active_lease:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="有効な契約が見つかりません",
        )

    if body.move_out_date < active_lease.move_in_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="退去日は入居日より後の日付を指定してください",
        )

    room = active_lease.room

    # 退去日設定
    active_lease.move_out_date = body.move_out_date
    if body.memo:
        active_lease.memo = (active_lease.memo or "") + f"\n[退去備考] {body.memo}"

    # ドミトリーの場合はベッドステータスを解放
    if active_lease.bed_id:
        bed = db.query(DormitoryBed).filter_by(id=active_lease.bed_id).first()
        if bed:
            bed.status = "vacant"

        # ドミトリー部屋の他の入居者チェック
        other_active_beds = (
            db.query(DormitoryBed)
            .filter(
                DormitoryBed.room_id == room.id,
                DormitoryBed.status == "occupied",
                DormitoryBed.id != active_lease.bed_id,
            )
            .count()
        )
        if other_active_beds == 0:
            room.status = "vacant"
    else:
        room.status = "vacant"

    # 住人を非アクティブに
    tenant.is_active = False

    db.commit()

    _write_audit(
        db, "update", tenant.id, ip,
        old_values={"is_active": True, "move_out_date": None},
        new_values={"is_active": False, "move_out_date": str(body.move_out_date)},
    )
    logger.info(
        "退去手続き完了: tenant_id=%d room=%r move_out=%s",
        tenant_id, room.room_number, body.move_out_date,
    )
    return MessageResponse(
        message=f"{tenant.full_name} さんの退去手続きが完了しました（退去日: {body.move_out_date}）"
    )


# ============================================================
#  GET /api/v1/tenants/{tenant_id}/payments
# ============================================================
@router.get(
    "/{tenant_id}/payments",
    response_model=TenantPaymentHistoryResponse,
    summary="住人別入金履歴取得",
)
def get_payment_history(
    tenant_id: int,
    year: Optional[int] = Query(None, ge=2000, le=2100, description="年でフィルタ"),
    request: Request = None,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> TenantPaymentHistoryResponse:
    """住人別の家賃入金履歴を返す"""
    ip = get_client_ip(request) if request else "unknown"
    return get_tenant_payment_history(tenant_id, year, db, ip)


# ============================================================
#  PATCH /api/v1/tenants/{tenant_id}/lease
# ============================================================
@router.patch(
    "/{tenant_id}/lease",
    response_model=LeaseResponse,
    summary="契約家賃変更",
)
def update_lease_rent(
    tenant_id: int,
    request: Request,
    body: LeaseUpdateRequest,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(get_current_user),
) -> LeaseResponse:
    """
    住人の現在の契約家賃を変更する（合意済みの場合）。

    - 変更後の家賃は翌月分の請求から適用される
    - 変更履歴は監査ログに記録
    """
    ip = get_client_ip(request)
    tenant = db.query(Tenant).filter_by(id=tenant_id, is_active=True).first()
    if not tenant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="住人が見つかりません")

    active_lease = tenant.current_lease
    if not active_lease:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="有効な契約が見つかりません",
        )

    old_rent = int(active_lease.monthly_rent)

    if body.monthly_rent is not None:
        active_lease.monthly_rent = body.monthly_rent
    if body.memo is not None:
        active_lease.memo = body.memo

    db.commit()
    db.refresh(active_lease)

    _write_audit(
        db, "update", tenant.id, ip,
        old_values={"monthly_rent": old_rent},
        new_values={"monthly_rent": int(active_lease.monthly_rent)},
        entity_type="Lease",
    )
    logger.info("契約家賃変更: tenant_id=%d %d -> %d", tenant_id, old_rent, int(active_lease.monthly_rent))
    return LeaseResponse.model_validate(active_lease)
