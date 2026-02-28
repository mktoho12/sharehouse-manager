"""
tests/backend/conftest.py — pytest フィクスチャ共通定義

テスト方針:
  - SQLite in-memory DB を使用（本番 DB を汚染しない）
  - 各テスト関数は独立したトランザクションで動作
  - FastAPI TestClient でエンドポイントを直接テスト
  - 認証セッションのモックを提供
  - 実際の models.py フィールドに準拠したフィクスチャ
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

# テスト用に in-memory SQLite を使用
TEST_DATABASE_URL = "sqlite:///:memory:"


# ============================================================
#  テスト用エンジン・セッション
# ============================================================
@pytest.fixture(scope="session")
def engine():
    """セッションスコープのテスト用エンジン"""
    _engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(_engine, "connect")
    def set_sqlite_pragma(dbapi_conn, _):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.close()

    # テーブル作成
    from src.backend.database import Base
    import src.backend.models  # noqa: F401 — モデル登録のためインポート
    Base.metadata.create_all(bind=_engine)

    yield _engine

    Base.metadata.drop_all(bind=_engine)
    _engine.dispose()


@pytest.fixture(scope="function")
def db_session(engine) -> Generator[Session, None, None]:
    """テスト関数ごとにロールバックするセッション"""
    connection = engine.connect()
    transaction = connection.begin()
    TestSessionLocal = sessionmaker(
        bind=connection, autocommit=False, autoflush=False
    )
    session = TestSessionLocal()

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


# ============================================================
#  システム設定の初期化
# ============================================================
@pytest.fixture(scope="function")
def initialized_db(db_session: Session) -> Session:
    """システム設定初期値が投入済みのセッション"""
    from src.backend.database import init_system_configs
    init_system_configs(db_session)
    return db_session


# ============================================================
#  FastAPI TestClient
# ============================================================
@pytest.fixture(scope="function")
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """テスト用 FastAPI クライアント（DB セッションを上書き）"""
    from src.backend.main import app
    from src.backend.database import get_db, init_system_configs

    # システム設定初期化
    init_system_configs(db_session)

    def override_get_db():
        try:
            yield db_session
        finally:
            pass  # ロールバックは db_session フィクスチャで管理

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app, raise_server_exceptions=True) as c:
        yield c

    app.dependency_overrides.clear()


# ============================================================
#  認証済みクライアント（管理者ユーザー作成 + ログイン済み）
# ============================================================
@pytest.fixture(scope="function")
def admin_user(db_session: Session):
    """テスト用管理者ユーザーを作成する"""
    from src.backend.models import AdminUser
    from passlib.context import CryptContext

    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

    user = AdminUser(
        username="testadmin",
        password_hash=pwd_context.hash("TestPass1"),
        failed_login_count=0,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture(scope="function")
def auth_client(client: TestClient, admin_user) -> TestClient:
    """ログイン済みの TestClient（Bearer トークンをデフォルトヘッダーに設定）"""
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "testadmin", "password": "TestPass1"},
    )
    assert response.status_code == 200, f"ログイン失敗: {response.json()}"
    token = response.json()["access_token"]
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client


# ============================================================
#  テストデータファクトリー
# ============================================================

@pytest.fixture(scope="function")
def sample_owned_property(db_session: Session):
    """購入物件のサンプルデータ（実際の models.py フィールドに準拠）"""
    from src.backend.models import Property

    prop = Property(
        name="テスト物件（購入）",
        address="東京都渋谷区テスト1-1-1",
        property_type="owned",
        structure="wood",
        purchase_price=20000000,
        purchase_date=date(2020, 4, 1),
        useful_life_years=22,
        land_price=5000000,
        building_price=15000000,
        property_tax_annual=150000,
        total_rooms=0,
        is_active=True,
    )
    db_session.add(prop)
    db_session.commit()
    db_session.refresh(prop)
    return prop


@pytest.fixture(scope="function")
def sample_leased_property(db_session: Session):
    """賃貸転貸物件のサンプルデータ"""
    from src.backend.models import Property

    prop = Property(
        name="テスト物件（賃貸）",
        address="東京都新宿区テスト2-2-2",
        property_type="leased",
        lease_monthly_cost=200000,
        total_rooms=0,
        is_active=True,
    )
    db_session.add(prop)
    db_session.commit()
    db_session.refresh(prop)
    return prop


@pytest.fixture(scope="function")
def sample_room(db_session: Session, sample_owned_property):
    """テスト用部屋データ（standard タイプ）"""
    from src.backend.models import Room

    room = Room(
        property_id=sample_owned_property.id,
        room_number="101",
        room_name="洋室A",
        floor_area=Decimal("25.5"),
        standard_rent=Decimal("60000"),
        status="vacant",
        room_type="standard",
        capacity=1,
        is_active=True,
    )
    db_session.add(room)
    db_session.commit()
    db_session.refresh(room)
    return room


@pytest.fixture(scope="function")
def sample_dormitory_room(db_session: Session, sample_owned_property):
    """ドミトリー部屋のサンプルデータ"""
    from src.backend.models import Room, DormitoryBed

    room = Room(
        property_id=sample_owned_property.id,
        room_number="201",
        room_name="ドミトリーA",
        floor_area=Decimal("40.0"),
        standard_rent=Decimal("30000"),
        status="vacant",
        room_type="dormitory",
        capacity=3,
        is_active=True,
    )
    db_session.add(room)
    db_session.commit()
    db_session.refresh(room)

    # ベッドを 3 つ追加
    for bed_label in ["A", "B", "C"]:
        bed = DormitoryBed(
            room_id=room.id,
            bed_number=bed_label,
            status="vacant",
        )
        db_session.add(bed)
    db_session.commit()
    db_session.refresh(room)
    return room


@pytest.fixture(scope="function")
def sample_tenant(db_session: Session):
    """テスト用住人データ（契約なし）"""
    from src.backend.models import Tenant

    tenant = Tenant(
        full_name="テスト太郎",
        full_name_kana="テストタロウ",
        birth_date=date(1990, 1, 15),
        phone="090-1234-5678",
        email="test@example.com",
        occupation="会社員",
        is_active=True,
    )
    db_session.add(tenant)
    db_session.commit()
    db_session.refresh(tenant)
    return tenant


@pytest.fixture(scope="function")
def sample_lease(db_session: Session, sample_room, sample_tenant):
    """テスト用入居契約データ"""
    from src.backend.models import Lease

    # 部屋を入居中に
    sample_room.status = "occupied"
    db_session.commit()

    lease = Lease(
        tenant_id=sample_tenant.id,
        room_id=sample_room.id,
        move_in_date=date(2024, 1, 1),
        monthly_rent=Decimal("60000"),
        deposit=Decimal("120000"),
        key_money=Decimal("60000"),
        contract_type="fixed_term",
        contract_years=2,
    )
    db_session.add(lease)
    db_session.commit()
    db_session.refresh(lease)
    return lease


@pytest.fixture(scope="function")
def sample_billing(db_session: Session, sample_lease):
    """テスト用家賃請求データ"""
    from src.backend.models import RentBilling

    billing = RentBilling(
        lease_id=sample_lease.id,
        billing_year=2024,
        billing_month=6,
        billing_amount=Decimal("60000"),
        is_prorated=False,
        due_date=date(2024, 6, 25),
        status="unpaid",
        paid_amount=Decimal("0"),
    )
    db_session.add(billing)
    db_session.commit()
    db_session.refresh(billing)
    return billing


@pytest.fixture(scope="function")
def sample_expense(db_session: Session, sample_owned_property):
    """テスト用経費データ"""
    from src.backend.models import Expense

    expense = Expense(
        property_id=sample_owned_property.id,
        expense_date=date(2024, 6, 15),
        category="repair",
        amount=Decimal("50000"),
        description="外壁修繕",
        is_depreciation=False,
        fiscal_year=2024,
        is_active=True,
    )
    db_session.add(expense)
    db_session.commit()
    db_session.refresh(expense)
    return expense


@pytest.fixture(scope="function")
def sample_depreciation_schedule(db_session: Session, sample_owned_property):
    """テスト用減価償却スケジュールデータ
    木造22年: 償却率0.045, 対象額=20000000-5000000=15000000
    年額=15000000*0.045=675000
    初年度(2020年4月取得)=675000*9/12=506250
    """
    from src.backend.models import DepreciationSchedule

    schedule = DepreciationSchedule(
        property_id=sample_owned_property.id,
        fiscal_year=2020,
        depreciation_amount=Decimal("506250"),
        book_value_start=Decimal("15000000"),
        book_value_end=Decimal("14493750"),
        is_final_year=False,
        is_booked=False,
    )
    db_session.add(schedule)
    db_session.commit()
    db_session.refresh(schedule)
    return schedule
