"""
conftest.py — pytest フィクスチャ定義

設計方針:
  - インメモリ SQLite でテスト間の独立性を保証
  - 各テストはトランザクション内で実行し、自動ロールバック
  - FastAPI TestClient はセッションをバイパスした認証済み状態で提供
  - 家賃計算・減価償却テスト用のサンプルデータを共通フィクスチャで提供
"""

import os
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

# ── プロジェクトルートを sys.path に追加 ──────────────────────────────
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# ── テスト用インメモリ DB の設定 ──────────────────────────────────────
TEST_DATABASE_URL = "sqlite:///:memory:"


@pytest.fixture(scope="session")
def engine():
    """
    セッションスコープのインメモリ SQLite エンジン。
    foreign_keys / WAL などの PRAGMA を本番と同じ設定にする。
    """
    _engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        echo=False,
    )

    @event.listens_for(_engine, "connect")
    def _set_pragmas(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.execute("PRAGMA journal_mode = MEMORY")  # テスト用: メモリ内のみ
        cursor.close()

    # テーブル作成
    from src.backend.database import Base
    from src.backend import models  # noqa: F401 — モデル登録のためインポート
    Base.metadata.create_all(bind=_engine)

    yield _engine

    Base.metadata.drop_all(bind=_engine)
    _engine.dispose()


@pytest.fixture(scope="function")
def db_session(engine) -> Generator[Session, None, None]:
    """
    関数スコープの DB セッション。
    各テストは同一コネクション上のセーブポイントで実行し、
    テスト後にロールバックすることでデータを隔離する。
    """
    connection = engine.connect()
    transaction = connection.begin()

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=connection,
    )
    session = TestingSessionLocal()

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture(scope="function")
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """
    FastAPI TestClient。
    get_db の依存性を db_session に差し替え、
    セッション認証をバイパスして認証済み状態をシミュレートする。
    """
    # テスト用 DB に環境変数を設定
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL

    from src.backend.main import app
    from src.backend.database import get_db
    from src.backend.routers.deps import get_current_user, _session_store, _session_lock
    from src.backend.models import AdminUser
    from src.backend.utils.security import hash_password

    # ── 管理ユーザーを作成 ─────────────────────────────────────────────
    admin = db_session.query(AdminUser).filter_by(id=1).first()
    if not admin:
        admin = AdminUser(
            id=1,
            username="admin",
            password_hash=hash_password("TestPass123!"),
            failed_login_count=0,
        )
        db_session.add(admin)
        db_session.commit()

    # ── セッションをシミュレート ─────────────────────────────────────
    import secrets
    test_session_id = secrets.token_hex(32)
    with _session_lock:
        _session_store[test_session_id] = {
            "user_id": 1,
            "expires_at": datetime.utcnow() + timedelta(hours=1),
        }

    # ── get_db を差し替え ────────────────────────────────────────────
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app, raise_server_exceptions=True) as test_client:
        # セッション Cookie と CSRF Cookie を設定
        test_client.cookies.set("session_id", test_session_id)
        csrf_token = secrets.token_hex(32)
        test_client.cookies.set("csrf_token", csrf_token)
        # テストクライアントに CSRF トークンを属性として保持
        test_client.csrf_token = csrf_token  # type: ignore[attr-defined]
        yield test_client

    # クリーンアップ
    with _session_lock:
        _session_store.pop(test_session_id, None)
    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def client_no_auth() -> Generator[TestClient, None, None]:
    """
    未認証状態の TestClient（認証ガードテスト用）。
    """
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL

    from src.backend.main import app
    from src.backend.database import get_db

    engine_local = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        echo=False,
    )

    @event.listens_for(engine_local, "connect")
    def _set_pragmas(dbapi_conn, _):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.close()

    from src.backend.database import Base
    from src.backend import models  # noqa: F401
    Base.metadata.create_all(bind=engine_local)

    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine_local)

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    engine_local.dispose()


# ─────────────────────────────────────────────────────────────────────────
#  サンプルデータフィクスチャ
# ─────────────────────────────────────────────────────────────────────────

@pytest.fixture
def sample_owned_property(db_session: Session):
    """
    テスト用の購入物件（木造・22年耐用）。
    減価償却スケジュール生成のベースデータ。
    """
    from src.backend.models import Property
    prop = Property(
        name="テストシェアハウス渋谷",
        address="東京都渋谷区渋谷1-1-1",
        property_type="owned",
        structure="wood",
        built_year=2000,
        total_floor_area=Decimal("120.50"),
        purchase_price=Decimal("50000000"),   # 5000万円
        purchase_date=date(2020, 4, 1),        # 4月取得
        useful_life_years=22,
        land_price=Decimal("20000000"),        # 土地2000万円
        fixed_asset_tax_annual=Decimal("150000"),
        is_active=True,
    )
    db_session.add(prop)
    db_session.commit()
    db_session.refresh(prop)
    return prop


