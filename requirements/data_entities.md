# 主要データエンティティ概要

**システム名**: シェアハウス管理基幹システム  
**作成日**: 2025年  
**バージョン**: 6.0（Next.js App Router + OpenAPI-first 完全準拠版）  
**対象DB**: SQLite 3.37+（WAL モード）  
**技術スタック**:
- バックエンド: Python 3.12 + FastAPI（JSON API Only、OpenAPI 3.1 自動生成）
- フロントエンド: Next.js 14+ App Router + TypeScript + Tailwind CSS
- ORM: SQLAlchemy 2.x + Alembic マイグレーション

---

## ER 図（テキスト表現）

```
[AdminUser] (単体: 単一管理人)

[Property] 1 ─── N [Room] 1 ─── N [Lease]
    │                │              │
    │                │ ※ドミトリー   N [Tenant]
    │                │   複数Lease許可
    N [Expense]      N [ConsumablePurchase]
    │
    N [DepreciationSchedule]

[Lease] 1 ─── N [RentBilling] 1 ─── N [RentPayment]

[ConsumableItem] (品目マスター)
    └─── N [ConsumablePurchase]
    └─── N [ConsumableAlert]

[Property] 1 ─── N [ConsumableAlert]

[SystemConfig] (Key-Value シングルトンテーブル)
[AuditLog]     (全エンティティへの変更ログ、追記専用)
```

---

## エンティティ詳細

---

### 1. AdminUser（管理人）

**概要**: システムを操作する唯一のユーザー。マルチテナント不要のため 1 レコード固定。

| カラム名 | 型 | 制約 | 説明 |
|----------|----|------|------|
| id | INTEGER | PK | 固定値 1（シングルトン）|
| username | VARCHAR(50) | NOT NULL, UNIQUE | ログイン名（デフォルト: admin）|
| password_hash | VARCHAR(255) | NOT NULL | bcrypt ハッシュ |
| failed_login_count | INTEGER | DEFAULT 0 | 連続ログイン失敗回数 |
| locked_until | DATETIME | NULL | アカウントロック解除日時 |
| last_login_at | DATETIME | NULL | 最終ログイン日時 |
| created_at | DATETIME | NOT NULL | 作成日時 |
| updated_at | DATETIME | NOT NULL | 更新日時 |

**ビジネスルール**:
- レコードは 1 件のみ存在する
- `failed_login_count` が 5 を超えると `locked_until` に現在時刻+30 分を設定
- ログイン成功時に `failed_login_count` をリセット
- パスワードハッシュは API レスポンスに絶対に含めない

**インデックス**: `username` (UNIQUE)

---

### 2. Property（物件）

**概要**: 管理する物件の基本情報。購入物件と賃貸物件（転貸）を区別して管理する。

| カラム名 | 型 | 制約 | 説明 |
|----------|----|------|------|
| id | INTEGER | PK, AUTO | 物件 ID |
| name | VARCHAR(100) | NOT NULL | 物件名（例: シェアハウス渋谷）|
| address | TEXT | NOT NULL | 住所（〒含む）|
| property_type | VARCHAR(20) | NOT NULL | `owned`（購入）/ `leased`（賃貸転貸）|
| structure | VARCHAR(20) | NULL | 建物構造（`wood` / `light_steel` / `light_steel_thick` / `steel` / `rc` / `src`）|
| built_year | INTEGER | NULL | 建築年（西暦）|
| total_floor_area | DECIMAL(8,2) | NULL | 延床面積（㎡）|
| purchase_price | DECIMAL(12,2) | NULL | 建物取得価格（購入物件のみ、土地除く）|
| land_price | DECIMAL(12,2) | NULL | 土地取得価格（建物と区分するため）|
| purchase_date | DATE | NULL | 取得日（購入物件のみ）|
| useful_life_years | INTEGER | NULL | 法定耐用年数（購入物件のみ）|
| fixed_asset_tax_annual | DECIMAL(10,2) | NULL | 固定資産税年額（購入物件のみ）|
| monthly_rent_cost | DECIMAL(10,2) | NULL | 支払家賃（賃貸転貸物件のみ）|
| lease_start_date | DATE | NULL | 賃借開始日（賃貸転貸物件のみ）|
| lease_end_date | DATE | NULL | 賃借終了日 |
| memo | TEXT | NULL | 備考 |
| is_active | BOOLEAN | DEFAULT TRUE | 運用中フラグ（売却・解約済みは FALSE）|
| created_at | DATETIME | NOT NULL | 作成日時 |
| updated_at | DATETIME | NOT NULL | 更新日時 |

