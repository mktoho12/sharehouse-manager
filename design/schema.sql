-- ============================================================
--  シェアハウス管理基幹システム — CREATE TABLE 定義
--  バージョン : 5.1（requirements/data_entities.md v5.0 完全準拠・最終確定版）
--  対応DB     : SQLite 3.37+（WAL モード推奨）
--  作成日     : 2025年
--  アーキテクチャ:
--    バックエンド: Python 3.12 + FastAPI（JSON API Only, OpenAPI 3.1 自動生成）
--    フロントエンド: Next.js 14+ App Router + TypeScript + Tailwind CSS
--    ORM: SQLAlchemy 2.x（Alembic でマイグレーション管理）
-- ============================================================
--
--  【v5.1 変更点】
--  - rooms: room_type / bed_count / capacity 追加（ドミトリー対応）
--  - rooms.status: 'partial' ステータス追加（一部空き）
--  - leases: bed_number 追加（ドミトリーのベッド番号）
--  - expenses: utility_type / 'consumables' カテゴリ / is_active 追加
--  - rent_payments: is_cancelled 追加（取消フラグ）
--  - 新規テーブル: consumable_items, consumable_purchases, consumable_alerts
--
--  【設計方針】
--  1. 外部キー制約を有効化（SQLite はデフォルト OFF）
--  2. 全テーブルに created_at / updated_at を付与
--  3. 個人情報（tenants）は論理削除のみ（物理削除禁止）
--  4. 会計データ（rent_payments / expenses）は削除不可
--  5. audit_logs は INSERT 専用（追記専用テーブル）
--  6. DECIMAL 型は SQLite では NUMERIC として格納（SQLAlchemy が自動変換）
--  7. BOOLEAN は SQLite では INTEGER(0/1) として格納
--  8. Pydantic モデルの CHECK 制約と整合させる
--  9. 単一管理人のため admin_users は id=1 固定のシングルトンレコード
--  10. トリガーで updated_at 自動更新・ステータス整合性を維持
--
--  【実行順序】
--  外部キー参照の依存関係により以下の順序で CREATE TABLE を実行:
--  1. admin_users, system_configs, audit_logs（独立テーブル）
--  2. properties（親テーブル）
--  3. consumable_items（独立マスター）
--  4. rooms, expenses, depreciation_schedules（properties 子テーブル）
--  5. tenants（独立）
--  6. leases（rooms + tenants の子テーブル）
--  7. rent_billings（leases の子テーブル）
--  8. rent_payments（rent_billings の子テーブル）
--  9. consumable_purchases, consumable_alerts（properties + tenants + consumable_items）
--
--  【SQLAlchemy モデルとの対応】
--  各テーブルは src/backend/models.py の SQLAlchemy DeclarativeBase モデルに対応。
--  Alembic でマイグレーション管理（design/schema.sql は参照用）。
--
--  【Alembic マイグレーション連携】
--  本ファイルは参照用 DDL。実際のデータベース管理は Alembic を使用:
--    cd src/backend
--    alembic revision --autogenerate -m "initial_schema_v5"
--    alembic upgrade head
--
-- ============================================================

-- 外部キー制約を有効化（SQLite はセッションごとに設定が必要）
PRAGMA foreign_keys = ON;

-- WAL モードを推奨（並列読み取り性能・クラッシュ安全性の向上）
PRAGMA journal_mode = WAL;

-- SQLite の厳格な型チェックを有効化（SQLite 3.37+）
PRAGMA strict = ON;

-- ============================================================
--  1. admin_users（管理人アカウント）
--  − シングルトン: id=1 の 1レコードのみ存在
--  − FastAPI: POST /api/v1/auth/token, PUT /api/v1/auth/password
--  − Pydantic: AdminUserResponse（password_hash は絶対に含めない）
-- ============================================================

CREATE TABLE IF NOT EXISTS admin_users (
    id                   INTEGER      NOT NULL PRIMARY KEY,   -- 固定値 1（シングルトン）
    username             VARCHAR(50)  NOT NULL UNIQUE,        -- デフォルト: 'admin'
    password_hash        VARCHAR(255) NOT NULL,               -- bcrypt ハッシュ

    -- ブルートフォース対策
    failed_login_count   INTEGER      NOT NULL DEFAULT 0
                             CHECK (failed_login_count >= 0),
    locked_until         DATETIME     NULL,                   -- NULL = ロックなし

    -- セッション管理
    last_login_at        DATETIME     NULL,

    -- 監査用タイムスタンプ
    created_at           DATETIME     NOT NULL DEFAULT (DATETIME('now', 'localtime')),
    updated_at           DATETIME     NOT NULL DEFAULT (DATETIME('now', 'localtime')),

    -- シングルトン強制: id は必ず 1
    CHECK (id = 1)
);

-- updated_at 自動更新トリガー
CREATE TRIGGER IF NOT EXISTS trg_admin_users_updated_at
    AFTER UPDATE ON admin_users
    FOR EACH ROW
BEGIN
    UPDATE admin_users SET updated_at = DATETIME('now', 'localtime') WHERE id = NEW.id;
END;

-- ============================================================
--  2. system_configs（システム設定）
--  − Key-Value ストア（シングルトンテーブル）
--  − FastAPI: GET/PUT /api/v1/system/config
--  − 初期値は INSERT OR IGNORE で投入
-- ============================================================

CREATE TABLE IF NOT EXISTS system_configs (
    id           INTEGER      NOT NULL PRIMARY KEY AUTOINCREMENT,
    config_key   VARCHAR(100) NOT NULL UNIQUE,  -- 例: 'rent_due_day'
    config_value TEXT         NOT NULL,          -- 例: '27'
    description  TEXT         NULL,
    updated_at   DATETIME     NOT NULL DEFAULT (DATETIME('now', 'localtime'))
);

-- updated_at 自動更新トリガー
CREATE TRIGGER IF NOT EXISTS trg_system_configs_updated_at
    AFTER UPDATE ON system_configs
    FOR EACH ROW
BEGIN
    UPDATE system_configs SET updated_at = DATETIME('now', 'localtime') WHERE id = NEW.id;
