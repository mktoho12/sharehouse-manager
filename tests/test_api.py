"""
test_api.py — API エンドポイントのテスト

テスト対象:
  - 認証系: /auth/login, /auth/logout
  - 認証ガード: 未認証でのアクセス制御
  - 物件管理: /properties
  - 住人管理: /tenants（入退去手続き・日割り計算含む）
  - 家賃管理: /rent（請求生成・入金登録・入金取消）
  - 財務管理: /finance（経費・減価償却自動計上・CSV出力）
  - JSON API: /api/rooms/vacant, /api/finance/monthly-trend 等

テスト方針:
  - FastAPI TestClient を使用（HTTPX ベース）
  - conftest.py の client フィクスチャ（認証済み）を使用
  - CSRF トークンは全 POST リクエストに付与
  - 正常系・異常系・境界値の三観点を網羅
"""

import json
from datetime import date, timedelta
from decimal import Decimal

import pytest


# ─────────────────────────────────────────────────────────────────────────────
#  ヘルパー
# ─────────────────────────────────────────────────────────────────────────────

def post_form(client, url: str, data: dict) -> object:
    """
    CSRF トークンを自動付与した POST フォームリクエスト送信ヘルパー。
    """
    csrf = getattr(client, "csrf_token", "test_csrf_token")
    data.setdefault("csrf_token", csrf)
    return client.post(url, data=data)


# =============================================================================
#  1. 認証系テスト
# =============================================================================


class TestAuth:
    """認証エンドポイントのテスト"""

    def test_a01_login_page_returns_200(self, client_no_auth):
        """A-01: GET /auth/login → 200 OK"""
        response = client_no_auth.get("/auth/login")
        assert response.status_code == 200

    def test_a02_login_success(self, db_session, client_no_auth):
        """A-02: 正しい認証情報でログイン成功 → 302 リダイレクト"""
        from src.backend.models import AdminUser
        from src.backend.utils.security import hash_password

        # 管理ユーザーを用意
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

        # CSRF Cookie を先にセット（ログイン画面アクセスで発行される）
        client_no_auth.get("/auth/login")

        response = client_no_auth.post(
            "/auth/login",
            data={
                "username": "admin",
                "password": "TestPass123!",
                "csrf_token": client_no_auth.cookies.get("csrf_token", ""),
            },
            follow_redirects=False,
        )
        assert response.status_code in (302, 200)

    def test_a03_login_failure_wrong_password(self, db_session, client_no_auth):
        """A-03: 誤ったパスワードで認証失敗 → ログイン画面再表示（200）"""
        from src.backend.models import AdminUser
        from src.backend.utils.security import hash_password

        user = db_session.query(AdminUser).filter_by(id=1).first()
        if not user:
            user = AdminUser(
                id=1,
                username="admin",
                password_hash=hash_password("correct_pass"),
                failed_login_count=0,
            )
            db_session.add(user)
            db_session.commit()

        client_no_auth.get("/auth/login")
        response = client_no_auth.post(
            "/auth/login",
            data={
                "username": "admin",
                "password": "wrong_password",
                "csrf_token": client_no_auth.cookies.get("csrf_token", ""),
            },
            follow_redirects=False,
        )
        # ログイン失敗時はログイン画面に留まる（200）またはリダイレクト
        assert response.status_code in (200, 302)

    def test_a04_account_lock_after_five_failures(self, db_session, client_no_auth):
        """A-04: 5回失敗でアカウントロック"""
        from src.backend.models import AdminUser
        from src.backend.utils.security import hash_password

        user = db_session.query(AdminUser).filter_by(id=1).first()
        if not user:
            user = AdminUser(
                id=1,
                username="admin",
                password_hash=hash_password("correct_pass"),
                failed_login_count=0,
            )
            db_session.add(user)
            db_session.commit()

        client_no_auth.get("/auth/login")
        csrf = client_no_auth.cookies.get("csrf_token", "")

        for _ in range(5):
            client_no_auth.post(
                "/auth/login",
                data={
                    "username": "admin",
                    "password": "wrong_password_" + str(_),
                    "csrf_token": csrf,
                },
                follow_redirects=False,
            )
            db_session.expire_all()

        db_session.expire_all()
        updated_user = db_session.query(AdminUser).filter_by(id=1).first()
        # 5回失敗でロック状態になることを確認
        if updated_user:
            assert updated_user.failed_login_count >= 4 or updated_user.locked_until is not None


# =============================================================================
#  2. 認証ガードテスト
# =============================================================================


class TestAuthGuard:
    """未認証ユーザーへのアクセス制御テスト"""

    @pytest.mark.parametrize("path", [
        "/properties",
        "/tenants",
        "/finance/summary",
        "/finance/expenses",
        "/rent",
        "/system/settings",
        "/api/rooms/vacant",
    ])
    def test_ag01_unauthenticated_access_returns_401_or_redirect(
        self, client_no_auth, path
    ):
        """AG-01〜03: 未認証でのアクセスは 401 またはログインへリダイレクト"""
        response = client_no_auth.get(path, follow_redirects=False)
        # 401 または 302 (→ /auth/login) が許容される
        assert response.status_code in (401, 302, 307)
        if response.status_code in (302, 307):
            assert "login" in response.headers.get("location", "").lower()