**ビジネスルール**:
- `property_type = 'owned'` の場合: `purchase_price`, `purchase_date`, `useful_life_years` が必須
- `property_type = 'leased'` の場合: `monthly_rent_cost`, `lease_start_date` が必須
- `is_active = FALSE` の場合でも全データは論理的に保持される
- **土地は減価償却の対象外**。`purchase_price`（建物のみ）に対して償却計算を行う

**インデックス**: `is_active`, `property_type`

---

### 3. Room（部屋）

**概要**: 物件内の個々の部屋情報。家賃単価と現在の入居状況を管理する。**ドミトリー対応**で複数人入居も管理できる。

| カラム名 | 型 | 制約 | 説明 |
|----------|----|------|------|
| id | INTEGER | PK, AUTO | 部屋 ID |
| property_id | INTEGER | FK → Property.id | 所属物件 ID |
| room_number | VARCHAR(20) | NOT NULL | 部屋番号（例: 101, A-1）|
| room_name | VARCHAR(50) | NULL | 表示名（オプション）|
| room_type | VARCHAR(20) | NOT NULL DEFAULT 'private' | `private`（個室）/ `dormitory`（ドミトリー）※New |
| bed_count | INTEGER | NULL | ベッド数（ドミトリーのみ必須）※New |
| capacity | INTEGER | NULL | 定員人数（ドミトリーのみ、通常は bed_count と同値）※New |
| floor_area | DECIMAL(6,2) | NULL | 専有面積（㎡）|
| standard_rent | DECIMAL(10,2) | NOT NULL | 標準家賃単価（ドミトリーは 1 ベッドあたり参考額）|
| status | VARCHAR(20) | DEFAULT 'vacant' | `vacant`（空室）/ `partial`（一部空き、ドミトリー）/ `occupied`（満室）/ `maintenance`（清掃・修繕中）|
| key_number | VARCHAR(50) | NULL | 鍵番号（セキュリティ情報: 表示時マスキング対応）|
| memo | TEXT | NULL | 設備・注意事項メモ |
| is_active | BOOLEAN | DEFAULT TRUE | 有効フラグ |
| created_at | DATETIME | NOT NULL | 作成日時 |
| updated_at | DATETIME | NOT NULL | 更新日時 |

**ビジネスルール**:
- 同一物件内で `room_number` は重複不可（`is_active = TRUE` の場合）
- `room_type = 'private'` の場合: 同一部屋に `is_active = TRUE` な Lease は 1 件のみ（アプリ層で制御）
- `room_type = 'dormitory'` の場合: `is_active = TRUE` な Lease が `bed_count` 件まで許容
- `status` の計算ルール（ドミトリー）:
  - 全ベッド空き → `vacant`
  - 一部空き → `partial`
  - 全ベッド埋まり → `occupied`
- `key_number` は表示時にマスキング対応

**インデックス**: `property_id`, `(property_id, room_number) UNIQUE WHERE is_active = TRUE`

---

### 4. Tenant（住人）

**概要**: 住人の個人情報。個人情報保護法の観点から最重要エンティティ。退去後も論理削除のみ。

