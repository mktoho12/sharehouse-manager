# API リファレンス

> シェアハウス管理基幹システム — REST API 仕様書  
> **OpenAPI バージョン**: 3.1  
> **ベース URL**: `http://localhost:8000`  
> **API プレフィックス**: `/api/v1`

---

## 目次

- [認証](#認証)
- [共通仕様](#共通仕様)
- [1. 認証 API](#1-認証-api)
- [2. ダッシュボード API](#2-ダッシュボード-api)
- [3. 物件管理 API](#3-物件管理-api)
- [4. 部屋管理 API](#4-部屋管理-api)
- [5. 住人管理 API](#5-住人管理-api)
- [6. 賃貸契約 API](#6-賃貸契約-api)
- [7. 家賃管理 API](#7-家賃管理-api)
- [8. 財務管理 API](#8-財務管理-api)
- [9. 消耗品管理 API](#9-消耗品管理-api)
- [10. システム管理 API](#10-システム管理-api)
- [エラーレスポンス一覧](#エラーレスポンス一覧)

---

## 認証

本 API は JWT Bearer トークン認証を使用します。

### 認証フロー

1. `POST /api/v1/auth/token` にユーザー名とパスワードを送信する
2. レスポンスの `access_token` を取得する
3. 以降のリクエストのヘッダーに `Authorization: Bearer <access_token>` を付与する

```http
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

- トークン有効期限: **30 分**
- 5 回連続認証失敗でアカウントが **30 分ロック**される
- レスポンスには `session_id` Cookie（HttpOnly / SameSite=Strict）も設定される

### Swagger UI での認証

`http://localhost:8000/docs` を開き、右上の「Authorize」ボタンをクリックして Bearer トークンを入力してください。

---

## 共通仕様

| 項目 | 仕様 |
|---|---|
| データ形式 | JSON (`Content-Type: application/json`) |
| 文字コード | UTF-8 |
| 日付フォーマット | `YYYY-MM-DD`（例: `2025-01-15`） |
| 日時フォーマット | ISO 8601（例: `2025-01-15T10:30:00`） |
| 金額 | 円単位の整数または小数点 2 桁（例: `85000` または `85000.00`） |
| 論理削除 | DELETE は全て論理削除（`is_active = false`）。物理削除エンドポイントは存在しない |
| エラー形式 | `{"detail": "エラーメッセージ"}` |

### HTTP ステータスコード

| コード | 意味 | 使用場面 |
|---|---|---|
| `200 OK` | 成功 | 取得・更新成功 |
| `201 Created` | 作成成功 | 新規リソース作成 |
| `400 Bad Request` | バリデーションエラー | 入力値が不正 |
| `401 Unauthorized` | 認証エラー | 未ログイン・トークン期限切れ |
| `403 Forbidden` | 認可エラー | 権限不足 |
| `404 Not Found` | リソース不存在 | 指定 ID が存在しない |
| `409 Conflict` | ビジネスルール違反 | 入居中の部屋に再登録など |
| `423 Locked` | アカウントロック | ログイン失敗上限超過 |
| `500 Internal Server Error` | サーバー内部エラー | 予期せぬエラー |

---

## 1. 認証 API

### `POST /api/v1/auth/token` — ログイン（トークン取得）

**認証不要**

#### リクエストボディ

```json
{
  "username": "admin",
  "password": "your_password"
}
```

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `username` | string | ✓ | ユーザー名 |
| `password` | string | ✓ | パスワード |

#### レスポンス `200 OK`

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer"
}
```

同時に `Set-Cookie: session_id=...; HttpOnly; SameSite=Strict; Secure; Path=/` が設定される。

#### エラー

| ステータス | 状況 |
|---|---|
| `401` | ユーザー名またはパスワードが違う |
| `423` | アカウントがロックされている |

---

### `POST /api/v1/auth/logout` — ログアウト

#### レスポンス `200 OK`

```json
{"message": "ログアウトしました"}
```

サーバー側のセッションを削除し、Cookie をクリアする。

---

### `PUT /api/v1/auth/password` — パスワード変更

#### リクエストボディ

```json
{
  "current_password": "old_password",
  "new_password": "NewPassword123",
  "new_password_confirm": "NewPassword123"
}
```

| フィールド | 型 | 必須 | バリデーション |
|---|---|---|---|
| `current_password` | string | ✓ | 現在のパスワードと一致すること |
| `new_password` | string | ✓ | 8 文字以上・英数字混在 |
| `new_password_confirm` | string | ✓ | `new_password` と一致すること |

#### レスポンス `200 OK`

```json
{"message": "パスワードを変更しました"}
```

---

## 2. ダッシュボード API

### `GET /api/v1/dashboard/summary` — ダッシュボードサマリー取得

#### レスポンス `200 OK`

```json
{
  "occupancy": {
    "total_rooms": 20,
    "occupied_rooms": 17,
    "vacant_rooms": 3,
    "occupancy_rate": 85.0
  },
  "rent_summary": {
    "year": 2025,
    "month": 6,
    "total_count": 17,
    "paid_count": 14,
    "unpaid_count": 2,
    "partial_count": 1,
    "total_billing": 1360000,
    "total_paid": 1105000,
    "total_unpaid": 255000
  },
  "overdue_billings": [
    {
      "billing_id": 42,
      "tenant_name": "山田 太郎",
      "room_number": "101",
      "property_name": "渋谷シェアハウスA棟",
      "billing_month": "2025年5月",
      "billing_amount": 80000,
      "paid_amount": 0,
      "overdue_months": 1,
      "due_date": "2025-05-25"
    }
  ],
  "monthly_trends": [
    {
      "year": 2025,
      "month": 4,
      "income": 1280000,
      "expense": 320000,
      "profit": 960000
    }
  ],
  "consumable_alerts": [
    {
      "alert_id": 5,
      "item_name": "トイレットペーパー",
      "property_name": "渋谷シェアハウスA棟",
      "reported_by": "鈴木 花子",
      "reported_at": "2025-06-10T09:00:00"
    }
  ]
}
```

---

## 3. 物件管理 API

### `GET /api/v1/properties` — 物件一覧取得

#### クエリパラメータ

| パラメータ | 型 | デフォルト | 説明 |
|---|---|---|---|
| `type` | string | `all` | `all` / `owned` / `leased` でフィルタ |
| `active` | boolean | `true` | `true` = 運用中のみ |

#### レスポンス `200 OK`

```json
{
  "properties": [
    {
      "id": 1,
      "name": "渋谷シェアハウスA棟",
      "address": "東京都渋谷区...",
      "property_type": "owned",
      "total_rooms": 10,
      "occupied_rooms": 8,
      "occupancy_rate": 80.0,
      "monthly_income": 640000,
      "is_active": true
    }
  ],
  "total": 3
}
```

---

### `POST /api/v1/properties` — 物件新規登録

#### リクエストボディ

```json
{
  "name": "渋谷シェアハウスA棟",
  "address": "東京都渋谷区道玄坂1-1-1",
  "property_type": "owned",
  "structure": "wood",
  "built_year": 2010,
  "total_floor_area": 150.5,
  "purchase_price": 30000000,
  "purchase_date": "2020-04-01",
  "useful_life_years": 22,
  "land_price": 10000000,
  "fixed_asset_tax_annual": 120000,
  "memo": "最寄り駅から徒歩5分"
}
```

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `name` | string | ✓ | 物件名（1〜100文字） |
| `address` | string | ✓ | 住所（1〜500文字） |
| `property_type` | string | ✓ | `owned`（購入）または `leased`（転貸） |
| `structure` | string | — | `wood` / `light_steel` / `steel` / `rc` / `src` |
| `built_year` | integer | — | 築年（西暦） |
| `total_floor_area` | number | — | 延床面積（㎡） |
| `purchase_price` | number | owned のみ ✓ | 取得価格（円） |
| `purchase_date` | date | owned のみ ✓ | 取得日 |
| `useful_life_years` | integer | owned のみ ✓ | 法定耐用年数 |
| `land_price` | number | — | 土地代（減価償却計算用） |
| `fixed_asset_tax_annual` | number | — | 固定資産税年額（円） |
| `monthly_rent_cost` | number | leased のみ ✓ | 月額支払い家賃（円） |
| `lease_start_date` | date | leased のみ ✓ | 賃貸借開始日 |
| `lease_end_date` | date | — | 賃貸借終了日 |
| `memo` | string | — | メモ |

#### レスポンス `201 Created`

```json
{
  "id": 1,
  "name": "渋谷シェアハウスA棟",
  "property_type": "owned",
  ...
}
```

**副作用**: `property_type = "owned"` の場合、DepreciationSchedule が自動生成される。

---

### `GET /api/v1/properties/{property_id}` — 物件詳細取得

#### パスパラメータ

| パラメータ | 型 | 説明 |
|---|---|---|
| `property_id` | integer | 物件 ID |

#### レスポンス `200 OK`

```json
{
  "id": 1,
  "name": "渋谷シェアハウスA棟",
  "address": "東京都渋谷区...",
  "property_type": "owned",
  "structure": "wood",
  "built_year": 2010,
  "total_floor_area": 150.5,
  "purchase_price": 30000000,
  "purchase_date": "2020-04-01",
  "useful_life_years": 22,
  "land_price": 10000000,
  "fixed_asset_tax_annual": 120000,
  "is_active": true,
  "rooms": [
    {
      "id": 1,
      "room_number": "101",
      "room_type": "private",
      "standard_rent": 80000,
      "status": "occupied",
      "current_tenant_name": "山田 太郎"
    }
  ],
  "occupancy_rate": 80.0,
  "current_month_income": 640000,
  "ytd_income": 3840000,
  "ytd_expense": 960000,
  "depreciation_schedule": [...],
  "current_book_value": 22000000
}
```

---

### `PUT /api/v1/properties/{property_id}` — 物件更新

リクエストボディは `POST /api/v1/properties` と同じ。

---

### `DELETE /api/v1/properties/{property_id}` — 物件を無効化（論理削除）

**ビジネスルール**: 入居中の住人がいる場合は `409 Conflict`。

#### レスポンス `200 OK`

```json
{"message": "物件を無効化しました"}
```

---

## 4. 部屋管理 API

### `GET /api/v1/properties/{property_id}/rooms` — 部屋一覧取得

#### レスポンス `200 OK`

```json
{
  "rooms": [
    {
      "id": 1,
      "room_number": "101",
      "room_name": "南向き個室",
      "floor_area": 18.5,
      "room_type": "private",
      "bed_count": null,
      "standard_rent": 80000,
      "status": "occupied",
      "is_active": true,
      "current_tenant_name": "山田 太郎"
    },
    {
      "id": 2,
      "room_number": "201",
      "room_name": "ドミトリールーム",
      "floor_area": 40.0,
      "room_type": "dormitory",
      "bed_count": 4,
      "standard_rent": 45000,
      "status": "occupied",
      "is_active": true,
      "occupied_beds": 3,
      "vacant_beds": 1
    }
  ]
}
```

---

### `POST /api/v1/properties/{property_id}/rooms` — 部屋新規登録

#### リクエストボディ

```json
{
  "room_number": "101",
  "room_name": "南向き個室",
  "floor_area": 18.5,
  "room_type": "private",
  "bed_count": null,
  "standard_rent": 80000,
  "key_number": "K-101",
  "memo": ""
}
```

| フィールド | 型 | 必須 | バリデーション |
|---|---|---|---|
| `room_number` | string | ✓ | 1〜20文字、同一物件内でユニーク |
| `room_name` | string | — | 1〜50文字 |
| `floor_area` | number | — | 0 より大きい |
| `room_type` | string | ✓ | `private`（個室）または `dormitory`（ドミトリー） |
| `bed_count` | integer | ドミトリー時 ✓ | 1 以上の整数 |
| `standard_rent` | number | ✓ | 0 より大きい |
| `key_number` | string | — | 1〜50文字（表示時はマスキング） |
| `memo` | string | — | 自由記述 |

#### レスポンス `201 Created`

---

### `GET /api/v1/rooms/{room_id}` — 部屋詳細取得

#### レスポンス `200 OK`

```json
{
  "id": 1,
  "room_number": "101",
  "room_type": "private",
  "standard_rent": 80000,
  "status": "occupied",
  "property": {
    "id": 1,
    "name": "渋谷シェアハウスA棟"
  },
  "current_lease": {
    "id": 5,
    "tenant_id": 3,
    "tenant_name": "山田 太郎",
    "move_in_date": "2024-04-01",
    "monthly_rent": 80000
  },
  "lease_history": [...]
}
```

---

### `PUT /api/v1/rooms/{room_id}` — 部屋情報更新

---

### `DELETE /api/v1/rooms/{room_id}` — 部屋を無効化（論理削除）

**ビジネスルール**: 入居中の場合は `409 Conflict`。

---

## 5. 住人管理 API

### `GET /api/v1/tenants` — 住人一覧取得

#### クエリパラメータ

| パラメータ | 型 | デフォルト | 説明 |
|---|---|---|---|
| `status` | string | `active` | `active` / `moved_out` / `all` |
| `q` | string | — | 氏名の部分一致検索 |
| `property_id` | integer | — | 物件で絞り込み |
| `page` | integer | `1` | ページ番号（50 件/ページ） |

#### レスポンス `200 OK`

```json
{
  "tenants": [
    {
      "id": 3,
      "full_name": "山田 太郎",
      "full_name_kana": "ヤマダ タロウ",
      "room_number": "101",
      "property_name": "渋谷シェアハウスA棟",
      "move_in_date": "2024-04-01",
      "monthly_rent": 80000,
      "status": "active",
      "rent_status": "paid",
      "overdue_months": 0
    }
  ],
  "total": 17,
  "page": 1,
  "per_page": 50
}
```

> **セキュリティ**: 住人一覧の閲覧は監査ログ（`view` アクション）に記録されます。

---

### `POST /api/v1/tenants` — 住人登録（入居手続き）

#### リクエストボディ

```json
{
  "full_name": "山田 太郎",
  "full_name_kana": "ヤマダ タロウ",
  "birth_date": "1990-05-15",
  "gender": "male",
  "nationality": "日本",
  "phone": "090-1234-5678",
  "email": "yamada@example.com",
  "emergency_contact_name": "山田 花子",
  "emergency_contact_relation": "母",
  "emergency_contact_phone": "03-1234-5678",
  "memo": "",
  "room_id": 1,
  "move_in_date": "2025-07-01",
  "monthly_rent": 80000,
  "deposit": 80000,
  "key_money": 0
}
```

| フィールド | 型 | 必須 | バリデーション |
|---|---|---|---|
| `full_name` | string | ✓ | 1〜100文字 |
| `full_name_kana` | string | ✓ | 1〜100文字、全角カタカナ |
| `birth_date` | date | — | 過去の日付 |
| `gender` | string | — | `male` / `female` / `other` |
| `nationality` | string | — | デフォルト: `日本` |
| `phone` | string | — | 電話番号形式 |
| `email` | string | — | メールアドレス形式 |
| `emergency_contact_name` | string | — | 1〜100文字 |
| `emergency_contact_relation` | string | — | 1〜50文字 |
| `emergency_contact_phone` | string | — | 電話番号形式 |
| `memo` | string | — | — |
| `room_id` | integer | ✓ | 存在する、かつ `status='vacant'` であること |
| `move_in_date` | date | ✓ | 有効な日付 |
| `monthly_rent` | number | ✓ | 0 より大きい |
| `deposit` | number | — | 0 以上 |
| `key_money` | number | — | 0 以上 |

#### レスポンス `201 Created`

**副作用**:
1. `Tenant` レコード作成
2. `Lease` レコード作成（`is_active=True`）
3. `Room.status = 'occupied'` に更新
4. 月途中入居の場合、日割り計算で `RentBilling` を自動作成
5. 監査ログに個人情報登録を記録

---

### `GET /api/v1/tenants/{tenant_id}` — 住人詳細取得

#### レスポンス `200 OK`

```json
{
  "id": 3,
  "full_name": "山田 太郎",
  "full_name_kana": "ヤマダ タロウ",
  "birth_date": "1990-05-15",
  "gender": "male",
  "nationality": "日本",
  "phone": "090-XXXX-5678",
  "email": "yamada@example.com",
  "emergency_contact_name": "山田 花子",
  "emergency_contact_relation": "母",
  "emergency_contact_phone": "03-XXXX-5678",
  "status": "active",
  "memo": "",
  "current_lease": {
    "id": 5,
    "room_id": 1,
    "room_number": "101",
    "property_name": "渋谷シェアハウスA棟",
    "move_in_date": "2024-04-01",
    "monthly_rent": 80000,
    "deposit": 80000,
    "key_money": 0
  },
  "rent_billing_history": [
    {
      "year": 2025,
      "month": 6,
      "billing_amount": 80000,
      "paid_amount": 80000,
      "status": "paid",
      "payments": [...]
    }
  ],
  "total_paid": 960000,
  "overdue_count": 0
}
```

> **セキュリティ**: 電話番号等の鍵番号はマスキングして返す。詳細閲覧は監査ログに記録される。

---

### `PUT /api/v1/tenants/{tenant_id}` — 住人情報更新

リクエストボディは個人情報フィールドのみ（`room_id`, `move_in_date` 等の契約情報は含まない）。

**副作用**: 変更内容（変更前・変更後）を監査ログに記録。

---

### `POST /api/v1/tenants/{tenant_id}/move-out` — 退去処理

#### リクエストボディ

```json
{
  "move_out_date": "2025-07-31",
  "deposit_returned": 80000,
  "deposit_deduction": 0,
  "deposit_deduction_reason": ""
}
```

| フィールド | 型 | 必須 | バリデーション |
|---|---|---|---|
| `move_out_date` | date | ✓ | `move_in_date` 以降の日付 |
| `deposit_returned` | number | — | 0 以上 |
| `deposit_deduction` | number | — | 0 以上、`deposit` 以下 |
| `deposit_deduction_reason` | string | 差引あり時 ✓ | 差引理由 |

#### レスポンス `200 OK`

**副作用**（トランザクション内）:
1. `Lease.move_out_date`, `deposit_returned`, `deposit_deduction` 更新
2. `Lease.is_active = False`
3. `Room.status = 'vacant'`
4. `Tenant.status = 'moved_out'`
5. 月途中退去の場合、日割りで `RentBilling` を再計算
6. 監査ログに退去処理を記録

---

## 6. 賃貸契約 API

### `GET /api/v1/leases` — 契約一覧取得

#### クエリパラメータ

| パラメータ | 型 | 説明 |
|---|---|---|
| `tenant_id` | integer | 特定住人の契約 |
| `room_id` | integer | 特定部屋の契約 |
| `is_active` | boolean | `true` = 有効な契約のみ |

---

### `GET /api/v1/leases/{lease_id}` — 契約詳細取得

---

## 7. 家賃管理 API

### `GET /api/v1/rent/billings` — 家賃請求一覧取得

#### クエリパラメータ

| パラメータ | 型 | デフォルト | 説明 |
|---|---|---|---|
| `year` | integer | 現在年 | 対象年 |
| `month` | integer | 現在月 | 対象月（1〜12） |
| `property_id` | integer | — | 物件で絞り込み |
| `status` | string | `all` | `unpaid` / `partial` / `paid` / `all` |

#### レスポンス `200 OK`

```json
{
  "year": 2025,
  "month": 6,
  "billings": [
    {
      "billing_id": 42,
      "tenant_name": "山田 太郎",
      "room_number": "101",
      "property_name": "渋谷シェアハウスA棟",
      "billing_amount": 80000,
      "paid_amount": 80000,
      "remaining": 0,
      "status": "paid",
      "due_date": "2025-06-25",
      "is_overdue": false,
      "overdue_days": 0,
      "is_prorated": false,
      "payments": [
        {
          "id": 10,
          "payment_date": "2025-06-20",
          "amount": 80000,
          "payment_method": "transfer",
          "transfer_name": "ヤマダ タロウ"
        }
      ]
    }
  ],
  "summary": {
    "total_billing": 1360000,
    "total_paid": 1105000,
    "paid_count": 14,
    "unpaid_count": 3
  }
}
```

---

### `POST /api/v1/rent/billings/generate` — 月次請求を一括生成

#### リクエストボディ

```json
{
  "year": 2025,
  "month": 7
}
```

#### レスポンス `200 OK`

```json
{
  "generated_count": 17,
  "skipped_count": 0,
  "message": "2025年7月の家賃請求を17件生成しました"
}
```

**ビジネスルール**:
- 既に同月の RentBilling が存在する Lease はスキップ（冪等性保証）
- 月途中入居の場合は日割り計算
- 月途中退去の場合は退去日までの日割り計算

---

### `POST /api/v1/rent/billings/{billing_id}/payments` — 入金記録

#### リクエストボディ

```json
{
  "payment_date": "2025-06-20",
  "amount": 80000,
  "payment_method": "transfer",
  "transfer_name": "ヤマダ タロウ",
  "memo": ""
}
```

| フィールド | 型 | 必須 | バリデーション |
|---|---|---|---|
| `payment_date` | date | ✓ | 有効な日付 |
| `amount` | number | ✓ | 0 より大きい |
| `payment_method` | string | ✓ | `transfer`（振込）/ `cash`（現金）/ `other` |
| `transfer_name` | string | 振込時 推奨 | 振込名義人 |
| `memo` | string | — | — |

#### レスポンス `201 Created`

**副作用**（トランザクション内）:
1. `RentPayment` レコード作成
2. `RentBilling.paid_amount` を合計で更新
3. `RentBilling.status` を再計算
   - `paid_amount >= billing_amount` → `paid`
   - `0 < paid_amount < billing_amount` → `partial`
   - `paid_amount == 0` → `unpaid`

---

### `DELETE /api/v1/rent/payments/{payment_id}` — 入金を取り消す（論理削除）

#### レスポンス `200 OK`

```json
{"message": "入金記録を取り消しました"}
```

**副作用**: `is_cancelled=True` に設定し、`RentBilling.paid_amount` を再計算。監査ログに取消操作を記録。

---

### `GET /api/v1/tenants/{tenant_id}/payments` — 住人別入金履歴

#### クエリパラメータ

| パラメータ | 型 | 説明 |
|---|---|---|
| `year` | integer | 年で絞り込み |

---

## 8. 財務管理 API

### `GET /api/v1/finance/summary` — 収支サマリー取得

#### クエリパラメータ

| パラメータ | 型 | デフォルト | 説明 |
|---|---|---|---|
| `year` | integer | 現在年 | 集計年度 |
| `property_id` | integer | — | 物件で絞り込み（未指定 = 全物件合計） |

#### レスポンス `200 OK`

```json
{
  "year": 2025,
  "monthly_summary": [
    {
      "month": 1,
      "rent_income": 1280000,
      "expense_total": 320000,
      "depreciation": 45000,
      "profit": 915000
    }
  ],
  "annual_summary": {
    "total_rent_income": 15360000,
    "total_expense": 3840000,
    "total_depreciation": 540000,
    "real_estate_income": 10980000
  },
  "expense_by_category": {
    "repair": 500000,
    "management_fee": 200000,
    "insurance": 150000,
    "property_tax": 480000,
    "utilities": 360000,
    "advertising": 100000,
    "loan_interest": 0,
    "lease_cost": 0,
    "misc": 50000
  },
  "property_breakdown": [
    {
      "property_id": 1,
      "property_name": "渋谷シェアハウスA棟",
      "rent_income": 9600000,
      "expense": 2400000,
      "profit": 7200000
    }
  ]
}
```

---

### `GET /api/v1/finance/expenses` — 経費一覧取得

#### クエリパラメータ

| パラメータ | 型 | デフォルト | 説明 |
|---|---|---|---|
| `year` | integer | 現在年 | 計上年度 |
| `property_id` | integer | — | 物件で絞り込み |
| `category` | string | — | 費目で絞り込み |

---

### `POST /api/v1/finance/expenses` — 経費登録

#### リクエストボディ

```json
{
  "property_id": 1,
  "expense_date": "2025-06-15",
  "category": "repair",
  "amount": 50000,
  "description": "浴室シャワーヘッド交換",
  "fiscal_year": 2025
}
```

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `property_id` | integer | — | NULL 可（共通経費の場合） |
| `expense_date` | date | ✓ | 支払日 |
| `category` | string | ✓ | 費目コード（下表参照） |
| `amount` | number | ✓ | 金額（円、0より大きい） |
| `description` | string | — | 詳細説明 |
| `fiscal_year` | integer | ✓ | 計上年度（通常は expense_date の年） |

**費目コード一覧**

| コード | 表示名 | 確定申告科目 |
|---|---|---|
| `depreciation` | 減価償却費 | 減価償却費（自動計上のみ、手動不可） |
| `repair` | 修繕費 | 修繕費 |
| `management_fee` | 管理費 | 管理費 |
| `insurance` | 損害保険料 | 損害保険料 |
| `property_tax` | 租税公課 | 租税公課 |
| `utilities` | 水道光熱費 | 水道光熱費 |
| `advertising` | 広告宣伝費 | 広告宣伝費 |
| `loan_interest` | 借入金利子 | 借入金利子 |
| `lease_cost` | 地代家賃 | 地代家賃 |
| `misc` | 雑費 | 雑費 |

#### レスポンス `201 Created`

---

### `PUT /api/v1/finance/expenses/{expense_id}` — 経費更新

**ビジネスルール**: `is_depreciation=True`（自動計上の減価償却費）は更新不可（`403`）。

---

### `DELETE /api/v1/finance/expenses/{expense_id}` — 経費削除（論理削除）

**ビジネスルール**: `is_depreciation=True` は削除不可（`403`）。

---

### `GET /api/v1/finance/depreciation` — 減価償却スケジュール取得

#### クエリパラメータ

| パラメータ | 型 | 説明 |
|---|---|---|
| `property_id` | integer | 物件 ID（owned 物件のみ有効） |

#### レスポンス `200 OK`

```json
{
  "property": {
    "id": 1,
    "name": "渋谷シェアハウスA棟",
    "purchase_price": 30000000,
    "land_price": 10000000,
    "useful_life_years": 22
  },
  "calculation_basis": {
    "depreciable_cost": 20000000,
    "rate": 0.046,
    "annual_depreciation": 920000,
    "residual_value": 1
  },
  "schedule": [
    {
      "fiscal_year": 2020,
      "depreciation_amount": 920000,
      "book_value_end": 19080000,
      "is_recorded": true
    }
  ],
  "current_book_value": 15800000
}
```

---

### `GET /api/v1/finance/export` — 確定申告用 CSV 出力

#### クエリパラメータ

| パラメータ | 型 | 必須 | 説明 |
|---|---|---|---|
| `year` | integer | ✓ | 対象年度 |
| `property_id` | integer | — | 物件で絞り込み（未指定 = 全物件） |

#### レスポンス `200 OK`

`Content-Type: text/csv; charset=utf-8`

CSV ファイルがダウンロードされる。

---

## 9. 消耗品管理 API

### `GET /api/v1/consumables/items` — 消耗品品目一覧

#### クエリパラメータ

| パラメータ | 型 | 説明 |
|---|---|---|
| `property_id` | integer | 物件で絞り込み |

#### レスポンス `200 OK`

```json
{
  "items": [
    {
      "id": 1,
      "name": "トイレットペーパー",
      "property_id": 1,
      "property_name": "渋谷シェアハウスA棟",
      "unit": "ロール",
      "is_active": true
    }
  ]
}
```

---

### `POST /api/v1/consumables/items` — 消耗品品目登録

#### リクエストボディ

```json
{
  "name": "トイレットペーパー",
  "property_id": 1,
  "unit": "ロール"
}
```

---

### `GET /api/v1/consumables/purchases` — 消耗品購入履歴一覧

#### クエリパラメータ

| パラメータ | 型 | 説明 |
|---|---|---|
| `property_id` | integer | 物件で絞り込み |
| `item_id` | integer | 品目で絞り込み |
| `from_date` | date | 期間開始日 |
| `to_date` | date | 期間終了日 |

#### レスポンス `200 OK`

```json
{
  "purchases": [
    {
      "id": 10,
      "item_id": 1,
      "item_name": "トイレットペーパー",
      "property_name": "渋谷シェアハウスA棟",
      "purchased_by_tenant_id": 3,
      "purchased_by_name": "山田 太郎",
      "quantity": 12,
      "unit_price": 500,
      "total_amount": 6000,
      "purchase_date": "2025-06-10",
      "memo": "ドラッグストアで購入"
    }
  ]
}
```

---

### `POST /api/v1/consumables/purchases` — 消耗品購入報告（住人が登録）

#### リクエストボディ

```json
{
  "item_id": 1,
  "tenant_id": 3,
  "quantity": 12,
  "unit_price": 500,
  "purchase_date": "2025-06-10",
  "memo": "ドラッグストアで購入"
}
```

---

### `GET /api/v1/consumables/alerts` — 在庫切れアラート一覧

#### クエリパラメータ

| パラメータ | 型 | 説明 |
|---|---|---|
| `property_id` | integer | 物件で絞り込み |
| `is_resolved` | boolean | `false` = 未対応のみ（デフォルト） |

#### レスポンス `200 OK`

```json
{
  "alerts": [
    {
      "id": 5,
      "item_id": 1,
      "item_name": "トイレットペーパー",
      "property_name": "渋谷シェアハウスA棟",
      "reported_by_tenant_id": 3,
      "reported_by_name": "鈴木 花子",
      "reported_at": "2025-06-10T09:00:00",
      "memo": "残り1個です",
      "is_resolved": false,
      "resolved_at": null
    }
  ]
}
```

---

### `POST /api/v1/consumables/alerts` — 在庫切れ通知（住人が報告）

#### リクエストボディ

```json
{
  "item_id": 1,
  "tenant_id": 3,
  "memo": "残り1個です"
}
```

---

### `PUT /api/v1/consumables/alerts/{alert_id}/resolve` — アラートを対応済みにする

#### レスポンス `200 OK`

```json
{"message": "アラートを対応済みにしました"}
```

---

### `GET /api/v1/consumables/analytics` — 消費ペース分析

#### クエリパラメータ

| パラメータ | 型 | 説明 |
|---|---|---|
| `property_id` | integer | 物件で絞り込み |
| `item_id` | integer | 品目で絞り込み |
| `months` | integer | 過去 N ヶ月分（デフォルト: 3） |

#### レスポンス `200 OK`

```json
{
  "analytics": [
    {
      "item_id": 1,
      "item_name": "トイレットペーパー",
      "property_name": "渋谷シェアハウスA棟",
      "monthly_consumption": 24.5,
      "unit": "ロール",
      "estimated_next_shortage": "2025-07-15",
      "trend": "increasing"
    }
  ]
}
```

---

### `GET /api/v1/consumables/electricity` — 電気代分析

#### クエリパラメータ

| パラメータ | 型 | 説明 |
|---|---|---|
| `property_id` | integer | 物件で絞り込み |
| `year` | integer | 対象年（デフォルト: 現在年） |

#### レスポンス `200 OK`

```json
{
  "electricity_analytics": [
    {
      "property_id": 1,
      "property_name": "渋谷シェアハウスA棟",
      "monthly_data": [
        {
          "year": 2025,
          "month": 5,
          "amount": 38000,
          "occupants_count": 8,
          "per_person_cost": 4750,
          "yoy_change_rate": -5.2
        }
      ]
    }
  ]
}
```

---

## 10. システム管理 API

### `GET /api/v1/system/settings` — システム設定取得

#### レスポンス `200 OK`

```json
{
  "settings": [
    {
      "key": "session_timeout_minutes",
      "value": "30",
      "description": "セッションタイムアウト（分）"
    }
  ]
}
```

---

### `PUT /api/v1/system/settings` — システム設定更新

#### リクエストボディ

```json
{
  "key": "session_timeout_minutes",
  "value": "60"
}
```

---

### `GET /api/v1/system/audit-logs` — 監査ログ取得

#### クエリパラメータ

| パラメータ | 型 | デフォルト | 説明 |
|---|---|---|---|
| `action` | string | — | `view` / `create` / `update` / `delete` |
| `resource` | string | — | `tenant` / `property` / `payment` 等 |
| `from_date` | date | — | 期間開始日 |
| `to_date` | date | — | 期間終了日 |
| `page` | integer | `1` | ページ番号（100 件/ページ） |

#### レスポンス `200 OK`

```json
{
  "logs": [
    {
      "id": 100,
      "timestamp": "2025-06-10T14:30:00",
      "action": "view",
      "resource": "tenant",
      "resource_id": 3,
      "description": "住人詳細を閲覧（山田 太郎）",
      "ip_address": "192.168.1.10"
    }
  ],
  "total": 1500,
  "page": 1,
  "per_page": 100
}
```

---

### `GET /health` — ヘルスチェック

**認証不要**

#### レスポンス `200 OK`

```json
{
  "status": "ok",
  "version": "2.0.0",
  "database": "connected"
}
```

---

## エラーレスポンス一覧

全エラーレスポンスは以下の形式で返されます。

```json
{
  "detail": "エラーメッセージ（日本語）"
}
```

### バリデーションエラー（400）

Pydantic によるバリデーション失敗時は詳細なフィールドエラーが返されます。

```json
{
  "detail": [
    {
      "loc": ["body", "monthly_rent"],
      "msg": "ensure this value is greater than 0",
      "type": "value_error.number.not_gt"
    }
  ]
}
```

### よくあるエラー

| ステータス | `detail` の例 | 原因 |
|---|---|---|
| `401` | `認証が必要です` | トークンなし・期限切れ |
| `401` | `ユーザー名またはパスワードが違います` | ログイン失敗 |
| `403` | `この操作は許可されていません` | 権限不足 |
| `404` | `物件が見つかりません` | 指定 ID の物件が存在しない |
| `409` | `この部屋は既に入居中です` | 空室でない部屋への入居登録 |
| `409` | `この月の請求は既に存在します` | 二重生成の防止 |
| `423` | `アカウントがロックされています。30分後にお試しください` | ログイン失敗 5 回 |

---

## Swagger UI の使い方

1. バックエンドを起動した状態で `http://localhost:8000/docs` を開く
2. 右上の「Authorize」ボタンをクリックする
3. まず `POST /api/v1/auth/token` を実行して `access_token` を取得する
4. 取得したトークンを「Authorize」ダイアログの `bearerAuth` 欄に貼り付ける
5. 各エンドポイントを展開して「Try it out」→「Execute」で API を試せる

OpenAPI スキーマ（JSON）は `http://localhost:8000/openapi.json` で取得できます。