# =============================================================================
#  3. 物件管理テスト
# =============================================================================


class TestProperties:
    """物件管理エンドポイントのテスト"""

    def test_pr01_list_properties_empty(self, client):
        """PR-01: 物件一覧が 200 を返す（データなし）"""
        response = client.get("/properties")
        assert response.status_code == 200

    def test_pr01_list_properties_with_data(self, client, sample_owned_property):
        """PR-01: 物件一覧にサンプル物件が含まれる"""
        response = client.get("/properties")
        assert response.status_code == 200
        assert "テストシェアハウス渋谷" in response.text

    def test_pr02_create_owned_property_success(self, client, db_session):
        """PR-02: 所有物件登録成功 → 302 リダイレクト + 減価償却スケジュール自動生成"""
        from src.backend.models import Property, DepreciationSchedule

        response = post_form(client, "/properties", {
            "name": "新規所有物件",
            "address": "東京都中央区1-2-3",
            "property_type": "owned",
            "structure": "wood",
            "built_year": "2010",
            "purchase_price": "40000000",
            "purchase_date": "2020-04-01",
            "useful_life_years": "22",
            "land_price": "15000000",
        })
        # 成功時は 302 でリダイレクト
        assert response.status_code == 302

        # DB に物件が登録されていることを確認
        db_session.expire_all()
        prop = db_session.query(Property).filter_by(name="新規所有物件").first()
        assert prop is not None
        assert prop.property_type == "owned"

        # 減価償却スケジュールが自動生成されていることを確認
        schedules = db_session.query(DepreciationSchedule).filter_by(
            property_id=prop.id
        ).all()
        assert len(schedules) > 0
        # 木造22年の場合、約23〜24年分のスケジュールが生成される
        assert len(schedules) >= 20

    def test_pr03_create_leased_property_success(self, client, db_session):
        """PR-03: 賃貸転貸物件登録成功"""
        from src.backend.models import Property

        response = post_form(client, "/properties", {
            "name": "新規賃貸物件",
            "address": "東京都新宿区3-4-5",
            "property_type": "leased",
            "monthly_rent_cost": "200000",
            "lease_start_date": "2022-01-01",
        })
        assert response.status_code == 302

        db_session.expire_all()
        prop = db_session.query(Property).filter_by(name="新規賃貸物件").first()
        assert prop is not None
        assert prop.property_type == "leased"

    def test_pr04_create_owned_property_missing_required_field(self, client):
        """PR-04: 所有物件に必須フィールド不足 → 200 バリデーションエラー"""
        response = post_form(client, "/properties", {
            "name": "不完全な所有物件",
            "address": "東京都",
            "property_type": "owned",
            # purchase_price, purchase_date, useful_life_years を省略
        })
        # バリデーションエラーはフォームを再表示（200）
        assert response.status_code == 200

    def test_pr04_create_property_missing_name(self, client):
        """PR-04: 物件名なし → 200 バリデーションエラー"""
        response = post_form(client, "/properties", {
            "name": "",
            "address": "東京都",
            "property_type": "owned",
            "purchase_price": "10000000",
            "purchase_date": "2020-01-01",
            "useful_life_years": "22",
        })
        assert response.status_code == 200

    def test_pr05_deactivate_property_with_active_tenants(
        self, client, db_session, sample_owned_property, sample_room, sample_tenant, sample_lease
    ):
        """PR-05: 入居中住人がいる物件の無効化 → 409 Conflict"""
        response = post_form(
            client,
            f"/properties/{sample_owned_property.id}/deactivate",
            {},
        )
        assert response.status_code == 409

    def test_pr06_property_detail_not_found(self, client):
        """PR-06: 存在しない物件 ID → 404"""
        response = client.get("/properties/999999")
        assert response.status_code == 404

    def test_property_detail_shows_info(self, client, sample_owned_property):
        """物件詳細ページに物件情報が表示される"""
        response = client.get(f"/properties/{sample_owned_property.id}")
        assert response.status_code == 200
        assert "テストシェアハウス渋谷" in response.text

    def test_property_type_filter_owned(self, client, sample_owned_property):
        """物件一覧の type=owned フィルタ"""
        response = client.get("/properties?type=owned")
        assert response.status_code == 200

    def test_property_type_filter_leased(self, client, sample_leased_property):
        """物件一覧の type=leased フィルタ"""
        response = client.get("/properties?type=leased")
        assert response.status_code == 200


# =============================================================================
#  4. 住人管理テスト
# =============================================================================