@pytest.fixture
def sample_leased_property(db_session: Session):
    """テスト用の賃貸転貸物件。"""
    from src.backend.models import Property
    prop = Property(
        name="テストシェアハウス新宿",
        address="東京都新宿区西新宿2-2-2",
        property_type="leased",
        monthly_rent_cost=Decimal("200000"),   # 支払家賃20万円
        lease_start_date=date(2022, 1, 1),
        is_active=True,
    )
    db_session.add(prop)
    db_session.commit()
    db_session.refresh(prop)
    return prop


@pytest.fixture
def sample_room(db_session: Session, sample_owned_property):
    """テスト用の部屋（空室状態）。"""
    from src.backend.models import Room
    room = Room(
        property_id=sample_owned_property.id,
        room_number="101",
        room_name="101号室",
        floor_area=Decimal("25.00"),
        standard_rent=Decimal("60000"),
        status="vacant",
        key_number="K-101",
        is_active=True,
    )
    db_session.add(room)
    db_session.commit()
    db_session.refresh(room)
    return room


@pytest.fixture
def sample_room_2(db_session: Session, sample_owned_property):
    """テスト用の部屋2（空室状態）。"""
    from src.backend.models import Room
    room = Room(
        property_id=sample_owned_property.id,
        room_number="102",
        floor_area=Decimal("20.00"),
        standard_rent=Decimal("55000"),
        status="vacant",
        is_active=True,
    )
    db_session.add(room)
    db_session.commit()
    db_session.refresh(room)
    return room


@pytest.fixture
def sample_tenant(db_session: Session):
    """テスト用の住人（入居中状態）。"""
    from src.backend.models import Tenant
    tenant = Tenant(
        full_name="山田太郎",
        full_name_kana="ヤマダタロウ",
        birth_date=date(1990, 5, 15),
        gender="male",
        nationality="日本",
        phone="090-1234-5678",
        email="yamada@example.com",
        emergency_contact_name="山田花子",
        emergency_contact_relation="配偶者",
        emergency_contact_phone="090-8765-4321",
        status="active",
    )
    db_session.add(tenant)
    db_session.commit()
    db_session.refresh(tenant)
    return tenant


@pytest.fixture
def sample_lease(db_session: Session, sample_tenant, sample_room):
    """テスト用の入居契約。部屋ステータスを occupied に更新。"""
    from src.backend.models import Lease
    # 部屋ステータスを occupied に
    sample_room.status = "occupied"
    db_session.flush()

    lease = Lease(
        tenant_id=sample_tenant.id,
        room_id=sample_room.id,
        move_in_date=date(2024, 1, 1),
        monthly_rent=Decimal("60000"),
        deposit=Decimal("120000"),
        key_money=Decimal("0"),
        is_active=True,
    )
    db_session.add(lease)
    db_session.commit()
    db_session.refresh(lease)
    return lease


@pytest.fixture
def sample_rent_billing(db_session: Session, sample_lease):
    """テスト用の家賃請求（未払い）。"""
    from src.backend.models import RentBilling
    billing = RentBilling(
        lease_id=sample_lease.id,
        billing_year=2025,
        billing_month=1,
        billing_amount=Decimal("60000"),
        is_prorated=False,
        due_date=date(2025, 1, 27),
        status="unpaid",
        paid_amount=Decimal("0"),
    )
    db_session.add(billing)
    db_session.commit()
    db_session.refresh(billing)
    return billing


@pytest.fixture
def sample_depreciation_schedule(db_session: Session, sample_owned_property):
    """
    テスト用の減価償却スケジュール（木造22年・5000万円・土地2000万円）。
    `calculate_depreciation_schedule` を実行して DB に格納。
    """
    from src.backend.models import DepreciationSchedule
    from src.backend.utils.depreciation import calculate_depreciation_schedule

    schedules = calculate_depreciation_schedule(
        purchase_price=Decimal("50000000"),
        land_price=Decimal("20000000"),
        useful_life_years=22,
        purchase_date=date(2020, 4, 1),
    )
    ds_list = []
    for sched in schedules:
        ds = DepreciationSchedule(
            property_id=sample_owned_property.id,
            fiscal_year=sched["fiscal_year"],
            depreciation_amount=float(sched["depreciation_amount"]),
            book_value_start=float(sched["book_value_start"]),
            book_value_end=float(sched["book_value_end"]),
            is_final_year=sched["is_final_year"],
        )
        db_session.add(ds)
        ds_list.append(ds)
    db_session.commit()
    return ds_list


@pytest.fixture
def admin_user(db_session: Session):
    """テスト用の管理ユーザー（認証テスト用）。"""
    from src.backend.models import AdminUser
    from src.backend.utils.security import hash_password

    user = db_session.query(AdminUser).filter_by(id=1).first()
    if not user:
        user = AdminUser(
            id=1,
            username="admin",
            password_hash=hash_password("TestPass123!"),
            failed_login_count=0,
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
    return user