| カラム名 | 型 | 制約 | 説明 |
|----------|----|------|------|
| id | INTEGER | PK, AUTO | 住人 ID |
| full_name | VARCHAR(100) | NOT NULL | 氏名（漢字）【PII】|
| full_name_kana | VARCHAR(100) | NOT NULL | フリガナ（五十音検索用）【PII】|
| birth_date | DATE | NULL | 生年月日【PII】|
| gender | VARCHAR(10) | NULL | 性別【PII】|
| nationality | VARCHAR(50) | DEFAULT '日本' | 国籍【PII】|
| phone | VARCHAR(20) | NULL | 電話番号【PII】|
| email | VARCHAR(100) | NULL | メールアドレス【PII】|
| emergency_contact_name | VARCHAR(100) | NULL | 緊急連絡先氏名【PII】|
| emergency_contact_relation | VARCHAR(50) | NULL | 緊急連絡先続柄 |
| emergency_contact_phone | VARCHAR(20) | NULL | 緊急連絡先電話番号【PII】|
| status | VARCHAR(20) | DEFAULT 'active' | `active`（在籍）/ `moved_out`（退去済み）|
| memo | TEXT | NULL | 管理メモ |
| created_at | DATETIME | NOT NULL | 作成日時 |
| updated_at | DATETIME | NOT NULL | 更新日時 |

**ビジネスルール**:
- `status = 'moved_out'` でも物理削除はしない（借地借家法・民法の時効管理のため）
- 個人情報の全変更は `AuditLog` に記録
- 氏名・連絡先はセッション確認後のみ表示
- データ保持期間: 退去後 5 年以上（個人情報保護法 安全管理措置）

**インデックス**: `status`, `full_name_kana`

---

### 5. Lease（入居契約）

**概要**: 住人と部屋の紐付け。入居から退去までの 1 契約を 1 レコードとして管理する。**ドミトリー対応**で同一部屋の複数契約に対応。

| カラム名 | 型 | 制約 | 説明 |
|----------|----|------|------|
| id | INTEGER | PK, AUTO | 契約 ID |
| tenant_id | INTEGER | FK → Tenant.id | 住人 ID |
| room_id | INTEGER | FK → Room.id | 部屋 ID |
| move_in_date | DATE | NOT NULL | 入居日 |
| move_out_date | DATE | NULL | 退去日（NULL = 在籍中）|
| monthly_rent | DECIMAL(10,2) | NOT NULL | 契約時月額家賃（住人ごとに個別設定可）|
| deposit | DECIMAL(10,2) | DEFAULT 0 | 敷金 |
| key_money | DECIMAL(10,2) | DEFAULT 0 | 礼金 |
| deposit_returned | DECIMAL(10,2) | NULL | 敷金返還額（退去時）|
| deposit_deduction | DECIMAL(10,2) | NULL | 敷金差引額 |
| deposit_deduction_reason | TEXT | NULL | 差引理由 |
| bed_number | VARCHAR(20) | NULL | ベッド番号（ドミトリーの場合オプション）※New |
| is_active | BOOLEAN | DEFAULT TRUE | 在籍中フラグ |
| memo | TEXT | NULL | 契約メモ |
| created_at | DATETIME | NOT NULL | 作成日時 |
| updated_at | DATETIME | NOT NULL | 更新日時 |

**ビジネスルール**:
- 個室（`Room.room_type = 'private'`）の場合: 同一部屋の `is_active = TRUE` なレコードは 1 件のみ
- ドミトリー（`Room.room_type = 'dormitory'`）の場合: `is_active = TRUE` なレコードが `bed_count` 件まで許容
- 退去処理: `move_out_date` を設定 → `is_active = FALSE` → `Room.status` を更新
- 入居履歴として過去のレコードを保持（物理削除不可）
- ドミトリーでは `monthly_rent` を住人ごとに個別設定する

**インデックス**: `tenant_id`, `room_id`, `is_active`, `move_out_date`
- 個室の場合: `(room_id) UNIQUE WHERE is_active = 1 AND room.room_type = 'private'`（アプリ層で制御）

---

### 6. RentBilling（家賃請求）

**概要**: 月次で生成される住人ごとの家賃請求レコード。請求の根拠となる。