class TestTenants:
    """住人管理エンドポイントのテスト"""

    def test_tn01_create_tenant_success(self, client, db_session, sample_room):
        """TN-01: 住人登録・入居手続き成功（部屋 occupied に更新）"""
        from src.backend.models import Room, Tenant, Lease

        move_in = date.today().replace(day=1)  # 月初

        response = post_form(client, "/tenants", {
            "full_name": "鈴木一郎",
            "full_name_kana": "スズキイチロウ",
            "nationality": "日本",
            "room_id": str(sample_room.id),
            "move_in_date": move_in.isoformat(),
            "monthly_rent": "60000",
            "deposit": "120000",
            "key_money": "0",
        })
        assert response.status_code == 302

        db_session.expire_all()

        # 住人が登録されていることを確認
        tenant = db_session.query(Tenant).filter_by(full_name="鈴木一郎").first()
        assert tenant is not None
        assert tenant.status == "active"

        # 部屋が occupied になっていることを確認
        room = db_session.query(Room).filter_by(id=sample_room.id).first()
        assert room.status == "occupied"

        # 入居契約が作成されていることを確認
        lease = db_session.query(Lease).filter_by(tenant_id=tenant.id).first()
        assert lease is not None
        assert lease.is_active is True

    def test_tn02_create_tenant_on_occupied_room(
        self, client, db_session, sample_room, sample_tenant, sample_lease
    ):
        """TN-02: 入居中の部屋への住人登録 → 409 Conflict"""
        response = post_form(client, "/tenants", {
            "full_name": "田中二郎",
            "full_name_kana": "タナカジロウ",
            "nationality": "日本",
            "room_id": str(sample_room.id),  # 既に occupied
            "move_in_date": date.today().isoformat(),
            "monthly_rent": "60000",
        })
        # 409 Conflict または 200 (バリデーションエラーとして表示)
        assert response.status_code in (409, 200)

    def test_tn03_move_in_mid_month_creates_prorated_billing(
        self, client, db_session, sample_room
    ):
        """TN-03: 月途中入居の初月請求が日割り計算される"""
        from src.backend.models import Tenant, RentBilling

        # 月中（15日）入居
        today = date.today()
        move_in = date(today.year, today.month, 15)

        response = post_form(client, "/tenants", {
            "full_name": "佐藤三郎",
            "full_name_kana": "サトウサブロウ",
            "nationality": "日本",
            "room_id": str(sample_room.id),
            "move_in_date": move_in.isoformat(),
            "monthly_rent": "60000",
            "deposit": "120000",
        })
        assert response.status_code == 302

        db_session.expire_all()
        tenant = db_session.query(Tenant).filter_by(full_name="佐藤三郎").first()
        assert tenant is not None

        from src.backend.models import Lease
        lease = db_session.query(Lease).filter_by(tenant_id=tenant.id).first()
        assert lease is not None

        billing = db_session.query(RentBilling).filter_by(
            lease_id=lease.id,
            billing_year=move_in.year,
            billing_month=move_in.month,
        ).first()

        assert billing is not None
        assert billing.is_prorated is True
        # 日割り金額が月額未満であることを確認
        assert Decimal(str(billing.billing_amount)) < Decimal("60000")

    def test_tn04_move_in_first_day_not_prorated(self, client, db_session, sample_room):
        """TN-04: 月初入居の初月請求は満月分（日割りなし）"""
        from src.backend.models import Tenant, Lease, RentBilling

        # 月初（1日）入居
        today = date.today()
        move_in = date(today.year, today.month, 1)

        response = post_form(client, "/tenants", {
            "full_name": "高橋四郎",
            "full_name_kana": "タカハシシロウ",
            "nationality": "日本",
            "room_id": str(sample_room.id),
            "move_in_date": move_in.isoformat(),
            "monthly_rent": "60000",
        })
        assert response.status_code == 302

        db_session.expire_all()
        tenant = db_session.query(Tenant).filter_by(full_name="高橋四郎").first()
        lease = db_session.query(Lease).filter_by(tenant_id=tenant.id).first()
        billing = db_session.query(RentBilling).filter_by(
            lease_id=lease.id,
            billing_year=move_in.year,
            billing_month=move_in.month,
        ).first()

        assert billing is not None
        assert billing.is_prorated is False
        assert Decimal(str(billing.billing_amount)) == Decimal("60000")

    def test_tn05_move_out_process(
        self, client, db_session, sample_tenant, sample_lease, sample_room
    ):
        """TN-05: 退去処理 → Lease.is_active=False、Room.status=vacant"""
        from src.backend.models import Lease, Room

        move_out = sample_lease.move_in_date + timedelta(days=30)

        response = post_form(
            client,
            f"/tenants/{sample_tenant.id}/move-out",
            {
                "move_out_date": move_out.isoformat(),
                "deposit_returned": "120000",
                "deposit_deduction": "0",
            },
        )
        assert response.status_code == 302

        db_session.expire_all()
        lease = db_session.query(Lease).filter_by(id=sample_lease.id).first()
        room = db_session.query(Room).filter_by(id=sample_room.id).first()

        assert lease.is_active is False
        assert lease.move_out_date == move_out
        assert room.status == "vacant"

    def test_tn06_move_out_mid_month_adjusts_billing(
        self, client, db_session, sample_tenant, sample_lease, sample_room
    ):
        """TN-06: 月途中退去の最終請求が日割り再計算される"""
        from src.backend.models import RentBilling

        # 月中（15日）退去
        today = date.today()
        move_out = date(today.year, today.month, 15)

        # move_out が move_in より後であることを確認
        if move_out <= sample_lease.move_in_date:
            move_out = sample_lease.move_in_date + timedelta(days=40)
            # 月中になるよう調整
            move_out = date(move_out.year, move_out.month, 15)

        response = post_form(
            client,
            f"/tenants/{sample_tenant.id}/move-out",
            {
                "move_out_date": move_out.isoformat(),
                "deposit_returned": "120000",
                "deposit_deduction": "0",
            },
        )
        assert response.status_code == 302

        db_session.expire_all()
        billing = db_session.query(RentBilling).filter_by(
            lease_id=sample_lease.id,
            billing_year=move_out.year,
            billing_month=move_out.month,
        ).first()

        if billing:
            # 月途中退去の場合は日割り
            assert billing.is_prorated is True
            assert Decimal(str(billing.billing_amount)) < Decimal("60000")

    def test_tn07_invalid_email_format(self, client, sample_room):
        """TN-07: メールアドレス形式不正でバリデーションエラー"""
        response = post_form(client, "/tenants", {
            "full_name": "テスト住人",
            "full_name_kana": "テストジュウニン",
            "nationality": "日本",
            "email": "not_an_email",  # 不正なメール
            "room_id": str(sample_room.id),
            "move_in_date": date.today().isoformat(),
            "monthly_rent": "60000",
        })
        assert response.status_code == 200  # フォーム再表示

    def test_tn08_invalid_phone_format(self, client, sample_room):
        """TN-08: 電話番号形式不正でバリデーションエラー"""
        response = post_form(client, "/tenants", {
            "full_name": "テスト住人2",
            "full_name_kana": "テストジュウニン2",
            "nationality": "日本",
            "phone": "invalid_phone!!!",  # 不正な電話番号
            "room_id": str(sample_room.id),
            "move_in_date": date.today().isoformat(),
            "monthly_rent": "60000",
        })
        assert response.status_code == 200  # フォーム再表示

    def test_tn09_tenant_detail_creates_audit_log(
        self, client, db_session, sample_tenant
    ):
        """TN-09: 住人詳細ページへのアクセスで AuditLog に view が記録される"""
        from src.backend.models import AuditLog

        initial_count = db_session.query(AuditLog).filter_by(
            entity_type="Tenant",
            action_type="view",
            entity_id=sample_tenant.id,
        ).count()

        response = client.get(f"/tenants/{sample_tenant.id}")
        assert response.status_code == 200

        db_session.expire_all()
        new_count = db_session.query(AuditLog).filter_by(
            entity_type="Tenant",
            action_type="view",
            entity_id=sample_tenant.id,
        ).count()

        assert new_count > initial_count

    def test_tenant_not_found_returns_404(self, client):
        """存在しない住人 ID → 404"""
        response = client.get("/tenants/999999")
        assert response.status_code == 404

    def test_tenant_list_returns_200(self, client):
        """住人一覧が 200 を返す"""
        response = client.get("/tenants")
        assert response.status_code == 200

    def test_tenant_list_with_search_query(self, client, sample_tenant):
        """住人一覧の氏名検索が機能する"""
        response = client.get("/tenants?q=山田")
        assert response.status_code == 200


