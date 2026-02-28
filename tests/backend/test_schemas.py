"""
tests/backend/test_schemas.py — Pydantic スキーマのバリデーションテスト

テスト対象:
  - PropertyCreate / PropertyUpdate / PropertyResponse
  - RoomCreate / RoomUpdate
  - TenantCreate / TenantUpdate
  - LeaseCreate / LeaseResponse
  - RentPaymentCreate / GenerateBillingRequest
  - ExpenseCreate / ExpenseUpdate
  - PasswordChangeRequest / LoginRequest

テスト方針:
  - 正常系: 必須フィールド、デフォルト値
  - 異常系: バリデーションエラー（ValidationError）
  - 境界値: min_length, ge, le 等の境界
"""

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError


# ============================================================
#  PropertyCreate スキーマ
# ============================================================

class TestPropertyCreateSchema:
    """物件作成スキーマのバリデーション"""

    def test_valid_owned_property(self):
        """owned 物件の正常な入力"""
        from src.backend.schemas import PropertyCreate

        schema = PropertyCreate(
            name="テスト物件",
            address="東京都渋谷区1-1-1",
            property_type="owned",
            purchase_price=20000000,
            land_price=5000000,
            building_price=15000000,
            purchase_date=date(2020, 4, 1),
            useful_life_years=22,
            structure="wood",
        )
        assert schema.name == "テスト物件"
        assert schema.property_type == "owned"
        assert schema.purchase_price == 20000000

    def test_valid_leased_property(self):
        """leased 物件の正常な入力"""
        from src.backend.schemas import PropertyCreate

        schema = PropertyCreate(
            name="転貸物件",
            address="大阪府大阪市1-1-1",
            property_type="leased",
            lease_monthly_cost=200000,
        )
        assert schema.property_type == "leased"
        assert schema.lease_monthly_cost == 200000

    def test_invalid_property_type(self):
        """不正な property_type は ValidationError"""
        from src.backend.schemas import PropertyCreate

        with pytest.raises(ValidationError) as exc_info:
            PropertyCreate(
                name="テスト",
                address="東京都",
                property_type="invalid_type",
            )
        errors = exc_info.value.errors()
        assert any("property_type" in str(e) for e in errors)

    def test_missing_name_raises_error(self):
        """name 必須フィールドが欠けると ValidationError"""
        from src.backend.schemas import PropertyCreate

        with pytest.raises(ValidationError):
            PropertyCreate(
                address="東京都渋谷区1-1-1",
                property_type="owned",
            )

    def test_missing_address_raises_error(self):
        """address 必須フィールドが欠けると ValidationError"""
        from src.backend.schemas import PropertyCreate

        with pytest.raises(ValidationError):
            PropertyCreate(
                name="テスト物件",
                property_type="owned",
            )

    def test_negative_purchase_price(self):
        """負の purchase_price は ValidationError"""
        from src.backend.schemas import PropertyCreate

        with pytest.raises(ValidationError):
            PropertyCreate(
                name="テスト",
                address="東京都",
                property_type="owned",
                purchase_price=-1,
            )

    def test_zero_purchase_price_allowed(self):
        """purchase_price = 0 は許可"""
        from src.backend.schemas import PropertyCreate

        schema = PropertyCreate(
            name="テスト",
            address="東京都",
            property_type="owned",
            purchase_price=0,
        )
        assert schema.purchase_price == 0

    def test_useful_life_years_boundary_min(self):
        """useful_life_years の下限 (1) は有効"""
        from src.backend.schemas import PropertyCreate

        schema = PropertyCreate(
            name="テスト",
            address="東京都",
            property_type="owned",
            useful_life_years=1,
        )
        assert schema.useful_life_years == 1

    def test_useful_life_years_boundary_max(self):
        """useful_life_years の上限 (65) は有効"""
        from src.backend.schemas import PropertyCreate

        schema = PropertyCreate(
            name="テスト",
            address="東京都",
            property_type="owned",
            useful_life_years=65,
        )
        assert schema.useful_life_years == 65

    def test_useful_life_years_out_of_range(self):
        """useful_life_years = 0 は ValidationError"""
        from src.backend.schemas import PropertyCreate

        with pytest.raises(ValidationError):
            PropertyCreate(
                name="テスト",
                address="東京都",
                property_type="owned",
                useful_life_years=0,
            )

    def test_optional_fields_default_none(self):
        """Optional フィールドのデフォルトは None"""
        from src.backend.schemas import PropertyCreate

        schema = PropertyCreate(
            name="テスト",
            address="東京都",
        )
        assert schema.purchase_price is None
        assert schema.land_price is None
        assert schema.memo is None

    def test_default_property_type_is_owned(self):
        """property_type のデフォルトは 'owned'"""
        from src.backend.schemas import PropertyCreate

        schema = PropertyCreate(name="テスト", address="東京都")
        assert schema.property_type == "owned"


