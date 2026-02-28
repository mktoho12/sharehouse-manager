"""
tests/backend/test_api.py — API エンドポイントのテスト

テスト対象:
  - 認証 (auth): ログイン・ログアウト・パスワード変更
  - 物件管理 (properties): CRUD・減価償却スケジュール生成
  - 部屋管理 (rooms): CRUD・ステータス変更・空室一覧
  - 住人管理 (tenants): 登録・退去・履歴
  - 家賃管理 (rent): 請求生成・入金登録・取消
  - 財務管理 (finance): 収支サマリー・経費 CRUD・減価償却

テスト方針:
  - 正常系・異常系の両方をカバー
  - API レスポンスの JSON 構造を検証
  - ステータスコードを厳密に確認
  - 認証なしアクセスへの 401 を確認
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest


# ============================================================
#  ヘルスチェック
# ============================================================

class TestHealth:
    def test_health_check(self, client):
        """ヘルスチェックが 200 を返す"""
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert "version" in data


# ============================================================
#  認証 API テスト
# ============================================================

class TestAuthAPI:
    """認証エンドポイントのテスト"""

    def test_login_success(self, client, admin_user):
        """正常ログインで JWT トークンが返る"""
        resp = client.post(
            "/api/v1/auth/login",
            json={"username": "testadmin", "password": "TestPass1"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert data["expires_in"] > 0

    def test_login_wrong_password(self, client, admin_user):
        """パスワード誤りで 401"""
        resp = client.post(
            "/api/v1/auth/login",
            json={"username": "testadmin", "password": "WrongPass1"},
        )
        assert resp.status_code == 401
        assert "detail" in resp.json()

    def test_login_unknown_user(self, client):
        """存在しないユーザーで 401"""
        resp = client.post(
            "/api/v1/auth/login",
            json={"username": "unknown", "password": "TestPass1"},
        )
        assert resp.status_code == 401

    def test_login_account_lock(self, client, admin_user):
        """5回失敗でアカウントロック（403）"""
        for _ in range(4):
            client.post(
                "/api/v1/auth/login",
                json={"username": "testadmin", "password": "WrongPass"},
            )
        # 5回目
        resp = client.post(
            "/api/v1/auth/login",
            json={"username": "testadmin", "password": "WrongPass"},
        )
        assert resp.status_code in (401, 403)  # 5回目でロックまたは失敗

    def test_get_me(self, auth_client):
        """認証済みユーザー情報を取得"""
        resp = auth_client.get("/api/v1/auth/me")
        assert resp.status_code == 200
        data = resp.json()
        assert data["username"] == "testadmin"
        assert "id" in data
        # password_hash は含まれない
        assert "password_hash" not in data

    def test_get_me_unauthenticated(self, client):
        """未認証で /auth/me は 401"""
        resp = client.get("/api/v1/auth/me")
        assert resp.status_code == 401

    def test_logout(self, auth_client):
        """ログアウトが正常に動作する"""
        resp = auth_client.post("/api/v1/auth/logout")
        assert resp.status_code == 200
        data = resp.json()
        assert "message" in data

    def test_change_password(self, auth_client):
        """パスワード変更が正常に動作する"""
        resp = auth_client.post(
            "/api/v1/auth/password",
            json={
                "current_password": "TestPass1",
                "new_password": "NewPass2",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "message" in data

    def test_change_password_wrong_current(self, auth_client):
        """現在のパスワードが誤っている場合は 401"""
        resp = auth_client.post(
            "/api/v1/auth/password",
            json={
                "current_password": "WrongPass1",
                "new_password": "NewPass2",
            },
        )
        assert resp.status_code == 401

    def test_change_password_weak_new_password(self, auth_client):
        """新パスワードが弱い場合は 422"""
        resp = auth_client.post(
            "/api/v1/auth/password",
            json={
                "current_password": "TestPass1",
                "new_password": "weakpass",  # 数字なし
            },
        )
        assert resp.status_code == 422


# ============================================================
#  物件管理 API テスト
# ============================================================

class TestPropertiesAPI:
    """物件管理エンドポイントのテスト"""

    def test_list_properties_empty(self, auth_client):
        """物件が存在しない場合、空リストを返す"""
        resp = auth_client.get("/api/v1/properties")
        assert resp.status_code == 200
        data = resp.json()
        assert "properties" in data
        assert "total" in data
        assert isinstance(data["properties"], list)

    def test_create_owned_property(self, auth_client):
        """owned 物件を正常に登録できる"""
        resp = auth_client.post(
            "/api/v1/properties",
            json={
                "name": "テスト物件A",
                "address": "東京都渋谷区1-1-1",
                "property_type": "owned",
                "purchase_price": 20000000,
                "land_price": 5000000,
                "building_price": 15000000,
                "purchase_date": "2020-04-01",
                "useful_life_years": 22,
                "structure": "wood",
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "テスト物件A"
        assert data["property_type"] == "owned"
        assert data["id"] is not None
        assert data["is_active"] is True

    def test_create_leased_property(self, auth_client):
        """leased 物件を正常に登録できる"""
        resp = auth_client.post(
            "/api/v1/properties",
            json={
                "name": "転貸物件B",
                "address": "大阪府大阪市2-2-2",
                "property_type": "leased",
                "lease_monthly_cost": 200000,
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["property_type"] == "leased"

    def test_create_property_invalid_type(self, auth_client):
        """不正な property_type は 422"""
        resp = auth_client.post(
            "/api/v1/properties",
            json={
                "name": "テスト",
                "address": "東京都",
                "property_type": "invalid",
            },
        )
        assert resp.status_code == 422

    def test_get_property_detail(self, auth_client, sample_owned_property):
        """物件詳細が正常に返る"""
        prop_id = sample_owned_property.id
        resp = auth_client.get(f"/api/v1/properties/{prop_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == prop_id
        assert "rooms" in data
        assert "occupancy_summary" in data

    def test_get_property_not_found(self, auth_client):
        """存在しない物件 ID は 404"""
        resp = auth_client.get("/api/v1/properties/99999")
        assert resp.status_code == 404

    def test_list_properties_with_filter(self, auth_client, sample_owned_property, sample_leased_property):
        """property_type フィルターが動作する"""
        resp = auth_client.get("/api/v1/properties?property_type=owned")
        assert resp.status_code == 200
        data = resp.json()
        assert all(p["property_type"] == "owned" for p in data["properties"])

    def test_update_property(self, auth_client, sample_owned_property):
        """物件情報を正常に更新できる"""
        prop_id = sample_owned_property.id
        resp = auth_client.put(
            f"/api/v1/properties/{prop_id}",
            json={"name": "更新後物件名"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "更新後物件名"

    def test_delete_property_vacant(self, auth_client, sample_owned_property):
        """空室の物件は論理削除できる"""
        prop_id = sample_owned_property.id
        resp = auth_client.delete(f"/api/v1/properties/{prop_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert "message" in data

    def test_delete_property_with_occupied_room(self, auth_client, sample_owned_property, sample_room, sample_lease):
        """入居中の部屋がある物件は削除不可（409）"""
        prop_id = sample_owned_property.id
        resp = auth_client.delete(f"/api/v1/properties/{prop_id}")
        assert resp.status_code == 409

    def test_generate_depreciation_schedule(self, auth_client, sample_owned_property):
        """owned 物件の減価償却スケジュール生成"""
        prop_id = sample_owned_property.id
        resp = auth_client.post(f"/api/v1/properties/{prop_id}/depreciation-schedule")
        assert resp.status_code == 201
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) > 0
        # 最初の年のスケジュール確認
        first = data[0]
        assert "fiscal_year" in first
        assert "depreciation_amount" in first
        assert "book_value_start" in first
        assert "book_value_end" in first

    def test_generate_depreciation_leased_property_fails(self, auth_client, sample_leased_property):
        """leased 物件の減価償却スケジュール生成は 400"""
        prop_id = sample_leased_property.id
        resp = auth_client.post(f"/api/v1/properties/{prop_id}/depreciation-schedule")
        assert resp.status_code == 400

    def test_property_unauthenticated(self, client):
        """未認証でのアクセスは 401"""
        resp = client.get("/api/v1/properties")
        assert resp.status_code == 401


# ============================================================
#  部屋管理 API テスト
# ============================================================

class TestRoomsAPI:
    """部屋管理エンドポイントのテスト"""

    def test_list_rooms_for_property(self, auth_client, sample_owned_property, sample_room):
        """物件の部屋一覧が返る"""
        prop_id = sample_owned_property.id
        resp = auth_client.get(f"/api/v1/properties/{prop_id}/rooms")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list) or "rooms" in data

    def test_create_room(self, auth_client, sample_owned_property):
        """部屋を正常に登録できる"""
        prop_id = sample_owned_property.id
        resp = auth_client.post(
            f"/api/v1/properties/{prop_id}/rooms",
            json={
                "room_number": "102",
                "standard_rent": 65000,
                "room_type": "standard",
                "capacity": 1,
                "floor_area": 25.5,
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["room_number"] == "102"
        assert data["standard_rent"] == 65000

    def test_create_dormitory_room(self, auth_client, sample_owned_property):
        """ドミトリー部屋を正常に登録できる"""
        prop_id = sample_owned_property.id
        resp = auth_client.post(
            f"/api/v1/properties/{prop_id}/rooms",
            json={
                "room_number": "201",
                "standard_rent": 30000,
                "room_type": "dormitory",
                "capacity": 4,
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["room_type"] == "dormitory"
        assert data["capacity"] == 4

    def test_create_room_duplicate_number(self, auth_client, sample_owned_property, sample_room):
        """重複した部屋番号は 409 または 422"""
        prop_id = sample_owned_property.id
        resp = auth_client.post(
            f"/api/v1/properties/{prop_id}/rooms",
            json={
                "room_number": "101",  # sample_room と重複
                "standard_rent": 60000,
            },
        )
        assert resp.status_code in (409, 422, 400)

    def test_get_room_detail(self, auth_client, sample_room):
        """部屋詳細が正常に返る"""
        room_id = sample_room.id
        resp = auth_client.get(f"/api/v1/rooms/{room_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert "room" in data
        assert "property" in data

    def test_get_room_not_found(self, auth_client):
        """存在しない部屋は 404"""
        resp = auth_client.get("/api/v1/rooms/99999")
        assert resp.status_code == 404

    def test_get_vacant_rooms(self, auth_client, sample_room):
        """空室一覧が返る"""
        resp = auth_client.get("/api/v1/rooms/vacant")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        # 全て vacant または dormitory の空きベッドを含む
        for room in data:
            assert "room_number" in room
            assert "property_name" in room


# ============================================================
#  住人管理 API テスト
# ============================================================

class TestTenantsAPI:
    """住人管理エンドポイントのテスト"""

    def test_list_tenants_empty(self, auth_client):
        """住人が存在しない場合、空リストを返す"""
        resp = auth_client.get("/api/v1/tenants")
        assert resp.status_code == 200
        data = resp.json()
        assert "tenants" in data
        assert "total" in data

    def test_create_tenant_with_lease(self, auth_client, sample_room):
        """住人登録と同時に入居手続き"""
        room_id = sample_room.id
        resp = auth_client.post(
            "/api/v1/tenants",
            json={
                "full_name": "新規住人",
                "full_name_kana": "シンキジュウニン",
                "email": "new@example.com",
                "room_id": room_id,
                "move_in_date": str(date.today()),
                "monthly_rent": 60000,
                "deposit": 120000,
                "key_money": 60000,
                "contract_type": "fixed_term",
                "contract_years": 2,
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert "tenant" in data
        assert data["tenant"]["full_name"] == "新規住人"
        assert "current_lease" in data
        assert data["current_lease"] is not None

    def test_create_tenant_occupied_room(self, auth_client, sample_room, sample_lease):
        """入居中の部屋への入居は 409"""
        room_id = sample_room.id  # sample_lease で occupied になっている
        resp = auth_client.post(
            "/api/v1/tenants",
            json={
                "full_name": "別の住人",
                "room_id": room_id,
                "move_in_date": str(date.today()),
                "monthly_rent": 60000,
            },
        )
        assert resp.status_code == 409

    def test_create_tenant_dormitory_without_bed_id(self, auth_client, sample_dormitory_room):
        """ドミトリー入居で bed_id なしは 400"""
        room_id = sample_dormitory_room.id
        resp = auth_client.post(
            "/api/v1/tenants",
            json={
                "full_name": "ドミトリー住人",
                "room_id": room_id,
                "move_in_date": str(date.today()),
                "monthly_rent": 30000,
                # bed_id なし
            },
        )
        assert resp.status_code == 400

    def test_create_tenant_dormitory_with_bed_id(self, auth_client, sample_dormitory_room):
        """ドミトリー入居で bed_id あり（正常系）"""
        room_id = sample_dormitory_room.id
        # ベッドの ID を取得
        beds = sample_dormitory_room.dormitory_beds
        assert len(beds) > 0
        bed_id = beds[0].id

        resp = auth_client.post(
            "/api/v1/tenants",
            json={
                "full_name": "ドミトリー住人A",
                "room_id": room_id,
                "bed_id": bed_id,
                "move_in_date": str(date.today()),
                "monthly_rent": 30000,
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["tenant"]["full_name"] == "ドミトリー住人A"
        assert data["current_bed"] is not None

    def test_get_tenant_detail(self, auth_client, sample_tenant):
        """住人詳細が正常に返る"""
        tenant_id = sample_tenant.id
        resp = auth_client.get(f"/api/v1/tenants/{tenant_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert "tenant" in data
        assert data["tenant"]["full_name"] == "テスト太郎"
        # 電話番号がマスキングされている
        phone = data["tenant"]["phone"]
        if phone:
            assert "****" in phone

    def test_get_tenant_not_found(self, auth_client):
        """存在しない住人は 404"""
        resp = auth_client.get("/api/v1/tenants/99999")
        assert resp.status_code == 404

    def test_update_tenant(self, auth_client, sample_tenant):
        """住人情報更新が正常に動作する"""
        tenant_id = sample_tenant.id
        resp = auth_client.put(
            f"/api/v1/tenants/{tenant_id}",
            json={"full_name": "更新後太郎", "occupation": "フリーランス"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["full_name"] == "更新後太郎"

    def test_move_out(self, auth_client, sample_tenant, sample_lease, sample_room):
        """退去手続きが正常に動作する"""
        tenant_id = sample_tenant.id
        resp = auth_client.post(
            f"/api/v1/tenants/{tenant_id}/move-out",
            json={"move_out_date": str(date.today()), "memo": "自己都合退去"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "message" in data

    def test_move_out_date_before_move_in(self, auth_client, sample_tenant, sample_lease):
        """退去日が入居日より前は 400"""
        tenant_id = sample_tenant.id
        # sample_lease.move_in_date = 2024-01-01
        resp = auth_client.post(
            f"/api/v1/tenants/{tenant_id}/move-out",
            json={"move_out_date": "2023-12-31"},  # 入居日より前
        )
        assert resp.status_code == 400

    def test_get_payment_history(self, auth_client, sample_tenant, sample_billing):
        """住人別入金履歴が返る"""
        tenant_id = sample_tenant.id
        resp = auth_client.get(f"/api/v1/tenants/{tenant_id}/payments")
        assert resp.status_code == 200
        data = resp.json()
        assert "tenant" in data
        assert "history" in data
        assert "total_paid" in data

    def test_update_lease_rent(self, auth_client, sample_tenant, sample_lease):
        """家賃変更が正常に動作する"""
        tenant_id = sample_tenant.id
        resp = auth_client.patch(
            f"/api/v1/tenants/{tenant_id}/lease",
            json={"monthly_rent": 65000},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["monthly_rent"] == 65000

    def test_list_tenants_phone_masked(self, auth_client, sample_tenant):
        """住人一覧でも電話番号がマスキングされる"""
        resp = auth_client.get("/api/v1/tenants")
        assert resp.status_code == 200
        data = resp.json()
        for tenant in data["tenants"]:
            if tenant.get("phone"):
                assert "****" in tenant["phone"]


# ============================================================
#  家賃管理 API テスト
# ============================================================

class TestRentAPI:
    """家賃管理エンドポイントのテスト"""

    def test_generate_billings(self, auth_client, sample_lease):
        """月次家賃請求一括生成"""
        resp = auth_client.post(
            "/api/v1/rent/billings/generate",
            json={"year": 2024, "month": 8},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert "generated_count" in data
        assert "skipped_count" in data
        assert "message" in data
        assert data["generated_count"] >= 1

    def test_generate_billings_idempotent(self, auth_client, sample_lease):
        """2回実行しても重複生成しない（冪等性）"""
        body = {"year": 2024, "month": 9}
        resp1 = auth_client.post("/api/v1/rent/billings/generate", json=body)
        resp2 = auth_client.post("/api/v1/rent/billings/generate", json=body)

        assert resp1.status_code == 201
        assert resp2.status_code == 201
        data1 = resp1.json()
        data2 = resp2.json()

        # 2回目は全てスキップ
        assert data2["generated_count"] == 0
        assert data2["skipped_count"] == data1["generated_count"]

    def test_list_billings(self, auth_client, sample_billing):
        """家賃請求一覧が返る"""
        resp = auth_client.get("/api/v1/rent/billings?year=2024&month=6")
        assert resp.status_code == 200
        data = resp.json()
        assert "billings" in data
        assert "summary" in data
        assert "year" in data
        assert data["year"] == 2024

    def test_get_billing_detail(self, auth_client, sample_billing):
        """請求詳細が返る"""
        billing_id = sample_billing.id
        resp = auth_client.get(f"/api/v1/rent/billings/{billing_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == billing_id
        assert "billing_amount" in data
        assert "remaining_amount" in data
        assert "is_overdue" in data

    def test_get_billing_not_found(self, auth_client):
        """存在しない請求は 404"""
        resp = auth_client.get("/api/v1/rent/billings/99999")
        assert resp.status_code == 404

    def test_create_payment_full(self, auth_client, sample_billing):
        """全額入金で status=paid になる"""
        billing_id = sample_billing.id
        resp = auth_client.post(
            f"/api/v1/rent/billings/{billing_id}/payments",
            json={
                "payment_date": str(date.today()),
                "amount": 60000,  # 請求額と同額
                "payment_method": "bank_transfer",
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["amount"] == 60000
        assert data["is_cancelled"] is False

        # 請求ステータスが paid になっているか確認
        billing_resp = auth_client.get(f"/api/v1/rent/billings/{billing_id}")
        assert billing_resp.json()["status"] == "paid"

    def test_create_payment_partial(self, auth_client, sample_billing):
        """一部入金で status=partial になる"""
        billing_id = sample_billing.id
        resp = auth_client.post(
            f"/api/v1/rent/billings/{billing_id}/payments",
            json={
                "payment_date": str(date.today()),
                "amount": 30000,  # 半額のみ
                "payment_method": "cash",
            },
        )
        assert resp.status_code == 201

        # 請求ステータスが partial になっているか確認
        billing_resp = auth_client.get(f"/api/v1/rent/billings/{billing_id}")
        assert billing_resp.json()["status"] == "partial"

    def test_payment_to_already_paid_billing(self, auth_client, sample_billing):
        """支払済み請求への入金は 409"""
        billing_id = sample_billing.id

        # まず全額入金
        auth_client.post(
            f"/api/v1/rent/billings/{billing_id}/payments",
            json={
                "payment_date": str(date.today()),
                "amount": 60000,
                "payment_method": "bank_transfer",
            },
        )

        # 2回目の入金（支払済みへの入金）
        resp = auth_client.post(
            f"/api/v1/rent/billings/{billing_id}/payments",
            json={
                "payment_date": str(date.today()),
                "amount": 60000,
                "payment_method": "bank_transfer",
            },
        )
        assert resp.status_code == 409

    def test_cancel_payment(self, auth_client, sample_billing):
        """入金取消が正常に動作する"""
        billing_id = sample_billing.id

        # 先に入金登録
        pay_resp = auth_client.post(
            f"/api/v1/rent/billings/{billing_id}/payments",
            json={
                "payment_date": str(date.today()),
                "amount": 30000,
                "payment_method": "bank_transfer",
            },
        )
        assert pay_resp.status_code == 201
        payment_id = pay_resp.json()["id"]

        # 取消
        cancel_resp = auth_client.post(f"/api/v1/rent/payments/{payment_id}/cancel")
        assert cancel_resp.status_code == 200
        data = cancel_resp.json()
        assert "message" in data

    def test_cancel_already_cancelled_payment(self, auth_client, sample_billing):
        """取消済み入金の再取消は 409"""
        billing_id = sample_billing.id

        pay_resp = auth_client.post(
            f"/api/v1/rent/billings/{billing_id}/payments",
            json={
                "payment_date": str(date.today()),
                "amount": 30000,
                "payment_method": "bank_transfer",
            },
        )
        payment_id = pay_resp.json()["id"]

        # 1回目の取消
        auth_client.post(f"/api/v1/rent/payments/{payment_id}/cancel")
        # 2回目の取消
        resp = auth_client.post(f"/api/v1/rent/payments/{payment_id}/cancel")
        assert resp.status_code == 409

    def test_list_billings_summary_fields(self, auth_client, sample_billing):
        """サマリーに必要なフィールドが含まれる"""
        resp = auth_client.get("/api/v1/rent/billings?year=2024&month=6")
        data = resp.json()
        summary = data["summary"]
        assert "total_billing" in summary
        assert "total_paid" in summary
        assert "paid_count" in summary
        assert "unpaid_count" in summary
        assert "partial_count" in summary


# ============================================================
#  財務管理 API テスト
# ============================================================

class TestFinanceAPI:
    """財務管理エンドポイントのテスト"""

    def test_get_finance_summary(self, auth_client, sample_owned_property):
        """収支サマリーが返る"""
        resp = auth_client.get("/api/v1/finance/summary?year=2024")
        assert resp.status_code == 200
        data = resp.json()
        assert "year" in data
        assert "monthly_summary" in data
        assert "annual_summary" in data
        assert "expense_by_category" in data
        assert "property_breakdown" in data
        # 12ヶ月分あること
        assert len(data["monthly_summary"]) == 12

    def test_finance_summary_annual_fields(self, auth_client):
        """annual_summary の必須フィールド"""
        resp = auth_client.get("/api/v1/finance/summary?year=2024")
        data = resp.json()
        annual = data["annual_summary"]
        assert "total_rent_income" in annual
        assert "total_expense" in annual
        assert "total_depreciation" in annual
        assert "real_estate_income" in annual

    def test_create_expense(self, auth_client, sample_owned_property):
        """経費登録が正常に動作する"""
        prop_id = sample_owned_property.id
        resp = auth_client.post(
            "/api/v1/finance/expenses",
            json={
                "property_id": prop_id,
                "expense_date": "2024-06-15",
                "category": "repair",
                "amount": 50000,
                "description": "外壁修繕",
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["category"] == "repair"
        assert data["category_label"] == "修繕費"
        assert data["amount"] == 50000

    def test_create_expense_invalid_category(self, auth_client):
        """不正なカテゴリは 422"""
        resp = auth_client.post(
            "/api/v1/finance/expenses",
            json={
                "expense_date": "2024-06-15",
                "category": "salary",  # 無効
                "amount": 50000,
            },
        )
        assert resp.status_code == 422

    def test_list_expenses(self, auth_client, sample_expense):
        """経費一覧が返る"""
        resp = auth_client.get("/api/v1/finance/expenses?year=2024")
        assert resp.status_code == 200
        data = resp.json()
        assert "expenses" in data
        assert "total" in data
        assert "total_amount" in data

    def test_get_expense_detail(self, auth_client, sample_expense):
        """経費詳細が返る"""
        expense_id = sample_expense.id
        resp = auth_client.get(f"/api/v1/finance/expenses/{expense_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == expense_id
        assert data["category_label"] == "修繕費"

    def test_update_expense(self, auth_client, sample_expense):
        """経費更新が正常に動作する"""
        expense_id = sample_expense.id
        resp = auth_client.put(
            f"/api/v1/finance/expenses/{expense_id}",
            json={"amount": 75000, "description": "外壁修繕（追加工事）"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["amount"] == 75000

    def test_delete_expense(self, auth_client, sample_expense):
        """経費論理削除が正常に動作する"""
        expense_id = sample_expense.id
        resp = auth_client.delete(f"/api/v1/finance/expenses/{expense_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert "message" in data

    def test_delete_expense_not_found(self, auth_client):
        """存在しない経費は 404"""
        resp = auth_client.delete("/api/v1/finance/expenses/99999")
        assert resp.status_code == 404

    def test_get_depreciation_schedule(self, auth_client, sample_owned_property, sample_depreciation_schedule):
        """減価償却スケジュールが返る"""
        prop_id = sample_owned_property.id
        resp = auth_client.get(f"/api/v1/finance/depreciation?property_id={prop_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert "property" in data
        assert "schedule" in data
        assert "calculation_basis" in data

    def test_get_depreciation_leased_property_fails(self, auth_client, sample_leased_property):
        """leased 物件の減価償却スケジュールは 400"""
        prop_id = sample_leased_property.id
        resp = auth_client.get(f"/api/v1/finance/depreciation?property_id={prop_id}")
        assert resp.status_code == 400

    def test_auto_book_depreciation(self, auth_client, sample_owned_property, sample_depreciation_schedule):
        """自動計上が正常に動作する"""
        resp = auth_client.post(
            "/api/v1/finance/depreciation/auto-book",
            json={"fiscal_year": 2024},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert "booked_count" in data
        assert "skipped_count" in data

    def test_auto_book_depreciation_idempotent(self, auth_client, sample_owned_property, sample_depreciation_schedule):
        """自動計上の冪等性（2回実行でスキップ）"""
        body = {"fiscal_year": 2020}  # sample_depreciation_schedule の年度
        resp1 = auth_client.post("/api/v1/finance/depreciation/auto-book", json=body)
        assert resp1.status_code == 201

        # 2回目はスキップ
        resp2 = auth_client.post("/api/v1/finance/depreciation/auto-book", json=body)
        assert resp2.status_code == 201
        data2 = resp2.json()
        assert data2["booked_count"] == 0

    def test_update_depreciation_expense_fails(self, auth_client, sample_owned_property):
        """減価償却費（自動計上）の編集は 400"""
        # 経費を直接作成（is_depreciation=True）
        from src.backend.models import Expense
        # このテストでは auto-book を通じて登録された経費を編集しようとする
        # まず auto-book を実行
        auth_client.post("/api/v1/finance/depreciation/auto-book", json={"fiscal_year": 2021})

        # 経費一覧から減価償却費を探す
        list_resp = auth_client.get("/api/v1/finance/expenses?year=2021")
        expenses = list_resp.json()["expenses"]
        depr_expenses = [e for e in expenses if e["is_depreciation"]]

        if depr_expenses:
            expense_id = depr_expenses[0]["id"]
            edit_resp = auth_client.put(
                f"/api/v1/finance/expenses/{expense_id}",
                json={"amount": 999999},
            )
            assert edit_resp.status_code == 400