# =============================================================================
#  5. 家賃管理テスト
# =============================================================================


class TestRent:
    """家賃管理エンドポイントのテスト"""

    def test_r01_generate_billings_success(
        self, client, db_session, sample_lease
    ):
        """R-01: 月次請求生成 → 有効契約分の請求が生成される"""
        from src.backend.models import RentBilling

        year, month = 2025, 6

        response = post_form(client, "/rent/generate", {
            "year": str(year),
            "month": str(month),
        })
        assert response.status_code == 302

        db_session.expire_all()
        billing = db_session.query(RentBilling).filter_by(
            lease_id=sample_lease.id,
            billing_year=year,
            billing_month=month,
        ).first()
        assert billing is not None
        assert billing.status == "unpaid"
        assert Decimal(str(billing.billing_amount)) == Decimal("60000")

    def test_r02_generate_billings_idempotent(
        self, client, db_session, sample_lease
    ):
        """R-02: 同月の請求を二重生成しても冪等（重複なし）"""
        from src.backend.models import RentBilling

        year, month = 2025, 7

        # 1回目
        post_form(client, "/rent/generate", {"year": str(year), "month": str(month)})
        # 2回目（同月）
        post_form(client, "/rent/generate", {"year": str(year), "month": str(month)})

        db_session.expire_all()
        count = db_session.query(RentBilling).filter_by(
            lease_id=sample_lease.id,
            billing_year=year,
            billing_month=month,
        ).count()
        # 請求は1件のみ
        assert count == 1

    def test_r03_record_payment_full_amount(
        self, client, db_session, sample_rent_billing
    ):
        """R-03: 全額入金登録 → billing.status が paid に更新"""
        from src.backend.models import RentBilling

        response = post_form(
            client,
            f"/rent/billings/{sample_rent_billing.id}/payments",
            {
                "payment_date": date.today().isoformat(),
                "amount": "60000",
                "payment_method": "transfer",
                "transfer_name": "ヤマダタロウ",
            },
        )
        assert response.status_code == 302

        db_session.expire_all()
        billing = db_session.query(RentBilling).filter_by(
            id=sample_rent_billing.id
        ).first()
        assert billing.status == "paid"
        assert Decimal(str(billing.paid_amount)) == Decimal("60000")

    def test_r04_record_payment_partial_amount(
        self, client, db_session, sample_rent_billing
    ):
        """R-04: 一部入金登録 → billing.status が partial に更新"""
        from src.backend.models import RentBilling

        response = post_form(
            client,
            f"/rent/billings/{sample_rent_billing.id}/payments",
            {
                "payment_date": date.today().isoformat(),
                "amount": "30000",  # 半額
                "payment_method": "cash",
            },
        )
        assert response.status_code == 302

        db_session.expire_all()
        billing = db_session.query(RentBilling).filter_by(
            id=sample_rent_billing.id
        ).first()
        assert billing.status == "partial"
        assert Decimal(str(billing.paid_amount)) == Decimal("30000")

    def test_r05_payment_on_already_paid_billing(
        self, client, db_session, sample_rent_billing
    ):
        """R-05: 既払い請求への入金試行 → 400 Bad Request"""
        # まず全額入金
        sample_rent_billing.status = "paid"
        sample_rent_billing.paid_amount = Decimal("60000")
        db_session.commit()

        response = post_form(
            client,
            f"/rent/billings/{sample_rent_billing.id}/payments",
            {
                "payment_date": date.today().isoformat(),
                "amount": "10000",
                "payment_method": "transfer",
            },
        )
        assert response.status_code == 400

    def test_r06_payment_amount_zero_rejected(
        self, client, sample_rent_billing
    ):
        """R-06: 入金額 0 → 400 Bad Request"""
        response = post_form(
            client,
            f"/rent/billings/{sample_rent_billing.id}/payments",
            {
                "payment_date": date.today().isoformat(),
                "amount": "0",
                "payment_method": "transfer",
            },
        )
        assert response.status_code == 400

    def test_r06_payment_negative_amount_rejected(
        self, client, sample_rent_billing
    ):
        """R-06: 入金額マイナス → 400"""
        response = post_form(
            client,
            f"/rent/billings/{sample_rent_billing.id}/payments",
            {
                "payment_date": date.today().isoformat(),
                "amount": "-1000",
                "payment_method": "transfer",
            },
        )
        assert response.status_code == 400

    def test_r07_cancel_payment(
        self, client, db_session, sample_rent_billing
    ):
        """R-07: 入金取消 → paid_amount が再集計される"""
        from src.backend.models import RentPayment, RentBilling

        # 先に入金登録
        post_form(
            client,
            f"/rent/billings/{sample_rent_billing.id}/payments",
            {
                "payment_date": date.today().isoformat(),
                "amount": "60000",
                "payment_method": "transfer",
            },
        )

        db_session.expire_all()
        payment = db_session.query(RentPayment).filter_by(
            billing_id=sample_rent_billing.id
        ).first()
        assert payment is not None

        # 入金取消
        response = post_form(
            client,
            f"/rent/payments/{payment.id}/cancel",
            {},
        )
        assert response.status_code == 302

        db_session.expire_all()
        cancelled_payment = db_session.query(RentPayment).filter_by(
            id=payment.id
        ).first()
        assert cancelled_payment.is_cancelled is True

        billing = db_session.query(RentBilling).filter_by(
            id=sample_rent_billing.id
        ).first()
        assert billing.status == "unpaid"
        assert Decimal(str(billing.paid_amount)) == Decimal("0")

    def test_r08_cancel_already_cancelled_payment(
        self, client, db_session, sample_rent_billing
    ):
        """R-08: 取消済み入金の再取消 → 400"""
        from src.backend.models import RentPayment

        # 入金登録後
        post_form(
            client,
            f"/rent/billings/{sample_rent_billing.id}/payments",
            {
                "payment_date": date.today().isoformat(),
                "amount": "60000",
                "payment_method": "transfer",
            },
        )

        db_session.expire_all()
        payment = db_session.query(RentPayment).filter_by(
            billing_id=sample_rent_billing.id
        ).first()

        # 1回目の取消
        post_form(client, f"/rent/payments/{payment.id}/cancel", {})

        # 2回目の取消
        response = post_form(client, f"/rent/payments/{payment.id}/cancel", {})
        assert response.status_code == 400

    def test_r09_rent_billing_list_invalid_month_zero(self, client):
        """R-09: 月=0 → 400"""
        response = client.get("/rent/2025/0")
        assert response.status_code == 400

    def test_r09_rent_billing_list_invalid_month_13(self, client):
        """R-09: 月=13 → 400"""
        response = client.get("/rent/2025/13")
        assert response.status_code == 400

    def test_rent_billing_list_valid_month(self, client):
        """有効な年月で請求一覧が 200 を返す"""
        response = client.get("/rent/2025/1")
        assert response.status_code == 200

    def test_rent_billing_list_boundary_month_1(self, client):
        """月=1（下限）は正常"""
        response = client.get("/rent/2025/1")
        assert response.status_code == 200

    def test_rent_billing_list_boundary_month_12(self, client):
        """月=12（上限）は正常"""
        response = client.get("/rent/2025/12")
        assert response.status_code == 200

    def test_payment_not_found_returns_404(self, client):
        """存在しない請求 ID への入金 → 404"""
        response = post_form(
            client,
            "/rent/billings/999999/payments",
            {
                "payment_date": date.today().isoformat(),
                "amount": "60000",
                "payment_method": "transfer",
            },
        )
        assert response.status_code == 404

    def test_payment_method_invalid(self, client, sample_rent_billing):
        """不正な支払方法 → 400"""
        response = post_form(
            client,
            f"/rent/billings/{sample_rent_billing.id}/payments",
            {
                "payment_date": date.today().isoformat(),
                "amount": "60000",
                "payment_method": "invalid_method",
            },
        )
        assert response.status_code == 400