# ============================================================
#  RoomCreate スキーマ
# ============================================================

class TestRoomCreateSchema:
    """部屋作成スキーマのバリデーション"""

    def test_valid_standard_room(self):
        """通常部屋の正常な入力"""
        from src.backend.schemas import RoomCreate

        schema = RoomCreate(
            room_number="101",
            standard_rent=60000,
            room_type="standard",
            capacity=1,
        )
        assert schema.room_number == "101"
        assert schema.standard_rent == 60000

    def test_valid_dormitory_room(self):
        """ドミトリー部屋の正常な入力"""
        from src.backend.schemas import RoomCreate

        schema = RoomCreate(
            room_number="201",
            standard_rent=30000,
            room_type="dormitory",
            capacity=4,
        )
        assert schema.room_type == "dormitory"
        assert schema.capacity == 4

    def test_standard_rent_zero_allowed(self):
        """standard_rent = 0 は許可（フリースペース等）"""
        from src.backend.schemas import RoomCreate

        schema = RoomCreate(
            room_number="001",
            standard_rent=0,
        )
        assert schema.standard_rent == 0

    def test_capacity_boundary_min(self):
        """capacity の下限 (1) は有効"""
        from src.backend.schemas import RoomCreate

        schema = RoomCreate(room_number="001", standard_rent=50000, capacity=1)
        assert schema.capacity == 1

    def test_capacity_boundary_max(self):
        """capacity の上限 (50) は有効"""
        from src.backend.schemas import RoomCreate

        schema = RoomCreate(room_number="001", standard_rent=50000, capacity=50)
        assert schema.capacity == 50

    def test_capacity_below_min(self):
        """capacity = 0 は ValidationError"""
        from src.backend.schemas import RoomCreate

        with pytest.raises(ValidationError):
            RoomCreate(room_number="001", standard_rent=50000, capacity=0)

    def test_capacity_above_max(self):
        """capacity = 51 は ValidationError"""
        from src.backend.schemas import RoomCreate

        with pytest.raises(ValidationError):
            RoomCreate(room_number="001", standard_rent=50000, capacity=51)

    def test_invalid_room_type(self):
        """不正な room_type は ValidationError"""
        from src.backend.schemas import RoomCreate

        with pytest.raises(ValidationError):
            RoomCreate(
                room_number="001",
                standard_rent=50000,
                room_type="invalid",
            )

    def test_default_room_type_standard(self):
        """room_type のデフォルトは 'standard'"""
        from src.backend.schemas import RoomCreate

        schema = RoomCreate(room_number="001", standard_rent=50000)
        assert schema.room_type == "standard"

    def test_default_capacity_is_one(self):
        """capacity のデフォルトは 1"""
        from src.backend.schemas import RoomCreate

        schema = RoomCreate(room_number="001", standard_rent=50000)
        assert schema.capacity == 1

    def test_floor_area_positive(self):
        """floor_area は正数のみ"""
        from src.backend.schemas import RoomCreate

        with pytest.raises(ValidationError):
            RoomCreate(
                room_number="001",
                standard_rent=50000,
                floor_area=0.0,  # gt=0 なので 0 は NG
            )


# ============================================================
#  TenantCreate スキーマ
# ============================================================

