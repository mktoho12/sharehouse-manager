"""
tests/backend/test_models.py — SQLAlchemy ORM モデルのユニットテスト

テスト対象:
  - Property, Room, DormitoryBed, Tenant, Lease
  - RentBilling, RentPayment, Expense, DepreciationSchedule
  - 各モデルのプロパティ・制約・デフォルト値

方針:
  - DB 永続化レベルでのテスト（in-memory SQLite）
  - フィールドのデフォルト値・必須制約を検証
  - UniqueConstraint 違反を IntegrityError として検証
  - ORM プロパティ（is_active, is_overdue 等）の動作確認
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError


# ============================================================
#  Property モデル
# ============================================================

class TestPropertyModel:
    """物件モデルのテスト"""

    def test_create_owned_property(self, db_session):
        """owned 物件を正常に作成できる"""
        from src.backend.models import Property

        prop = Property(
            name="テスト物件",
            address="東京都渋谷区1-1-1",
            property_type="owned",
            purchase_price=Decimal("20000000"),
            land_price=Decimal("5000000"),
            building_price=Decimal("15000000"),
            purchase_date=date(2020, 4, 1),
            useful_life_years=22,
            structure="wood",
            total_rooms=0,
            is_active=True,
        )
        db_session.add(prop)
        db_session.commit()
        db_session.refresh(prop)

        assert prop.id is not None
        assert prop.name == "テスト物件"
        assert prop.property_type == "owned"
        assert prop.is_active is True
        assert prop.total_rooms == 0

    def test_create_leased_property(self, db_session):
        """leased 物件を正常に作成できる"""
        from src.backend.models import Property

        prop = Property(
            name="賃貸転貸物件",
            address="大阪府大阪市1-1-1",
            property_type="leased",
            lease_monthly_cost=Decimal("200000"),
            total_rooms=0,
            is_active=True,
        )
        db_session.add(prop)
        db_session.commit()
        db_session.refresh(prop)

        assert prop.property_type == "leased"
        assert prop.lease_monthly_cost == Decimal("200000")
        # 購入物件用フィールドは None
        assert prop.purchase_price is None
        assert prop.useful_life_years is None

    def test_property_defaults(self, db_session):
        """Property のデフォルト値が正しく設定される"""
        from src.backend.models import Property

        prop = Property(
            name="デフォルトテスト",
            address="東京都港区1-1-1",
            property_type="owned",
            total_rooms=0,
        )
        db_session.add(prop)
        db_session.commit()

        assert prop.is_active is True
        assert prop.total_rooms == 0
        assert prop.memo is None
        assert prop.property_tax_annual is None

    def test_property_relationship_rooms(self, db_session, sample_owned_property, sample_room):
        """Property と Room のリレーションシップが正常に動作する"""
        db_session.refresh(sample_owned_property)
        # rooms リレーションシップ経由でアクセス
        rooms = sample_owned_property.rooms
        assert len(rooms) >= 1
        assert any(r.room_number == "101" for r in rooms)


# ============================================================
#  Room モデル
# ============================================================

class TestRoomModel:
    """部屋モデルのテスト"""

    def test_create_standard_room(self, db_session, sample_owned_property):
        """通常部屋を正常に作成できる"""
        from src.backend.models import Room

        room = Room(
            property_id=sample_owned_property.id,
            room_number="102",
            standard_rent=Decimal("65000"),
            status="vacant",
            room_type="standard",
            capacity=1,
            is_active=True,
        )
        db_session.add(room)
        db_session.commit()
        db_session.refresh(room)

        assert room.id is not None
        assert room.room_type == "standard"
        assert room.capacity == 1
        assert room.status == "vacant"

    def test_create_dormitory_room(self, db_session, sample_owned_property):
        """ドミトリー部屋を正常に作成できる"""
        from src.backend.models import Room

        room = Room(
            property_id=sample_owned_property.id,
            room_number="201",
            standard_rent=Decimal("30000"),
            status="vacant",
            room_type="dormitory",
            capacity=4,
            is_active=True,
        )
        db_session.add(room)
        db_session.commit()
        db_session.refresh(room)

        assert room.room_type == "dormitory"
        assert room.capacity == 4

    def test_room_unique_constraint(self, db_session, sample_owned_property):
        """同じ物件内で重複した部屋番号は IntegrityError になる"""
        from src.backend.models import Room

        room1 = Room(
            property_id=sample_owned_property.id,
            room_number="101",  # 既存と重複
            standard_rent=Decimal("50000"),
            status="vacant",
            room_type="standard",
            capacity=1,
            is_active=True,
        )
        db_session.add(room1)

        room2 = Room(
            property_id=sample_owned_property.id,
            room_number="101",  # 重複
            standard_rent=Decimal("55000"),
            status="vacant",
            room_type="standard",
            capacity=1,
            is_active=True,
        )
        db_session.add(room2)

        with pytest.raises(IntegrityError):
            db_session.commit()

    def test_room_unique_constraint_different_property(self, db_session, sample_owned_property, sample_leased_property):
        """異なる物件なら同じ部屋番号でも登録できる"""
        from src.backend.models import Room

        room1 = Room(
            property_id=sample_owned_property.id,
            room_number="101",
            standard_rent=Decimal("50000"),
            status="vacant",
            room_type="standard",
            capacity=1,
            is_active=True,
        )
        room2 = Room(
            property_id=sample_leased_property.id,
            room_number="101",  # 異なる物件なら OK
            standard_rent=Decimal("50000"),
            status="vacant",
            room_type="standard",
            capacity=1,
            is_active=True,
        )
        db_session.add(room1)
        db_session.add(room2)
        db_session.commit()  # エラーにならない

        assert room1.id is not None
        assert room2.id is not None

    def test_masked_key_number_long(self, db_session, sample_owned_property):
        """鍵番号が 3 桁以上の場合、末尾 2 桁のみ表示される"""
        from src.backend.models import Room

        room = Room(
            property_id=sample_owned_property.id,
            room_number="102",
            standard_rent=Decimal("60000"),
            status="vacant",
            room_type="standard",
            capacity=1,
            key_number="ABC123",
            is_active=True,
        )
        db_session.add(room)
        db_session.commit()

        assert room.masked_key_number == "****23"

    def test_masked_key_number_short(self, db_session, sample_owned_property):
        """鍵番号が 2 桁以下の場合はそのまま返す"""
        from src.backend.models import Room

        room = Room(
            property_id=sample_owned_property.id,
            room_number="103",
            standard_rent=Decimal("60000"),
            status="vacant",
            room_type="standard",
            capacity=1,
            key_number="12",
            is_active=True,
        )
        db_session.add(room)
        db_session.commit()

        assert room.masked_key_number == "12"

    def test_masked_key_number_none(self, db_session, sample_room):
        """鍵番号が None の場合は None を返す"""
        sample_room.key_number = None
        assert sample_room.masked_key_number is None


# ============================================================
#  DormitoryBed モデル
# ============================================================

class TestDormitoryBedModel:
    """ドミトリーベッドモデルのテスト"""

    def test_create_dormitory_bed(self, db_session, sample_dormitory_room):
        """ドミトリーベッドが正常に作成される"""
        from src.backend.models import DormitoryBed

        bed = DormitoryBed(
            room_id=sample_dormitory_room.id,
            bed_number="D",
            status="vacant",
        )
        db_session.add(bed)
        db_session.commit()
        db_session.refresh(bed)

        assert bed.id is not None
        assert bed.bed_number == "D"
        assert bed.status == "vacant"

    def test_dormitory_bed_unique_constraint(self, db_session, sample_dormitory_room):
        """同じ部屋内で重複したベッド番号は IntegrityError になる"""
        from src.backend.models import DormitoryBed

        bed1 = DormitoryBed(
            room_id=sample_dormitory_room.id,
            bed_number="A",  # 既存のベッド番号と重複
            status="vacant",
        )
        db_session.add(bed1)

        with pytest.raises(IntegrityError):
            db_session.commit()

    def test_dormitory_bed_relationship(self, db_session, sample_dormitory_room):
        """DormitoryBed と Room のリレーションシップ"""
        db_session.refresh(sample_dormitory_room)
        beds = sample_dormitory_room.dormitory_beds
        assert len(beds) == 3
        bed_numbers = {b.bed_number for b in beds}
        assert bed_numbers == {"A", "B", "C"}


# ============================================================
#  Tenant モデル
# ============================================================

class TestTenantModel:
    """住人モデルのテスト"""

    def test_create_tenant(self, db_session):
        """住人を正常に作成できる"""
        from src.backend.models import Tenant

        tenant = Tenant(
            full_name="田中花子",
            full_name_kana="タナカハナコ",
            email="hanako@example.com",
            phone="080-9876-5432",
            emergency_contact_name="田中一郎",
            emergency_contact_phone="090-1111-2222",
            emergency_contact_relation="父",
            birth_date=date(1995, 3, 20),
            occupation="学生",
            is_active=True,
        )
        db_session.add(tenant)
        db_session.commit()
        db_session.refresh(tenant)

        assert tenant.id is not None
        assert tenant.full_name == "田中花子"
        assert tenant.is_active is True

    def test_tenant_current_lease_none(self, db_session, sample_tenant):
        """アクティブな契約がない場合 current_lease は None"""
        # sample_tenant は契約なし
        db_session.refresh(sample_tenant)
        assert sample_tenant.current_lease is None

    def test_tenant_current_lease_active(self, db_session, sample_tenant, sample_lease):
        """アクティブな契約がある場合 current_lease を返す"""
        db_session.refresh(sample_tenant)
        current = sample_tenant.current_lease
        assert current is not None
        assert current.id == sample_lease.id

    def test_tenant_current_lease_after_move_out(self, db_session, sample_tenant, sample_lease):
        """退去後（move_out_date が過去）は current_lease が None"""
        sample_lease.move_out_date = date(2023, 12, 31)  # 過去の日付
        db_session.commit()
        db_session.refresh(sample_tenant)
        # move_out_date < today なので is_active = False
        assert sample_tenant.current_lease is None


# ============================================================
#  Lease モデル
# ============================================================

class TestLeaseModel:
    """賃貸契約モデルのテスト"""

    def test_lease_is_active_no_moveout(self, db_session, sample_lease):
        """退去日なしの契約はアクティブ"""
        sample_lease.move_out_date = None
        db_session.commit()
        assert sample_lease.is_active is True

    def test_lease_is_active_future_moveout(self, db_session, sample_lease):
        """退去日が未来の場合はアクティブ"""
        sample_lease.move_out_date = date.today() + timedelta(days=30)
        db_session.commit()
        assert sample_lease.is_active is True

    def test_lease_is_active_past_moveout(self, db_session, sample_lease):
        """退去日が過去の場合は非アクティブ"""
        sample_lease.move_out_date = date(2023, 6, 30)
        db_session.commit()
        assert sample_lease.is_active is False

    def test_lease_is_active_today_moveout(self, db_session, sample_lease):
        """退去日が今日の場合はアクティブ（当日まで有効）"""
        sample_lease.move_out_date = date.today()
        db_session.commit()
        assert sample_lease.is_active is True


# ============================================================
#  RentBilling モデル
# ============================================================

class TestRentBillingModel:
    """家賃請求モデルのテスト"""

    def test_billing_is_overdue_unpaid_past(self, db_session, sample_billing):
        """期限超過かつ未払いの場合 is_overdue = True"""
        sample_billing.due_date = date(2024, 1, 1)  # 過去の日付
        sample_billing.status = "unpaid"
        db_session.commit()
        assert sample_billing.is_overdue is True

    def test_billing_not_overdue_paid(self, db_session, sample_billing):
        """支払済みの場合 is_overdue = False（期限切れでも）"""
        sample_billing.due_date = date(2024, 1, 1)
        sample_billing.status = "paid"
        db_session.commit()
        assert sample_billing.is_overdue is False

    def test_billing_not_overdue_future_due(self, db_session, sample_billing):
        """期限が未来の場合 is_overdue = False"""
        sample_billing.due_date = date.today() + timedelta(days=10)
        sample_billing.status = "unpaid"
        db_session.commit()
        assert sample_billing.is_overdue is False

    def test_billing_unique_constraint(self, db_session, sample_lease):
        """同一 lease_id・同一年月の請求は IntegrityError"""
        from src.backend.models import RentBilling

        billing1 = RentBilling(
            lease_id=sample_lease.id,
            billing_year=2024,
            billing_month=7,
            billing_amount=Decimal("60000"),
            is_prorated=False,
            due_date=date(2024, 7, 25),
            status="unpaid",
            paid_amount=Decimal("0"),
        )
        billing2 = RentBilling(
            lease_id=sample_lease.id,
            billing_year=2024,
            billing_month=7,  # 重複
            billing_amount=Decimal("60000"),
            is_prorated=False,
            due_date=date(2024, 7, 25),
            status="unpaid",
            paid_amount=Decimal("0"),
        )
        db_session.add(billing1)
        db_session.add(billing2)

        with pytest.raises(IntegrityError):
            db_session.commit()

    def test_billing_different_months_ok(self, db_session, sample_lease):
        """同一リースで異なる月の請求は正常に作成できる"""
        from src.backend.models import RentBilling

        for month in [7, 8, 9]:
            billing = RentBilling(
                lease_id=sample_lease.id,
                billing_year=2024,
                billing_month=month,
                billing_amount=Decimal("60000"),
                is_prorated=False,
                due_date=date(2024, month, 25),
                status="unpaid",
                paid_amount=Decimal("0"),
            )
            db_session.add(billing)
        db_session.commit()  # エラーにならない


# ============================================================
#  Expense モデル
# ============================================================

class TestExpenseModel:
    """経費モデルのテスト"""

    def test_expense_category_label(self, db_session, sample_expense):
        """category_label プロパティが日本語を返す"""
        assert sample_expense.category_label == "修繕費"

    def test_expense_category_labels_all(self, db_session, sample_owned_property):
        """全カテゴリの category_label が正しい"""
        from src.backend.models import Expense

        category_expected = {
            "depreciation": "減価償却費",
            "repair": "修繕費",
            "management_fee": "管理費",
            "insurance": "損害保険料",
            "property_tax": "固定資産税",
            "utilities": "水道光熱費",
            "advertising": "広告費",
            "loan_interest": "借入金利子",
            "lease_cost": "賃借料",
            "misc": "雑費",
        }

        for cat, expected_label in category_expected.items():
            expense = Expense(
                property_id=sample_owned_property.id,
                expense_date=date(2024, 1, 1),
                category=cat,
                amount=Decimal("10000"),
                fiscal_year=2024,
                is_depreciation=(cat == "depreciation"),
                is_active=True,
            )
            db_session.add(expense)
            db_session.flush()
            assert expense.category_label == expected_label, \
                f"{cat} の label が {expense.category_label} != {expected_label}"

    def test_expense_unknown_category_label(self, db_session, sample_owned_property):
        """未知のカテゴリは category 文字列をそのまま返す"""
        from src.backend.models import Expense

        expense = Expense(
            property_id=sample_owned_property.id,
            expense_date=date(2024, 1, 1),
            category="custom_cat",
            amount=Decimal("5000"),
            fiscal_year=2024,
            is_depreciation=False,
            is_active=True,
        )
        # label は定義外なのでキーをそのまま返す
        assert expense.category_label == "custom_cat"


# ============================================================
#  DepreciationSchedule モデル
# ============================================================

class TestDepreciationScheduleModel:
    """減価償却スケジュールモデルのテスト"""

    def test_create_depreciation_schedule(self, db_session, sample_owned_property):
        """減価償却スケジュールを正常に作成できる"""
        from src.backend.models import DepreciationSchedule

        schedule = DepreciationSchedule(
            property_id=sample_owned_property.id,
            fiscal_year=2021,
            depreciation_amount=Decimal("675000"),
            book_value_start=Decimal("14493750"),
            book_value_end=Decimal("13818750"),
            is_final_year=False,
            is_booked=False,
        )
        db_session.add(schedule)
        db_session.commit()
        db_session.refresh(schedule)

        assert schedule.id is not None
        assert schedule.is_final_year is False
        assert schedule.is_booked is False

    def test_depreciation_schedule_unique_constraint(self, db_session, sample_owned_property):
        """同一物件・同一年度の減価償却スケジュールは IntegrityError"""
        from src.backend.models import DepreciationSchedule

        sched1 = DepreciationSchedule(
            property_id=sample_owned_property.id,
            fiscal_year=2022,
            depreciation_amount=Decimal("675000"),
            book_value_start=Decimal("13143750"),
            book_value_end=Decimal("12468750"),
            is_final_year=False,
            is_booked=False,
        )
        sched2 = DepreciationSchedule(
            property_id=sample_owned_property.id,
            fiscal_year=2022,  # 重複
            depreciation_amount=Decimal("675000"),
            book_value_start=Decimal("13143750"),
            book_value_end=Decimal("12468750"),
            is_final_year=False,
            is_booked=False,
        )
        db_session.add(sched1)
        db_session.add(sched2)

        with pytest.raises(IntegrityError):
            db_session.commit()