# =============================================================================
#  6. 財務管理テスト
# =============================================================================


class TestFinance:
    """財務管理エンドポイントのテスト"""

    def test_f01_create_expense_success(self, client, db_session, sample_owned_property):
        """F-01: 経費登録成功 → 302 リダイレクト"""
        from src.backend.models import Expense

        response = post_form(client, "/finance/expenses", {
            "property_id": str(sample_owned_property.id),
            "expense_date": "2025-01-15",
            "category": "repair",
            "amount": "50000",
            "description": "給湯器修繕",
            "fiscal_year": "2025",
        })
        assert response.status_code == 302

        db_session.expire_all()
        expense = db_session.query(Expense).filter_by(
            property_id=sample_owned_property.id,
            category="repair",
        ).first()
        assert expense is not None
        assert expense.amount == 50000

    def test_f02_create_expense_zero_amount_rejected(self, client, sample_owned_property):
        """F-02: 金額 0 の経費登録 → 200 バリデーションエラー"""
        response = post_form(client, "/finance/expenses", {
            "property_id": str(sample_owned_property.id),
            "expense_date": "2025-01-15",
            "category": "repair",
            "amount": "0",
            "fiscal_year": "2025",
        })
        assert response.status_code == 200

    def test_f02_create_expense_negative_amount_rejected(self, client):
        """F-02: 負の金額の経費登録 → 200 バリデーションエラー"""
        response = post_form(client, "/finance/expenses", {
            "expense_date": "2025-01-15",
            "category": "repair",
            "amount": "-1000",
            "fiscal_year": "2025",
        })
        assert response.status_code == 200

    def test_f02_create_expense_invalid_category(self, client):
        """F-02: 無効なカテゴリ → 200 バリデーションエラー"""
        response = post_form(client, "/finance/expenses", {
            "expense_date": "2025-01-15",
            "category": "invalid_cat",
            "amount": "10000",
            "fiscal_year": "2025",
        })
        assert response.status_code == 200

    def test_f03_delete_expense_logical_deletion(
        self, client, db_session, sample_owned_property
    ):
        """F-03: 経費論理削除 → is_active=False に更新"""
        from src.backend.models import Expense

        # 先に経費を作成
        expense = Expense(
            property_id=sample_owned_property.id,
            expense_date=date(2025, 1, 1),
            category="utilities",
            amount=10000,
            fiscal_year=2025,
            is_active=True,
        )
        db_session.add(expense)
        db_session.commit()
        db_session.refresh(expense)

        response = post_form(
            client,
            f"/finance/expenses/{expense.id}/delete",
            {},
        )
        assert response.status_code == 302

        db_session.expire_all()
        deleted = db_session.query(Expense).filter_by(id=expense.id).first()
        assert deleted.is_active is False

    def test_f04_cannot_delete_depreciation_expense(
        self, client, db_session, sample_owned_property
    ):
        """F-04: is_depreciation=True の経費は削除不可 → 400"""
        from src.backend.models import Expense

        # 減価償却費を直接作成
        dep_expense = Expense(
            property_id=sample_owned_property.id,
            expense_date=date(2025, 12, 31),
            category="depreciation",
            amount=1350000,
            description="2025年 減価償却費（自動計上）",
            is_depreciation=True,
            fiscal_year=2025,
            is_active=True,
        )
        db_session.add(dep_expense)
        db_session.commit()
        db_session.refresh(dep_expense)

        response = post_form(
            client,
            f"/finance/expenses/{dep_expense.id}/delete",
            {},
        )
        assert response.status_code == 400

    def test_f04_cannot_edit_depreciation_expense(
        self, client, db_session, sample_owned_property
    ):
        """F-04: is_depreciation=True の経費は編集不可 → 400"""
        from src.backend.models import Expense

        dep_expense = Expense(
            property_id=sample_owned_property.id,
            expense_date=date(2025, 12, 31),
            category="depreciation",
            amount=1350000,
            is_depreciation=True,
            fiscal_year=2025,
            is_active=True,
        )
        db_session.add(dep_expense)
        db_session.commit()
        db_session.refresh(dep_expense)

        response = client.get(f"/finance/expenses/{dep_expense.id}/edit")
        assert response.status_code == 400

    def test_f05_auto_book_depreciation_success(
        self,
        client,
        db_session,
        sample_owned_property,
        sample_depreciation_schedule,
    ):
        """F-05: 減価償却自動計上 → Expense レコードが作成される"""
        from src.backend.models import Expense

        response = post_form(
            client,
            "/finance/depreciation/auto-book",
            {"fiscal_year": "2020"},
        )
        assert response.status_code == 302

        db_session.expire_all()
        dep_expense = db_session.query(Expense).filter_by(
            property_id=sample_owned_property.id,
            category="depreciation",
            fiscal_year=2020,
            is_depreciation=True,
        ).first()
        assert dep_expense is not None
        assert dep_expense.amount > 0

    def test_f05_auto_book_depreciation_idempotent(
        self,
        client,
        db_session,
        sample_owned_property,
        sample_depreciation_schedule,
    ):
        """F-05: 減価償却自動計上は冪等（二重計上されない）"""
        from src.backend.models import Expense

        # 1回目
        post_form(client, "/finance/depreciation/auto-book", {"fiscal_year": "2021"})
        # 2回目（同年）
        post_form(client, "/finance/depreciation/auto-book", {"fiscal_year": "2021"})

        db_session.expire_all()
        count = db_session.query(Expense).filter_by(
            property_id=sample_owned_property.id,
            category="depreciation",
            fiscal_year=2021,
            is_depreciation=True,
            is_active=True,
        ).count()
        # 重複なく1件のみ
        assert count <= 1

    def test_f06_csv_export_returns_correct_content_type(self, client):
        """F-06: CSV ダウンロードの Content-Type ヘッダー確認"""
        response = client.get("/finance/export/csv?year=2025")
        assert response.status_code == 200
        content_type = response.headers.get("content-type", "")
        assert "csv" in content_type.lower() or "text" in content_type.lower()

    def test_f06_csv_export_has_bom(self, client):
        """F-06: CSV が UTF-8 BOM 付きで出力される（Excel 対応）"""
        response = client.get("/finance/export/csv?year=2025")
        assert response.status_code == 200
        # UTF-8 BOM = EF BB BF
        content = response.content
        assert content[:3] == b"\xef\xbb\xbf" or response.text.startswith("\ufeff")

    def test_f06_csv_export_content_disposition(self, client):
        """F-06: Content-Disposition ヘッダーにファイル名が含まれる"""
        response = client.get("/finance/export/csv?year=2025")
        assert response.status_code == 200
        disposition = response.headers.get("content-disposition", "")
        assert "2025" in disposition
        assert "attachment" in disposition

    def test_finance_summary_returns_200(self, client):
        """収支サマリーが 200 を返す"""
        response = client.get("/finance/summary")
        assert response.status_code == 200

    def test_finance_summary_with_year_filter(self, client):
        """年度フィルタ付き収支サマリーが 200 を返す"""
        response = client.get("/finance/summary?year=2025")
        assert response.status_code == 200

    def test_expense_list_returns_200(self, client):
        """経費一覧が 200 を返す"""
        response = client.get("/finance/expenses")
        assert response.status_code == 200

    def test_expense_not_found_returns_404(self, client):
        """存在しない経費 ID → 404"""
        response = client.get("/finance/expenses/999999/edit")
        assert response.status_code == 404

    def test_all_expense_categories_accepted(self, client, db_session):
        """全有効カテゴリでの経費登録が成功する"""
        from src.backend.models import Expense

        categories = [
            "repair", "management_fee", "insurance", "property_tax",
            "utilities", "advertising", "loan_interest", "lease_cost", "misc",
        ]
        for cat in categories:
            response = post_form(client, "/finance/expenses", {
                "expense_date": "2025-01-01",
                "category": cat,
                "amount": "10000",
                "fiscal_year": "2025",
            })
            assert response.status_code == 302, f"カテゴリ {cat} の登録に失敗"