class TestTenantCreateSchema:
    """住人作成スキーマのバリデーション"""

    def test_valid_tenant(self):
        """正常な住人データ"""
        from src.backend.schemas import TenantCreate

        schema = TenantCreate(
            full_name="田中太郎",
            email="tanaka@example.com",
            room_id=1,
            move_in_date=date(2024, 4, 1),
            monthly_rent=60000,
        )
        assert schema.full_name == "田中太郎"
        assert schema.monthly_rent == 60000

    def test_invalid_email(self):
        """不正なメールアドレスは ValidationError"""
        from src.backend.schemas import TenantCreate

        with pytest.raises(ValidationError):
            TenantCreate(
                full_name="田中太郎",
                email="not-an-email",
                room_id=1,
                move_in_date=date(2024, 4, 1),
                monthly_rent=60000,
            )

    def test_valid_no_email(self):
        """メールアドレスなしは許可"""
        from src.backend.schemas import TenantCreate

        schema = TenantCreate(
            full_name="田中太郎",
            room_id=1,
            move_in_date=date(2024, 4, 1),
            monthly_rent=60000,
        )
        assert schema.email is None

    def test_invalid_contract_type(self):
        """不正な contract_type は ValidationError"""
        from src.backend.schemas import TenantCreate

        with pytest.raises(ValidationError):
            TenantCreate(
                full_name="田中太郎",
                room_id=1,
                move_in_date=date(2024, 4, 1),
                monthly_rent=60000,
                contract_type="invalid_type",
            )

    def test_default_contract_type(self):
        """contract_type のデフォルトは 'fixed_term'"""
        from src.backend.schemas import TenantCreate

        schema = TenantCreate(
            full_name="田中太郎",
            room_id=1,
            move_in_date=date(2024, 4, 1),
            monthly_rent=60000,
        )
        assert schema.contract_type == "fixed_term"

    def test_contract_years_boundary(self):
        """contract_years は 1 以上 20 以下"""
        from src.backend.schemas import TenantCreate

        # 有効
        schema = TenantCreate(
            full_name="田中太郎",
            room_id=1,
            move_in_date=date(2024, 4, 1),
            monthly_rent=60000,
            contract_years=20,
        )
        assert schema.contract_years == 20

        # 無効
        with pytest.raises(ValidationError):
            TenantCreate(
                full_name="田中太郎",
                room_id=1,
                move_in_date=date(2024, 4, 1),
                monthly_rent=60000,
                contract_years=21,
            )

    def test_missing_required_fields(self):
        """必須フィールド欠如で ValidationError"""
        from src.backend.schemas import TenantCreate

        # room_id が必須
        with pytest.raises(ValidationError):
            TenantCreate(
                full_name="田中太郎",
                move_in_date=date(2024, 4, 1),
                monthly_rent=60000,
            )


# ============================================================
#  PasswordChangeRequest スキーマ
# ============================================================

class TestPasswordChangeRequestSchema:
    """パスワード変更スキーマのバリデーション"""

    def test_valid_password(self):
        """英数字混在 8 文字以上は有効"""
        from src.backend.schemas import PasswordChangeRequest

        schema = PasswordChangeRequest(
            current_password="OldPass1",
            new_password="NewPass1",
        )
        assert schema.new_password == "NewPass1"

    def test_password_too_short(self):
        """7 文字以下は ValidationError"""
        from src.backend.schemas import PasswordChangeRequest

        with pytest.raises(ValidationError):
            PasswordChangeRequest(
                current_password="OldPass1",
                new_password="Pass1",  # 5 文字
            )

    def test_password_only_digits(self):
        """数字のみのパスワードは ValidationError（英字が必要）"""
        from src.backend.schemas import PasswordChangeRequest

        with pytest.raises(ValidationError):
            PasswordChangeRequest(
                current_password="OldPass1",
                new_password="12345678",
            )

    def test_password_only_alpha(self):
        """英字のみのパスワードは ValidationError（数字が必要）"""
        from src.backend.schemas import PasswordChangeRequest

        with pytest.raises(ValidationError):
            PasswordChangeRequest(
                current_password="OldPass1",
                new_password="password",
            )

    def test_password_exact_8_chars(self):
        """8 文字ちょうどは有効（境界値）"""
        from src.backend.schemas import PasswordChangeRequest

        schema = PasswordChangeRequest(
            current_password="OldPass1",
            new_password="Passw0rd",  # ちょうど 8 文字
        )
        assert len(schema.new_password) == 8

    def test_password_100_chars_max(self):
        """100 文字は有効（上限）"""
        from src.backend.schemas import PasswordChangeRequest

        long_pass = "A1" + "a" * 98  # 100 文字
        schema = PasswordChangeRequest(
            current_password="OldPass1",
            new_password=long_pass,
        )
        assert len(schema.new_password) == 100

    def test_password_101_chars_invalid(self):
        """101 文字は ValidationError（上限超過）"""
        from src.backend.schemas import PasswordChangeRequest

        with pytest.raises(ValidationError):
            PasswordChangeRequest(
                current_password="OldPass1",
                new_password="A1" + "a" * 99,  # 101 文字
            )


# ============================================================
#  RentPaymentCreate スキーマ
# ============================================================