END;

-- 初期設定値の投入
INSERT OR IGNORE INTO system_configs (config_key, config_value, description) VALUES
    ('rent_due_day',             '27',  '家賃支払期限日（毎月何日）'),
    ('alert_overdue_days',       '3',   '期限超過何日後にアラート表示'),
    ('session_timeout_minutes',  '30',  'セッションタイムアウト（分）'),
    ('backup_reminder_days',     '30',  'バックアップ促進通知間隔（日）'),
    ('fiscal_year_start_month',  '1',   '会計年度開始月（1=1月）');

-- ============================================================
--  3. audit_logs（監査ログ）
--  − INSERT 専用（UPDATE・DELETE 禁止）
--  − 個人情報保護法対応: 5年以上保持
--  − FastAPI: ミドルウェアで自動記録
--  − FastAPI: GET /api/v1/system/audit-log（Phase 2）
-- ============================================================

CREATE TABLE IF NOT EXISTS audit_logs (
    id             INTEGER     NOT NULL PRIMARY KEY AUTOINCREMENT,

    -- アクション分類
    action_type    VARCHAR(20) NOT NULL
                      CHECK (action_type IN (
                          'view', 'create', 'update', 'delete',
                          'export', 'login', 'logout'
                      )),

    -- 対象エンティティ
    entity_type    VARCHAR(50) NOT NULL,  -- 例: 'Tenant', 'RentPayment', 'AdminUser'
    entity_id      INTEGER     NULL,      -- NULL = エンティティ特定不要（ログイン等）

    -- 変更内容（JSON 文字列: 機密情報を除く）
    changed_fields TEXT        NULL,      -- 例: '["phone", "email"]'
    old_values     TEXT        NULL,      -- 例: '{"phone": "090-0000-0000"}'
    new_values     TEXT        NULL,      -- 例: '{"phone": "090-1111-1111"}'

    -- 操作元情報
    ip_address     VARCHAR(45) NULL,      -- IPv4/IPv6

    -- 追記専用タイムスタンプ（変更不可）
    created_at     DATETIME    NOT NULL DEFAULT (DATETIME('now', 'localtime'))

    -- NOTE: 意図的に updated_at を設けない（追記専用テーブル）
    -- NOTE: password_hash 等の機密情報は old_values/new_values に含めない
    -- NOTE: audit_logs への UPDATE/DELETE はトリガーで禁止（下記参照）
);

-- 監査ログの改ざん防止トリガー（UPDATE 禁止）
CREATE TRIGGER IF NOT EXISTS trg_audit_logs_no_update
    BEFORE UPDATE ON audit_logs
    FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'audit_logs の UPDATE は禁止されています（追記専用）');
END;

-- 監査ログの改ざん防止トリガー（DELETE 禁止）
CREATE TRIGGER IF NOT EXISTS trg_audit_logs_no_delete
    BEFORE DELETE ON audit_logs
    FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'audit_logs の DELETE は禁止されています（追記専用）');
END;

-- ============================================================
--  4. properties（物件）
--  − 購入物件 (owned) と賃貸転貸物件 (leased) を区別
--  − 論理削除のみ（is_active = 0）
--  − FastAPI: GET/POST/PUT /api/v1/properties
--  − Pydantic: PropertyCreate, PropertyUpdate, PropertyResponse
-- ============================================================

CREATE TABLE IF NOT EXISTS properties (
    id                      INTEGER        NOT NULL PRIMARY KEY AUTOINCREMENT,

    -- 基本情報
    name                    VARCHAR(100)   NOT NULL,       -- 例: 'シェアハウス渋谷'
    address                 TEXT           NOT NULL,       -- 〒含む住所
    property_type           VARCHAR(20)    NOT NULL
                               CHECK (property_type IN ('owned', 'leased')),

    -- 建物情報
    structure               VARCHAR(20)    NULL
                               CHECK (structure IS NULL OR structure IN (
                                   'wood',               -- 木造: 22年
                                   'light_steel',        -- 軽量鉄骨(3mm以下): 19年
                                   'light_steel_thick',  -- 軽量鉄骨(3〜4mm): 27年
                                   'steel',              -- 鉄骨造: 34年
                                   'rc',                 -- RC造: 47年
                                   'src'                 -- SRC造: 47年
                               )),
    built_year              INTEGER        NULL            -- 西暦
                               CHECK (built_year IS NULL OR built_year BETWEEN 1900 AND 2100),
    total_floor_area        NUMERIC(8, 2)  NULL            -- 延床面積（㎡）
                               CHECK (total_floor_area IS NULL OR total_floor_area > 0),

    -- 購入物件専用（property_type = 'owned' の場合必須: アプリ層で検証）
    purchase_price          NUMERIC(12, 2) NULL            -- 建物取得価格（土地除く）
                               CHECK (purchase_price IS NULL OR purchase_price > 0),
    land_price              NUMERIC(12, 2) NULL            -- 土地取得価格（減価償却計算除外）
                               CHECK (land_price IS NULL OR land_price >= 0),
    purchase_date           DATE           NULL,           -- 取得日
    useful_life_years       INTEGER        NULL            -- 法定耐用年数
                               CHECK (useful_life_years IS NULL OR useful_life_years BETWEEN 1 AND 100),
    fixed_asset_tax_annual  NUMERIC(10, 2) NULL            -- 固定資産税年額
                               CHECK (fixed_asset_tax_annual IS NULL OR fixed_asset_tax_annual >= 0),

    -- 賃貸転貸物件専用（property_type = 'leased' の場合必須: アプリ層で検証）
    monthly_rent_cost       NUMERIC(10, 2) NULL            -- 支払家賃（月額）
                               CHECK (monthly_rent_cost IS NULL OR monthly_rent_cost > 0),
    lease_start_date        DATE           NULL,           -- 賃借開始日
    lease_end_date          DATE           NULL,           -- 賃借終了日

    -- メモ
    memo                    TEXT           NULL,

    -- 論理削除フラグ（売却・解約済みは 0）
    is_active               INTEGER        NOT NULL DEFAULT 1
                               CHECK (is_active IN (0, 1)),

    -- タイムスタンプ
    created_at              DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime')),
    updated_at              DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime')),

    -- ビジネスルール: 賃借期間の整合性チェック
    CHECK (lease_end_date IS NULL OR lease_start_date IS NULL OR lease_end_date > lease_start_date)

    -- NOTE: 以下の制約はアプリ層（Pydantic バリデーション）で実施:
    --   - property_type = 'owned'  → purchase_price, purchase_date, useful_life_years が必須
    --   - property_type = 'leased' → monthly_rent_cost, lease_start_date が必須
    -- NOTE: 土地は減価償却の対象外。purchase_price（建物のみ）に対して計算する
);

