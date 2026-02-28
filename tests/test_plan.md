# シェアハウス管理基幹システム テスト計画書

## 1. テスト概要

| 項目 | 内容 |
|------|------|
| システム名 | シェアハウス管理基幹システム |
| バージョン | 1.0.0 |
| テスト作成日 | 2025-01-01 |
| 担当者 | Test Engineer |

---

## 2. テスト方針

### 2.1 バックエンド（pytest）

- **フレームワーク**: pytest + httpx (FastAPI TestClient)
- **DB**: SQLite in-memory（本番 DB を汚染しない）
- **認証**: JWT Bearer トークンをフィクスチャで自動付与
- **カバレッジ目標**: ライン 80% 以上

### 2.2 フロントエンド（Jest + React Testing Library）

- **フレームワーク**: Jest + @testing-library/react
- **モック**: jest.mock() で API クライアントをモック
- **カバレッジ目標**: コンポーネント単位 70% 以上

---

## 3. バックエンドテスト仕様

### 3.1 モデルユニットテスト（test_models.py）

| テストID | 対象モデル | テスト内容 | 種別 |
|----------|-----------|------------|------|
| M-001 | Property | 基本フィールド・デフォルト値 | 正常系 |
| M-002 | Property | property_type 区別 (owned/leased) | 正常系 |
| M-003 | Room | UniqueConstraint (property_id, room_number) | 異常系 |
| M-004 | Room | masked_key_number プロパティ | 正常系 |
| M-005 | Room | room_type (standard/dormitory) | 正常系 |
| M-006 | DormitoryBed | UniqueConstraint (room_id, bed_number) | 異常系 |
| M-007 | Tenant | 個人情報フィールド | 正常系 |
| M-008 | Tenant | current_lease プロパティ | 正常系 |
| M-009 | Lease | is_active プロパティ（退去後） | 正常系 |
| M-010 | Lease | is_active プロパティ（入居中） | 正常系 |
| M-011 | RentBilling | is_overdue プロパティ（期限超過） | 正常系 |
| M-012 | RentBilling | is_overdue プロパティ（支払済み） | 正常系 |
| M-013 | RentBilling | UniqueConstraint (lease_id, year, month) | 異常系 |
| M-014 | Expense | category_label 日本語変換 | 正常系 |
| M-015 | DepreciationSchedule | 年度ユニーク制約 | 異常系 |

### 3.2 スキーマバリデーションテスト（test_schemas.py）

| テストID | 対象スキーマ | テスト内容 | 種別 |
|----------|-------------|------------|------|
| S-001 | PropertyCreate | 必須フィールド検証 | 正常系 |
| S-002 | PropertyCreate | property_type 不正値 | 異常系 |
| S-003 | PropertyCreate | purchase_price 負数 | 異常系 |
| S-004 | RoomCreate | standard_rent ゼロ許可 | 境界値 |
| S-005 | RoomCreate | capacity 範囲 (1-50) | 境界値 |
| S-006 | TenantCreate | EmailStr バリデーション | 異常系 |
| S-007 | TenantCreate | contract_type 不正値 | 異常系 |
| S-008 | PasswordChangeRequest | 英数字混在8文字以上 | 正常系 |
| S-009 | PasswordChangeRequest | 数字のみパスワード拒否 | 異常系 |
| S-010 | RentPaymentCreate | payment_method 不正値 | 異常系 |
| S-011 | ExpenseCreate | category 不正値 | 異常系 |
| S-012 | GenerateBillingRequest | year 範囲 (2000-2100) | 境界値 |
| S-013 | MoveOutRequest | 退去日必須 | 正常系 |
| S-014 | RoomUpdate | confirm_rent_change フラグ | 正常系 |

### 3.3 API エンドポイントテスト（test_api.py）

#### 認証（auth）

| テストID | エンドポイント | テスト内容 | 期待ステータス |
|----------|---------------|------------|----------------|
| A-001 | POST /auth/login | 正常ログイン | 200 |
| A-002 | POST /auth/login | パスワード不正 | 401 |
| A-003 | POST /auth/login | ユーザー不存在 | 401 |
| A-004 | POST /auth/login | 5回失敗でロック | 403 |
| A-005 | POST /auth/logout | ログアウト | 200 |
| A-006 | POST /auth/password | パスワード変更（正常） | 200 |
| A-007 | POST /auth/password | 現在PW不正 | 401 |
| A-008 | GET /auth/me | ユーザー情報取得 | 200 |
| A-009 | GET /auth/me | 未認証 | 401 |

#### 物件管理（properties）

| テストID | エンドポイント | テスト内容 | 期待ステータス |
|----------|---------------|------------|----------------|
| P-001 | GET /properties | 物件一覧取得 | 200 |
| P-002 | POST /properties | 物件登録（owned） | 201 |
| P-003 | POST /properties | 物件登録（leased） | 201 |
| P-004 | GET /properties/{id} | 物件詳細 | 200 |
| P-005 | GET /properties/{id} | 存在しない物件 | 404 |
| P-006 | PUT /properties/{id} | 物件更新 | 200 |
| P-007 | DELETE /properties/{id} | 論理削除 | 200 |
| P-008 | DELETE /properties/{id} | 入居中は削除不可 | 409 |
| P-009 | POST /properties/{id}/depreciation-schedule | 減価償却スケジュール生成 | 201 |
| P-010 | POST /properties/{id}/depreciation-schedule | leased は不可 | 400 |

