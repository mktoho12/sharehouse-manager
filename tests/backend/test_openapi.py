"""
tests/backend/test_openapi.py — OpenAPI スキーマ整合性テスト

テスト対象:
  - /openapi.json のレスポンス内容検証
  - 必須エンドポイントの存在確認
  - summary・タグの定義確認
  - スキーマコンポーネントの存在確認
  - セキュリティスキームの定義確認

テスト方針:
  - /openapi.json を実際に HTTP GET して構造を検証
  - OpenAPI 3.x 準拠の構造要件を確認
  - 全エンドポイントに summary が設定されていることを確認
"""

import pytest


class TestOpenAPISchema:
    """OpenAPI スキーマの整合性テスト"""

    @pytest.fixture(autouse=True)
    def fetch_schema(self, client):
        """テスト前に /openapi.json を取得してキャッシュ"""
        resp = client.get("/openapi.json")
        assert resp.status_code == 200, f"/openapi.json が 200 を返さない: {resp.status_code}"
        self.schema = resp.json()

    def test_openapi_json_returns_200(self, client):
        """/openapi.json が 200 OK を返す"""
        resp = client.get("/openapi.json")
        assert resp.status_code == 200

    def test_openapi_content_type(self, client):
        """/openapi.json が application/json を返す"""
        resp = client.get("/openapi.json")
        assert "application/json" in resp.headers.get("content-type", "")

    def test_openapi_version_field(self):
        """openapi バージョンフィールドが存在する"""
        assert "openapi" in self.schema
        version = self.schema["openapi"]
        assert version.startswith("3."), f"OpenAPI バージョンが 3.x ではない: {version}"

    def test_info_field(self):
        """info フィールドが存在し、title と version を持つ"""
        assert "info" in self.schema
        info = self.schema["info"]
        assert "title" in info
        assert "version" in info
        assert info["title"] != ""
        assert info["version"] != ""

    def test_paths_field_exists(self):
        """paths フィールドが存在する"""
        assert "paths" in self.schema
        assert len(self.schema["paths"]) > 0

    # ============================================================
    #  必須エンドポイントの存在確認
    # ============================================================

    def test_auth_login_endpoint_exists(self):
        """/api/v1/auth/login が paths に存在する"""
        assert "/api/v1/auth/login" in self.schema["paths"]

    def test_auth_logout_endpoint_exists(self):
        """/api/v1/auth/logout が paths に存在する"""
        assert "/api/v1/auth/logout" in self.schema["paths"]

    def test_auth_me_endpoint_exists(self):
        """/api/v1/auth/me が paths に存在する"""
        assert "/api/v1/auth/me" in self.schema["paths"]

    def test_properties_list_endpoint_exists(self):
        """/api/v1/properties が paths に存在する"""
        assert "/api/v1/properties" in self.schema["paths"]

    def test_properties_detail_endpoint_exists(self):
        """/api/v1/properties/{property_id} が paths に存在する"""
        assert "/api/v1/properties/{property_id}" in self.schema["paths"]

    def test_properties_depreciation_endpoint_exists(self):
        """/api/v1/properties/{property_id}/depreciation-schedule が paths に存在する"""
        assert "/api/v1/properties/{property_id}/depreciation-schedule" in self.schema["paths"]

    def test_rooms_endpoint_exists(self):
        """/api/v1/properties/{property_id}/rooms が paths に存在する"""
        paths = self.schema["paths"]
        # 部屋エンドポイントが何らかの形で存在すること
        room_paths = [p for p in paths if "rooms" in p]
        assert len(room_paths) > 0, "rooms に関するエンドポイントが存在しない"

    def test_tenants_list_endpoint_exists(self):
        """/api/v1/tenants が paths に存在する"""
        assert "/api/v1/tenants" in self.schema["paths"]

    def test_tenants_move_out_endpoint_exists(self):
        """/api/v1/tenants/{tenant_id}/move-out が paths に存在する"""
        assert "/api/v1/tenants/{tenant_id}/move-out" in self.schema["paths"]

    def test_rent_billings_endpoint_exists(self):
        """/api/v1/rent/billings が paths に存在する"""
        assert "/api/v1/rent/billings" in self.schema["paths"]

    def test_rent_billings_generate_endpoint_exists(self):
        """/api/v1/rent/billings/generate が paths に存在する"""
        assert "/api/v1/rent/billings/generate" in self.schema["paths"]

    def test_finance_expenses_endpoint_exists(self):
        """/api/v1/finance/expenses が paths に存在する"""
        assert "/api/v1/finance/expenses" in self.schema["paths"]

    def test_finance_summary_endpoint_exists(self):
        """/api/v1/finance/summary が paths に存在する"""
        assert "/api/v1/finance/summary" in self.schema["paths"]

    def test_finance_depreciation_endpoint_exists(self):
        """/api/v1/finance/depreciation が paths に存在する"""
        assert "/api/v1/finance/depreciation" in self.schema["paths"]

    def test_health_endpoint_exists(self):
        """/health エンドポイントが存在する"""
        assert "/health" in self.schema["paths"]

    # ============================================================
    #  HTTP メソッドの確認
    # ============================================================

    def test_auth_login_is_post(self):
        """/api/v1/auth/login は POST メソッドを持つ"""
        path_def = self.schema["paths"].get("/api/v1/auth/login", {})
        assert "post" in path_def

    def test_properties_get_and_post(self):
        """/api/v1/properties は GET と POST を持つ"""
        path_def = self.schema["paths"].get("/api/v1/properties", {})
        assert "get" in path_def
        assert "post" in path_def

    def test_properties_detail_get_put_delete(self):
        """/api/v1/properties/{property_id} は GET・PUT・DELETE を持つ"""
        path_def = self.schema["paths"].get("/api/v1/properties/{property_id}", {})
        assert "get" in path_def
        assert "put" in path_def
        assert "delete" in path_def

    def test_tenants_get_and_post(self):
        """/api/v1/tenants は GET と POST を持つ"""
        path_def = self.schema["paths"].get("/api/v1/tenants", {})
        assert "get" in path_def
        assert "post" in path_def

    def test_rent_billings_generate_is_post(self):
        """/api/v1/rent/billings/generate は POST メソッドを持つ"""
        path_def = self.schema["paths"].get("/api/v1/rent/billings/generate", {})
        assert "post" in path_def

    # ============================================================
    #  summary の存在確認（全エンドポイント）
    # ============================================================

    def test_all_endpoints_have_summary(self):
        """全エンドポイントに summary が設定されている"""
        missing_summary = []
        paths = self.schema.get("paths", {})

        for path, path_item in paths.items():
            for method in ["get", "post", "put", "patch", "delete"]:
                if method in path_item:
                    operation = path_item[method]
                    if not operation.get("summary"):
                        missing_summary.append(f"{method.upper()} {path}")

        assert len(missing_summary) == 0, \
            f"summary が設定されていないエンドポイント:\n" + "\n".join(missing_summary)

    def test_all_endpoints_have_tags(self):
        """全エンドポイントにタグが設定されている"""
        missing_tags = []
        paths = self.schema.get("paths", {})

        for path, path_item in paths.items():
            for method in ["get", "post", "put", "patch", "delete"]:
                if method in path_item:
                    operation = path_item[method]
                    if not operation.get("tags"):
                        missing_tags.append(f"{method.upper()} {path}")

        assert len(missing_tags) == 0, \
            f"tags が設定されていないエンドポイント:\n" + "\n".join(missing_tags)

    # ============================================================
    #  スキーマコンポーネントの確認
    # ============================================================

    def test_components_schemas_exist(self):
        """components.schemas が存在する"""
        assert "components" in self.schema
        assert "schemas" in self.schema["components"]

    def test_token_response_schema_exists(self):
        """TokenResponse スキーマが components に存在する"""
        schemas = self.schema.get("components", {}).get("schemas", {})
        assert "TokenResponse" in schemas, \
            f"TokenResponse が schemas に存在しない. 利用可能: {list(schemas.keys())[:10]}"

    def test_error_response_schema_exists(self):
        """ErrorResponse または detail 形式のエラーが定義されている"""
        schemas = self.schema.get("components", {}).get("schemas", {})
        # ErrorResponse または HTTPValidationError が存在するか
        has_error = "ErrorResponse" in schemas or "HTTPValidationError" in schemas
        assert has_error, "エラーレスポンススキーマが存在しない"

    def test_property_response_schema_exists(self):
        """PropertyResponse スキーマが存在する"""
        schemas = self.schema.get("components", {}).get("schemas", {})
        assert "PropertyResponse" in schemas

    def test_tenant_response_schema_exists(self):
        """TenantResponse スキーマが存在する"""
        schemas = self.schema.get("components", {}).get("schemas", {})
        assert "TenantResponse" in schemas

    def test_lease_response_schema_exists(self):
        """LeaseResponse スキーマが存在する"""
        schemas = self.schema.get("components", {}).get("schemas", {})
        assert "LeaseResponse" in schemas

    def test_rent_billing_response_schema_exists(self):
        """RentBillingResponse スキーマが存在する"""
        schemas = self.schema.get("components", {}).get("schemas", {})
        assert "RentBillingResponse" in schemas

    def test_expense_response_schema_exists(self):
        """ExpenseResponse スキーマが存在する"""
        schemas = self.schema.get("components", {}).get("schemas", {})
        assert "ExpenseResponse" in schemas

    # ============================================================
    #  セキュリティスキームの確認
    # ============================================================

    def test_security_schemes_exist(self):
        """セキュリティスキームが定義されている"""
        components = self.schema.get("components", {})
        # HTTPBearer を使っているため securitySchemes が存在するはず
        # FastAPI は HTTPBearer を自動的に securitySchemes に追加する
        security_schemes = components.get("securitySchemes", {})
        assert len(security_schemes) > 0, "securitySchemes が定義されていない"

    def test_bearer_auth_scheme_defined(self):
        """Bearer 認証スキームが定義されている"""
        security_schemes = self.schema.get("components", {}).get("securitySchemes", {})
        # HTTPBearer は "HTTPBearer" という名前で登録される
        bearer_schemes = [
            name for name, scheme in security_schemes.items()
            if scheme.get("scheme", "").lower() == "bearer" or
               scheme.get("type", "").lower() == "http"
        ]
        assert len(bearer_schemes) > 0, "Bearer 認証スキームが定義されていない"

    # ============================================================
    #  レスポンス定義の確認
    # ============================================================

    def test_login_returns_200_response(self):
        """ログインエンドポイントに 200 レスポンスが定義されている"""
        login_path = self.schema["paths"].get("/api/v1/auth/login", {})
        post_op = login_path.get("post", {})
        responses = post_op.get("responses", {})
        assert "200" in responses

    def test_create_property_returns_201(self):
        """物件作成エンドポイントに 201 レスポンスが定義されている"""
        prop_path = self.schema["paths"].get("/api/v1/properties", {})
        post_op = prop_path.get("post", {})
        responses = post_op.get("responses", {})
        assert "201" in responses

    def test_create_tenant_returns_201(self):
        """住人作成エンドポイントに 201 レスポンスが定義されている"""
        tenant_path = self.schema["paths"].get("/api/v1/tenants", {})
        post_op = tenant_path.get("post", {})
        responses = post_op.get("responses", {})
        assert "201" in responses

    # ============================================================
    #  タグの定義確認
    # ============================================================

    def test_tags_defined(self):
        """グローバルタグが定義されている"""
        assert "tags" in self.schema
        tag_names = {t["name"] for t in self.schema["tags"]}
        required_tags = {"auth", "properties", "rooms", "tenants", "rent", "finance", "system"}
        missing = required_tags - tag_names
        assert len(missing) == 0, f"不足しているタグ: {missing}"

    def test_tags_have_descriptions(self):
        """各タグに description が設定されている"""
        tags = self.schema.get("tags", [])
        missing_desc = [t["name"] for t in tags if not t.get("description")]
        assert len(missing_desc) == 0, f"description がないタグ: {missing_desc}"

    # ============================================================
    #  実際のエンドポイント動作との整合性確認
    # ============================================================

    def test_openapi_schema_matches_login_response(self, client, admin_user):
        """実際のログインレスポンスが OpenAPI スキーマに定義された形式と一致する"""
        resp = client.post(
            "/api/v1/auth/login",
            json={"username": "testadmin", "password": "TestPass1"},
        )
        assert resp.status_code == 200
        data = resp.json()

        # TokenResponse のフィールドが存在するか
        assert "access_token" in data
        assert "token_type" in data
        assert "expires_in" in data

        # 型チェック
        assert isinstance(data["access_token"], str)
        assert isinstance(data["token_type"], str)
        assert isinstance(data["expires_in"], int)

    def test_openapi_schema_matches_property_response(self, client, admin_user):
        """物件取得レスポンスが OpenAPI スキーマと整合している"""
        # 認証
        login_resp = client.post(
            "/api/v1/auth/login",
            json={"username": "testadmin", "password": "TestPass1"},
        )
        token = login_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 物件取得（空リストでも構造は正しいはず）
        resp = client.get("/api/v1/properties", headers=headers)
        assert resp.status_code == 200
        data = resp.json()

        # PropertyListResponse の構造
        assert "properties" in data
        assert "total" in data
        assert isinstance(data["properties"], list)
        assert isinstance(data["total"], int)

    def test_404_response_format(self, client, admin_user):
        """404 エラーレスポンスが detail フォーマットに準拠している"""
        login_resp = client.post(
            "/api/v1/auth/login",
            json={"username": "testadmin", "password": "TestPass1"},
        )
        token = login_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        resp = client.get("/api/v1/properties/99999", headers=headers)
        assert resp.status_code == 404
        data = resp.json()
        assert "detail" in data
        assert isinstance(data["detail"], str)

    def test_422_response_format(self, client, admin_user):
        """バリデーションエラーが 422 で detail を含む"""
        login_resp = client.post(
            "/api/v1/auth/login",
            json={"username": "testadmin", "password": "TestPass1"},
        )
        token = login_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        resp = client.post(
            "/api/v1/properties",
            headers=headers,
            json={"name": "テスト"},  # address が必須なのに欠落
        )
        assert resp.status_code == 422
        data = resp.json()
        assert "detail" in data