| カラム名 | 型 | 制約 | 説明 |
|----------|----|------|------|
| id | INTEGER | PK, AUTO | 請求 ID |
| lease_id | INTEGER | FK → Lease.id | 入居契約 ID |
| billing_year | INTEGER | NOT NULL | 請求年 |
| billing_month | INTEGER | NOT NULL | 請求月（1〜12）|
| billing_amount | DECIMAL(10,2) | NOT NULL | 請求金額（日割り後）|
| is_prorated | BOOLEAN | DEFAULT FALSE | 日割り計算フラグ |
| prorate_days | INTEGER | NULL | 日割り対象日数 |
| due_date | DATE | NOT NULL | 支払期日 |
| status | VARCHAR(20) | DEFAULT 'unpaid' | `unpaid` / `partial` / `paid` |
| paid_amount | DECIMAL(10,2) | DEFAULT 0 | 入金済み合計額 |
| created_at | DATETIME | NOT NULL | 作成日時 |
| updated_at | DATETIME | NOT NULL | 更新日時 |

**ビジネスルール**:
- 同一 `(lease_id, billing_year, billing_month)` は UNIQUE
- `paid_amount >= billing_amount` になると `status = 'paid'` に自動更新
- `0 < paid_amount < billing_amount` → `status = 'partial'`
- 日割り計算: `billing_amount = monthly_rent ÷ 月の日数 × prorate_days`

**インデックス**: `(billing_year, billing_month)`, `(lease_id, billing_year, billing_month) UNIQUE`, `status`

---

### 7. RentPayment（入金記録）

**概要**: 家賃の実際の入金トランザクション。1 請求に対して複数回の入金が可能。

| カラム名 | 型 | 制約 | 説明 |
|----------|----|------|------|
| id | INTEGER | PK, AUTO | 入金 ID |
| billing_id | INTEGER | FK → RentBilling.id | 請求 ID |
| payment_date | DATE | NOT NULL | 入金日 |
| amount | DECIMAL(10,2) | NOT NULL | 入金額 |
| payment_method | VARCHAR(20) | NOT NULL | `transfer`（銀行振込）/ `cash`（現金）/ `other` |
| transfer_name | VARCHAR(100) | NULL | 振込名義（振込の場合）|
| memo | TEXT | NULL | 備考 |
| is_cancelled | BOOLEAN | DEFAULT FALSE | 取消フラグ |
| created_at | DATETIME | NOT NULL | 記録日時 |

**ビジネスルール**:
- 入金後に `RentBilling.paid_amount` を更新し `status` を再計算する
- 誤入力の修正は削除+再登録（修正ログを `AuditLog` に記録）
- データ保持期間: 7 年以上（所得税法（帳簿書類の保存義務））

**インデックス**: `billing_id`, `payment_date`

---

### 8. Expense（経費）

**概要**: 物件運営にかかる全経費の記録。確定申告の必要経費算出に使用する。

| カラム名 | 型 | 制約 | 説明 |
|----------|----|------|------|
| id | INTEGER | PK, AUTO | 経費 ID |
| property_id | INTEGER | FK → Property.id, NULL | 物件 ID（物件共通経費は NULL）|
| expense_date | DATE | NOT NULL | 費用発生日 |
| category | VARCHAR(50) | NOT NULL | 費目（下記参照）|
| utility_type | VARCHAR(30) | NULL | 光熱費サブタイプ（`electricity` / `gas` / `water` / `other`）※New |
| amount | DECIMAL(12,2) | NOT NULL | 金額 |
| description | TEXT | NULL | 摘要 |
| receipt_path | VARCHAR(255) | NULL | 領収書画像パス（Phase 3）|
| is_depreciation | BOOLEAN | DEFAULT FALSE | 減価償却費フラグ（自動計上分）|
| fiscal_year | INTEGER | NOT NULL | 計上年（確定申告区分用）|
| is_active | BOOLEAN | DEFAULT TRUE | 有効フラグ（7 年保持義務）|
| created_at | DATETIME | NOT NULL | 作成日時 |
| updated_at | DATETIME | NOT NULL | 更新日時 |