-- updated_at 自動更新トリガー
CREATE TRIGGER IF NOT EXISTS trg_properties_updated_at
    AFTER UPDATE ON properties
    FOR EACH ROW
BEGIN
    UPDATE properties SET updated_at = DATETIME('now', 'localtime') WHERE id = NEW.id;
END;

-- ============================================================
--  5. consumable_items（消耗品品目マスター）★ New v5.0
--  − 物件を跨いで共通使用するマスターテーブル
--  − FastAPI: GET/POST/PUT/DELETE /api/v1/consumables/items
--  − Pydantic: ConsumableItemCreate, ConsumableItemResponse
-- ============================================================

CREATE TABLE IF NOT EXISTS consumable_items (
    id              INTEGER        NOT NULL PRIMARY KEY AUTOINCREMENT,

    -- 品目識別情報
    name            VARCHAR(100)   NOT NULL UNIQUE,   -- 例: 'トイレットペーパー'
    category        VARCHAR(30)    NOT NULL
                       CHECK (category IN (
                           'hygiene',   -- 衛生用品（トイレットペーパー・ティッシュ等）
                           'cleaning',  -- 清掃用品（洗剤・スポンジ等）
                           'kitchen',   -- キッチン用品（ゴミ袋・ラップ等）
                           'other'      -- その他
                       )),
    unit            VARCHAR(20)    NULL,               -- 単位（例: ロール、個、袋）
    standard_price  NUMERIC(10, 2) NULL                -- 標準単価（参考値）
                       CHECK (standard_price IS NULL OR standard_price >= 0),
    memo            TEXT           NULL,               -- 備考

    -- 論理削除フラグ
    is_active       INTEGER        NOT NULL DEFAULT 1
                       CHECK (is_active IN (0, 1)),

    -- タイムスタンプ
    created_at      DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime')),
    updated_at      DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime'))
);

-- updated_at 自動更新トリガー
CREATE TRIGGER IF NOT EXISTS trg_consumable_items_updated_at
    AFTER UPDATE ON consumable_items
    FOR EACH ROW
BEGIN
    UPDATE consumable_items SET updated_at = DATETIME('now', 'localtime') WHERE id = NEW.id;
END;

-- ============================================================
--  6. rooms（部屋）
--  − 物件に紐づく個々の部屋情報
--  − ドミトリー対応: room_type / bed_count / capacity 追加（v5.0）
--  − status に 'partial'（一部空き）追加（v5.0）
--  − 同一物件内で room_number は UNIQUE（is_active=1 のみ）
--  − FastAPI: GET/POST/PUT /api/v1/rooms, GET /api/v1/properties/{id}/rooms
--  − Pydantic: RoomCreate, RoomResponse, RoomListItem
-- ============================================================

CREATE TABLE IF NOT EXISTS rooms (
    id              INTEGER        NOT NULL PRIMARY KEY AUTOINCREMENT,

    -- 物件への外部キー
    property_id     INTEGER        NOT NULL
                       REFERENCES properties(id) ON UPDATE CASCADE ON DELETE RESTRICT,

    -- 部屋識別情報
    room_number     VARCHAR(20)    NOT NULL,   -- 例: '101', 'A-1'（物件内で UNIQUE）
    room_name       VARCHAR(50)    NULL,        -- オプション表示名

    -- 部屋タイプ（v5.0 追加）
    room_type       VARCHAR(20)    NOT NULL DEFAULT 'private'
                       CHECK (room_type IN (
                           'private',    -- 個室: 同一部屋に is_active=1 な Lease は 1件のみ
                           'dormitory'   -- ドミトリー: is_active=1 な Lease が bed_count 件まで許容
                       )),
    bed_count       INTEGER        NULL        -- ベッド数（ドミトリーのみ必須）
                       CHECK (bed_count IS NULL OR bed_count BETWEEN 1 AND 100),
    capacity        INTEGER        NULL        -- 定員人数（ドミトリーのみ、通常は bed_count と同値）
                       CHECK (capacity IS NULL OR capacity BETWEEN 1 AND 100),

    -- 物件仕様
    floor_area      NUMERIC(6, 2)  NULL         -- 専有面積（㎡）
                       CHECK (floor_area IS NULL OR floor_area > 0),
    standard_rent   NUMERIC(10, 2) NOT NULL     -- 標準家賃単価（ドミトリーは1ベッドあたり参考額）
                       CHECK (standard_rent > 0),

    -- 入居状況（Lease テーブルと整合性を保つ）
    status          VARCHAR(20)    NOT NULL DEFAULT 'vacant'
                       CHECK (status IN (
                           'vacant',       -- 空室（全ベッド空き）
                           'partial',      -- 一部空き（ドミトリーで一部ベッドに入居）
                           'occupied',     -- 満室（全ベッド埋まり）
                           'maintenance'   -- 清掃・修繕中
                       )),

    -- セキュリティ情報（表示時マスキング対応）
    key_number      VARCHAR(50)    NULL,

    -- メモ（設備・注意事項）
    memo            TEXT           NULL,

    -- 論理削除フラグ
    is_active       INTEGER        NOT NULL DEFAULT 1
                       CHECK (is_active IN (0, 1)),

    -- タイムスタンプ
    created_at      DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime')),
    updated_at      DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime')),

    -- ビジネスルール: ドミトリーの場合 bed_count は必須
    CHECK (room_type = 'private' OR (room_type = 'dormitory' AND bed_count IS NOT NULL)),

    -- ビジネスルール: 個室の場合 bed_count は不要
    CHECK (room_type = 'dormitory' OR bed_count IS NULL)

    -- NOTE: (property_id, room_number) の UNIQUE 制約（is_active=1 のみ）は
    --       design/indexes.sql の部分インデックスで実現する:
    --       idx_rooms_property_room_number_active
);