#### 部屋管理（rooms）

| テストID | エンドポイント | テスト内容 | 期待ステータス |
|----------|---------------|------------|----------------|
| R-001 | GET /properties/{id}/rooms | 部屋一覧 | 200 |
| R-002 | POST /properties/{id}/rooms | 部屋登録 | 201 |
| R-003 | GET /rooms/{id} | 部屋詳細 | 200 |
| R-004 | PUT /rooms/{id} | 部屋更新 | 200 |
| R-005 | PATCH /rooms/{id}/status | ステータス変更 | 200 |
| R-006 | GET /rooms/vacant | 空室一覧 | 200 |

#### 住人管理（tenants）

| テストID | エンドポイント | テスト内容 | 期待ステータス |
|----------|---------------|------------|----------------|
| T-001 | GET /tenants | 住人一覧 | 200 |
| T-002 | POST /tenants | 住人登録（入居手続き同時） | 201 |
| T-003 | POST /tenants | ドミトリー入居（bed_id必須） | 201 |
| T-004 | POST /tenants | bed_id なしでドミトリー入居 | 400 |
| T-005 | POST /tenants | 満室部屋への入居 | 409 |
| T-006 | GET /tenants/{id} | 住人詳細 | 200 |
| T-007 | PUT /tenants/{id} | 住人情報更新 | 200 |
| T-008 | POST /tenants/{id}/move-out | 退去手続き | 200 |
| T-009 | POST /tenants/{id}/move-out | 退去日 < 入居日 | 400 |
| T-010 | GET /tenants/{id}/payments | 入金履歴 | 200 |
| T-011 | PATCH /tenants/{id}/lease | 契約家賃変更 | 200 |

#### 家賃管理（rent）

| テストID | エンドポイント | テスト内容 | 期待ステータス |
|----------|---------------|------------|----------------|
| RE-001 | POST /rent/billings/generate | 月次請求一括生成 | 201 |
| RE-002 | POST /rent/billings/generate | 冪等性（2重実行） | 201 |
| RE-003 | GET /rent/billings | 請求一覧取得 | 200 |
| RE-004 | GET /rent/billings/{id} | 請求詳細 | 200 |
| RE-005 | POST /rent/billings/{id}/payments | 入金登録 | 201 |
| RE-006 | POST /rent/billings/{id}/payments | 全額入金でstatus=paid | 201 |
| RE-007 | POST /rent/billings/{id}/payments | 一部入金でstatus=partial | 201 |
| RE-008 | POST /rent/billings/{id}/payments | 入金済みは拒否 | 409 |
| RE-009 | POST /rent/payments/{id}/cancel | 入金取消 | 200 |
| RE-010 | POST /rent/payments/{id}/cancel | 取消済みは拒否 | 409 |

#### 財務・税務（finance）

| テストID | エンドポイント | テスト内容 | 期待ステータス |
|----------|---------------|------------|----------------|
| F-001 | GET /finance/summary | 収支サマリー | 200 |
| F-002 | POST /finance/expenses | 経費登録 | 201 |
| F-003 | GET /finance/expenses | 経費一覧 | 200 |
| F-004 | PUT /finance/expenses/{id} | 経費更新 | 200 |
| F-005 | PUT /finance/expenses/{id} | 減価償却費は更新不可 | 400 |
| F-006 | DELETE /finance/expenses/{id} | 論理削除 | 200 |
| F-007 | GET /finance/depreciation | 減価償却スケジュール | 200 |
| F-008 | POST /finance/depreciation/auto-book | 自動計上（冪等性） | 201 |
| F-009 | GET /finance/export/csv | CSV出力 | 200 |

### 3.4 OpenAPI スキーマ整合性テスト（test_openapi.py）

| テストID | テスト内容 |
|----------|------------|
| O-001 | /openapi.json が 200 を返す |
| O-002 | openapi バージョンが 3.x |
| O-003 | /api/v1/auth/login が paths に存在 |
| O-004 | /api/v1/properties が paths に存在 |
| O-005 | /api/v1/tenants が paths に存在 |
| O-006 | /api/v1/rent/billings が paths に存在 |
| O-007 | /api/v1/finance/expenses が paths に存在 |
| O-008 | 全エンドポイントに summary が設定されている |
| O-009 | TokenResponse スキーマが components に存在 |
| O-010 | /health エンドポイントが存在 |
| O-011 | 認証必須エンドポイントに securitySchemes 定義 |

---

## 4. ロジックテスト仕様

### 4.1 減価償却計算ロジック（utils/depreciation.py）

