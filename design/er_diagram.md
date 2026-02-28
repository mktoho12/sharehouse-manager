# ER 図 — シェアハウス管理基幹システム

**バージョン**: 5.1（requirements/data_entities.md v5.0 完全準拠・最終確定版）
**作成日**: 2025年
**対象DB**: SQLite 3.37+（WAL モード）
**技術スタック**:
- バックエンド: Python 3.12 + FastAPI（JSON API Only、OpenAPI 3.1 自動生成）
- フロントエンド: Next.js 14+ App Router + TypeScript + Tailwind CSS
- ORM: SQLAlchemy 2.x + Alembic マイグレーション

**v5.1 確定内容**:
- `rooms` テーブル: `room_type`（private/dormitory）、`bed_count`、`capacity` 追加
- `rooms.status`: `partial`（一部空き）ステータス追加
- `leases` テーブル: `bed_number` 追加（ドミトリーのベッド番号）
- `expenses` テーブル: `utility_type`、`consumables` カテゴリ、`is_active` 追加
- `rent_payments` テーブル: `is_cancelled` 追加（取消フラグ）
- 新規テーブル: `consumable_items`、`consumable_purchases`、`consumable_alerts`

---

## 1. Mermaid ER 図

```mermaid
erDiagram
    %% ================================================================
    %%  シェアハウス管理基幹システム — ER 図 v5.1
    %%  (Mermaid erDiagram 記法)
    %% ================================================================

    %% ────────────────────────────────────────────────────────────────
    %%  管理・設定系テーブル（独立）
    %% ────────────────────────────────────────────────────────────────

    admin_users {
        INTEGER  id                  PK  "固定値 1（シングルトン）"
        VARCHAR  username            UK  "ログイン名（デフォルト: admin）"
        VARCHAR  password_hash           "bcrypt ハッシュ（API レスポンス除外）"
        INTEGER  failed_login_count      "連続ログイン失敗回数（5回でロック）"
        DATETIME locked_until            "ロック解除日時（NULL=ロックなし）"
        DATETIME last_login_at           "最終ログイン日時"
        DATETIME created_at
        DATETIME updated_at
    }

    system_configs {
        INTEGER  id           PK
        VARCHAR  config_key   UK  "設定キー（例: rent_due_day）"
        TEXT     config_value     "設定値（文字列）"
        TEXT     description      "説明"
        DATETIME updated_at
    }

    audit_logs {
        INTEGER  id             PK
        VARCHAR  action_type        "view|create|update|delete|export|login|logout"
        VARCHAR  entity_type        "対象エンティティ名（例: Tenant）"
        INTEGER  entity_id          "対象レコード ID（NULL 可）"
        TEXT     changed_fields     "変更フィールド名（JSON 配列）"
        TEXT     old_values         "変更前値（JSON、パスワード除外）"
        TEXT     new_values         "変更後値（JSON）"
        VARCHAR  ip_address         "操作元 IP アドレス（IPv4/v6）"
        DATETIME created_at         "追記専用（UPDATE/DELETE 禁止）"
    }

    %% ────────────────────────────────────────────────────────────────
    %%  物件・部屋系テーブル
    %% ────────────────────────────────────────────────────────────────

    properties {
        INTEGER  id                     PK
        VARCHAR  name                       "物件名（例: シェアハウス渋谷）"
        TEXT     address                    "住所（〒含む）"
        VARCHAR  property_type              "owned（購入）| leased（賃貸転貸）"
        VARCHAR  structure                  "wood|light_steel|light_steel_thick|steel|rc|src"
        INTEGER  built_year                 "建築年（西暦）"
        NUMERIC  total_floor_area           "延床面積（㎡）"
        NUMERIC  purchase_price             "建物取得価格（購入物件のみ、土地除く）"
        NUMERIC  land_price                 "土地取得価格（減価償却計算除外）"
        DATE     purchase_date              "取得日（購入物件のみ）"
        INTEGER  useful_life_years          "法定耐用年数（購入物件のみ）"
        NUMERIC  fixed_asset_tax_annual     "固定資産税年額（購入物件のみ）"
        NUMERIC  monthly_rent_cost          "支払家賃月額（賃貸転貸のみ）"
        DATE     lease_start_date           "賃借開始日（賃貸転貸のみ）"
        DATE     lease_end_date             "賃借終了日"
        TEXT     memo
        INTEGER  is_active                  "1=運用中, 0=売却・解約済み（論理削除）"
        DATETIME created_at
        DATETIME updated_at
    }

    rooms {
        INTEGER  id             PK
        INTEGER  property_id    FK  "→ properties.id"
        VARCHAR  room_number        "部屋番号（例: 101, A-1）"
        VARCHAR  room_name          "表示名（オプション）"
        VARCHAR  room_type          "private（個室）| dormitory（ドミトリー）"
        INTEGER  bed_count          "ベッド数（ドミトリーのみ必須）"
        INTEGER  capacity           "定員人数（ドミトリーのみ）"
        NUMERIC  floor_area         "専有面積（㎡）"
        NUMERIC  standard_rent      "標準家賃単価（ドミトリーは1ベッドあたり参考額）"
        VARCHAR  status             "vacant|partial（一部空き）|occupied|maintenance"
        VARCHAR  key_number         "鍵番号（表示時マスキング対応）"
        TEXT     memo               "設備・注意事項メモ"
        INTEGER  is_active          "1=有効, 0=廃止（論理削除）"
        DATETIME created_at
        DATETIME updated_at
    }

    %% ────────────────────────────────────────────────────────────────
    %%  住人・契約系テーブル
    %% ────────────────────────────────────────────────────────────────

    tenants {
        INTEGER  id                          PK
        VARCHAR  full_name                       "氏名（漢字）【PII】"
        VARCHAR  full_name_kana                  "フリガナ（五十音検索用）【PII】"
        DATE     birth_date                      "生年月日【PII】"
        VARCHAR  gender                          "性別【PII】"
        VARCHAR  nationality                     "国籍（デフォルト: 日本）【PII】"
        VARCHAR  phone                           "電話番号【PII】"
        VARCHAR  email                           "メールアドレス【PII】"
        VARCHAR  emergency_contact_name          "緊急連絡先氏名【PII】"
        VARCHAR  emergency_contact_relation      "緊急連絡先続柄"
        VARCHAR  emergency_contact_phone         "緊急連絡先電話番号【PII】"
        VARCHAR  status                          "active（在籍）| moved_out（退去済み）"
        TEXT     memo                            "管理メモ"
        DATETIME created_at
        DATETIME updated_at
    }

    leases {
        INTEGER  id                      PK
        INTEGER  tenant_id               FK  "→ tenants.id"
        INTEGER  room_id                 FK  "→ rooms.id"
        DATE     move_in_date                "入居日"
        DATE     move_out_date               "退去日（NULL=在籍中）"
        NUMERIC  monthly_rent                "契約時月額家賃（住人ごとに個別設定可）"
        NUMERIC  deposit                     "敷金"
        NUMERIC  key_money                   "礼金"
        NUMERIC  deposit_returned            "敷金返還額（退去時）"
        NUMERIC  deposit_deduction           "敷金差引額"
        TEXT     deposit_deduction_reason    "差引理由"
        VARCHAR  bed_number                  "ベッド番号（ドミトリーの場合オプション）"
        INTEGER  is_active                   "1=在籍中, 0=退去済み（論理削除）"
        TEXT     memo
        DATETIME created_at
        DATETIME updated_at
    }

    %% ────────────────────────────────────────────────────────────────
    %%  家賃管理系テーブル
    %% ────────────────────────────────────────────────────────────────

    rent_billings {
        INTEGER  id              PK
        INTEGER  lease_id        FK  "→ leases.id"
        INTEGER  billing_year        "請求年"
        INTEGER  billing_month       "請求月（1〜12）"
        NUMERIC  billing_amount      "請求金額（日割り後）"
        INTEGER  is_prorated         "1=日割り計算済み"
        INTEGER  prorate_days        "日割り対象日数"
        DATE     due_date            "支払期日（system_configs.rent_due_day から計算）"
        VARCHAR  status              "unpaid | partial | paid"
        NUMERIC  paid_amount         "入金済み合計額（rent_payments 集計）"
        DATETIME created_at
        DATETIME updated_at
    }

    rent_payments {
        INTEGER  id              PK
        INTEGER  billing_id      FK  "→ rent_billings.id"
        DATE     payment_date        "入金日"
        NUMERIC  amount              "入金額"
        VARCHAR  payment_method      "transfer（銀行振込）| cash（現金）| other"
        VARCHAR  transfer_name       "振込名義（振込の場合）"
        TEXT     memo
        INTEGER  is_cancelled        "1=取消済み（修正は削除+再登録）"
        DATETIME created_at         "追記専用（修正は削除+再登録）"
    }

    %% ────────────────────────────────────────────────────────────────
    %%  財務・減価償却系テーブル
    %% ────────────────────────────────────────────────────────────────

    expenses {
        INTEGER  id               PK
        INTEGER  property_id      FK  "→ properties.id（NULL=全物件共通）"
        DATE     expense_date         "費用発生日"
        VARCHAR  category             "depreciation|repair|management_fee|insurance|property_tax|utilities|advertising|loan_interest|lease_cost|consumables|misc"
        VARCHAR  utility_type         "electricity|gas|water|other（category=utilities のみ）"
        NUMERIC  amount               "金額"
        TEXT     description          "摘要"
        VARCHAR  receipt_path         "領収書画像パス（Phase 3）"
        INTEGER  is_depreciation      "1=減価償却費（自動計上）"
        INTEGER  fiscal_year          "計上年（確定申告区分）"
        INTEGER  is_active            "1=有効, 0=無効（7年保持義務）"
        DATETIME created_at
        DATETIME updated_at
    }

    depreciation_schedules {
        INTEGER  id                   PK
        INTEGER  property_id          FK  "→ properties.id（owned のみ）"
        INTEGER  fiscal_year              "会計年度"
        NUMERIC  depreciation_amount      "年間償却費（定額法）"
        NUMERIC  book_value_start         "期首帳簿価額"
        NUMERIC  book_value_end           "期末帳簿価額（最終年は1円）"
        INTEGER  is_final_year            "1=最終償却年（残存1円）"
        DATETIME created_at               "追記専用（削除不可）"
    }

    %% ────────────────────────────────────────────────────────────────
    %%  消耗品管理系テーブル（New v5.0）
    %% ────────────────────────────────────────────────────────────────

    consumable_items {
        INTEGER  id             PK
        VARCHAR  name           UK  "品目名（例: トイレットペーパー）"
        VARCHAR  category           "hygiene|cleaning|kitchen|other"
        VARCHAR  unit               "単位（例: ロール、個、袋）"
        NUMERIC  standard_price     "標準単価（参考値）"
        TEXT     memo               "備考"
        INTEGER  is_active          "1=有効"
        DATETIME created_at
        DATETIME updated_at
    }

    consumable_purchases {
        INTEGER  id             PK
        INTEGER  property_id    FK  "→ properties.id"
        INTEGER  item_id        FK  "→ consumable_items.id（NULL=フリー入力）"
        VARCHAR  item_name          "品目名（マスターまたはフリー入力）"
        INTEGER  tenant_id      FK  "→ tenants.id（NULL=管理者購入）"
        DATE     purchase_date      "購入日"
        NUMERIC  amount             "購入金額"
        NUMERIC  quantity           "数量"
        VARCHAR  unit               "単位"
        VARCHAR  receipt_path       "レシート画像パス（Phase 3）"
        TEXT     memo               "備考"
        INTEGER  reimbursed         "1=精算済み"
        DATETIME created_at
        DATETIME updated_at
    }

    consumable_alerts {
        INTEGER  id                      PK
        INTEGER  property_id             FK  "→ properties.id"
        INTEGER  item_id                 FK  "→ consumable_items.id（NULL=フリー入力）"
        VARCHAR  item_name                   "品目名"
        INTEGER  reported_by_tenant_id   FK  "→ tenants.id（NULL=管理者）"
        VARCHAR  urgency                     "normal | urgent"
        VARCHAR  status                      "open（未対応）| resolved（対応済み）"
        DATETIME resolved_at                 "対応済みマーク日時"
        TEXT     memo                        "備考"
        DATETIME created_at
        DATETIME updated_at
    }

    %% ================================================================
    %%  リレーション定義
    %% ================================================================

    %% 物件系
    properties      ||--o{  rooms                   : "1物件 → N部屋"
    properties      ||--o{  expenses                : "1物件 → N経費（property_id NULLable）"
    properties      ||--o{  depreciation_schedules  : "1物件(owned) → N年次償却"
    properties      ||--o{  consumable_purchases    : "1物件 → N消耗品購入履歴"
    properties      ||--o{  consumable_alerts       : "1物件 → N在庫切れアラート"

    %% 部屋・住人・契約
    rooms           ||--o{  leases                  : "1部屋 → N契約（入退去履歴、ドミトリーは複数同時）"
    tenants         ||--o{  leases                  : "1住人 → N契約（再入居・複数物件移動対応）"
    tenants         ||--o{  consumable_purchases    : "1住人 → N購入報告"
    tenants         ||--o{  consumable_alerts       : "1住人 → N在庫切れ通知"

    %% 家賃
    leases          ||--o{  rent_billings            : "1契約 → N月次請求"
    rent_billings   ||--o{  rent_payments            : "1請求 → N入金（分割払い対応）"

    %% 消耗品マスター
    consumable_items ||--o{ consumable_purchases    : "1品目 → N購入報告"
    consumable_items ||--o{ consumable_alerts       : "1品目 → Nアラート"
```