class TestRentPaymentCreateSchema:
    """入金登録スキーマのバリデーション"""

    def test_valid_payment(self):
        """正常な入金データ"""
        from src.backend.schemas import RentPaymentCreate

        schema = RentPaymentCreate(
            payment_date=date(2024, 6, 20),
            amount=60000,
            payment_method="bank_transfer",
        )
        assert schema.amount == 60000
        assert schema.payment_method == "bank_transfer"

    def test_invalid_payment_method(self):
        """不正な payment_method は ValidationError"""
        from src.backend.schemas import RentPaymentCreate

        with pytest.raises(ValidationError):
            RentPaymentCreate(
                payment_date=date(2024, 6, 20),
                amount=60000,
                payment_method="credit_card",  # 無効
            )

    def test_all_valid_payment_methods(self):
        """全ての有効な payment_method が受け入れられる"""
        from src.backend.schemas import RentPaymentCreate, VALID_PAYMENT_METHODS

        for method in VALID_PAYMENT_METHODS:
            schema = RentPaymentCreate(
                payment_date=date(2024, 6, 20),
                amount=60000,
                payment_method=method,
            )
            assert schema.payment_method == method

    def test_amount_must_be_positive(self):
        """amount = 0 は ValidationError（ge=1）"""
        from src.backend.schemas import RentPaymentCreate

        with pytest.raises(ValidationError):
            RentPaymentCreate(
                payment_date=date(2024, 6, 20),
                amount=0,
                payment_method="bank_transfer",
            )

    def test_amount_negative_invalid(self):
        """負の amount は ValidationError"""
        from src.backend.schemas import RentPaymentCreate

        with pytest.raises(ValidationError):
            RentPaymentCreate(
                payment_date=date(2024, 6, 20),
                amount=-1000,
                payment_method="cash",
            )


# ============================================================
#  ExpenseCreate スキーマ
# ============================================================

class TestExpenseCreateSchema:
    """経費登録スキーマのバリデーション"""

    def test_valid_expense(self):
        """正常な経費データ"""
        from src.backend.schemas import ExpenseCreate

        schema = ExpenseCreate(
            expense_date=date(2024, 6, 15),
            category="repair",
            amount=50000,
        )
        assert schema.category == "repair"
        assert schema.amount == 50000

    def test_invalid_category(self):
        """不正な category は ValidationError"""
        from src.backend.schemas import ExpenseCreate

        with pytest.raises(ValidationError):
            ExpenseCreate(
                expense_date=date(2024, 6, 15),
                category="salary",  # 無効
                amount=50000,
            )

    def test_all_valid_categories(self):
        """全ての有効なカテゴリが受け入れられる"""
        from src.backend.schemas import ExpenseCreate, VALID_EXPENSE_CATEGORIES

        for cat in VALID_EXPENSE_CATEGORIES:
            schema = ExpenseCreate(
                expense_date=date(2024, 6, 15),
                category=cat,
                amount=10000,
            )
            assert schema.category == cat

    def test_amount_minimum_one(self):
        """amount の最小値は 1（ge=1）"""
        from src.backend.schemas import ExpenseCreate

        with pytest.raises(ValidationError):
            ExpenseCreate(
                expense_date=date(2024, 6, 15),
                category="repair",
                amount=0,
            )

    def test_fiscal_year_defaults_to_expense_date_year(self):
        """fiscal_year 未指定時は expense_date の年が使われる（API 側で処理）"""
        from src.backend.schemas import ExpenseCreate

        schema = ExpenseCreate(
            expense_date=date(2024, 6, 15),
            category="repair",
            amount=50000,
            fiscal_year=None,
        )
        assert schema.fiscal_year is None  # スキーマでは None（API 側で処理）

    def test_fiscal_year_boundary(self):
        """fiscal_year の有効範囲 2000〜2100"""
        from src.backend.schemas import ExpenseCreate

        # 有効
        schema = ExpenseCreate(
            expense_date=date(2024, 6, 15),
            category="repair",
            amount=50000,
            fiscal_year=2000,
        )
        assert schema.fiscal_year == 2000

        # 無効
        with pytest.raises(ValidationError):
            ExpenseCreate(
                expense_date=date(2024, 6, 15),
                category="repair",
                amount=50000,
                fiscal_year=1999,
            )


# ============================================================
#  GenerateBillingRequest スキーマ
# ============================================================

