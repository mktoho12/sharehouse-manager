# REST API エンドポイント仕様書

**システム名**: シェアハウス管理基幹システム  
**作成日**: 2025年  
**バージョン**: 1.0  
**ベースURL**: `http://localhost:8000`

---

## 設計原則

### エンドポイント方針

本システムはJinja2テンプレートによるサーバーサイドレンダリングを基本とする。  
エンドポイントは以下の2種類に分類される：

| 種別 | HTTPメソッド | レスポンス形式 | 説明 |
|------|------------|-------------|------|
| **ページルート** | GET | `text/html` (Jinja2レンダリング) | 画面表示 |
| **フォームルート** | POST | `302 Redirect` または `text/html` (バリデーションエラー時) | データ変更 |
| **APIルート** | GET/POST | `application/json` | 非同期通信・ダウンロード専用 |

### 共通仕様

| 項目 | 仕様 |
|------|------|
| 認証 | 全エンドポイント（`/auth/*` を除く）にセッション認証が必要 |
| CSRF | 全POSTエンドポイントにCSRFトークン（`X-CSRF-Token` ヘッダー または フォームフィールド `csrf_token`）が必要 |
| 文字コード | UTF-8 |
| 日付フォーマット | `YYYY-MM-DD` |
| 金額 | 円単位（小数点なし整数、または `.2f` 形式） |
| 論理削除 | DELETEは全て論理削除（`is_active=False`）。物理削除エンドポイントは存在しない |
| エラーレスポンス | `{"detail": "エラーメッセージ"}` 形式 |

### HTTPステータスコード

| コード | 使用場面 |
|-------|---------|
| `200 OK` | 取得・表示成功 |
| `302 Found` | フォーム送信後のリダイレクト |
| `400 Bad Request` | バリデーションエラー |
| `401 Unauthorized` | 未認証（セッション切れ） |
| `403 Forbidden` | CSRF不正・認証失敗 |
| `404 Not Found` | リソース不存在 |
| `409 Conflict` | ビジネスルール違反（二重契約等） |
| `423 Locked` | アカウントロック中 |
| `500 Internal Server Error` | サーバー内部エラー |

---

## 1. 認証 (`/auth`)

### 1.1 ログイン画面表示

```
GET /auth/login
```

| 項目 | 内容 |
|------|------|
| 認証不要 | ✓（未認証ユーザー向け） |
| レスポンス | `200 OK` — `templates/auth/login.html` |
| 備考 | ログイン済みの場合は `/` にリダイレクト |

---

### 1.2 ログイン処理

```
POST /auth/login
Content-Type: application/x-www-form-urlencoded
```

**リクエストボディ（フォーム）**:

| フィールド | 型 | 必須 | 説明 |
|-----------|------|------|------|
| `username` | string | ✓ | ログイン名 |
| `password` | string | ✓ | パスワード（平文、TLS保護下） |
| `csrf_token` | string | ✓ | CSRFトークン |

**レスポンス**:

| 条件 | ステータス | 内容 |
|------|-----------|------|
| 認証成功 | `302 Redirect` | `/` へリダイレクト。`Set-Cookie: session_id=...; HttpOnly; SameSite=Strict` |
| 認証失敗 | `200 OK` | ログイン画面を再表示（エラーメッセージ付き） |
| アカウントロック中 | `423 Locked` | ロック解除時刻を表示 |
| CSRF不正 | `403 Forbidden` | エラー画面 |

**ビジネスロジック**:
- 失敗5回でアカウントロック（30分）
- 成功時: `failed_login_count=0`、`last_login_at` 更新、セッションID再生成（固定化対策）

---

### 1.3 ログアウト処理

```
POST /auth/logout
```

| フィールド | 型 | 必須 |
|-----------|------|------|
| `csrf_token` | string | ✓ |

**レスポンス**: `302 Redirect` → `/auth/login`  
**処理**: サーバーサイドセッション削除、Cookieクリア

---

### 1.4 パスワード変更

```
GET  /auth/password
POST /auth/password
```

**GET**: パスワード変更フォーム表示

**POST リクエストボディ（フォーム）**:

| フィールド | 型 | 必須 | バリデーション |
|-----------|------|------|------------|
| `current_password` | string | ✓ | 現在のパスワードと一致すること |
| `new_password` | string | ✓ | 8文字以上、英数字混在 |
| `new_password_confirm` | string | ✓ | `new_password` と一致すること |
| `csrf_token` | string | ✓ | — |

**レスポンス**: 成功 → `302 Redirect` `/auth/login`（自動ログアウト）

---

## 2. ダッシュボード (`/`)

### 2.1 ダッシュボード表示

```
GET /
```

**レスポンス**: `200 OK` — `templates/dashboard/index.html`

**テンプレートに渡されるデータ**:

```python
{
    # 稼働率サマリー
    "occupancy": {
        "total_rooms": int,        # 全部屋数
        "occupied_rooms": int,     # 入居中部屋数
        "vacant_rooms": int,       # 空室数
        "occupancy_rate": float,   # 稼働率（%）
    },
    
    # 当月家賃サマリー
    "rent_summary": {
        "year": int,
        "month": int,
        "total_count": int,        # 請求件数
        "paid_count": int,         # 入金済み件数
        "unpaid_count": int,       # 未入金件数
        "partial_count": int,      # 一部入金件数
        "total_billing": Decimal,  # 請求合計額
        "total_paid": Decimal,     # 入金合計額
        "total_unpaid": Decimal,   # 未入金合計額
    },
    
    # 未入金アラート（期限超過）
    "overdue_billings": [
        {
            "billing_id": int,
            "tenant_name": str,
            "room_number": str,
            "property_name": str,
            "billing_month": str,     # "2025年1月" 形式
            "billing_amount": Decimal,
            "paid_amount": Decimal,
            "overdue_months": int,    # 滞納月数
            "due_date": date,
        }
    ],
    
    # 直近3ヶ月収支（グラフ用）
    "monthly_trends": [
        {
            "year": int,
            "month": int,
            "income": Decimal,   # 家賃収入合計
            "expense": Decimal,  # 経費合計（減価償却含む）
            "profit": Decimal,   # 利益
        }
    ],
    
    # 退去予定アラート（30日以内） ※Phase 2
    "upcoming_move_outs": [...]
}
```

---

## 3. 物件管理 (`/properties`)

### 3.1 物件一覧

```
GET /properties
```

**クエリパラメータ**:

| パラメータ | 型 | デフォルト | 説明 |
|-----------|------|---------|------|
| `type` | string | `all` | `all` / `owned` / `leased` でフィルタ |
| `active` | bool | `true` | `true`=運用中のみ、`false`=全件 |

**レスポンス**: `200 OK` — `templates/properties/list.html`

テンプレートデータ:
```python
{
    "properties": [
        {
            "id": int,
            "name": str,
            "address": str,
            "property_type": str,    # "owned" / "leased"
            "total_rooms": int,
            "occupied_rooms": int,
            "occupancy_rate": float,
            "monthly_income": Decimal,  # 当月家賃収入合計
            "is_active": bool,
        }
    ],
    "filter_type": str,
}
```

---

### 3.2 物件登録フォーム

```
GET /properties/new
```

**レスポンス**: `200 OK` — `templates/properties/form.html`（新規モード）

---

### 3.3 物件登録実行

```
POST /properties
Content-Type: application/x-www-form-urlencoded
```

**リクエストボディ（フォーム）**:

| フィールド | 型 | 必須 | バリデーション |
|-----------|------|------|------------|
| `name` | string | ✓ | 1〜100文字 |
| `address` | string | ✓ | 1〜500文字 |
| `property_type` | string | ✓ | `owned` / `leased` |
| `structure` | string | — | `wood` / `light_steel` / `steel` / `rc` / `src` |
| `built_year` | integer | — | 1900〜現在年 |
| `total_floor_area` | decimal | — | 0より大きい |
| `purchase_price` | decimal | owned時✓ | 0より大きい |
| `purchase_date` | date | owned時✓ | 有効な日付 |
| `useful_life_years` | integer | owned時✓ | 法定耐用年数の範囲内 |
| `land_price` | decimal | — | 0以上 |
| `monthly_rent_cost` | decimal | leased時✓ | 0より大きい |
| `lease_start_date` | date | leased時✓ | 有効な日付 |
| `lease_end_date` | date | — | `lease_start_date` より後 |
| `fixed_asset_tax_annual` | decimal | — | 0以上 |
| `memo` | text | — | — |
| `csrf_token` | string | ✓ | — |

**レスポンス**:
- 成功: `302 Redirect` → `/properties/{id}` + フラッシュメッセージ
- エラー: `200 OK` フォーム再表示（エラーメッセージ付き）

**サイドエフェクト**:
- `property_type = 'owned'` の場合: `DepreciationSchedule` を自動生成
- AuditLog に登録を記録

---

### 3.4 物件詳細

```
GET /properties/{property_id}
```

**パスパラメータ**: `property_id` (integer)

**レスポンス**: `200 OK` — `templates/properties/detail.html`

テンプレートデータ:
```python
{
    "property": Property,
    "rooms": [Room + 現入居者名],
    "occupancy_rate": float,
    "current_month_income": Decimal,
    "ytd_income": Decimal,             # 今年度累計収入
    "ytd_expense": Decimal,            # 今年度累計経費
    "depreciation_schedule": [DepreciationSchedule],  # owned物件のみ
    "current_book_value": Decimal,     # 現在の帳簿価額
    "recent_expenses": [Expense],      # 直近10件
}
```

---

### 3.5 物件編集フォーム

```
GET /properties/{property_id}/edit
```

**レスポンス**: `200 OK` — `templates/properties/form.html`（編集モード）