| テストID | テスト内容 | 入力 | 期待値 |
|----------|-----------|------|--------|
| D-001 | 償却率計算（耐用年数 22 年） | 22 | 0.045 |
| D-002 | 償却率計算（耐用年数 47 年） | 47 | 0.021 |
| D-003 | 償却率計算（不正値 0） | 0 | ValueError |
| D-004 | スケジュール生成（木造 22 年） | 建物 15,000,000 円, 2020/4/1 | 初年度 = 506,250 円 |
| D-005 | 最終年に帳簿価額が 1 円 | 任意 | 最終 book_value_end = 1 |
| D-006 | 土地価格 >= 取得価格 | 償却なし | [] |
| D-007 | 初年度月割り（4月取得） | 取得月 4 月 | 9 ヶ月分 |
| D-008 | 初年度月割り（1月取得） | 取得月 1 月 | 12 ヶ月分（=通常年） |

### 4.2 日割り家賃計算ロジック（utils/prorate.py）

| テストID | テスト内容 | 入力 | 期待値 |
|----------|-----------|------|--------|
| PR-001 | 月割り（全日居住） | 60,000 円, 30 日, 30 日 | 60,000 円 |
| PR-002 | 日割り（15 日居住） | 60,000 円, 30 日, 15 日 | 30,000 円 |
| PR-003 | 1 円未満切り捨て | 60,000 円, 31 日, 16 日 | 30,967 円 |
| PR-004 | target_days = 0 | 任意 | 0 円 |
| PR-005 | 入居月の日割り（15 日入居） | 30 日月, 15 日 | move_in 分 = 月末まで |
| PR-006 | 退去月の日割り（15 日退去） | 30 日月, 15 日 | 月初から退去日まで |
| PR-007 | 月初入居は日割りなし | move_in_date = 1 日 | is_prorated = False |
| PR-008 | 月末退去は日割りなし | move_out_date = 月末 | is_prorated = False |

---

## 5. フロントエンドテスト仕様

### 5.1 Navigation コンポーネント（Navigation.test.tsx）

| テストID | テスト内容 |
|----------|------------|
| N-001 | ナビゲーションリンクが全て描画される |
| N-002 | 現在のパスに対応するリンクが aria-current="page" を持つ |
| N-003 | ダッシュボードリンクがルートパス "/" でのみアクティブ |
| N-004 | ログアウトボタンが存在する |
| N-005 | ログアウトボタンクリックで confirm が呼ばれる |
| N-006 | ログアウト成功後に /login へリダイレクト |
| N-007 | ログアウト中はボタンが disabled |
| N-008 | モバイルメニューボタンが存在する |
| N-009 | モバイルメニューの開閉トグル動作 |
| N-010 | aria-expanded 属性が正しく切り替わる |

### 5.2 DataTable コンポーネント（DataTable.test.tsx）

| テストID | テスト内容 |
|----------|------------|
| DT-001 | ヘッダーが columns 定義通りに描画される |
| DT-002 | データ行が data 配列通りに描画される |
| DT-003 | loading=true でスケルトン行が表示される |
| DT-004 | data=[] で emptyMessage が表示される |
| DT-005 | onRowClick が行クリックで呼ばれる |
| DT-006 | accessor が関数の場合カスタムレンダリング |
| DT-007 | align="right" で text-right クラスが付与 |
| DT-008 | null/undefined 値が "—" 表示 |
| DT-009 | Pagination：totalItems <= perPage は非表示 |
| DT-010 | Pagination：ページ変更コールバック |
| DT-011 | StatusBadge が各ステータスを日本語表示 |
| DT-012 | rowClassName が各行に適用される |

---

## 6. 実行コマンド

### バックエンド

```bash
# 全テスト実行
cd [project-root]
python -m pytest tests/backend/ -v --tb=short

# カバレッジ計測
python -m pytest tests/backend/ --cov=src/backend --cov-report=html

# 特定テストのみ
python -m pytest tests/backend/test_api.py -v -k "test_login"
```

### フロントエンド

```bash
cd src/frontend

# 全テスト実行
npx jest --testPathPattern=tests/frontend

# ウォッチモード
npx jest --watch --testPathPattern=tests/frontend

# カバレッジ計測
npx jest --coverage --testPathPattern=tests/frontend
```

---

## 7. テスト環境

| 区分 | 内容 |
|------|------|
| Python | 3.11 以上 |
| pytest | 7.x 以上 |
| httpx | 0.27 以上 |
| Node.js | 20.x 以上 |
| Jest | 29.x |
| @testing-library/react | 14.x |

---

## 8. 既知の注意点

1. **JWT 鍵**: テスト時は環境変数 `JWT_SECRET_KEY` を固定値で使用
2. **DB**: in-memory SQLite を使用するため、テスト間でロールバック
3. **電話番号マスキング**: API レスポンスでは末尾 4 桁のみ返却
4. **減価償却計算**: 2 通りの実装（utils/depreciation.py と properties.py）が存在する。整合性を要確認
5. **conftest.py の既存フィクスチャ**: 実際のモデルフィールドと不一致あり（`built_year`, `total_floor_area`, `monthly_rent_cost` 等は存在しないカラム）

---

## 9. フィードバック対応

テスト実行中に発見した問題は `submit_feedback` で報告し、次のイテレーションで修正する。