class TestGenerateBillingRequestSchema:
    """家賃請求一括生成スキーマのバリデーション"""

    def test_valid_request(self):
        """正常なリクエスト"""
        from src.backend.schemas import GenerateBillingRequest

        schema = GenerateBillingRequest(year=2024, month=6)
        assert schema.year == 2024
        assert schema.month == 6

    def test_year_boundary_min(self):
        """year の下限 (2000) は有効"""
        from src.backend.schemas import GenerateBillingRequest

        schema = GenerateBillingRequest(year=2000, month=1)
        assert schema.year == 2000

    def test_year_boundary_max(self):
        """year の上限 (2100) は有効"""
        from src.backend.schemas import GenerateBillingRequest

        schema = GenerateBillingRequest(year=2100, month=12)
        assert schema.year == 2100

    def test_year_below_min(self):
        """year = 1999 は ValidationError"""
        from src.backend.schemas import GenerateBillingRequest

        with pytest.raises(ValidationError):
            GenerateBillingRequest(year=1999, month=1)

    def test_month_boundary(self):
        """month の境界値テスト"""
        from src.backend.schemas import GenerateBillingRequest

        # 有効な境界
        schema_min = GenerateBillingRequest(year=2024, month=1)
        schema_max = GenerateBillingRequest(year=2024, month=12)
        assert schema_min.month == 1
        assert schema_max.month == 12

        # 無効
        with pytest.raises(ValidationError):
            GenerateBillingRequest(year=2024, month=0)
        with pytest.raises(ValidationError):
            GenerateBillingRequest(year=2024, month=13)


# ============================================================
#  LoginRequest スキーマ
# ============================================================

class TestLoginRequestSchema:
    """ログインスキーマのバリデーション"""

    def test_valid_login(self):
        """正常なログインリクエスト"""
        from src.backend.schemas import LoginRequest

        schema = LoginRequest(username="admin", password="password123")
        assert schema.username == "admin"

    def test_empty_username_invalid(self):
        """空の username は ValidationError（min_length=1）"""
        from src.backend.schemas import LoginRequest

        with pytest.raises(ValidationError):
            LoginRequest(username="", password="password123")

    def test_empty_password_invalid(self):
        """空のパスワードは ValidationError（min_length=1）"""
        from src.backend.schemas import LoginRequest

        with pytest.raises(ValidationError):
            LoginRequest(username="admin", password="")

    def test_username_max_length(self):
        """username の上限 (50) を超えると ValidationError"""
        from src.backend.schemas import LoginRequest

        with pytest.raises(ValidationError):
            LoginRequest(username="a" * 51, password="password123")


# ============================================================
#  MoveOutRequest スキーマ
# ============================================================

class TestMoveOutRequestSchema:
    """退去リクエストスキーマのバリデーション"""

    def test_valid_move_out(self):
        """正常な退去リクエスト"""
        from src.backend.schemas import MoveOutRequest

        schema = MoveOutRequest(move_out_date=date(2024, 6, 30))
        assert schema.move_out_date == date(2024, 6, 30)

    def test_move_out_with_memo(self):
        """メモ付き退去リクエスト"""
        from src.backend.schemas import MoveOutRequest

        schema = MoveOutRequest(
            move_out_date=date(2024, 6, 30),
            memo="退去理由: 転勤",
        )
        assert schema.memo == "退去理由: 転勤"

    def test_move_out_date_required(self):
        """move_out_date は必須"""
        from src.backend.schemas import MoveOutRequest

        with pytest.raises(ValidationError):
            MoveOutRequest()  # move_out_date なし


# ============================================================
#  レスポンススキーマの from_attributes テスト
# ============================================================

class TestResponseSchemas:
    """ORM → Pydantic 変換テスト"""

    def test_property_response_from_orm(self, db_session, sample_owned_property):
        """PropertyResponse が ORM モデルから正常に変換できる"""
        from src.backend.schemas import PropertyResponse

        resp = PropertyResponse.model_validate(sample_owned_property)
        assert resp.id == sample_owned_property.id
        assert resp.name == sample_owned_property.name
        assert resp.property_type == "owned"
        assert resp.is_active is True

    def test_room_response_from_orm(self, db_session, sample_room):
        """RoomResponse が ORM モデルから正常に変換できる"""
        from src.backend.schemas import RoomResponse

        resp = RoomResponse.model_validate(sample_room)
        assert resp.id == sample_room.id
        assert resp.room_number == "101"
        assert resp.status == "vacant"