---

## 2. テキスト形式 ER 図（ASCII）

```
┌──────────────────────────────────────────────────────────────────────────────┐
│          シェアハウス管理基幹システム — エンティティ関係図 v5.1              │
└──────────────────────────────────────────────────────────────────────────────┘

  ┌─────────────────┐         ┌──────────────────────────────────────────────────────┐
  │   admin_users   │         │                    properties                        │
  │ (singleton)     │         │  id / name / address / property_type                 │
  │─────────────────│         │  [owned]  purchase_price, purchase_date,             │
  │ id=1 固定       │         │           useful_life_years, fixed_asset_tax          │
  │ username        │         │  [leased] monthly_rent_cost, lease_start_date        │
  │ password_hash   │         │  structure / built_year / total_floor_area           │
  │ failed_login_   │         │  land_price（土地: 減価償却対象外）                  │
  │   count         │         │  is_active（論理削除）                               │
  │ locked_until    │         └──┬─────────────────┬────────────────┬───────────────┘
  └─────────────────┘            │ 1               │ 1              │ 1
                                 │ N               │ N              │ N
  ┌─────────────────┐    ┌───────▼──────┐  ┌──────▼──────┐  ┌─────▼────────────────┐
  │  system_configs │    │    rooms     │  │  expenses   │  │ depreciation_schedules│
  │ (Key-Value)     │    │──────────────│  │─────────────│  │──────────────────────│
  │─────────────────│    │ property_id  │  │ property_id │  │ property_id          │
  │ rent_due_day    │    │ room_number  │  │ expense_    │  │ fiscal_year          │
  │ alert_overdue_  │    │ room_type ★  │  │   date      │  │ depreciation_amount  │
  │   days          │    │  private /   │  │ category    │  │ book_value_start     │
  │ session_timeout │    │  dormitory   │  │  + NEW:     │  │ book_value_end       │
  │ backup_reminder │    │ bed_count ★  │  │  consumables│  │ is_final_year        │
  │ fiscal_year_    │    │ capacity ★   │  │  utility_   │  │ [削除不可]           │
  │   start_month   │    │ standard_    │  │  type ★     │  └──────────────────────┘
  └─────────────────┘    │   rent       │  │ is_active ★ │
                         │ status       │  │ amount      │
  ┌─────────────────┐    │  vacant /    │  │ fiscal_year │
  │  audit_logs     │    │  partial ★ / │  └─────────────┘
  │ (追記専用)      │    │  occupied /  │
  │─────────────────│    │  maintenance │
  │ action_type     │    │ key_number   │
  │ entity_type     │    │ is_active    │
  │ entity_id       │    └──────┬───────┘
  │ old/new vals    │           │ 1
  │ [不変]          │           │ N（入退去履歴として全て保持）
  └─────────────────┘           │
                                │
        ┌───────────────────────┴──────────────────────────┐
        │                                                  │
        │ 1:N（再入居・複数物件移動対応）     ┌────────────▼──────────────────┐
        │                                    │            leases             │
        ▼                                    │───────────────────────────────│
  ┌─────────────────────────────┐            │ tenant_id  FK→tenants         │
  │          tenants            │            │ room_id    FK→rooms           │
  │─────────────────────────────│            │ move_in_date                  │
  │ full_name          【PII】  │            │ move_out_date（NULL=在籍中）   │
  │ full_name_kana     【PII】  ◄────────────┤ monthly_rent（個別設定可）    │
  │ birth_date         【PII】  │            │ deposit / key_money           │
  │ phone / email      【PII】  │            │ deposit_returned              │
  │ emergency_contact_ 【PII】  │            │ bed_number ★                  │
  │ status                      │            │ is_active（論理削除）         │
  │  active / moved_out         │            └───────────────┬───────────────┘
  │ [論理削除のみ]              │                            │ 1
  └───────────┬─────────────────┘                            │ N
              │ 1                                             │
              │ N                             ┌──────────────▼──────────────────┐
              │                              │         rent_billings             │
              │                              │───────────────────────────────────│
              │                              │ lease_id                          │
              │                              │ billing_year                      │
              │                              │ billing_month                     │
              │                              │ billing_amount                    │
              │                              │ is_prorated                       │
              │                              │ due_date                          │
              │                              │ status                            │
              │                              │  unpaid / partial / paid          │
              │                              │ paid_amount（集計値）            │
              │                              │ UNIQUE(lease_id,year,month)       │
              │                              └───────────────┬───────────────────┘
              │                                              │ 1
              │                                              │ N（分割払い対応）
              │                              ┌──────────────▼──────────────────┐
              │                              │         rent_payments             │
              │                              │───────────────────────────────────│
              │                              │ billing_id                        │
              │                              │ payment_date                      │
              │                              │ amount                            │
              │                              │ payment_method                    │
              │                              │  transfer/cash/other              │
              │                              │ transfer_name                     │
              │                              │ is_cancelled ★                    │
              │                              │ [UPDATE禁止: 削除+再登録]         │
              │                              └───────────────────────────────────┘
              │
              │       消耗品管理系（★ New v5.0）
              │
              │  ┌──────────────────────────┐     ┌────────────────────────────┐
              │  │   consumable_items        │     │    consumable_alerts        │
              │  │   (品目マスター)          │     │    (在庫切れアラート)       │
              │  │──────────────────────────│     │────────────────────────────│
              │  │ name (UNIQUE)             │ 1   │ property_id FK→props        │
              │  │ category                  ├─────► item_id FK→items(NULL)     │
              │  │  hygiene/cleaning/        │ N   │ item_name                  │
              │  │  kitchen/other            │     │ reported_by_tenant_id      │
              │  │ unit                      │     │   FK→tenants(NULL)         │
              │  │ standard_price            │     │ urgency: normal|urgent     │
              │  │ is_active                 │     │ status: open|resolved      │
              │  └──────────┬────────────────┘     │ resolved_at               │
              │             │ 1                    └────────────────────────────┘
              │             │ N                                ▲
              └─────────────►──────────────────┐              │ 1
                   1:N      │                  │              │ N
                            │ consumable_      │         properties（上記）
                            │   purchases      │         tenants  （上記）
                            │──────────────────│
                            │ property_id FK   │
                            │ item_id FK(NULL) │
                            │ item_name        │
                            │ tenant_id FK     │
                            │ purchase_date    │
                            │ amount           │
                            │ quantity         │
                            │ reimbursed       │
                            └──────────────────┘

  ★ = New in v5.0/v5.1
  【PII】 = 個人情報保護法対象
```