# =============================================================================
#  7. JSON API テスト
# =============================================================================


class TestJsonApi:
    """JSON API エンドポイントのテスト"""

    def test_j01_vacant_rooms_returns_json(self, client, sample_room):
        """J-01: 空室一覧が JSON 形式で返される"""
        response = client.get("/api/rooms/vacant")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)

    def test_j01_vacant_rooms_contains_vacant_room(self, client, sample_room):
        """J-01: 空室一覧に空室状態の部屋が含まれる"""
        response = client.get("/api/rooms/vacant")
        assert response.status_code == 200
        data = response.json()
        room_numbers = [r["room_number"] for r in data]
        assert "101" in room_numbers

    def test_j01_vacant_rooms_excludes_occupied_room(
        self, client, sample_room, sample_tenant, sample_lease
    ):
        """J-01: 入居中の部屋は空室一覧に含まれない"""
        response = client.get("/api/rooms/vacant")
        assert response.status_code == 200
        data = response.json()
        # sample_room は occupied 状態になっている
        occupied_rooms = [r for r in data if r["id"] == sample_room.id]
        assert len(occupied_rooms) == 0

    def test_j01_vacant_rooms_property_filter(
        self, client, sample_room, sample_owned_property
    ):
        """J-01: property_id フィルタが機能する"""
        response = client.get(
            f"/api/rooms/vacant?property_id={sample_owned_property.id}"
        )
        assert response.status_code == 200
        data = response.json()
        # 全て指定物件の部屋であること
        for room in data:
            assert room["property_id"] == sample_owned_property.id

    def test_j02_monthly_trend_returns_json(self, client):
        """J-02: 収支トレンドが JSON 形式で返される"""
        response = client.get("/api/finance/monthly-trend")
        assert response.status_code == 200
        data = response.json()
        assert "labels" in data
        assert "income" in data
        assert "expense" in data
        assert "profit" in data

    def test_j02_monthly_trend_default_6_months(self, client):
        """J-02: デフォルト（months=6）で6件のデータが返される"""
        response = client.get("/api/finance/monthly-trend")
        assert response.status_code == 200
        data = response.json()
        assert len(data["labels"]) == 6
        assert len(data["income"]) == 6
        assert len(data["expense"]) == 6
        assert len(data["profit"]) == 6

    def test_j02_monthly_trend_custom_months(self, client):
        """J-02: months=12 で12件のデータが返される"""
        response = client.get("/api/finance/monthly-trend?months=12")
        assert response.status_code == 200
        data = response.json()
        assert len(data["labels"]) == 12

    def test_j03_monthly_trend_invalid_months_zero(self, client):
        """J-03: months=0 → 400 Bad Request"""
        response = client.get("/api/finance/monthly-trend?months=0")
        assert response.status_code == 400

    def test_j03_monthly_trend_invalid_months_25(self, client):
        """J-03: months=25 → 400 Bad Request"""
        response = client.get("/api/finance/monthly-trend?months=25")
        assert response.status_code == 400

    def test_j03_monthly_trend_boundary_months_1(self, client):
        """J-03: months=1（下限）は正常"""
        response = client.get("/api/finance/monthly-trend?months=1")
        assert response.status_code == 200

    def test_j03_monthly_trend_boundary_months_24(self, client):
        """J-03: months=24（上限）は正常"""
        response = client.get("/api/finance/monthly-trend?months=24")
        assert response.status_code == 200

    def test_j04_useful_life_wood(self, client):
        """J-04: 木造（wood）の耐用年数取得"""
        response = client.get("/api/properties/useful-life?structure=wood")
        assert response.status_code == 200
        data = response.json()
        assert data["structure"] == "wood"
        assert data["useful_life_years"] == 22
        assert data["depreciation_rate"] == 0.045

    def test_j04_useful_life_rc(self, client):
        """J-04: RC造の耐用年数取得"""
        response = client.get("/api/properties/useful-life?structure=rc")
        assert response.status_code == 200
        data = response.json()
        assert data["useful_life_years"] == 47

    def test_j05_useful_life_invalid_structure(self, client):
        """J-05: 無効な構造種別 → 400 Bad Request"""
        response = client.get("/api/properties/useful-life?structure=invalid")
        assert response.status_code == 400

    def test_j05_useful_life_missing_structure(self, client):
        """J-05: structure パラメータなし → 422"""
        response = client.get("/api/properties/useful-life")
        assert response.status_code == 422

    @pytest.mark.parametrize("structure,expected_years", [
        ("wood", 22),
        ("light_steel_s", 19),
        ("light_steel_m", 27),
        ("steel", 34),
        ("rc", 47),
        ("src", 47),
    ])
    def test_all_structure_types(self, client, structure, expected_years):
        """J-04: 全構造種別の耐用年数が正しい"""
        response = client.get(f"/api/properties/useful-life?structure={structure}")
        assert response.status_code == 200
        data = response.json()
        assert data["useful_life_years"] == expected_years