**費目（category）の値一覧**:
| 値 | 表示名 | 確定申告科目 |
|----|--------|-------------|
| `depreciation` | 減価償却費 | 減価償却費 |
| `repair` | 修繕費 | 修繕費 |
| `management_fee` | 管理費 | 管理費 |
| `insurance` | 損害保険料 | 損害保険料 |
| `property_tax` | 租税公課（固定資産税）| 租税公課 |
| `utilities` | 水道光熱費 | 水道光熱費 |
| `advertising` | 広告宣伝費 | 広告宣伝費 |
| `loan_interest` | 借入金利子 | 借入金利子 |
| `lease_cost` | 地代家賃（支払家賃）| 地代家賃 |
| `consumables` | 消耗品費 ※New | 消耗品費 |
| `misc` | 雑費 | 雑費 |

**`utility_type` フィールド補足（消耗品・電気代分析との連携）**:
- `category = 'utilities'` の場合に `utility_type` を設定する
- `utility_type = 'electricity'` → 電気代分析（US-CONS-04）の対象データとして使用
- `utility_type = 'gas'` / `'water'` / `'other'` も個別追跡可能

**インデックス**: `property_id`, `fiscal_year`, `category`, `expense_date`

---

### 9. DepreciationSchedule（減価償却スケジュール）

**概要**: 購入物件の減価償却計算結果。毎年の償却額と未償却残高を記録する。

| カラム名 | 型 | 制約 | 説明 |
|----------|----|------|------|
| id | INTEGER | PK, AUTO | スケジュール ID |
| property_id | INTEGER | FK → Property.id | 物件 ID |
| fiscal_year | INTEGER | NOT NULL | 会計年度 |
| depreciation_amount | DECIMAL(12,2) | NOT NULL | 年間償却費（定額法）|
| book_value_start | DECIMAL(12,2) | NOT NULL | 期首帳簿価額 |
| book_value_end | DECIMAL(12,2) | NOT NULL | 期末帳簿価額（最終年は 1 円）|
| is_final_year | BOOLEAN | DEFAULT FALSE | 最終償却年フラグ（残存 1 円）|
| created_at | DATETIME | NOT NULL | 追記専用（削除不可）|

**計算ロジック（定額法）**:
```
償却率 = 1 ÷ useful_life_years（小数点以下 3 位まで）
年間償却費 = purchase_price（建物のみ）× 償却率
取得初年度: 年間償却費 × (取得月から 12 月までの月数) ÷ 12
最終年度: 帳簿価額が 1 円になるよう調整
土地（land_price）は計算に含めない
```

**インデックス**: `(property_id, fiscal_year) UNIQUE`

---

### 10. ConsumableItem（消耗品品目マスター）※New

**概要**: よく使う消耗品の品目マスター。物件を跨いで共通で使用する。

| カラム名 | 型 | 制約 | 説明 |
|----------|----|------|------|
| id | INTEGER | PK, AUTO | 品目 ID |
| name | VARCHAR(100) | NOT NULL, UNIQUE | 品目名（例: トイレットペーパー）|
| category | VARCHAR(30) | NOT NULL | カテゴリ（`hygiene` / `cleaning` / `kitchen` / `other`）|
| unit | VARCHAR(20) | NULL | 単位（例: ロール、個、袋）|
| standard_price | DECIMAL(10,2) | NULL | 標準単価（参考値）|
| memo | TEXT | NULL | 備考 |
| is_active | BOOLEAN | DEFAULT TRUE | 有効フラグ |
| created_at | DATETIME | NOT NULL | 作成日時 |
| updated_at | DATETIME | NOT NULL | 更新日時 |

**カテゴリ（category）の値**:
| 値 | 表示名 |
|----|--------|
| `hygiene` | 衛生用品（トイレットペーパー・ティッシュ等）|
| `cleaning` | 清掃用品（洗剤・スポンジ等）|
| `kitchen` | キッチン用品（ゴミ袋・ラップ等）|
| `other` | その他 |

**インデックス**: `name` (UNIQUE), `category`

---

### 11. ConsumablePurchase（消耗品購入報告）※New

**概要**: 住人が消耗品を購入した際の報告記録。費用精算・消費ペース分析の基礎データ。