---

## 3. エンティティ詳細一覧

### テーブル構成サマリー

| テーブル名 | 概要 | 行数規模 | 削除方針 | 法的根拠 |
|-----------|------|---------|---------|---------|
| admin_users | 管理人アカウント（シングルトン） | 1行固定 | 論理削除 | — |
| system_configs | システム設定 Key-Value | 〜10行 | 変更可 | — |
| audit_logs | 監査ログ（追記専用） | 数万行/年 | 削除不可 | 個人情報保護法（5年保持） |
| properties | 物件 | 〜10行 | 論理削除 | 確定申告・減価償却の連続性 |
| rooms | 部屋 | 〜100行 | 論理削除 | — |
| tenants | 住人 | 〜100行 | 論理削除のみ | 民法 消滅時効・個人情報保護法 |
| leases | 入居契約 | 〜500行/5年 | 論理削除のみ | 借地借家法・確定申告 |
| rent_billings | 家賃請求 | 〜6,000行/5年 | 削除不可 | 所得税法（帳簿書類の保存義務7年） |
| rent_payments | 入金記録 | 〜6,000行/5年 | 削除不可 | 所得税法（帳簿書類の保存義務7年） |
| expenses | 経費 | 〜500行/年 | 削除不可 | 所得税法（帳簿書類の保存義務7年） |
| depreciation_schedules | 減価償却 | 〜200行/物件 | 削除不可 | 所得税法 |
| consumable_items | 消耗品品目マスター | 〜30行 | 論理削除 | — |
| consumable_purchases | 消耗品購入報告 | 〜1,000行/年 | 削除可 | — |
| consumable_alerts | 在庫切れアラート | 〜200行/年 | 削除可 | — |