-- updated_at 自動更新トリガー
CREATE TRIGGER IF NOT EXISTS trg_rooms_updated_at
    AFTER UPDATE ON rooms
    FOR EACH ROW
BEGIN
    UPDATE rooms SET updated_at = DATETIME('now', 'localtime') WHERE id = NEW.id;
END;

-- ============================================================
--  7. tenants（住人）
--  − 個人情報保護法対象エンティティ
--  − 退去後も論理削除のみ（物理削除禁止）
--  − FastAPI: GET/POST/PUT /api/v1/tenants
--  − Pydantic: TenantCreate, TenantResponse（センシティブ情報は認証後のみ）
-- ============================================================

CREATE TABLE IF NOT EXISTS tenants (
    id                          INTEGER      NOT NULL PRIMARY KEY AUTOINCREMENT,

    -- 基本情報（個人情報: AuditLog 記録対象）
    full_name                   VARCHAR(100) NOT NULL,    -- 氏名（漢字）
    full_name_kana              VARCHAR(100) NOT NULL,    -- フリガナ（五十音検索用）
    birth_date                  DATE         NULL,        -- 生年月日（個人情報）
    gender                      VARCHAR(10)  NULL,        -- 性別
    nationality                 VARCHAR(50)  NOT NULL DEFAULT '日本',  -- 国籍（個人情報）

    -- 連絡先（個人情報: AuditLog 記録対象）
    phone                       VARCHAR(20)  NULL,        -- 電話番号
    email                       VARCHAR(100) NULL,        -- メールアドレス

    -- 緊急連絡先（個人情報: AuditLog 記録対象）
    emergency_contact_name      VARCHAR(100) NULL,        -- 緊急連絡先氏名
    emergency_contact_relation  VARCHAR(50)  NULL,        -- 続柄
    emergency_contact_phone     VARCHAR(20)  NULL,        -- 緊急連絡先電話番号

    -- 在籍状況
    status                      VARCHAR(20)  NOT NULL DEFAULT 'active'
                                    CHECK (status IN ('active', 'moved_out')),

    -- 管理メモ（個人情報保護法の観点から必要最小限に）
    memo                        TEXT         NULL,

    -- タイムスタンプ
    created_at                  DATETIME     NOT NULL DEFAULT (DATETIME('now', 'localtime')),
    updated_at                  DATETIME     NOT NULL DEFAULT (DATETIME('now', 'localtime'))

    -- NOTE: 物理削除禁止（民法 消滅時効・個人情報保護法 安全管理措置対応）
    -- NOTE: 個人情報の全変更は audit_logs に記録（FastAPI ミドルウェアで自動）
    -- NOTE: 退去後 5年以上保持（安全管理措置）
);

-- updated_at 自動更新トリガー
CREATE TRIGGER IF NOT EXISTS trg_tenants_updated_at
    AFTER UPDATE ON tenants
    FOR EACH ROW
BEGIN
    UPDATE tenants SET updated_at = DATETIME('now', 'localtime') WHERE id = NEW.id;
END;

-- ============================================================
--  8. leases（入居契約）
--  − 住人と部屋の紐付け（入居〜退去の 1期間 = 1レコード）
--  − ドミトリー対応: bed_number 追加（v5.0）
--  − 同一部屋に is_active=1 のレコードは:
--    - 個室 (private): 1件のみ
--    - ドミトリー (dormitory): bed_count 件まで許容
--  − FastAPI: POST /api/v1/leases, PUT /api/v1/leases/{id}/move-out
--  − Pydantic: LeaseCreate, LeaseMoveOut, LeaseResponse
-- ============================================================

CREATE TABLE IF NOT EXISTS leases (
    id                       INTEGER        NOT NULL PRIMARY KEY AUTOINCREMENT,

    -- 住人・部屋への外部キー
    tenant_id                INTEGER        NOT NULL
                                REFERENCES tenants(id) ON UPDATE CASCADE ON DELETE RESTRICT,
    room_id                  INTEGER        NOT NULL
                                REFERENCES rooms(id)   ON UPDATE CASCADE ON DELETE RESTRICT,

    -- 入退去日
    move_in_date             DATE           NOT NULL,
    move_out_date            DATE           NULL,   -- NULL = 在籍中

    -- 契約条件
    monthly_rent             NUMERIC(10, 2) NOT NULL  -- 契約時月額家賃（住人ごとに個別設定可能）
                                CHECK (monthly_rent > 0),
    deposit                  NUMERIC(10, 2) NOT NULL DEFAULT 0
                                CHECK (deposit >= 0),
    key_money                NUMERIC(10, 2) NOT NULL DEFAULT 0
                                CHECK (key_money >= 0),

    -- 退去時敷金精算
    deposit_returned         NUMERIC(10, 2) NULL     -- 敷金返還額
                                CHECK (deposit_returned IS NULL OR deposit_returned >= 0),
    deposit_deduction        NUMERIC(10, 2) NULL     -- 敷金差引額
                                CHECK (deposit_deduction IS NULL OR deposit_deduction >= 0),
    deposit_deduction_reason TEXT           NULL,    -- 差引理由

    -- ベッド番号（ドミトリーの場合オプション）（v5.0 追加）
    bed_number               VARCHAR(20)    NULL,    -- 例: 'A', 'B', '1', '2'

    -- 在籍フラグ（退去処理で 0 に更新）
    is_active                INTEGER        NOT NULL DEFAULT 1
                                CHECK (is_active IN (0, 1)),

    -- メモ
    memo                     TEXT           NULL,

    -- タイムスタンプ
    created_at               DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime')),
    updated_at               DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime')),

    -- ビジネスルール: 退去日は入居日より後
    CHECK (move_out_date IS NULL OR move_out_date >= move_in_date),

    -- ビジネスルール: 敷金精算額は敷金以下（アプリ層でも検証）
    CHECK (deposit_returned IS NULL OR deposit_returned <= deposit)

    -- NOTE: 個室の場合: 同一 room_id で is_active=1 なレコードは 1件のみ
    --       → design/indexes.sql の部分 UNIQUE インデックスで制約
    --         idx_leases_room_active_private_unique
    -- NOTE: ドミトリーの場合: is_active=1 なレコードが bed_count 件まで許容
    --       → アプリ層（FastAPI サービス層）で bed_count < COUNT(is_active=1) を確認
    -- NOTE: 物理削除禁止（借地借家法・確定申告 連続性のため）
);