---

### 3.6 物件更新実行

```
POST /properties/{property_id}/edit
Content-Type: application/x-www-form-urlencoded
```

**リクエストボディ**: 3.3と同じフィールド（`csrf_token` 含む）

**レスポンス**:
- 成功: `302 Redirect` → `/properties/{property_id}`
- エラー: `200 OK` フォーム再表示

**サイドエフェクト**:
- 減価償却情報（取得価格・耐用年数）変更時は `DepreciationSchedule` を再計算
- AuditLog に変更内容を記録（old_values / new_values）

---

### 3.7 物件論理削除（無効化）

```
POST /properties/{property_id}/deactivate
Content-Type: application/x-www-form-urlencoded
```

| フィールド | 型 | 必須 |
|-----------|------|------|
| `csrf_token` | string | ✓ |

**ビジネスルール**:
- 入居中の住人がいる場合は `409 Conflict`（エラーメッセージ表示）
- `is_active = False` に設定（物理削除しない）

**レスポンス**: 成功 → `302 Redirect` → `/properties`

---

## 4. 部屋管理 (`/rooms`)

### 4.1 部屋登録フォーム

```
GET /properties/{property_id}/rooms/new
```

---

### 4.2 部屋登録実行

```
POST /properties/{property_id}/rooms
Content-Type: application/x-www-form-urlencoded
```

**リクエストボディ**:

| フィールド | 型 | 必須 | バリデーション |
|-----------|------|------|------------|
| `room_number` | string | ✓ | 1〜20文字、同一物件内でユニーク |
| `room_name` | string | — | 1〜50文字 |
| `floor_area` | decimal | — | 0より大きい |
| `standard_rent` | decimal | ✓ | 0より大きい |
| `key_number` | string | — | 1〜50文字（表示時はマスキング） |
| `memo` | text | — | — |
| `csrf_token` | string | ✓ | — |

**レスポンス**:
- 成功: `302 Redirect` → `/properties/{property_id}`
- エラー: `200 OK` フォーム再表示
- 重複: `409 Conflict` エラーメッセージ表示

**サイドエフェクト**: `Room.status = 'vacant'` で初期化

---

### 4.3 部屋詳細

```
GET /rooms/{room_id}
```

テンプレートデータ:
```python
{
    "room": Room,
    "property": Property,
    "current_lease": Lease (or None),  # 現在の契約
    "current_tenant": Tenant (or None),
    "lease_history": [Lease + Tenant],  # 過去の入退去履歴
}
```

---

### 4.4 部屋編集フォーム

```
GET /rooms/{room_id}/edit
```

---

### 4.5 部屋更新実行

```
POST /rooms/{room_id}/edit
Content-Type: application/x-www-form-urlencoded
```

**リクエストボディ**: 4.2と同じ（`property_id` 除く）

**ビジネスルール**:
- `standard_rent` 変更時、入居中の住人がいる場合は確認フラグ `confirm_rent_change=true` が必要
  - `confirm_rent_change=false` の場合: 警告メッセージを表示してフォームに戻す
  - `confirm_rent_change=true` の場合: 変更実行（既存Leaseの `monthly_rent` は変更しない）

---

### 4.6 部屋論理削除

```
POST /rooms/{room_id}/deactivate
```

**ビジネスルール**: 入居中の場合は `409 Conflict`

---

### 4.7 部屋ステータス更新

```
POST /rooms/{room_id}/status
Content-Type: application/x-www-form-urlencoded
```

| フィールド | 型 | 必須 | 説明 |
|-----------|------|------|------|
| `status` | string | ✓ | `vacant` / `maintenance` |
| `csrf_token` | string | ✓ | — |

**ビジネスルール**: `occupied` への変更は入居手続き（Lease作成）経由のみ

---

## 5. 住人管理 (`/tenants`)

### 5.1 住人一覧

```
GET /tenants
```

**クエリパラメータ**:

| パラメータ | 型 | デフォルト | 説明 |
|-----------|------|---------|------|
| `status` | string | `active` | `active` / `moved_out` / `all` |
| `q` | string | — | 氏名（部分一致）検索 |
| `property_id` | integer | — | 物件で絞り込み |
| `page` | integer | `1` | ページ番号（50件/ページ） |

**レスポンス**: `200 OK` — `templates/tenants/list.html`

テンプレートデータ:
```python
{
    "tenants": [
        {
            "id": int,
            "full_name": str,          # 認証済みセッションのみ表示
            "full_name_kana": str,
            "room_number": str,
            "property_name": str,
            "move_in_date": date,
            "monthly_rent": Decimal,
            "status": str,
            "rent_status": str,        # 当月の入金状況
            "overdue_months": int,     # 滞納月数
        }
    ],
    "total": int,
    "page": int,
    "per_page": int,
}
```

**セキュリティ**: 氏名等の個人情報は AuditLog の `view` アクションとして記録