---

## 4. エンティティ間リレーション一覧

| 親エンティティ | 子エンティティ | カーディナリティ | 説明 |
|---------------|---------------|-----------------|------|
| Property | Room | 1 : N | 1物件に複数部屋 |
| Property | Expense | 1 : N | 1物件に複数経費（property_id NULLable） |
| Property | DepreciationSchedule | 1 : N | 1物件(owned) に年次スケジュール |
| Property | ConsumablePurchase | 1 : N | 1物件に消耗品購入履歴 |
| Property | ConsumableAlert | 1 : N | 1物件に在庫切れアラート |
| Room | Lease | 1 : N | 1部屋に過去含む複数契約（ドミトリーは同時複数） |
| Tenant | Lease | 1 : N | 1住人に過去含む複数契約（再入居・複数物件移動対応） |
| Tenant | ConsumablePurchase | 1 : N | 1住人に複数購入報告 |
| Tenant | ConsumableAlert | 1 : N | 1住人に複数アラート通知 |
| Lease | RentBilling | 1 : N | 1契約に月次請求レコード |
| RentBilling | RentPayment | 1 : N | 1請求に複数入金（分割払い対応） |
| ConsumableItem | ConsumablePurchase | 1 : N | 1品目に複数購入報告 |
| ConsumableItem | ConsumableAlert | 1 : N | 1品目に複数アラート |