| カラム名 | 型 | 制約 | 説明 |
|----------|----|------|------|
| id | INTEGER | PK, AUTO | 購入報告 ID |
| property_id | INTEGER | FK → Property.id | 対象物件 ID |
| item_id | INTEGER | FK → ConsumableItem.id, NULL | 品目 ID（マスターにない場合は NULL + `item_name` 使用）|
| item_name | VARCHAR(100) | NOT NULL | 品目名（マスター品目名またはフリー入力）|
| tenant_id | INTEGER | FK → Tenant.id, NULL | 購入した住人 ID（NULL = 管理者購入）|
| purchase_date | DATE | NOT NULL | 購入日 |
| amount | DECIMAL(10,2) | NOT NULL | 購入金額 |
| quantity | DECIMAL(8,2) | NOT NULL DEFAULT 1 | 数量 |
| unit | VARCHAR(20) | NULL | 単位 |
| receipt_path | VARCHAR(255) | NULL | レシート画像パス（Phase 3）|
| memo | TEXT | NULL | 備考 |
| reimbursed | BOOLEAN | DEFAULT FALSE | 精算済みフラグ |
| created_at | DATETIME | NOT NULL | 作成日時 |
| updated_at | DATETIME | NOT NULL | 更新日時 |

**ビジネスルール**:
- `item_id` が NULL の場合は `item_name` にフリーテキストを使用する
- `item_id` が設定されている場合は `ConsumableItem.name` から `item_name` を自動設定する
- 消費ペース分析は `property_id` + `item_id`（または `item_name`）ごとに集計する

**インデックス**: `property_id`, `item_id`, `purchase_date`, `tenant_id`

---

### 12. ConsumableAlert（消耗品在庫切れアラート）※New

**概要**: 住人からの在庫切れ通知。管理人が迅速に対応できるよう記録する。

| カラム名 | 型 | 制約 | 説明 |
|----------|----|------|------|
| id | INTEGER | PK, AUTO | アラート ID |
| property_id | INTEGER | FK → Property.id | 対象物件 ID |
| item_id | INTEGER | FK → ConsumableItem.id, NULL | 品目 ID（NULL = フリー入力）|
| item_name | VARCHAR(100) | NOT NULL | 品目名 |
| reported_by_tenant_id | INTEGER | FK → Tenant.id, NULL | 通知した住人 ID |
| urgency | VARCHAR(20) | NOT NULL DEFAULT 'normal' | `normal`（通常）/ `urgent`（緊急）|
| status | VARCHAR(20) | NOT NULL DEFAULT 'open' | `open`（未対応）/ `resolved`（対応済み）|
| resolved_at | DATETIME | NULL | 対応済みマーク日時 |
| memo | TEXT | NULL | 備考 |
| created_at | DATETIME | NOT NULL | 作成日時 |
| updated_at | DATETIME | NOT NULL | 更新日時 |

**ビジネスルール**:
- `status = 'open'` のアラートはダッシュボードに件数バッジとして表示する
- `urgency = 'urgent'` は特別な強調表示で管理者に通知する
- `PATCH /api/v1/consumables/alerts/{id}/resolve` で対応済みにする

**インデックス**: `property_id`, `status`, `urgency`

---

### 13. SystemConfig（システム設定）

**概要**: システム全体の設定値を Key-Value 形式で保持するシングルトンテーブル。

| カラム名 | 型 | 制約 | 説明 |
|----------|----|------|------|
| id | INTEGER | PK, AUTO | 設定 ID |
| config_key | VARCHAR(100) | NOT NULL, UNIQUE | 設定キー |
| config_value | TEXT | NOT NULL | 設定値（文字列）|
| description | TEXT | NULL | 説明 |
| updated_at | DATETIME | NOT NULL | 更新日時 |

**初期設定値**:
| config_key | デフォルト値 | 説明 |
|------------|------------|------|
| `rent_due_day` | `27` | 家賃支払期限日（毎月何日）|
| `alert_overdue_days` | `3` | 期限超過何日後にアラート表示 |
| `session_timeout_minutes` | `30` | セッションタイムアウト（分）|
| `backup_reminder_days` | `30` | バックアップ促進通知間隔（日）|
| `fiscal_year_start_month` | `1` | 会計年度開始月（1=1月）|

---

### 14. AuditLog（監査ログ）