---

### 5.2 住人登録フォーム

```
GET /tenants/new
```

**クエリパラメータ**:

| パラメータ | 型 | 説明 |
|-----------|------|------|
| `room_id` | integer | 部屋詳細からの誘導時に部屋を事前選択 |

---

### 5.3 住人登録実行（入居手続き）

```
POST /tenants
Content-Type: application/x-www-form-urlencoded
```

**リクエストボディ**:

| フィールド | 型 | 必須 | バリデーション |
|-----------|------|------|------------|
| `full_name` | string | ✓ | 1〜100文字 |
| `full_name_kana` | string | ✓ | 1〜100文字、全角カタカナ |
| `birth_date` | date | — | 有効な日付、未来日不可 |
| `gender` | string | — | `male` / `female` / `other` |
| `nationality` | string | — | デフォルト: `日本` |
| `phone` | string | — | 電話番号形式 |
| `email` | string | — | メールアドレス形式 |
| `emergency_contact_name` | string | — | 1〜100文字 |
| `emergency_contact_relation` | string | — | 1〜50文字 |
| `emergency_contact_phone` | string | — | 電話番号形式 |
| `memo` | text | — | — |
| `room_id` | integer | ✓ | 存在すること、`status='vacant'` であること |
| `move_in_date` | date | ✓ | 有効な日付 |
| `monthly_rent` | decimal | ✓ | 0より大きい（部屋の `standard_rent` をデフォルト表示） |
| `deposit` | decimal | — | 0以上 |
| `key_money` | decimal | — | 0以上 |
| `csrf_token` | string | ✓ | — |

**レスポンス**:
- 成功: `302 Redirect` → `/tenants/{id}`
- 入居中の部屋への登録試行: `409 Conflict`

**サイドエフェクト**:
1. `Tenant` レコード作成
2. `Lease` レコード作成（`is_active=True`）
3. `Room.status = 'occupied'` に更新
4. 入居月が月途中の場合: `RentBilling` を日割りで作成
5. AuditLog に個人情報登録を記録

---

### 5.4 住人詳細

```
GET /tenants/{tenant_id}
```

テンプレートデータ:
```python
{
    "tenant": Tenant,              # 個人情報（認証済みセッションのみ）
    "current_lease": Lease,
    "room": Room,
    "property": Property,
    "rent_billing_history": [      # 入金履歴（直近12ヶ月）
        {
            "billing": RentBilling,
            "payments": [RentPayment],
        }
    ],
    "total_paid": Decimal,        # 累計入金額
    "overdue_count": int,         # 累計滞納回数
}
```

**サイドエフェクト**: AuditLog に `view` アクション記録（個人情報閲覧）

---

### 5.5 住人情報編集フォーム

```
GET /tenants/{tenant_id}/edit
```

---

### 5.6 住人情報更新実行

```
POST /tenants/{tenant_id}/edit
Content-Type: application/x-www-form-urlencoded
```

**リクエストボディ**: 5.3と同じ個人情報フィールド（`room_id`, `move_in_date`等の契約情報は除く）

**サイドエフェクト**:
- AuditLog に `update` アクション記録（`old_values` / `new_values` のJSON）
- パスワード・センシティブフィールドは `old_values` から除外

---

### 5.7 退去処理フォーム

```
GET /tenants/{tenant_id}/move-out
```

**前提条件**: `Tenant.status = 'active'`

---

### 5.8 退去処理実行

```
POST /tenants/{tenant_id}/move-out
Content-Type: application/x-www-form-urlencoded
```

**リクエストボディ**:

| フィールド | 型 | 必須 | バリデーション |
|-----------|------|------|------------|
| `move_out_date` | date | ✓ | `move_in_date` 以降 |
| `deposit_returned` | decimal | — | 0以上 |
| `deposit_deduction` | decimal | — | 0以上、`deposit` 以下 |
| `deposit_deduction_reason` | text | 差引あり時✓ | — |
| `csrf_token` | string | ✓ | — |

**サイドエフェクト**（トランザクション内）:
1. `Lease.move_out_date`, `deposit_returned`, `deposit_deduction` 更新
2. `Lease.is_active = False`
3. `Room.status = 'vacant'`
4. `Tenant.status = 'moved_out'`
5. 退去月が月途中の場合: `RentBilling` を日割り再計算
6. AuditLog に退去処理を記録

---

## 6. 家賃管理 (`/rent`)

### 6.1 家賃入金状況一覧

```
GET /rent
GET /rent/{year}/{month}
```

**クエリパラメータ / パスパラメータ**:

| パラメータ | 型 | デフォルト | 説明 |
|-----------|------|---------|------|
| `year` | integer | 現在年 | 対象年 |
| `month` | integer | 現在月 | 対象月（1〜12） |
| `property_id` | integer | — | 物件で絞り込み |
| `status` | string | `all` | `unpaid` / `partial` / `paid` / `all` |