---

## 5. ドミトリー対応の設計変更まとめ

### Room テーブルへの追加フィールド
```
room_type  VARCHAR(20) NOT NULL DEFAULT 'private'  -- 'private' / 'dormitory'
bed_count  INTEGER     NULL                         -- ドミトリーのみ必須
capacity   INTEGER     NULL                         -- 定員人数
```

### Room.status の拡張
```
従来: vacant / occupied / maintenance
追加: partial  -- ドミトリーの一部空き状態
```

### Lease テーブルへの追加フィールド
```
bed_number  VARCHAR(20) NULL  -- ドミトリーのベッド番号（オプション）
```

### 個室 vs ドミトリーの制約切り替え
```
個室 (private):   同一 room_id で is_active=TRUE な Lease は 1件のみ（アプリ層で制御）
ドミトリー (dormitory): 同一 room_id で is_active=TRUE な Lease が bed_count 件まで許容
```

### 稼働率計算の変更
```
従来: 入居部屋数 / 全部屋数
新規: (個室の入居数 + ドミトリーの occupied_beds 合計) / (個室の全室数 + ドミトリーの全 bed_count 合計)
```

---

## 6. セキュリティ設計

| エンティティ | センシティブ度 | 対策 |
|-------------|--------------|------|
| admin_users | 最高 | password_hash は API レスポンス除外、bcrypt 使用 |
| tenants | 高 | 個人情報保護法対応、AuditLog 記録、マスキング表示 |
| rent_payments | 高 | 帳簿データのため削除不可、変更ログ記録 |
| expenses | 中 | 税務データのため変更履歴保持 |
| rooms | 低 | 鍵番号はマスキング対応 |
| audit_logs | 最高 | 追記専用、削除・変更不可 |
| consumable_purchases | 低 | 住人 ID が含まれる点に注意 |
| consumable_alerts | 低 | 住人 ID が含まれる点に注意 |