-- updated_at 自動更新トリガー
CREATE TRIGGER IF NOT EXISTS trg_leases_updated_at
    AFTER UPDATE ON leases
    FOR EACH ROW
BEGIN
    UPDATE leases SET updated_at = DATETIME('now', 'localtime') WHERE id = NEW.id;
END;

-- ============================================================
--  9. rent_billings（家賃請求）
--  − 月次で生成される住人ごとの家賃請求レコード
--  − 請求の根拠となる
--  − FastAPI: GET /api/v1/rent/billings, POST /api/v1/rent/billings/generate
--  − Pydantic: RentBillingResponse, RentBillingGenerateRequest
-- ============================================================

CREATE TABLE IF NOT EXISTS rent_billings (
    id              INTEGER        NOT NULL PRIMARY KEY AUTOINCREMENT,

    -- 入居契約への外部キー
    lease_id        INTEGER        NOT NULL
                       REFERENCES leases(id) ON UPDATE CASCADE ON DELETE RESTRICT,

    -- 請求期間
    billing_year    INTEGER        NOT NULL
                       CHECK (billing_year BETWEEN 2000 AND 2100),
    billing_month   INTEGER        NOT NULL
                       CHECK (billing_month BETWEEN 1 AND 12),

    -- 請求金額
    billing_amount  NUMERIC(10, 2) NOT NULL  -- 請求金額（日割り後）
                       CHECK (billing_amount > 0),
    is_prorated     INTEGER        NOT NULL DEFAULT 0
                       CHECK (is_prorated IN (0, 1)),         -- 1=日割り計算済み
    prorate_days    INTEGER        NULL                        -- 日割り対象日数
                       CHECK (prorate_days IS NULL OR (prorate_days BETWEEN 1 AND 31)),

    -- 支払期日（system_configs.rent_due_day から計算）
    due_date        DATE           NOT NULL,

    -- 入金状況
    status          VARCHAR(20)    NOT NULL DEFAULT 'unpaid'
                       CHECK (status IN ('unpaid', 'partial', 'paid')),
    paid_amount     NUMERIC(10, 2) NOT NULL DEFAULT 0  -- 入金済み合計額（rent_payments 集計）
                       CHECK (paid_amount >= 0),

    -- タイムスタンプ
    created_at      DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime')),
    updated_at      DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime')),

    -- ビジネスルール: 同一契約の同一月に重複請求レコードを防止
    UNIQUE (lease_id, billing_year, billing_month)
);

-- updated_at 自動更新トリガー
CREATE TRIGGER IF NOT EXISTS trg_rent_billings_updated_at
    AFTER UPDATE ON rent_billings
    FOR EACH ROW
BEGIN
    UPDATE rent_billings SET updated_at = DATETIME('now', 'localtime') WHERE id = NEW.id;
END;

-- 入金後に paid_amount と status を自動更新するトリガー
-- NOTE: FastAPI サービス層でも同様のロジックを実装すること
CREATE TRIGGER IF NOT EXISTS trg_rent_billings_update_status_on_payment_insert
    AFTER INSERT ON rent_payments
    FOR EACH ROW
    WHEN NEW.is_cancelled = 0
BEGIN
    UPDATE rent_billings
    SET
        paid_amount = (
            SELECT COALESCE(SUM(amount), 0)
            FROM rent_payments
            WHERE billing_id = NEW.billing_id
              AND is_cancelled = 0
        ),
        status = CASE
            WHEN (
                SELECT COALESCE(SUM(amount), 0)
                FROM rent_payments
                WHERE billing_id = NEW.billing_id
                  AND is_cancelled = 0
            ) <= 0 THEN 'unpaid'
            WHEN (
                SELECT COALESCE(SUM(amount), 0)
                FROM rent_payments
                WHERE billing_id = NEW.billing_id
                  AND is_cancelled = 0
            ) >= billing_amount THEN 'paid'
            ELSE 'partial'
        END,
        updated_at = DATETIME('now', 'localtime')
    WHERE id = NEW.billing_id;
END;

-- 入金取消後に paid_amount と status を再計算するトリガー
CREATE TRIGGER IF NOT EXISTS trg_rent_billings_update_status_on_payment_cancel
    AFTER UPDATE OF is_cancelled ON rent_payments
    FOR EACH ROW
    WHEN NEW.is_cancelled = 1
BEGIN
    UPDATE rent_billings
    SET
        paid_amount = (
            SELECT COALESCE(SUM(amount), 0)
            FROM rent_payments
            WHERE billing_id = NEW.billing_id
              AND is_cancelled = 0
        ),
        status = CASE
            WHEN (
                SELECT COALESCE(SUM(amount), 0)
                FROM rent_payments
                WHERE billing_id = NEW.billing_id
                  AND is_cancelled = 0
            ) <= 0 THEN 'unpaid'
            WHEN (
                SELECT COALESCE(SUM(amount), 0)
                FROM rent_payments
                WHERE billing_id = NEW.billing_id
                  AND is_cancelled = 0
            ) >= billing_amount THEN 'paid'
            ELSE 'partial'
        END,
        updated_at = DATETIME('now', 'localtime')
    WHERE id = NEW.billing_id;
END;

-- ============================================================
--  10. rent_payments（入金記録）
--  − 家賃の実際の入金トランザクション
--  − 1請求に対して複数回の入金が可能（分割払い対応）
--  − FastAPI: POST /api/v1/rent/payments, DELETE /api/v1/rent/payments/{id}
--  − Pydantic: RentPaymentCreate, RentPaymentResponse
-- ============================================================