**レスポンス**: `200 OK` — `templates/rent/billing_list.html`

テンプレートデータ:
```python
{
    "year": int,
    "month": int,
    "billings": [
        {
            "billing_id": int,
            "tenant_name": str,
            "room_number": str,
            "property_name": str,
            "billing_amount": Decimal,
            "paid_amount": Decimal,
            "remaining": Decimal,
            "status": str,            # "unpaid" / "partial" / "paid"
            "due_date": date,
            "is_overdue": bool,
            "overdue_days": int,
            "is_prorated": bool,      # 日割り計算フラグ
            "payments": [RentPayment],
        }
    ],
    "summary": {
        "total_billing": Decimal,
        "total_paid": Decimal,
        "paid_count": int,
        "unpaid_count": int,
    },
    "properties": [Property],        # 絞り込み用物件リスト
    "prev_month": {"year": int, "month": int},
    "next_month": {"year": int, "month": int},
}
```

---

### 6.2 月次家賃請求生成（バッチ実行）

```
POST /rent/generate
Content-Type: application/x-www-form-urlencoded
```

**リクエストボディ**:

| フィールド | 型 | 必須 | 説明 |
|-----------|------|------|------|
| `year` | integer | ✓ | 生成対象年 |
| `month` | integer | ✓ | 生成対象月 |
| `csrf_token` | string | ✓ | — |

**ビジネスロジック**:
- 既に同月のRentBillingが存在するLeaseはスキップ（冪等性保証）
- 入居月途中の場合: 日割り計算
- 退去月の場合: 退去日までの日割り計算

**レスポンス**: `302 Redirect` → `/rent/{year}/{month}`  
フラッシュメッセージ: `「YYYY年MM月の家賃請求をN件生成しました」`

---

### 6.3 入金登録

```
POST /rent/billings/{billing_id}/payments
Content-Type: application/x-www-form-urlencoded
```

**リクエストボディ**:

| フィールド | 型 | 必須 | バリデーション |
|-----------|------|------|------------|
| `payment_date` | date | ✓ | 有効な日付 |
| `amount` | decimal | ✓ | 0より大きい |
| `payment_method` | string | ✓ | `transfer` / `cash` / `other` |
| `transfer_name` | string | transfer時推奨 | 振込名義 |
| `memo` | text | — | — |
| `csrf_token` | string | ✓ | — |

**サイドエフェクト**（トランザクション内）:
1. `RentPayment` レコード作成
2. `RentBilling.paid_amount` を合計で更新
3. `RentBilling.status` を再計算:
   - `paid_amount >= billing_amount` → `paid`
   - `0 < paid_amount < billing_amount` → `partial`
   - `paid_amount == 0` → `unpaid`

**レスポンス**: `302 Redirect` → `/rent/{year}/{month}` + 成功フラッシュ

---

### 6.4 入金取消

```
POST /rent/payments/{payment_id}/cancel
Content-Type: application/x-www-form-urlencoded
```

| フィールド | 型 | 必須 |
|-----------|------|------|
| `csrf_token` | string | ✓ |

**ビジネスロジック**: 入金レコードを論理削除（`is_cancelled=True` フラグ追加）し、`RentBilling.paid_amount` を再計算。AuditLog に取消操作を記録。

---

### 6.5 入金履歴（住人別）

```
GET /tenants/{tenant_id}/payments
```

**クエリパラメータ**:

| パラメータ | 型 | デフォルト | 説明 |
|-----------|------|---------|------|
| `year` | integer | — | 年で絞り込み |

テンプレートデータ:
```python
{
    "tenant": Tenant,
    "billing_history": [
        {
            "year": int, "month": int,
            "billing_amount": Decimal,
            "paid_amount": Decimal,
            "status": str,
            "payments": [RentPayment],
        }
    ],
    "total_paid": Decimal,
    "overdue_count": int,     # 滞納があった月数
}
```

---

## 7. 財務・税務管理 (`/finance`)

### 7.1 収支サマリー

```
GET /finance/summary
```

**クエリパラメータ**:

| パラメータ | 型 | デフォルト | 説明 |
|-----------|------|---------|------|
| `year` | integer | 現在年 | 集計年度 |
| `property_id` | integer | — | 物件で絞り込み（未指定=全物件合計） |

テンプレートデータ:
```python
{
    "year": int,
    "monthly_summary": [
        {
            "month": int,
            "rent_income": Decimal,        # 家賃収入
            "expense_total": Decimal,      # 経費合計
            "depreciation": Decimal,       # 減価償却費
            "profit": Decimal,             # 利益（所得）
        }
    ],
    "annual_summary": {
        "total_rent_income": Decimal,
        "total_expense": Decimal,
        "total_depreciation": Decimal,
        "real_estate_income": Decimal,   # 不動産所得（確定申告用）
    },
    "expense_by_category": {             # カテゴリ別経費内訳
        "repair": Decimal,
        "management_fee": Decimal,
        "insurance": Decimal,
        "property_tax": Decimal,
        "utilities": Decimal,
        "advertising": Decimal,
        "loan_interest": Decimal,
        "lease_cost": Decimal,
        "misc": Decimal,
    },
    "property_breakdown": [              # 物件別内訳
        {
            "property_id": int,
            "property_name": str,
            "rent_income": Decimal,
            "expense": Decimal,
            "profit": Decimal,
        }
    ],
}
```