---

## 7. データ保持ポリシー

| エンティティ | 保持期間 | 削除方式 | 根拠 |
|-------------|----------|---------|------|
| Tenant | 退去後5年以上 | 論理削除のみ | 民法 消滅時効・個人情報保護法 |
| Lease | 永続保持 | 論理削除のみ | 借地借家法・確定申告 |
| RentPayment | 7年以上 | 削除不可 | 所得税法（帳簿書類の保存義務） |
| Expense | 7年以上 | 削除不可 | 所得税法（帳簿書類の保存義務） |
| AuditLog | 5年以上 | 削除不可 | 個人情報保護法（安全管理措置） |
| Property | 売却後も保持 | 論理削除のみ | 確定申告・減価償却の連続性 |
| DepreciationSchedule | 永続保持 | 削除不可 | 所得税法 |
| ConsumablePurchase | 任意 | 削除可 | 業務上の任意データ |
| ConsumableAlert | 任意 | 削除可 | 業務上の任意データ |

---

## 8. 建物構造と法定耐用年数（所得税法準拠）

| 構造コード | 表示名 | 法定耐用年数 |
|------------|--------|-------------|
| `wood` | 木造 | 22年 |
| `light_steel` | 軽量鉄骨（3mm以下） | 19年 |
| `light_steel_thick` | 軽量鉄骨（3〜4mm） | 27年 |
| `steel` | 鉄骨造 | 34年 |
| `rc` | RC造（鉄筋コンクリート） | 47年 |
| `src` | SRC造（鉄骨鉄筋コンクリート） | 47年 |