CREATE TABLE IF NOT EXISTS rent_payments (
    id              INTEGER        NOT NULL PRIMARY KEY AUTOINCREMENT,

    -- 家賃請求への外部キー
    billing_id      INTEGER        NOT NULL
                       REFERENCES rent_billings(id) ON UPDATE CASCADE ON DELETE RESTRICT,

    -- 入金情報
    payment_date    DATE           NOT NULL,
    amount          NUMERIC(10, 2) NOT NULL     -- 入金額
                       CHECK (amount > 0),
    payment_method  VARCHAR(20)    NOT NULL
                       CHECK (payment_method IN ('transfer', 'cash', 'other')),
    transfer_name   VARCHAR(100)   NULL,        -- 振込名義（振込の場合）
    memo            TEXT           NULL,        -- 備考

    -- 取消フラグ（v5.0 追加）
    -- 誤入力の修正は削除+再登録（修正ログを AuditLog に記録）
    is_cancelled    INTEGER        NOT NULL DEFAULT 0
                       CHECK (is_cancelled IN (0, 1)),

    -- 追記専用タイムスタンプ（修正は削除+再登録）
    created_at      DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime'))

    -- NOTE: updated_at を意図的に設けない（追記専用：修正は削除+再登録）
    -- NOTE: データ保持期間: 7年以上（所得税法 帳簿書類の保存義務）
    -- NOTE: 取消済みレコードは paid_amount 集計から除外する
);

-- rent_payments への UPDATE 禁止トリガー（追記専用）
-- 取消操作（is_cancelled=1 への UPDATE）のみ例外として許可
CREATE TRIGGER IF NOT EXISTS trg_rent_payments_restrict_update
    BEFORE UPDATE ON rent_payments
    FOR EACH ROW
    WHEN NOT (OLD.is_cancelled = 0 AND NEW.is_cancelled = 1
              AND OLD.billing_id = NEW.billing_id
              AND OLD.payment_date = NEW.payment_date
              AND OLD.amount = NEW.amount
              AND OLD.payment_method = NEW.payment_method)
BEGIN
    SELECT RAISE(ABORT, 'rent_payments の UPDATE は is_cancelled=1 への変更のみ許可されています');
END;

-- rent_payments への DELETE 禁止トリガー（会計データ保護）
CREATE TRIGGER IF NOT EXISTS trg_rent_payments_no_delete
    BEFORE DELETE ON rent_payments
    FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'rent_payments の DELETE は禁止されています（所得税法 帳簿書類の保存義務）');
END;

-- ============================================================
--  11. expenses（経費）
--  − 物件運営にかかる全経費の記録
--  − 確定申告の必要経費算出に使用する
--  − FastAPI: GET/POST/PUT /api/v1/expenses
--  − Pydantic: ExpenseCreate, ExpenseUpdate, ExpenseResponse
-- ============================================================

CREATE TABLE IF NOT EXISTS expenses (
    id               INTEGER        NOT NULL PRIMARY KEY AUTOINCREMENT,

    -- 物件への外部キー（NULL = 全物件共通経費）
    property_id      INTEGER        NULL
                        REFERENCES properties(id) ON UPDATE CASCADE ON DELETE RESTRICT,

    -- 経費情報
    expense_date     DATE           NOT NULL,
    category         VARCHAR(50)    NOT NULL
                        CHECK (category IN (
                            'depreciation',   -- 減価償却費（自動計上）
                            'repair',         -- 修繕費
                            'management_fee', -- 管理費
                            'insurance',      -- 損害保険料
                            'property_tax',   -- 租税公課（固定資産税）
                            'utilities',      -- 水道光熱費
                            'advertising',    -- 広告宣伝費
                            'loan_interest',  -- 借入金利子
                            'lease_cost',     -- 地代家賃（支払家賃）
                            'consumables',    -- 消耗品費 ★New v5.0
                            'misc'            -- 雑費
                        )),

    -- 光熱費サブタイプ（v5.0 追加: 電気代分析との連携）
    utility_type     VARCHAR(30)    NULL
                        CHECK (utility_type IS NULL OR utility_type IN (
                            'electricity',  -- 電気代（US-CONS-04 の対象）
                            'gas',          -- ガス代
                            'water',        -- 水道代
                            'other'         -- その他光熱費
                        )),

    -- 金額
    amount           NUMERIC(12, 2) NOT NULL
                        CHECK (amount > 0),
    description      TEXT           NULL,       -- 摘要

    -- 領収書（Phase 3）
    receipt_path     VARCHAR(255)   NULL,

    -- 減価償却費フラグ（自動計上分）
    is_depreciation  INTEGER        NOT NULL DEFAULT 0
                        CHECK (is_depreciation IN (0, 1)),

    -- 確定申告区分
    fiscal_year      INTEGER        NOT NULL
                        CHECK (fiscal_year BETWEEN 2000 AND 2100),

    -- 論理削除フラグ（7年保持義務） ★New v5.0
    is_active        INTEGER        NOT NULL DEFAULT 1
                        CHECK (is_active IN (0, 1)),

    -- タイムスタンプ
    created_at       DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime')),
    updated_at       DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime')),

    -- ビジネスルール: utility_type は category='utilities' の場合のみ設定可
    CHECK (utility_type IS NULL OR category = 'utilities')

    -- NOTE: データ保持期間: 7年以上（所得税法 帳簿書類の保存義務）
    -- NOTE: 取得初年度の減価償却費は月割り計算（アプリ層の utils/depreciation.py で実装）
);

-- updated_at 自動更新トリガー
CREATE TRIGGER IF NOT EXISTS trg_expenses_updated_at
    AFTER UPDATE ON expenses
    FOR EACH ROW
BEGIN
    UPDATE expenses SET updated_at = DATETIME('now', 'localtime') WHERE id = NEW.id;
END;