---

### 7.2 経費一覧

```
GET /finance/expenses
```

**クエリパラメータ**:

| パラメータ | 型 | デフォルト | 説明 |
|-----------|------|---------|------|
| `year` | integer | 現在年 | 計上年度 |
| `property_id` | integer | — | 物件で絞り込み |
| `category` | string | — | 費目で絞り込み |

---

### 7.3 経費登録フォーム

```
GET /finance/expenses/new
```

---

### 7.4 経費登録実行

```
POST /finance/expenses
Content-Type: application/x-www-form-urlencoded
```

**リクエストボディ**:

| フィールド | 型 | 必須 | バリデーション |
|-----------|------|------|------------|
| `property_id` | integer | — | 存在すること（NULL可: 共通経費） |
| `expense_date` | date | ✓ | 有効な日付 |
| `category` | string | ✓ | 有効な費目コード（下記一覧参照） |
| `amount` | decimal | ✓ | 0より大きい |
| `description` | text | — | — |
| `fiscal_year` | integer | ✓ | 自動入力（`expense_date` の年） |
| `csrf_token` | string | ✓ | — |

**費目コード一覧**:

| コード | 表示名 | 確定申告科目 |
|--------|--------|------------|
| `depreciation` | 減価償却費 | 減価償却費 |
| `repair` | 修繕費 | 修繕費 |
| `management_fee` | 管理費 | 管理費 |
| `insurance` | 損害保険料 | 損害保険料 |
| `property_tax` | 租税公課（固定資産税） | 租税公課 |
| `utilities` | 水道光熱費 | 水道光熱費 |
| `advertising` | 広告宣伝費 | 広告宣伝費 |
| `loan_interest` | 借入金利子 | 借入金利子 |
| `lease_cost` | 地代家賃（支払家賃） | 地代家賃 |
| `misc` | 雑費 | 雑費 |

---

### 7.5 経費編集・更新

```
GET  /finance/expenses/{expense_id}/edit
POST /finance/expenses/{expense_id}/edit
```

**ビジネスルール**: `is_depreciation=True`（自動計上の減価償却費）は編集不可（読み取り専用表示）

---

### 7.6 経費論理削除

```
POST /finance/expenses/{expense_id}/delete
```

**ビジネスルール**: `is_depreciation=True` は削除不可

---

### 7.7 減価償却スケジュール

```
GET /finance/depreciation
```

**クエリパラメータ**:

| パラメータ | 型 | デフォルト |
|-----------|------|---------|
| `property_id` | integer | — |

テンプレートデータ:
```python
{
    "properties": [Property (owned only)],
    "selected_property": Property,
    "schedule": [DepreciationSchedule],
    "calculation_basis": {
        "depreciable_cost": Decimal,   # 取得価格 − 土地代
        "rate": float,                 # 償却率
        "annual_amount": Decimal,      # 年間償却費
        "remaining_years": int,        # 残り償却年数
    }
}
```

---

### 7.8 確定申告CSV出力

```
GET /finance/export/csv
```

**クエリパラメータ**:

| パラメータ | 型 | 必須 | 説明 |
|-----------|------|------|------|
| `year` | integer | ✓ | 申告対象年 |

**レスポンス**: `200 OK`

```
Content-Type: text/csv; charset=utf-8-sig
Content-Disposition: attachment; filename="real_estate_income_{year}.csv"
```

**CSVフォーマット（不動産所得内訳書 準拠）**:

```csv
# シート1: 収支内訳書
物件名,所在地,構造,取得日,取得価格,耐用年数,
賃料収入合計,修繕費,管理費,損害保険料,租税公課,減価償却費,借入金利子,地代家賃,水道光熱費,広告宣伝費,雑費,経費合計,不動産所得

# シート2: 入金明細
年月,住人名,部屋番号,物件名,請求額,入金額,入金日,入金方法

# シート3: 経費明細
年月日,物件名,費目,金額,摘要
```

**セキュリティ**: AuditLog にダウンロード操作を記録

---

### 7.9 月次家賃請求の減価償却自動計上

```
POST /finance/depreciation/auto-book
Content-Type: application/x-www-form-urlencoded
```

| フィールド | 型 | 必須 | 説明 |
|-----------|------|------|------|
| `fiscal_year` | integer | ✓ | 計上年度 |
| `csrf_token` | string | ✓ | — |