※ 土地は減価償却の対象外。`purchase_price`（建物のみ）に対して償却計算を行う。

---

## 9. 減価償却計算ロジック（定額法・所得税法準拠）

```
償却率 = 1 ÷ useful_life_years（小数点以下3位まで）
年間償却費 = purchase_price（建物のみ） × 償却率
取得初年度: 年間償却費 × (取得月から12月までの月数) ÷ 12
最終年度: 帳簿価額が1円になるよう調整
土地（land_price）は計算に含めない
```

---

## 10. 経費カテゴリ（確定申告・不動産所得の収支内訳書準拠）

| 値 | 表示名 | 確定申告科目 |
|----|--------|-------------|
| `depreciation` | 減価償却費 | 減価償却費 |
| `repair` | 修繕費 | 修繕費 |
| `management_fee` | 管理費 | 管理費 |
| `insurance` | 損害保険料 | 損害保険料 |
| `property_tax` | 租税公課（固定資産税） | 租税公課 |
| `utilities` | 水道光熱費 | 水道光熱費 |
| `advertising` | 広告宣伝費 | 広告宣伝費 |
| `loan_interest` | 借入金利子 | 借入金利子 |
| `lease_cost` | 地代家賃（支払家賃） | 地代家賃 |
| `consumables` | 消耗品費 ★New | 消耗品費 |
| `misc` | 雑費 | 雑費 |

### utility_type フィールド補足（消耗品・電気代分析との連携）
- `category = 'utilities'` の場合に `utility_type` を設定する
- `utility_type = 'electricity'` → 電気代分析（US-CONS-04）の対象データとして使用
- `utility_type = 'gas'` / `'water'` / `'other'` も個別追跡可能