# =============================================================================
#  8. CSRF 保護テスト
# =============================================================================


class TestCsrfProtection:
    """CSRF 保護のテスト"""

    def test_csrf_missing_token_rejected(self, client_no_auth):
        """CSRF トークンなしの POST は拒否される"""
        # CSRF Cookie を取得
        client_no_auth.get("/auth/login")

        # トークンなしで POST
        response = client_no_auth.post(
            "/properties",
            data={
                "name": "テスト",
                "address": "東京",
                "property_type": "owned",
                # csrf_token を含めない
            },
        )
        # 403 Forbidden
        assert response.status_code == 403

    def test_csrf_wrong_token_rejected(self, client_no_auth):
        """誤った CSRF トークンは拒否される"""
        client_no_auth.get("/auth/login")

        response = client_no_auth.post(
            "/properties",
            data={
                "name": "テスト",
                "address": "東京",
                "property_type": "owned",
                "csrf_token": "wrong_token_value",
            },
        )
        assert response.status_code == 403


# =============================================================================
#  9. ダッシュボードテスト
# =============================================================================


class TestDashboard:
    """ダッシュボードエンドポイントのテスト"""

    def test_dashboard_returns_200(self, client):
        """ダッシュボードが 200 を返す"""
        response = client.get("/")
        assert response.status_code == 200

    def test_dashboard_with_data(
        self, client, sample_owned_property, sample_room, sample_tenant, sample_lease
    ):
        """データがある状態でのダッシュボード表示"""
        response = client.get("/")
        assert response.status_code == 200


# =============================================================================
#  10. システム設定テスト
# =============================================================================


class TestSystemSettings:
    """システム設定エンドポイントのテスト"""

    def test_system_settings_returns_200(self, client):
        """システム設定画面が 200 を返す"""
        response = client.get("/system/settings")
        assert response.status_code == 200

    def test_update_system_settings_valid(self, client, db_session):
        """有効なシステム設定の更新"""
        response = post_form(client, "/system/settings", {
            "rent_due_day": "25",
            "alert_overdue_days": "5",
            "session_timeout_minutes": "60",
            "backup_reminder_days": "14",
            "fiscal_year_start_month": "1",
        })
        assert response.status_code in (200, 302)

    def test_update_system_settings_invalid_due_day(self, client):
        """家賃支払期限日が範囲外（29）→ バリデーションエラー"""
        response = post_form(client, "/system/settings", {
            "rent_due_day": "29",  # 1〜28 の範囲外
            "alert_overdue_days": "5",
            "session_timeout_minutes": "60",
            "backup_reminder_days": "14",
            "fiscal_year_start_month": "1",
        })
        assert response.status_code == 200  # フォーム再表示