class TestDeprecationCalculationConsistency:
    """utils/depreciation.py と properties.py の計算ロジック整合性テスト"""

    def test_depreciation_rate_consistency(self):
        """depreciation.py の償却率が正しい（木造 22 年 → 0.045）"""
        from src.backend.utils.depreciation import get_depreciation_rate
        from decimal import Decimal

        rate = get_depreciation_rate(22)
        assert rate == Decimal("0.045"), f"22年の償却率が {rate} ≠ 0.045"

    def test_depreciation_rate_47_years(self):
        """RC 造 47 年の償却率"""
        from src.backend.utils.depreciation import get_depreciation_rate
        from decimal import Decimal

        rate = get_depreciation_rate(47)
        assert rate == Decimal("0.021"), f"47年の償却率が {rate} ≠ 0.021"

    def test_schedule_first_year_calculation(self):
        """初年度月割り計算（4月取得 → 9ヶ月）"""
        from src.backend.utils.depreciation import calculate_depreciation_schedule
        from decimal import Decimal
        from datetime import date

        records = calculate_depreciation_schedule(
            purchase_price=Decimal("20000000"),
            land_price=Decimal("5000000"),
            useful_life_years=22,
            purchase_date=date(2020, 4, 1),
        )
        assert len(records) > 0
        first = records[0]
        assert first["fiscal_year"] == 2020
        # 675000 * 9 / 12 = 506250
        assert first["depreciation_amount"] == Decimal("506250"), \
            f"初年度償却額が {first['depreciation_amount']} ≠ 506250"

    def test_schedule_last_year_book_value_one(self):
        """最終年の帳簿価額が 1 円"""
        from src.backend.utils.depreciation import calculate_depreciation_schedule
        from decimal import Decimal
        from datetime import date

        records = calculate_depreciation_schedule(
            purchase_price=Decimal("20000000"),
            land_price=Decimal("5000000"),
            useful_life_years=22,
            purchase_date=date(2020, 1, 1),
        )
        assert len(records) > 0
        last = records[-1]
        assert last["is_final_year"] is True
        assert last["book_value_end"] == Decimal("1"), \
            f"最終年帳簿価額が {last['book_value_end']} ≠ 1"

    def test_no_schedule_when_land_exceeds_purchase(self):
        """土地価格 >= 取得価格の場合はスケジュールなし"""
        from src.backend.utils.depreciation import calculate_depreciation_schedule
        from decimal import Decimal
        from datetime import date

        records = calculate_depreciation_schedule(
            purchase_price=Decimal("5000000"),
            land_price=Decimal("5000000"),  # 同額
            useful_life_years=22,
            purchase_date=date(2020, 1, 1),
        )
        assert records == []

    def test_schedule_january_purchase_full_year(self):
        """1月取得は初年度が全年分"""
        from src.backend.utils.depreciation import calculate_depreciation_schedule
        from decimal import Decimal
        from datetime import date

        records = calculate_depreciation_schedule(
            purchase_price=Decimal("20000000"),
            land_price=Decimal("5000000"),
            useful_life_years=22,
            purchase_date=date(2020, 1, 1),
        )
        first = records[0]
        # 675000 * 12 / 12 = 675000
        assert first["depreciation_amount"] == Decimal("675000"), \
            f"1月取得の初年度償却額が {first['depreciation_amount']} ≠ 675000"