**ビジネスロジック**:
- 各owned物件の`DepreciationSchedule`から年間償却費を取得
- `Expense` レコードを `is_depreciation=True` で自動登録
- 既に計上済みの場合はスキップ（冪等性保証）

---

## 8. システム設定 (`/system`)

### 8.1 設定画面表示

```
GET /system/settings
```

テンプレートデータ:
```python
{
    "configs": {
        "rent_due_day": int,                  # 家賃支払期限日
        "alert_overdue_days": int,            # 期限超過アラート日数
        "session_timeout_minutes": int,       # セッションタイムアウト
        "backup_reminder_days": int,          # バックアップ促進通知間隔
        "fiscal_year_start_month": int,       # 会計年度開始月
    },
    "last_backup_at": datetime (or None),     # 最終バックアップ日時
    "db_file_size_mb": float,                 # DBファイルサイズ
    "audit_log_count": int,                   # 監査ログ件数
}
```

---

### 8.2 設定更新

```
POST /system/settings
Content-Type: application/x-www-form-urlencoded
```

**リクエストボディ**:

| フィールド | 型 | 必須 | バリデーション |
|-----------|------|------|------------|
| `rent_due_day` | integer | ✓ | 1〜28 |
| `alert_overdue_days` | integer | ✓ | 0〜30 |
| `session_timeout_minutes` | integer | ✓ | 5〜480 |
| `backup_reminder_days` | integer | ✓ | 1〜90 |
| `fiscal_year_start_month` | integer | ✓ | 1〜12 |
| `csrf_token` | string | ✓ | — |

---

### 8.3 DBバックアップダウンロード

```
GET /system/backup
```

**レスポンス**: `200 OK`

```
Content-Type: application/octet-stream
Content-Disposition: attachment; filename="sharehouse_backup_{YYYYMMDD_HHMMSS}.db"
```

**処理**:
1. SQLite の `VACUUM INTO` または ファイルコピー でバックアップ生成
2. `SystemConfig` の `last_backup_at` を更新
3. AuditLog にバックアップダウンロードを記録

---

### 8.4 監査ログ閲覧

```
GET /system/audit-log
```

**クエリパラメータ**:

| パラメータ | 型 | デフォルト | 説明 |
|-----------|------|---------|------|
| `entity_type` | string | — | `Tenant` / `RentPayment` 等でフィルタ |
| `action_type` | string | — | `view` / `create` / `update` / `delete` |
| `from_date` | date | — | 開始日 |
| `to_date` | date | — | 終了日 |
| `page` | integer | `1` | ページ番号（100件/ページ） |

**注意**: 監査ログ画面へのアクセス自体も AuditLog に記録される

---

## 9. API エンドポイント（非同期通信専用）

### 9.1 空室一覧取得（入居登録フォーム用）

```
GET /api/rooms/vacant
```

**クエリパラメータ**:

| パラメータ | 型 | 説明 |
|-----------|------|------|
| `property_id` | integer | — |

**レスポンス**: `200 OK` — `application/json`

```json
[
  {
    "id": 1,
    "room_number": "101",
    "property_name": "シェアハウス渋谷",
    "standard_rent": 55000,
    "status": "vacant"
  }
]
```

---

### 9.2 当月収支サマリー取得（ダッシュボードChart.js用）

```
GET /api/finance/monthly-trend
```

**クエリパラメータ**:

| パラメータ | 型 | デフォルト |
|-----------|------|---------|
| `months` | integer | `6` | 直近N ヶ月（最大24） |

**レスポンス**: `200 OK` — `application/json`

```json
{
  "labels": ["2024年10月", "2024年11月", "2024年12月", "2025年1月", "2025年2月", "2025年3月"],
  "income": [450000, 450000, 450000, 450000, 450000, 450000],
  "expense": [120000, 150000, 110000, 130000, 115000, 125000],
  "profit": [330000, 300000, 340000, 320000, 335000, 325000]
}
```

---

### 9.3 耐用年数デフォルト取得（物件登録フォーム連動用）

```
GET /api/properties/useful-life
```

**クエリパラメータ**:

| パラメータ | 型 | 必須 |
|-----------|------|------|
| `structure` | string | ✓ |

**レスポンス**: `200 OK` — `application/json`

```json
{
  "structure": "wood",
  "useful_life_years": 22,
  "depreciation_rate": 0.046
}
```

---

## 10. エラーハンドリング

### カスタムエラーページ

| エラー | テンプレート | 表示内容 |
|--------|------------|---------|
| `401 Unauthorized` | `errors/401.html` | セッション切れメッセージ + ログインリンク |
| `403 Forbidden` | `errors/403.html` | CSRF不正またはアクセス拒否 |
| `404 Not Found` | `errors/404.html` | ページ不存在メッセージ |
| `500 Internal Server Error` | `errors/500.html` | エラー発生メッセージ（詳細は非表示） |

### バリデーションエラーの形式

