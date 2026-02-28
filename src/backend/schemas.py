"""
schemas.py — Pydantic リクエスト/レスポンススキーマ（API 層）

設計方針:
  - SQLAlchemy ORM（models.py）と明確に分離
  - 各リソースに Create / Update / Response の 3 スキーマを定義
  - Response スキーマは from_attributes=True で ORM → Pydantic 変換対応
  - 個人情報フィールド（phone, emergency_contact_phone）はレスポンスでマスキング
  - Decimal は float 変換して JSON シリアライズ可能にする
  - 日付は ISO 8601 (YYYY-MM-DD) 文字列
  - 列挙型は Literal / Enum で厳密にバリデーション
  - PII は明示的に除外 or マスキング
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# ============================================================
#  共通 Mixin
# ============================================================

class OrmBase(BaseModel):
    """ORM モデルからの変換を有効化する基底クラス"""
    model_config = ConfigDict(from_attributes=True)


# ============================================================
#  列挙型
# ============================================================

class PropertyType(str, Enum):
    owned = "owned"
    leased = "leased"


class RoomType(str, Enum):
    private = "private"
    dormitory = "dormitory"


class RoomStatus(str, Enum):
    vacant = "vacant"
    partial = "partial"
    occupied = "occupied"
    maintenance = "maintenance"


class BedStatus(str, Enum):
    vacant = "vacant"
    occupied = "occupied"
    maintenance = "maintenance"


class TenantStatus(str, Enum):
    active = "active"
    moved_out = "moved_out"


class ContractType(str, Enum):
    ordinary = "ordinary"        # 普通借家契約
    fixed_term = "fixed_term"    # 定期借家契約


class BillingStatus(str, Enum):
    unpaid = "unpaid"
    partial = "partial"
    paid = "paid"


class PaymentMethod(str, Enum):
    transfer = "transfer"
    cash = "cash"
    other = "other"


class ExpenseCategory(str, Enum):
    depreciation = "depreciation"
    repair = "repair"
    management_fee = "management_fee"
    insurance = "insurance"
    property_tax = "property_tax"
    utilities = "utilities"
    advertising = "advertising"
    loan_interest = "loan_interest"
    lease_cost = "lease_cost"
    consumables = "consumables"
    misc = "misc"


class ConsumableCategory(str, Enum):
    sanitary = "sanitary"
    cleaning = "cleaning"
    kitchen = "kitchen"
    other = "other"


class ReportStatus(str, Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class RequestUrgency(str, Enum):
    normal = "normal"
    urgent = "urgent"


class RequestStatus(str, Enum):
    open = "open"
    acknowledged = "acknowledged"
    resolved = "resolved"


# ============================================================
#  共通レスポンス
# ============================================================

class MessageResponse(BaseModel):
    """汎用メッセージレスポンス"""
    message: str


class ErrorResponse(BaseModel):
    """エラーレスポンス"""
    detail: str


# ============================================================
#  Property（物件）スキーマ
# ============================================================

class PropertyBase(BaseModel):
    """物件の共通フィールド"""
    name: str = Field(..., min_length=1, max_length=100, description="物件名")
    address: str = Field(..., min_length=1, description="所在地")
    property_type: PropertyType = Field(PropertyType.owned, description="物件種別 (owned/leased)")
    structure: Optional[str] = Field(None, max_length=30, description="構造（木造・RC等）")
    built_year: Optional[int] = Field(None, ge=1900, le=2100, description="建築年")
    total_floor_area: Optional[float] = Field(None, gt=0, description="延床面積（㎡）")
    # 購入物件専用
    purchase_price: Optional[float] = Field(None, ge=0, description="購入価格（円）")
    land_price: Optional[float] = Field(None, ge=0, description="土地価格（円）")
    purchase_date: Optional[date] = Field(None, description="取得日")
    useful_life_years: Optional[int] = Field(None, ge=1, le=100, description="耐用年数（年）")
    fixed_asset_tax_annual: Optional[float] = Field(None, ge=0, description="固定資産税年額（円）")
    # 賃貸転貸物件専用
    monthly_rent_cost: Optional[float] = Field(None, ge=0, description="支払い月額賃料（円）")
    lease_start_date: Optional[date] = Field(None, description="転貸開始日")
    lease_end_date: Optional[date] = Field(None, description="転貸終了日")
    memo: Optional[str] = Field(None, description="メモ")

    @field_validator("purchase_price", "land_price", "purchase_date",
                     "useful_life_years", "fixed_asset_tax_annual", mode="before")
    @classmethod
    def owned_only_fields(cls, v):
        return v

    @model_validator(mode="after")
    def validate_type_consistency(self) -> "PropertyBase":
        if self.property_type == PropertyType.owned:
            if self.monthly_rent_cost is not None:
                raise ValueError("owned 物件に monthly_rent_cost は設定できません")
        if self.property_type == PropertyType.leased:
            if self.purchase_price is not None:
                raise ValueError("leased 物件に purchase_price は設定できません")
        return self


class PropertyCreate(PropertyBase):
    pass


class PropertyUpdate(BaseModel):
    """物件更新（PATCH: 全フィールド任意）"""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    address: Optional[str] = Field(None, min_length=1)
    property_type: Optional[PropertyType] = None
    structure: Optional[str] = Field(None, max_length=30)
    built_year: Optional[int] = Field(None, ge=1900, le=2100)
    total_floor_area: Optional[float] = Field(None, gt=0)
    purchase_price: Optional[float] = Field(None, ge=0)
    land_price: Optional[float] = Field(None, ge=0)
    purchase_date: Optional[date] = None
    useful_life_years: Optional[int] = Field(None, ge=1, le=100)
    fixed_asset_tax_annual: Optional[float] = Field(None, ge=0)
    monthly_rent_cost: Optional[float] = Field(None, ge=0)
    lease_start_date: Optional[date] = None
    lease_end_date: Optional[date] = None
    memo: Optional[str] = None
    is_active: Optional[bool] = None


class PropertyResponse(OrmBase):
    """物件レスポンス（全フィールド）"""
    id: int
    name: str
    address: str
    property_type: str
    structure: Optional[str]
    built_year: Optional[int]
    total_floor_area: Optional[float]
    purchase_price: Optional[float]
    land_price: Optional[float]
    purchase_date: Optional[date]
    useful_life_years: Optional[int]
    fixed_asset_tax_annual: Optional[float]
    monthly_rent_cost: Optional[float]
    lease_start_date: Optional[date]
    lease_end_date: Optional[date]
    memo: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime
    # 集計フィールド（ルーター側で計算・付加）
    total_rooms: Optional[int] = None
    occupied_rooms: Optional[int] = None
    occupancy_rate: Optional[float] = None
    monthly_income: Optional[float] = None

    model_config = ConfigDict(from_attributes=True)


class PropertySummary(OrmBase):
    """物件一覧用サマリー（軽量）"""
    id: int
    name: str
    address: str
    property_type: str
    is_active: bool
    total_rooms: Optional[int] = None
    occupied_rooms: Optional[int] = None
    occupancy_rate: Optional[float] = None


# ============================================================
#  Room（部屋）スキーマ
# ============================================================

class RoomBase(BaseModel):
    property_id: int = Field(..., description="物件ID")
    room_number: str = Field(..., min_length=1, max_length=20, description="部屋番号")
    room_name: Optional[str] = Field(None, max_length=50, description="部屋名")
    room_type: RoomType = Field(RoomType.private, description="部屋タイプ (private/dormitory)")
    bed_count: Optional[int] = Field(None, ge=1, description="ドミトリーのベッド数")
    capacity: Optional[int] = Field(None, ge=1, description="定員")
    floor_area: Optional[float] = Field(None, gt=0, description="床面積（㎡）")
    standard_rent: float = Field(..., ge=0, description="標準家賃（円）")
    memo: Optional[str] = Field(None, description="備考（設備・注意事項）")

    @model_validator(mode="after")
    def validate_dormitory(self) -> "RoomBase":
        if self.room_type == RoomType.dormitory and self.bed_count is None:
            raise ValueError("ドミトリー部屋には bed_count が必要です")
        return self


class RoomCreate(RoomBase):
    pass


class RoomUpdate(BaseModel):
    room_number: Optional[str] = Field(None, min_length=1, max_length=20)
    room_name: Optional[str] = Field(None, max_length=50)
    room_type: Optional[RoomType] = None
    bed_count: Optional[int] = Field(None, ge=1)
    capacity: Optional[int] = Field(None, ge=1)
    floor_area: Optional[float] = Field(None, gt=0)
    standard_rent: Optional[float] = Field(None, ge=0)
    status: Optional[RoomStatus] = None
    memo: Optional[str] = None
    is_active: Optional[bool] = None


class RoomResponse(OrmBase):
    id: int
    property_id: int
    room_number: str
    room_name: Optional[str]
    room_type: str
    bed_count: Optional[int]
    capacity: Optional[int]
    floor_area: Optional[float]
    standard_rent: float
    status: str
    memo: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime
    # 集計付加
    current_tenant_name: Optional[str] = None
    occupied_bed_count: Optional[int] = None


class RoomSummary(OrmBase):
    id: int
    property_id: int
    room_number: str
    room_type: str
    standard_rent: float
    status: str
    bed_count: Optional[int]
    occupied_bed_count: Optional[int] = None


# ============================================================
#  DormitoryBed（ドミトリーベッド）スキーマ
# ============================================================

class DormitoryBedBase(BaseModel):
    room_id: int = Field(..., description="部屋ID（ドミトリー）")
    bed_number: str = Field(..., min_length=1, max_length=20, description="ベッド番号 (A/B/1/2等)")
    memo: Optional[str] = None


class DormitoryBedCreate(DormitoryBedBase):
    pass


class DormitoryBedUpdate(BaseModel):
    bed_number: Optional[str] = Field(None, max_length=20)
    status: Optional[BedStatus] = None
    memo: Optional[str] = None


class DormitoryBedResponse(OrmBase):
    id: int
    room_id: int
    bed_number: str
    status: str
    memo: Optional[str]
    created_at: datetime
    updated_at: datetime
    # 付加
    current_tenant_name: Optional[str] = None


# ============================================================
#  Tenant（住人）スキーマ  ※ PII 保護設計
# ============================================================

class TenantBase(BaseModel):
    """住人基本情報（PII 入力フィールド）"""
    full_name: str = Field(..., min_length=1, max_length=100, description="氏名")
    full_name_kana: Optional[str] = Field(None, max_length=100, description="氏名カナ")
    birth_date: Optional[date] = Field(None, description="生年月日")
    gender: Optional[str] = Field(None, max_length=10, description="性別")
    nationality: str = Field("日本", max_length=50, description="国籍")
    phone: Optional[str] = Field(None, max_length=20, description="電話番号")
    email: Optional[str] = Field(None, max_length=100, description="メールアドレス")
    emergency_contact_name: Optional[str] = Field(None, max_length=100, description="緊急連絡先氏名")
    emergency_contact_relation: Optional[str] = Field(None, max_length=50, description="続柄")
    emergency_contact_phone: Optional[str] = Field(None, max_length=20, description="緊急連絡先電話番号")
    occupation: Optional[str] = Field(None, max_length=100, description="職業")
    memo: Optional[str] = Field(None, description="管理メモ")


class TenantCreate(TenantBase):
    pass


class TenantUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=1, max_length=100)
    full_name_kana: Optional[str] = Field(None, max_length=100)
    birth_date: Optional[date] = None
    gender: Optional[str] = Field(None, max_length=10)
    nationality: Optional[str] = Field(None, max_length=50)
    phone: Optional[str] = Field(None, max_length=20)
    email: Optional[str] = Field(None, max_length=100)
    emergency_contact_name: Optional[str] = Field(None, max_length=100)
    emergency_contact_relation: Optional[str] = Field(None, max_length=50)
    emergency_contact_phone: Optional[str] = Field(None, max_length=20)
    occupation: Optional[str] = Field(None, max_length=100)
    memo: Optional[str] = None
    status: Optional[TenantStatus] = None


class TenantResponse(OrmBase):
    """住人レスポンス（PII はマスキング済み）"""
    id: int
    full_name: str
    full_name_kana: Optional[str]
    birth_date: Optional[date]
    gender: Optional[str]
    nationality: str
    # PII マスキング: 電話番号は末尾4桁のみ表示
    phone_masked: Optional[str] = Field(None, description="電話番号（マスク済み）")
    email: Optional[str]
    emergency_contact_name: Optional[str]
    emergency_contact_relation: Optional[str]
    emergency_contact_phone_masked: Optional[str] = Field(None, description="緊急連絡先電話（マスク済み）")
    occupation: Optional[str]
    status: str
    memo: Optional[str]
    created_at: datetime
    updated_at: datetime
    # 付加
    current_room_number: Optional[str] = None
    current_property_name: Optional[str] = None
    move_in_date: Optional[date] = None


class TenantDetailResponse(TenantResponse):
    """管理者向け詳細レスポンス（マスキングなし）"""
    phone: Optional[str] = None
    emergency_contact_phone: Optional[str] = None


class TenantSummary(OrmBase):
    id: int
    full_name: str
    status: str
    current_room_number: Optional[str] = None
    current_property_name: Optional[str] = None
    move_in_date: Optional[date] = None


# ============================================================
#  Lease（契約）スキーマ
# ============================================================

class LeaseBase(BaseModel):
    tenant_id: int = Field(..., description="住人ID")
    room_id: int = Field(..., description="部屋ID")
    bed_id: Optional[int] = Field(None, description="ベッドID（ドミトリー）")
    bed_number: Optional[str] = Field(None, max_length=20, description="ベッド番号（ドミトリー）")
    move_in_date: date = Field(..., description="入居日")
    move_out_date: Optional[date] = Field(None, description="退去日")
    monthly_rent: float = Field(..., ge=0, description="月額家賃（円）")
    deposit: float = Field(0, ge=0, description="敷金（円）")
    key_money: float = Field(0, ge=0, description="礼金（円）")
    contract_type: ContractType = Field(ContractType.ordinary, description="契約種別")
    contract_years: Optional[int] = Field(None, ge=1, description="契約年数（定期借家の場合）")
    memo: Optional[str] = None

    @model_validator(mode="after")
    def validate_dates(self) -> "LeaseBase":
        if self.move_out_date and self.move_in_date >= self.move_out_date:
            raise ValueError("退去日は入居日より後の日付を設定してください")
        if self.contract_type == ContractType.fixed_term and self.contract_years is None:
            raise ValueError("定期借家契約には contract_years が必要です")
        return self


class LeaseCreate(LeaseBase):
    pass


class LeaseUpdate(BaseModel):
    move_out_date: Optional[date] = None
    monthly_rent: Optional[float] = Field(None, ge=0)
    deposit_returned: Optional[float] = Field(None, ge=0, description="返還敷金（円）")
    deposit_deduction: Optional[float] = Field(None, ge=0, description="敷金控除額（円）")
    deposit_deduction_reason: Optional[str] = None
    is_active: Optional[bool] = None
    memo: Optional[str] = None


class MoveOutRequest(BaseModel):
    """退去処理リクエスト"""
    move_out_date: date = Field(..., description="退去日")
    deposit_returned: float = Field(0, ge=0, description="返還敷金（円）")
    deposit_deduction: float = Field(0, ge=0, description="敷金控除額（円）")
    deposit_deduction_reason: Optional[str] = Field(None, description="控除理由")
    memo: Optional[str] = None


class LeaseResponse(OrmBase):
    id: int
    tenant_id: int
    room_id: int
    bed_id: Optional[int]
    bed_number: Optional[str]
    move_in_date: date
    move_out_date: Optional[date]
    monthly_rent: float
    deposit: float
    key_money: float
    deposit_returned: Optional[float]
    deposit_deduction: Optional[float]
    deposit_deduction_reason: Optional[str]
    contract_type: str
    contract_years: Optional[int]
    is_active: bool
    memo: Optional[str]
    created_at: datetime
    updated_at: datetime
    # 付加情報
    tenant_name: Optional[str] = None
    room_number: Optional[str] = None
    property_name: Optional[str] = None


# ============================================================
#  RentBilling（家賃請求）スキーマ
# ============================================================

class RentBillingCreate(BaseModel):
    lease_id: int = Field(..., description="契約ID")
    billing_year: int = Field(..., ge=2000, le=2100, description="請求年")
    billing_month: int = Field(..., ge=1, le=12, description="請求月")
    billing_amount: float = Field(..., ge=0, description="請求金額（円）")
    is_prorated: bool = Field(False, description="日割り計算フラグ")
    prorate_days: Optional[int] = Field(None, ge=1, le=31, description="日割り日数")
    due_date: date = Field(..., description="支払期限日")


class RentBillingBulkCreate(BaseModel):
    """月次一括請求生成リクエスト"""
    billing_year: int = Field(..., ge=2000, le=2100)
    billing_month: int = Field(..., ge=1, le=12)


class RentBillingUpdate(BaseModel):
    billing_amount: Optional[float] = Field(None, ge=0)
    due_date: Optional[date] = None
    status: Optional[BillingStatus] = None


class RentBillingResponse(OrmBase):
    id: int
    lease_id: int
    billing_year: int
    billing_month: int
    billing_amount: float
    is_prorated: bool
    prorate_days: Optional[int]
    due_date: date
    status: str
    paid_amount: float
    created_at: datetime
    updated_at: datetime
    # 付加情報
    tenant_name: Optional[str] = None
    room_number: Optional[str] = None
    property_name: Optional[str] = None
    is_overdue: Optional[bool] = None
    unpaid_amount: Optional[float] = None


class UnpaidAlertResponse(BaseModel):
    """未払いアラート"""
    billing_id: int
    lease_id: int
    tenant_id: int
    tenant_name: str
    room_number: str
    property_name: str
    billing_year: int
    billing_month: int
    billing_amount: float
    paid_amount: float
    unpaid_amount: float
    due_date: date
    overdue_days: int
    status: str


# ============================================================
#  RentPayment（入金記録）スキーマ
# ============================================================

class RentPaymentCreate(BaseModel):
    billing_id: int = Field(..., description="請求ID")
    payment_date: date = Field(..., description="入金日")
    amount: float = Field(..., gt=0, description="入金額（円）")
    payment_method: PaymentMethod = Field(PaymentMethod.transfer, description="支払い方法")
    transfer_name: Optional[str] = Field(None, max_length=100, description="振込名義人")
    memo: Optional[str] = None


class RentPaymentResponse(OrmBase):
    id: int
    billing_id: int
    payment_date: date
    amount: float
    payment_method: str
    transfer_name: Optional[str]
    memo: Optional[str]
    is_cancelled: bool
    created_at: datetime


class RentPaymentCancelRequest(BaseModel):
    """入金取消リクエスト（物理削除禁止）"""
    reason: str = Field(..., min_length=1, description="取消理由")


# ============================================================
#  Expense（経費）スキーマ
# ============================================================

class ExpenseBase(BaseModel):
    property_id: Optional[int] = Field(None, description="物件ID（NULL=共通経費）")
    expense_date: date = Field(..., description="経費発生日")
    category: ExpenseCategory = Field(..., description="経費カテゴリ")
    utility_type: Optional[str] = Field(None, max_length=20, description="水道光熱費の種別")
    amount: float = Field(..., gt=0, description="金額（円）")
    description: Optional[str] = Field(None, max_length=255, description="摘要")
    receipt_path: Optional[str] = Field(None, max_length=255, description="領収書ファイルパス")


class ExpenseCreate(ExpenseBase):
    pass


class ExpenseUpdate(BaseModel):
    expense_date: Optional[date] = None
    category: Optional[ExpenseCategory] = None
    utility_type: Optional[str] = Field(None, max_length=20)
    amount: Optional[float] = Field(None, gt=0)
    description: Optional[str] = Field(None, max_length=255)
    receipt_path: Optional[str] = Field(None, max_length=255)
    is_active: Optional[bool] = None


class ExpenseResponse(OrmBase):
    id: int
    property_id: Optional[int]
    expense_date: date
    category: str
    utility_type: Optional[str]
    amount: float
    description: Optional[str]
    receipt_path: Optional[str]
    is_depreciation: bool
    fiscal_year: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
    # 付加
    property_name: Optional[str] = None
    category_label: Optional[str] = None


# ============================================================
#  DepreciationSchedule（減価償却スケジュール）スキーマ
# ============================================================

class DepreciationScheduleResponse(OrmBase):
    id: int
    property_id: int
    fiscal_year: int
    depreciation_amount: float
    book_value_start: float
    book_value_end: float
    is_final_year: bool
    is_booked: bool
    created_at: datetime
    # 付加
    property_name: Optional[str] = None


class DepreciationCalculateRequest(BaseModel):
    """減価償却計算リクエスト（新規物件登録時に一括生成）"""
    property_id: int
    start_fiscal_year: Optional[int] = Field(None, description="開始年度（省略時は取得年）")


# ============================================================
#  Finance Summary（収支サマリー）スキーマ
# ============================================================

class FinanceSummaryResponse(BaseModel):
    """確定申告用収支サマリー"""
    fiscal_year: int
    # 収入
    total_rent_income: float
    # 経費合計
    total_expenses: float
    # カテゴリ別経費
    expense_by_category: Dict[str, float]
    # 不動産所得 = 収入 - 経費
    net_income: float
    # 詳細
    total_depreciation: float
    total_repair: float
    total_management_fee: float
    total_insurance: float
    total_property_tax: float
    total_utilities: float
    total_other_expenses: float


class TaxSummaryResponse(BaseModel):
    """確定申告用データ（CSV エクスポート用）"""
    fiscal_year: int
    income_details: List[Dict[str, Any]]
    expense_details: List[Dict[str, Any]]
    summary: FinanceSummaryResponse


# ============================================================
#  ConsumableItem（消耗品マスター）スキーマ
# ============================================================

class ConsumableItemBase(BaseModel):
    property_id: int = Field(..., description="物件ID")
    name: str = Field(..., min_length=1, max_length=100, description="品目名")
    category: ConsumableCategory = Field(..., description="カテゴリ")
    unit: str = Field("個", max_length=20, description="単位")
    reorder_point: Optional[int] = Field(None, ge=0, description="補充目安数量")
    current_stock: int = Field(0, ge=0, description="現在庫数")
    memo: Optional[str] = None


class ConsumableItemCreate(ConsumableItemBase):
    pass


class ConsumableItemUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    category: Optional[ConsumableCategory] = None
    unit: Optional[str] = Field(None, max_length=20)
    reorder_point: Optional[int] = Field(None, ge=0)
    current_stock: Optional[int] = Field(None, ge=0)
    memo: Optional[str] = None
    is_active: Optional[bool] = None


class ConsumableItemResponse(OrmBase):
    id: int
    property_id: int
    name: str
    category: str
    unit: str
    reorder_point: Optional[int]
    current_stock: int
    memo: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime
    # 付加
    property_name: Optional[str] = None
    needs_reorder: Optional[bool] = None
    avg_monthly_usage: Optional[float] = None
    days_until_reorder: Optional[int] = None


# ============================================================
#  ConsumableReport（購入報告）スキーマ
# ============================================================

class ConsumableReportBase(BaseModel):
    item_id: int = Field(..., description="消耗品マスターID")
    tenant_id: int = Field(..., description="報告住人ID")
    quantity: int = Field(..., ge=1, description="購入数量")
    unit_price: float = Field(..., ge=0, description="単価（円）")
    total_price: float = Field(..., ge=0, description="合計金額（円）")
    purchase_date: date = Field(..., description="購入日")
    memo: Optional[str] = None
    receipt_note: Optional[str] = Field(None, max_length=255, description="領収書メモ")

    @model_validator(mode="after")
    def validate_total(self) -> "ConsumableReportBase":
        expected = round(self.quantity * self.unit_price, 2)
        if abs(expected - self.total_price) > 1:
            raise ValueError(f"合計金額が一致しません（期待値: {expected}円）")
        return self


class ConsumableReportCreate(ConsumableReportBase):
    pass


class ConsumableReportUpdate(BaseModel):
    status: Optional[ReportStatus] = None
    memo: Optional[str] = None


class ConsumableReportResponse(OrmBase):
    id: int
    item_id: int
    tenant_id: int
    quantity: int
    unit_price: float
    total_price: float
    purchase_date: date
    status: str
    memo: Optional[str]
    receipt_note: Optional[str]
    created_at: datetime
    updated_at: datetime
    # 付加
    item_name: Optional[str] = None
    tenant_name: Optional[str] = None
    property_name: Optional[str] = None


# ============================================================
#  ConsumableRequest（補充リクエスト）スキーマ
# ============================================================

class ConsumableRequestBase(BaseModel):
    item_id: int = Field(..., description="消耗品マスターID")
    tenant_id: int = Field(..., description="リクエスト住人ID")
    urgency: RequestUrgency = Field(RequestUrgency.normal, description="緊急度")
    memo: Optional[str] = None


class ConsumableRequestCreate(ConsumableRequestBase):
    pass


class ConsumableRequestUpdate(BaseModel):
    urgency: Optional[RequestUrgency] = None
    status: Optional[RequestStatus] = None
    memo: Optional[str] = None


class ConsumableRequestResponse(OrmBase):
    id: int
    item_id: int
    tenant_id: int
    urgency: str
    status: str
    memo: Optional[str]
    created_at: datetime
    updated_at: datetime
    # 付加
    item_name: Optional[str] = None
    tenant_name: Optional[str] = None
    property_name: Optional[str] = None


# ============================================================
#  消耗品分析スキーマ
# ============================================================

class ConsumableAnalytics(BaseModel):
    """消耗品消費ペース分析（管理者向け）"""
    item_id: int
    item_name: str
    property_name: str
    category: str
    unit: str
    current_stock: int
    reorder_point: Optional[int]
    avg_monthly_usage: float
    avg_monthly_cost: float
    days_until_reorder: Optional[int]
    total_reports: int
    total_cost_ytd: float   # 今年度合計費用


class ConsumptionTrend(BaseModel):
    """月次消費トレンド"""
    year: int
    month: int
    quantity: float
    total_cost: float


class ItemAnalyticsResponse(BaseModel):
    """品目別分析レスポンス"""
    item: ConsumableItemResponse
    analytics: ConsumableAnalytics
    monthly_trend: List[ConsumptionTrend]


# ============================================================
#  ElectricityBill（電気代）スキーマ
# ============================================================

class ElectricityBillBase(BaseModel):
    property_id: int = Field(..., description="物件ID")
    billing_year: int = Field(..., ge=2000, le=2100, description="請求年")
    billing_month: int = Field(..., ge=1, le=12, description="請求月")
    amount: float = Field(..., ge=0, description="電気代（円）")
    period_from: Optional[date] = Field(None, description="使用期間開始")
    period_to: Optional[date] = Field(None, description="使用期間終了")
    usage_kwh: Optional[float] = Field(None, ge=0, description="使用量（kWh）")
    tenant_count: Optional[int] = Field(None, ge=0, description="当時の住人数")
    memo: Optional[str] = None


class ElectricityBillCreate(ElectricityBillBase):
    pass


class ElectricityBillUpdate(BaseModel):
    amount: Optional[float] = Field(None, ge=0)
    period_from: Optional[date] = None
    period_to: Optional[date] = None
    usage_kwh: Optional[float] = Field(None, ge=0)
    tenant_count: Optional[int] = Field(None, ge=0)
    memo: Optional[str] = None


class ElectricityBillResponse(OrmBase):
    id: int
    property_id: int
    billing_year: int
    billing_month: int
    amount: float
    period_from: Optional[date]
    period_to: Optional[date]
    usage_kwh: Optional[float]
    tenant_count: Optional[int]
    memo: Optional[str]
    created_at: datetime
    updated_at: datetime
    # 付加
    property_name: Optional[str] = None
    cost_per_tenant: Optional[float] = None


class ElectricityAnalyticsResponse(BaseModel):
    """電気代分析レスポンス（物件ごと）"""
    property_id: int
    property_name: str
    year: int
    monthly_data: List[ElectricityBillResponse]
    annual_total: float
    annual_avg: float
    yoy_change_rate: Optional[float] = None    # 前年比（%）
    avg_cost_per_tenant: Optional[float] = None


# ============================================================
#  Dashboard スキーマ
# ============================================================

class OccupancyStats(BaseModel):
    """稼働率統計"""
    total_rooms: int
    occupied_rooms: int
    vacant_rooms: int
    occupancy_rate: float
    total_beds: int
    occupied_beds: int
    vacant_beds: int


class IncomeStats(BaseModel):
    """収入統計（当月）"""
    billing_year: int
    billing_month: int
    total_billed: float
    total_paid: float
    total_unpaid: float
    paid_rate: float
    overdue_count: int


class DashboardResponse(BaseModel):
    """ダッシュボードサマリー"""
    occupancy: OccupancyStats
    income: IncomeStats
    recent_unpaid: List[UnpaidAlertResponse]
    consumable_alerts: List[ConsumableItemResponse]   # 補充が必要な品目
    total_properties: int
    active_tenants: int


# ============================================================
#  Auth スキーマ
# ============================================================

class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=8, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="有効期限（秒）")


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=8, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)

    @model_validator(mode="after")
    def passwords_match(self) -> "PasswordChangeRequest":
        if self.new_password != self.confirm_password:
            raise ValueError("新しいパスワードと確認用パスワードが一致しません")
        return self


# ============================================================
#  SystemConfig スキーマ
# ============================================================

class SystemConfigResponse(OrmBase):
    id: int
    config_key: str
    config_value: Optional[str]
    description: Optional[str]
    updated_at: datetime


class SystemConfigUpdate(BaseModel):
    config_value: Optional[str] = None


# ============================================================
#  AuditLog スキーマ
# ============================================================

class AuditLogResponse(OrmBase):
    id: int
    action_type: str
    entity_type: str
    entity_id: Optional[int]
    changed_fields: Optional[str]
    old_values: Optional[str]
    new_values: Optional[str]
    ip_address: Optional[str]
    created_at: datetime


class AuditLogListResponse(BaseModel):
    total: int
    items: List[AuditLogResponse]


# ============================================================
#  ページネーション
# ============================================================

class PaginationMeta(BaseModel):
    total: int
    page: int
    per_page: int
    total_pages: int


class PropertyListResponse(BaseModel):
    meta: PaginationMeta
    items: List[PropertyResponse]


class RoomListResponse(BaseModel):
    meta: PaginationMeta
    items: List[RoomResponse]


class TenantListResponse(BaseModel):
    meta: PaginationMeta
    items: List[TenantSummary]


class RentBillingListResponse(BaseModel):
    meta: PaginationMeta
    items: List[RentBillingResponse]


class ExpenseListResponse(BaseModel):
    meta: PaginationMeta
    items: List[ExpenseResponse]


class ConsumableItemListResponse(BaseModel):
    meta: PaginationMeta
    items: List[ConsumableItemResponse]