-- ============================================================
--  12. depreciation_schedules（減価償却スケジュール）
--  − 購入物件の減価償却計算結果
--  − 毎年の償却額と未償却残高を記録する
--  − FastAPI: GET /api/v1/properties/{id}/depreciation/schedule
--  − Pydantic: DepreciationScheduleResponse
-- ============================================================

CREATE TABLE IF NOT EXISTS depreciation_schedules (
    id                   INTEGER        NOT NULL PRIMARY KEY AUTOINCREMENT,

    -- 物件への外部キー（owned のみ）
    property_id          INTEGER        NOT NULL
                            REFERENCES properties(id) ON UPDATE CASCADE ON DELETE RESTRICT,

    -- 会計年度
    fiscal_year          INTEGER        NOT NULL
                            CHECK (fiscal_year BETWEEN 2000 AND 2100),

    -- 減価償却計算結果（定額法）
    depreciation_amount  NUMERIC(12, 2) NOT NULL  -- 年間償却費
                            CHECK (depreciation_amount > 0),
    book_value_start     NUMERIC(12, 2) NOT NULL  -- 期首帳簿価額
                            CHECK (book_value_start > 0),
    book_value_end       NUMERIC(12, 2) NOT NULL  -- 期末帳簿価額（最終年は1円）
                            CHECK (book_value_end >= 1),

    -- 最終償却年フラグ（残存1円）
    is_final_year        INTEGER        NOT NULL DEFAULT 0
                            CHECK (is_final_year IN (0, 1)),

    -- 追記専用タイムスタンプ（削除不可）
    created_at           DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime')),

    -- ビジネスルール: 同一物件の同一年度に重複スケジュールを防止
    UNIQUE (property_id, fiscal_year)

    -- NOTE: 削除不可（所得税法 連続性の確保のため）
    -- NOTE: 計算ロジック（定額法）:
    --   償却率 = 1 ÷ useful_life_years（小数点以下3位まで）
    --   年間償却費 = purchase_price（建物のみ） × 償却率
    --   取得初年度: 年間償却費 × (取得月から12月までの月数) ÷ 12
    --   最終年度: 帳簿価額が1円になるよう調整
    --   土地（land_price）は計算に含めない
);

-- depreciation_schedules への DELETE 禁止トリガー
CREATE TRIGGER IF NOT EXISTS trg_depreciation_schedules_no_delete
    BEFORE DELETE ON depreciation_schedules
    FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'depreciation_schedules の DELETE は禁止されています（所得税法）');
END;

-- ============================================================
--  13. consumable_purchases（消耗品購入報告）★ New v5.0
--  − 住人が消耗品を購入した際の報告記録
--  − 費用精算・消費ペース分析の基礎データ
--  − FastAPI: GET/POST/PUT/DELETE /api/v1/consumables/purchases
--  − Pydantic: ConsumablePurchaseCreate, ConsumablePurchaseResponse
-- ============================================================

CREATE TABLE IF NOT EXISTS consumable_purchases (
    id             INTEGER        NOT NULL PRIMARY KEY AUTOINCREMENT,

    -- 対象物件への外部キー
    property_id    INTEGER        NOT NULL
                      REFERENCES properties(id) ON UPDATE CASCADE ON DELETE RESTRICT,

    -- 品目への外部キー（NULL = フリー入力）
    item_id        INTEGER        NULL
                      REFERENCES consumable_items(id) ON UPDATE CASCADE ON DELETE SET NULL,
    item_name      VARCHAR(100)   NOT NULL,  -- 品目名（マスターまたはフリー入力）

    -- 購入者への外部キー（NULL = 管理者購入）
    tenant_id      INTEGER        NULL
                      REFERENCES tenants(id) ON UPDATE CASCADE ON DELETE SET NULL,

    -- 購入情報
    purchase_date  DATE           NOT NULL,
    amount         NUMERIC(10, 2) NOT NULL   -- 購入金額
                      CHECK (amount > 0),
    quantity       NUMERIC(8, 2)  NOT NULL DEFAULT 1  -- 数量
                      CHECK (quantity > 0),
    unit           VARCHAR(20)    NULL,      -- 単位

    -- 領収書（Phase 3）
    receipt_path   VARCHAR(255)   NULL,

    -- 備考
    memo           TEXT           NULL,

    -- 精算フラグ
    reimbursed     INTEGER        NOT NULL DEFAULT 0   -- 1=精算済み
                      CHECK (reimbursed IN (0, 1)),

    -- タイムスタンプ
    created_at     DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime')),
    updated_at     DATETIME       NOT NULL DEFAULT (DATETIME('now', 'localtime'))

    -- NOTE: item_id が NULL の場合は item_name にフリーテキストを使用する
    -- NOTE: item_id が設定されている場合は ConsumableItem.name から item_name を自動設定する
    -- NOTE: 消費ペース分析は property_id + item_id（または item_name）ごとに集計する
);

-- updated_at 自動更新トリガー
CREATE TRIGGER IF NOT EXISTS trg_consumable_purchases_updated_at
    AFTER UPDATE ON consumable_purchases
    FOR EACH ROW
BEGIN
    UPDATE consumable_purchases SET updated_at = DATETIME('now', 'localtime') WHERE id = NEW.id;
END;

-- ============================================================
--  14. consumable_alerts（消耗品在庫切れアラート）★ New v5.0
--  − 住人からの在庫切れ通知
--  − 管理者が迅速に対応できるよう記録する
--  − FastAPI: GET/POST /api/v1/consumables/alerts
--  − FastAPI: PATCH /api/v1/consumables/alerts/{id}/resolve
--  − Pydantic: ConsumableAlertCreate, ConsumableAlertResponse
-- ============================================================