フォームPOST時のバリデーションエラーは、フォーム画面を再表示し、各フィールドのエラーメッセージをインライン表示する。

```html
<!-- 例 -->
<div class="mb-3">
  <label class="form-label">取得価格</label>
  <input type="number" class="form-control is-invalid" name="purchase_price" value="">
  <div class="invalid-feedback">取得価格は必須です（購入物件の場合）</div>
</div>
```

---

## 11. エンドポイント一覧（クイックリファレンス）

| # | メソッド | パス | 説明 | Phase |
|---|---------|------|------|-------|
| 1 | GET | `/auth/login` | ログイン画面 | 1 |
| 2 | POST | `/auth/login` | ログイン処理 | 1 |
| 3 | POST | `/auth/logout` | ログアウト | 1 |
| 4 | GET | `/auth/password` | パスワード変更画面 | 1 |
| 5 | POST | `/auth/password` | パスワード変更処理 | 1 |
| 6 | GET | `/` | ダッシュボード | 1 |
| 7 | GET | `/properties` | 物件一覧 | 1 |
| 8 | GET | `/properties/new` | 物件登録フォーム | 1 |
| 9 | POST | `/properties` | 物件登録実行 | 1 |
| 10 | GET | `/properties/{id}` | 物件詳細 | 1 |
| 11 | GET | `/properties/{id}/edit` | 物件編集フォーム | 1 |
| 12 | POST | `/properties/{id}/edit` | 物件更新実行 | 1 |
| 13 | POST | `/properties/{id}/deactivate` | 物件論理削除 | 1 |
| 14 | GET | `/properties/{id}/rooms/new` | 部屋登録フォーム | 1 |
| 15 | POST | `/properties/{id}/rooms` | 部屋登録実行 | 1 |
| 16 | GET | `/rooms/{id}` | 部屋詳細 | 1 |
| 17 | GET | `/rooms/{id}/edit` | 部屋編集フォーム | 1 |
| 18 | POST | `/rooms/{id}/edit` | 部屋更新実行 | 1 |
| 19 | POST | `/rooms/{id}/deactivate` | 部屋論理削除 | 1 |
| 20 | POST | `/rooms/{id}/status` | 部屋ステータス更新 | 1 |
| 21 | GET | `/tenants` | 住人一覧 | 1 |
| 22 | GET | `/tenants/new` | 住人登録フォーム | 1 |
| 23 | POST | `/tenants` | 住人登録実行（入居手続き） | 1 |
| 24 | GET | `/tenants/{id}` | 住人詳細 | 1 |
| 25 | GET | `/tenants/{id}/edit` | 住人情報編集フォーム | 1 |
| 26 | POST | `/tenants/{id}/edit` | 住人情報更新実行 | 1 |
| 27 | GET | `/tenants/{id}/move-out` | 退去処理フォーム | 1 |
| 28 | POST | `/tenants/{id}/move-out` | 退去処理実行 | 1 |
| 29 | GET | `/tenants/{id}/payments` | 住人別入金履歴 | 1 |
| 30 | GET | `/rent` | 家賃管理（当月） | 1 |
| 31 | GET | `/rent/{year}/{month}` | 家賃管理（指定月） | 1 |
| 32 | POST | `/rent/generate` | 月次家賃請求生成 | 1 |
| 33 | POST | `/rent/billings/{id}/payments` | 入金登録 | 1 |
| 34 | POST | `/rent/payments/{id}/cancel` | 入金取消 | 1 |
| 35 | GET | `/finance/summary` | 収支サマリー | 1 |
| 36 | GET | `/finance/expenses` | 経費一覧 | 1 |
| 37 | GET | `/finance/expenses/new` | 経費登録フォーム | 1 |
| 38 | POST | `/finance/expenses` | 経費登録実行 | 1 |
| 39 | GET | `/finance/expenses/{id}/edit` | 経費編集フォーム | 1 |
| 40 | POST | `/finance/expenses/{id}/edit` | 経費更新実行 | 1 |
| 41 | POST | `/finance/expenses/{id}/delete` | 経費論理削除 | 1 |
| 42 | GET | `/finance/depreciation` | 減価償却スケジュール | 1 |
| 43 | GET | `/finance/export/csv` | 確定申告CSV出力 | 1 |
| 44 | POST | `/finance/depreciation/auto-book` | 減価償却自動計上 | 1 |
| 45 | GET | `/system/settings` | システム設定画面 | 1 |
| 46 | POST | `/system/settings` | システム設定更新 | 1 |
| 47 | GET | `/system/backup` | DBバックアップダウンロード | 1 |
| 48 | GET | `/system/audit-log` | 監査ログ閲覧 | 1 |
| 49 | GET | `/api/rooms/vacant` | 空室一覧JSON | 1 |
| 50 | GET | `/api/finance/monthly-trend` | 収支トレンドJSON | 1 |
| 51 | GET | `/api/properties/useful-life` | 耐用年数取得JSON | 1 |
