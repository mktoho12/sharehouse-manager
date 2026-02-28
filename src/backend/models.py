"""
models.py — SQLAlchemy ORM モデル定義

設計方針:
  - SQLAlchemy 2.x の Mapped[] 型アノテーション使用
  - DB 層（ORM）と API 層（Pydantic schemas.py）を明確分離
  - 個人情報フィールド（電話番号・緊急連絡先）はアプリ層で秘匿
  - 全テーブルに created_at / updated_at を持つ
  - 論理削除（is_active / is_cancelled）を採用
  - ドミトリー対応: DormitoryBed テーブル
  - 消耗品管理: ConsumableItem / ConsumableReport / ConsumableRequest テーブル
  - 電気代分析: ElectricityBill テーブル

テーブル作成順（外部キー依存順）:
  1. admin_users, system_configs, audit_logs（独立）
  2. properties（親テーブル）
  3. consumable_items（独立マスター）
  4. rooms, expenses, depreciation_schedules（properties 子）
  5. tenants（独立）
  6. leases（rooms + tenants 子）
  7. rent_billings（leases 子）
  8. rent_payments（rent_billings 子）
  9. dormitory_beds（rooms 子）
  10. consumable_reports, consumable_requests, electricity_bills
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.backend.database import Base


# ============================================================
#  AdminUser — 管理者認証（シングルトン: id=1 固定）
# ============================================================
class AdminUser(Base):
    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # ブルートフォース対策
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    # セッション管理
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    # 監査タイムスタンプ
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )


# ============================================================
#  SystemConfig — システム設定 (Key-Value)
# ============================================================
class SystemConfig(Base):
    __tablename__ = "system_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    config_key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    config_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )


# ============================================================
#  AuditLog — 監査ログ（追記専用）
# ============================================================
class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # アクション分類: view|create|update|delete|export|login|logout
    action_type: Mapped[str] = mapped_column(String(20), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # 変更内容（JSON 文字列、機密情報を除く）
    changed_fields: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    old_values: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    new_values: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # 操作元情報
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    # 追記専用タイムスタンプ（UPDATE/DELETE 禁止）
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )


# ============================================================
#  Property — 物件
#   - owned: 購入物件（減価償却計算あり）
#   - leased: 賃貸転貸物件（支払い家賃あり）
# ============================================================
class Property(Base):
    __tablename__ = "properties"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 基本情報
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    # owned / leased
    property_type: Mapped[str] = mapped_column(String(20), nullable=False, default="owned")
    # 建物情報
    structure: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    built_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_floor_area: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2), nullable=True)
    # 購入物件専用
    purchase_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    land_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    purchase_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    useful_life_years: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    fixed_asset_tax_annual: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    # 賃貸転貸物件専用
    monthly_rent_cost: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    lease_start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    lease_end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    # メモ
    memo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # 論理削除（売却・解約済みは 0）
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # タイムスタンプ
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    rooms: Mapped[List["Room"]] = relationship(
        "Room", back_populates="property_rel", lazy="select"
    )
    expenses: Mapped[List["Expense"]] = relationship(
        "Expense", back_populates="property_rel", lazy="select"
    )
    depreciation_schedules: Mapped[List["DepreciationSchedule"]] = relationship(
        "DepreciationSchedule", back_populates="property_rel", lazy="select"
    )
    consumable_items: Mapped[List["ConsumableItem"]] = relationship(
        "ConsumableItem", back_populates="property_rel", lazy="select"
    )
    electricity_bills: Mapped[List["ElectricityBill"]] = relationship(
        "ElectricityBill", back_populates="property_rel", lazy="select"
    )


# ============================================================
#  Room — 部屋
#   - room_type: private（個室）/ dormitory（ドミトリー）
#   - status: vacant / partial（一部空き）/ occupied / maintenance
# ============================================================
class Room(Base):
    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False
    )
    # 部屋識別情報
    room_number: Mapped[str] = mapped_column(String(20), nullable=False)
    room_name: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    # 部屋タイプ（v5.0 追加）
    room_type: Mapped[str] = mapped_column(String(20), nullable=False, default="private")
    bed_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    capacity: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # 物件仕様
    floor_area: Mapped[Optional[Decimal]] = mapped_column(Numeric(6, 2), nullable=True)
    standard_rent: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    # 入居状況（Lease テーブルと整合性を保つ）
    status: Mapped[str] = mapped_column(String(20), default="vacant", nullable=False)
    # セキュリティ情報（表示時はマスキング対応）
    key_number: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    # メモ（設備・注意事項）
    memo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # 論理削除フラグ
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # タイムスタンプ
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # 同一物件内で room_number はユニーク（active のもののみ）
    __table_args__ = (
        UniqueConstraint("property_id", "room_number", name="uq_room_property_number"),
    )

    # Relationships
    property_rel: Mapped["Property"] = relationship("Property", back_populates="rooms")
    leases: Mapped[List["Lease"]] = relationship(
        "Lease", back_populates="room", lazy="select"
    )
    dormitory_beds: Mapped[List["DormitoryBed"]] = relationship(
        "DormitoryBed", back_populates="room", lazy="select"
    )

    @property
    def masked_key_number(self) -> Optional[str]:
        """鍵番号を末尾2桁のみ表示"""
        if self.key_number and len(self.key_number) > 2:
            return "****" + self.key_number[-2:]
        return self.key_number

    @property
    def property(self) -> Optional["Property"]:
        """property_rel の別名（下位互換）"""
        return self.property_rel


# ============================================================
#  DormitoryBed — ドミトリーベッド
# ============================================================
class DormitoryBed(Base):
    """ドミトリー部屋の個別ベッド管理"""
    __tablename__ = "dormitory_beds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("rooms.id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False
    )
    # A, B, C または 1, 2, 3 等
    bed_number: Mapped[str] = mapped_column(String(20), nullable=False)
    # vacant / occupied / maintenance
    status: Mapped[str] = mapped_column(String(20), default="vacant", nullable=False)
    memo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # タイムスタンプ
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("room_id", "bed_number", name="uq_bed_room_number"),
    )

    # Relationships
    room: Mapped["Room"] = relationship("Room", back_populates="dormitory_beds")


# ============================================================
#  Tenant — 住人（個人情報保護法対象エンティティ）
# ============================================================
class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 基本情報（PII）
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    full_name_kana: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    birth_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    gender: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    nationality: Mapped[str] = mapped_column(String(50), nullable=False, default="日本")
    # 連絡先（PII）
    phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    # 緊急連絡先（PII）
    emergency_contact_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    emergency_contact_relation: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    emergency_contact_phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    # 職業（任意）
    occupation: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    # 在籍状況: active / moved_out
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    # 管理メモ（個人情報保護法の観点から最小限に）
    memo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # タイムスタンプ
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # 物理削除禁止（民法 消滅時効・個人情報保護法 安全管理措置対応）
    # 退去後 5 年以上保持（安全管理措置）

    # Relationships
    leases: Mapped[List["Lease"]] = relationship(
        "Lease", back_populates="tenant", lazy="select"
    )
    consumable_reports: Mapped[List["ConsumableReport"]] = relationship(
        "ConsumableReport", back_populates="tenant", lazy="select"
    )
    consumable_requests: Mapped[List["ConsumableRequest"]] = relationship(
        "ConsumableRequest", back_populates="tenant", lazy="select"
    )

    @property
    def is_active(self) -> bool:
        """active ステータスと互換性を保つプロパティ"""
        return self.status == "active"

    @property
    def current_lease(self) -> Optional["Lease"]:
        """現在有効なリース契約を返す"""
        return next((l for l in self.leases if l.is_active), None)


# ============================================================
#  Lease — 賃貸契約
#   - 1住人 × 1部屋の 1 期間 = 1 レコード
#   - ドミトリーの場合は bed_id を設定
# ============================================================
class Lease(Base):
    __tablename__ = "leases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 住人・部屋への外部キー
    tenant_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("tenants.id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False
    )
    room_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("rooms.id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False
    )
    # ドミトリーのベッド（オプション）
    bed_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("dormitory_beds.id"), nullable=True
    )
    # 入退去日
    move_in_date: Mapped[date] = mapped_column(Date, nullable=False)
    move_out_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    # 契約条件
    monthly_rent: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    deposit: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    key_money: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    # 退去時敷金精算
    deposit_returned: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    deposit_deduction: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    deposit_deduction_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # ドミトリーのベッド番号（v5.0 追加）
    bed_number: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    # 契約種別（固定期間 / 普通借家）
    contract_type: Mapped[str] = mapped_column(String(20), default="ordinary", nullable=False)
    contract_years: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # 在籍フラグ（退去処理で 0 に更新）
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # メモ
    memo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # タイムスタンプ
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="leases")
    room: Mapped["Room"] = relationship("Room", back_populates="leases")
    bed: Mapped[Optional["DormitoryBed"]] = relationship("DormitoryBed")
    rent_billings: Mapped[List["RentBilling"]] = relationship(
        "RentBilling", back_populates="lease", lazy="select"
    )


# ============================================================
#  RentBilling — 家賃請求（月次）
# ============================================================
class RentBilling(Base):
    __tablename__ = "rent_billings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lease_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leases.id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False
    )
    billing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    billing_month: Mapped[int] = mapped_column(Integer, nullable=False)
    billing_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    # 日割り計算
    is_prorated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    prorate_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # 支払い期限日（system_configs.rent_due_day から計算）
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    # unpaid / partial / paid
    status: Mapped[str] = mapped_column(String(20), default="unpaid", nullable=False)
    # 入金済み合計額（rent_payments 集計）
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    # タイムスタンプ
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("lease_id", "billing_year", "billing_month", name="uq_billing_period"),
    )

    # Relationships
    lease: Mapped["Lease"] = relationship("Lease", back_populates="rent_billings")
    payments: Mapped[List["RentPayment"]] = relationship(
        "RentPayment", back_populates="billing", lazy="select"
    )

    @property
    def is_overdue(self) -> bool:
        return self.status != "paid" and date.today() > self.due_date


# ============================================================
#  RentPayment — 入金記録（修正は削除+再登録）
# ============================================================
class RentPayment(Base):
    __tablename__ = "rent_payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    billing_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("rent_billings.id", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False
    )
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    # transfer（銀行振込）/ cash / other
    payment_method: Mapped[str] = mapped_column(String(30), default="transfer", nullable=False)
    transfer_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    memo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # 取消フラグ（所得税法上の帳簿類保存義務 7 年のため物理削除なし）
    is_cancelled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # 追記専用タイムスタンプ（修正は削除+再登録）
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    # Relationships
    billing: Mapped["RentBilling"] = relationship("RentBilling", back_populates="payments")


# ============================================================
#  Expense — 経費
# ============================================================
class Expense(Base):
    __tablename__ = "expenses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # property_id=NULL は複数物件共通経費
    property_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("properties.id"), nullable=True
    )
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    # カテゴリ: depreciation/repair/management_fee/insurance/property_tax/
    #           utilities/advertising/loan_interest/lease_cost/consumables/misc
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    # utilities のサブ分類（電気/ガス/水道等）
    utility_type: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    receipt_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # 減価償却費の自動計上フラグ
    is_depreciation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # 確定申告区分（expense_date の年）
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    # 論理削除（7年保持義務）
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # タイムスタンプ
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    property_rel: Mapped[Optional["Property"]] = relationship(
        "Property", back_populates="expenses"
    )

    # 日本語カテゴリラベル
    _CATEGORY_LABELS: dict = {
        "depreciation": "減価償却費",
        "repair": "修繕費",
        "management_fee": "管理費",
        "insurance": "損害保険料",
        "property_tax": "固定資産税",
        "utilities": "水道光熱費",
        "advertising": "広告費",
        "loan_interest": "借入金利子",
        "lease_cost": "賃借料",
        "consumables": "消耗品費",
        "misc": "雑費",
    }

    @property
    def category_label(self) -> str:
        return self._CATEGORY_LABELS.get(self.category, self.category)


# ============================================================
#  DepreciationSchedule — 減価償却スケジュール
# ============================================================
class DepreciationSchedule(Base):
    __tablename__ = "depreciation_schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id"), nullable=False
    )
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    depreciation_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    book_value_start: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    book_value_end: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    is_final_year: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # 計上済みフラグ（Expense に登録済み）
    is_booked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # 追記専用タイムスタンプ
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("property_id", "fiscal_year", name="uq_depreciation_period"),
    )

    # Relationships
    property_rel: Mapped["Property"] = relationship(
        "Property", back_populates="depreciation_schedules"
    )


# ============================================================
#  ConsumableItem — 消耗品マスター（物件ごと）
# ============================================================
class ConsumableItem(Base):
    """消耗品マスター（物件ごとに管理する消耗品の種類）"""
    __tablename__ = "consumable_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)  # トイレットペーパー等
    # sanitary / cleaning / kitchen / other
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False, default="個")
    # 補充目安（在庫がこの数量を下回ったら補充アラート）
    reorder_point: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    current_stock: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    memo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # タイムスタンプ
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    property_rel: Mapped["Property"] = relationship(
        "Property", back_populates="consumable_items"
    )
    reports: Mapped[List["ConsumableReport"]] = relationship(
        "ConsumableReport", back_populates="item", lazy="select"
    )
    requests: Mapped[List["ConsumableRequest"]] = relationship(
        "ConsumableRequest", back_populates="item", lazy="select"
    )


# ============================================================
#  ConsumableReport — 消耗品購入報告（住人向け）
# ============================================================
class ConsumableReport(Base):
    """住人が消耗品を購入した際の報告"""
    __tablename__ = "consumable_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("consumable_items.id"), nullable=False
    )
    tenant_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("tenants.id"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    total_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    purchase_date: Mapped[date] = mapped_column(Date, nullable=False)
    # pending / approved / rejected
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    memo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    receipt_note: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # タイムスタンプ
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    item: Mapped["ConsumableItem"] = relationship("ConsumableItem", back_populates="reports")
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="consumable_reports")


# ============================================================
#  ConsumableRequest — 消耗品補充リクエスト（住人向け）
# ============================================================
class ConsumableRequest(Base):
    """住人が消耗品の補充をリクエストする"""
    __tablename__ = "consumable_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("consumable_items.id"), nullable=False
    )
    tenant_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("tenants.id"), nullable=False
    )
    # urgent / normal
    urgency: Mapped[str] = mapped_column(String(20), default="normal", nullable=False)
    # open / acknowledged / resolved
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False)
    memo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # タイムスタンプ
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    item: Mapped["ConsumableItem"] = relationship("ConsumableItem", back_populates="requests")
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="consumable_requests")


# ============================================================
#  ElectricityBill — 電気代記録（物件ごと月次）
# ============================================================
class ElectricityBill(Base):
    """物件ごとの電気代記録（管理者向け分析用）"""
    __tablename__ = "electricity_bills"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    property_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("properties.id"), nullable=False
    )
    billing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    billing_month: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    # 請求対象期間
    period_from: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    period_to: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    # 使用量 (kWh)
    usage_kwh: Mapped[Optional[Decimal]] = mapped_column(Numeric(8, 2), nullable=True)
    # 当時の在籍住人数
    tenant_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    memo: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # タイムスタンプ
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("property_id", "billing_year", "billing_month", name="uq_electricity_period"),
    )

    # Relationships
    property_rel: Mapped["Property"] = relationship(
        "Property", back_populates="electricity_bills"
    )