**概要**: 個人情報・金融データへのアクセスと変更を記録するセキュリティログ。追記専用。

| カラム名 | 型 | 制約 | 説明 |
|----------|----|------|------|
| id | INTEGER | PK, AUTO | ログ ID |
| action_type | VARCHAR(20) | NOT NULL | `view` / `create` / `update` / `delete` / `export` / `login` / `logout` |
| entity_type | VARCHAR(50) | NOT NULL | 対象エンティティ名（例: Tenant）|
| entity_id | INTEGER | NULL | 対象レコード ID |
| changed_fields | TEXT | NULL | 変更フィールド名（JSON 配列）|
| old_values | TEXT | NULL | 変更前の値（JSON 形式、パスワード等は除外）|
| new_values | TEXT | NULL | 変更後の値（JSON 形式）|
| ip_address | VARCHAR(45) | NULL | 操作者の IP アドレス |
| created_at | DATETIME | NOT NULL | 操作日時（追記専用）|

**ビジネスルール**:
- `AuditLog` 自体は変更・削除不可（追記専用）
- 個人情報（電話・メール等）の変更は必ずログに記録
- ログは最低 5 年間保持（個人情報保護法の安全管理措置）
- パスワードハッシュ等の機密情報はログに記録しない

**インデックス**: `entity_type`, `entity_id`, `created_at`

---

## エンティティ間リレーション一覧

| 親エンティティ | 子エンティティ | カーディナリティ | 説明 |
|---------------|---------------|-----------------|------|
| Property | Room | 1 : N | 1 物件に複数部屋 |
| Property | Expense | 1 : N | 1 物件に複数経費（property_id NULLable）|
| Property | DepreciationSchedule | 1 : N | 1 物件(owned) に年次スケジュール |
| Property | ConsumablePurchase | 1 : N | 1 物件に消耗品購入履歴 ※New |
| Property | ConsumableAlert | 1 : N | 1 物件に在庫切れアラート ※New |
| Room | Lease | 1 : N | 1 部屋に過去含む複数契約（ドミトリーは同時複数）|
| ConsumableItem | ConsumablePurchase | 1 : N | 1 品目に複数購入報告 ※New |
| ConsumableItem | ConsumableAlert | 1 : N | 1 品目に複数アラート ※New |
| Tenant | Lease | 1 : N | 1 住人に過去含む複数契約（再入居・複数物件移動対応）|
| Tenant | ConsumablePurchase | 1 : N | 1 住人に複数購入報告 ※New |
| Tenant | ConsumableAlert | 1 : N | 1 住人に複数アラート通知 ※New |
| Lease | RentBilling | 1 : N | 1 契約に月次請求レコード |
| RentBilling | RentPayment | 1 : N | 1 請求に複数入金（分割払い対応）|

---

## ドミトリー対応の設計変更まとめ ※New

### Room テーブルへの追加フィールド
```
room_type  VARCHAR(20) NOT NULL DEFAULT 'private'  -- 'private' / 'dormitory'
bed_count  INTEGER     NULL                         -- ドミトリーのみ必須
capacity   INTEGER     NULL                         -- 定員人数
```

### Room.status の拡張
```
従来: vacant / occupied / maintenance
追加: partial  -- ドミトリーの一部空き状態 ※New
```

### Lease テーブルへの追加フィールド
```
bed_number  VARCHAR(20) NULL  -- ドミトリーのベッド番号（オプション）※New
```

### 個室 vs ドミトリーの制約切り替え
```
個室 (private):   同一 room_id で is_active=TRUE な Lease は 1 件のみ（アプリ層で制御）
ドミトリー (dormitory): 同一 room_id で is_active=TRUE な Lease が bed_count 件まで許容
```

### 稼働率計算の変更
```
従来: 入居部屋数 / 全部屋数
新規: (個室の入居数 + ドミトリーの occupied_beds 合計) / (個室の全室数 + ドミトリーの全 bed_count 合計)
```

---

## データ保持ポリシー