CREATE TABLE IF NOT EXISTS consumable_alerts (
    id                      INTEGER     NOT NULL PRIMARY KEY AUTOINCREMENT,

    -- 対象物件への外部キー
    property_id             INTEGER     NOT NULL
                               REFERENCES properties(id) ON UPDATE CASCADE ON DELETE RESTRICT,

    -- 品目への外部キー（NULL = フリー入力）
    item_id                 INTEGER     NULL
                               REFERENCES consumable_items(id) ON UPDATE CASCADE ON DELETE SET NULL,
    item_name               VARCHAR(100) NOT NULL,  -- 品目名

    -- 通知した住人への外部キー（NULL = 管理者）
    reported_by_tenant_id   INTEGER     NULL
                               REFERENCES tenants(id) ON UPDATE CASCADE ON DELETE SET NULL,

    -- アラート情報
    urgency                 VARCHAR(20) NOT NULL DEFAULT 'normal'
                               CHECK (urgency IN ('normal', 'urgent')),
    status                  VARCHAR(20) NOT NULL DEFAULT 'open'
                               CHECK (status IN ('open', 'resolved')),
    resolved_at             DATETIME    NULL,       -- 対応済みマーク日時

    -- 備考
    memo                    TEXT        NULL,

    -- タイムスタンプ
    created_at              DATETIME    NOT NULL DEFAULT (DATETIME('now', 'localtime')),
    updated_at              DATETIME    NOT NULL DEFAULT (DATETIME('now', 'localtime'))

    -- NOTE: status = 'open' のアラートはダッシュボードに件数バッジとして表示する
    -- NOTE: urgency = 'urgent' は特別な強調表示で管理者に通知する
    -- NOTE: PATCH /api/v1/consumables/alerts/{id}/resolve で対応済みにする
);

-- updated_at 自動更新トリガー
CREATE TRIGGER IF NOT EXISTS trg_consumable_alerts_updated_at
    AFTER UPDATE ON consumable_alerts
    FOR EACH ROW
BEGIN
    UPDATE consumable_alerts SET updated_at = DATETIME('now', 'localtime') WHERE id = NEW.id;
END;

-- ============================================================
--  初期データ投入
-- ============================================================

-- 管理人アカウント（初期パスワードは別途設定が必要）
-- password_hash は起動時に環境変数 ADMIN_PASSWORD から bcrypt で生成する
-- INSERT OR IGNORE INTO admin_users (id, username, password_hash)
-- VALUES (1, 'admin', '$2b$12$placeholder_hash_replace_on_first_boot');

-- ============================================================
--  ビュー定義（よく使うクエリの簡略化）
-- ============================================================

-- 在籍中住人の現在の入居情報ビュー
CREATE VIEW IF NOT EXISTS v_active_leases AS
SELECT
    l.id              AS lease_id,
    l.tenant_id,
    l.room_id,
    l.move_in_date,
    l.monthly_rent,
    l.bed_number,
    t.full_name,
    t.full_name_kana,
    t.phone,
    t.email,
    t.status          AS tenant_status,
    r.room_number,
    r.room_type,
    r.bed_count,
    r.status          AS room_status,
    p.id              AS property_id,
    p.name            AS property_name
FROM leases l
JOIN tenants t ON t.id = l.tenant_id
JOIN rooms   r ON r.id = l.room_id
JOIN properties p ON p.id = r.property_id
WHERE l.is_active = 1;

-- ドミトリー部屋の空きベッド数ビュー
CREATE VIEW IF NOT EXISTS v_dormitory_occupancy AS
SELECT
    r.id              AS room_id,
    r.property_id,
    r.room_number,
    r.bed_count,
    COUNT(l.id)       AS occupied_beds,
    r.bed_count - COUNT(l.id) AS vacant_beds,
    ROUND(
        CAST(COUNT(l.id) AS REAL) / r.bed_count * 100, 1
    )                 AS occupancy_rate_pct
FROM rooms r
LEFT JOIN leases l ON l.room_id = r.id AND l.is_active = 1
WHERE r.room_type = 'dormitory'
  AND r.is_active = 1
GROUP BY r.id;

-- 未入金請求ビュー（ダッシュボードアラート用）
CREATE VIEW IF NOT EXISTS v_unpaid_billings AS
SELECT
    rb.id             AS billing_id,
    rb.lease_id,
    rb.billing_year,
    rb.billing_month,
    rb.billing_amount,
    rb.paid_amount,
    rb.billing_amount - rb.paid_amount AS remaining_amount,
    rb.due_date,
    rb.status,
    l.tenant_id,
    t.full_name,
    t.full_name_kana,
    r.room_number,
    p.name            AS property_name,
    CAST((JULIANDAY('now') - JULIANDAY(rb.due_date)) AS INTEGER) AS overdue_days
FROM rent_billings rb
JOIN leases l      ON l.id  = rb.lease_id
JOIN tenants t     ON t.id  = l.tenant_id
JOIN rooms r       ON r.id  = l.room_id
JOIN properties p  ON p.id  = r.property_id
WHERE rb.status IN ('unpaid', 'partial')
ORDER BY rb.due_date ASC;

-- 年次財務サマリービュー
CREATE VIEW IF NOT EXISTS v_annual_finance_summary AS
SELECT
    fiscal_year,
    property_id,
    SUM(CASE WHEN category = 'depreciation'   THEN amount ELSE 0 END) AS depreciation_total,
    SUM(CASE WHEN category = 'repair'         THEN amount ELSE 0 END) AS repair_total,
    SUM(CASE WHEN category = 'management_fee' THEN amount ELSE 0 END) AS management_fee_total,
    SUM(CASE WHEN category = 'insurance'      THEN amount ELSE 0 END) AS insurance_total,
    SUM(CASE WHEN category = 'property_tax'   THEN amount ELSE 0 END) AS property_tax_total,
    SUM(CASE WHEN category = 'utilities'      THEN amount ELSE 0 END) AS utilities_total,
    SUM(CASE WHEN category = 'advertising'    THEN amount ELSE 0 END) AS advertising_total,
    SUM(CASE WHEN category = 'loan_interest'  THEN amount ELSE 0 END) AS loan_interest_total,
    SUM(CASE WHEN category = 'lease_cost'     THEN amount ELSE 0 END) AS lease_cost_total,
    SUM(CASE WHEN category = 'consumables'    THEN amount ELSE 0 END) AS consumables_total,
    SUM(CASE WHEN category = 'misc'           THEN amount ELSE 0 END) AS misc_total,
    SUM(amount) AS total_expenses
FROM expenses
WHERE is_active = 1
GROUP BY fiscal_year, property_id;