| エンティティ | 保持期間 | 削除方式 | 根拠 |
|-------------|----------|----------|------|
| Tenant | 退去後 5 年以上 | 論理削除のみ | 民法 消滅時効・個人情報保護法 |
| Lease | 永続保持 | 論理削除のみ | 借地借家法・確定申告 |
| RentPayment | 7 年以上 | 削除不可 | 所得税法（帳簿書類の保存義務）|
| Expense | 7 年以上 | 削除不可 | 所得税法（帳簿書類の保存義務）|
| AuditLog | 5 年以上 | 削除不可 | 個人情報保護法（安全管理措置）|
| Property | 売却後も保持 | 論理削除のみ | 確定申告・減価償却の連続性 |
| DepreciationSchedule | 永続保持 | 削除不可 | 所得税法 |
| ConsumablePurchase | 任意 | 削除可 | 業務上の任意データ |
| ConsumableAlert | 任意 | 削除可 | 業務上の任意データ |

---

## OpenAPI スキーマとの対応

各エンティティは FastAPI + Pydantic を使用して以下のスキーマセットを定義する:

| スキーマ種別 | 用途 | 例 |
|-------------|------|-----|
| `{Entity}Create` | POST リクエストボディ | `PropertyCreate` |
| `{Entity}Update` | PUT リクエストボディ（部分更新）| `PropertyUpdate` |
| `{Entity}Response` | GET レスポンス（センシティブ情報除外）| `PropertyResponse` |
| `{Entity}ListResponse` | 一覧 GET レスポンス（ページネーション対応）| `PropertyListResponse` |

### 新規追加スキーマ（v6.0）

```python
# ドミトリー対応
class RoomCreate(BaseModel):
    room_type: Literal["private", "dormitory"] = "private"  # New
    bed_count: Optional[int] = None   # ドミトリーのみ必須 New
    capacity: Optional[int] = None    # New

class LeaseCreate(BaseModel):
    bed_number: Optional[str] = None  # ドミトリーのみ New

class RoomResponse(ORMBase):
    room_type: str
    bed_count: Optional[int] = None
    capacity: Optional[int] = None
    occupied_beds: Optional[int] = None   # computed New
    vacant_beds: Optional[int] = None     # computed New

# 消耗品管理
class ConsumableItemCreate(BaseModel): ...
class ConsumableItemResponse(ORMBase): ...
class ConsumablePurchaseCreate(BaseModel): ...
class ConsumablePurchaseResponse(ORMBase): ...
class ConsumableAlertCreate(BaseModel): ...
class ConsumableAlertResponse(ORMBase): ...
class ConsumableAnalyticsResponse(BaseModel): ...
class ElectricityAnalyticsResponse(BaseModel): ...

# 経費（消耗品費カテゴリ・電気代サブタイプ追加）
class ExpenseCreate(BaseModel):
    category: Literal[
        "depreciation", "repair", "management_fee", "insurance",
        "property_tax", "utilities", "advertising", "loan_interest",
        "lease_cost", "consumables", "misc"  # consumables 追加 New
    ]
    utility_type: Optional[Literal["electricity", "gas", "water", "other"]] = None  # New
```

`/openapi.json` エンドポイントから全スキーマを取得し、Next.js 側で `openapi-typescript` 等のツールを使用して型定義を自動生成する:

```bash
# フロントエンド型生成コマンド例
npx openapi-typescript http://localhost:8000/openapi.json -o src/types/api.d.ts
```

---

## セキュリティ考慮事項

| エンティティ | センシティブ度 | 対策 |
|-------------|--------------|------|
| AdminUser | 最高 | パスワードハッシュは API レスポンス除外、bcrypt 使用 |
| Tenant | 高 | 個人情報保護法対応、AuditLog 記録、マスキング表示 |
| RentPayment | 高 | 帳簿データのため削除不可、変更ログ記録 |
| Expense | 中 | 税務データのため変更履歴保持 |
| Room | 低 | 鍵番号はマスキング対応 |
| AuditLog | 最高 | 追記専用、削除・変更不可 |
| ConsumablePurchase | 低 | 住人 ID が含まれる点に注意 |
| ConsumableAlert | 低 | 住人 ID が含まれる点に注意 |
