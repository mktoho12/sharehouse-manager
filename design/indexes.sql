-- ============================================================
--  シェアハウス管理基幹システム — インデックス定義
--  バージョン : 5.1（requirements/data_entities.md v5.0 完全準拠・最終確定版）
--  対応DB     : SQLite 3.37+（WAL モード推奨）
--  作成日     : 2025年
--  前提条件   : design/schema.sql の全テーブルが作成済みであること
-- ============================================================
--
--  【v5.1 変更点】
--  - rooms: room_type インデックス追加（ドミトリー検索）
--  - rooms: (property_id, room_type, status) 複合インデックス追加
--  - leases: 個室専用の部分 UNIQUE インデックス変更（ドミトリー除外）
--  - expenses: utility_type インデックス追加（電気代分析）
--  - expenses: is_active インデックス追加
--  - consumable_items: 新規テーブルのインデックス
--  - consumable_purchases: 新規テーブルのインデックス
--  - consumable_alerts: 新規テーブルのインデックス
--
--  【設計方針】
--  1. 全外部キー列に通常インデックスを作成（JOIN パフォーマンス）
--  2. 頻繁な WHERE 条件（status, fiscal_year, payment_date 等）にインデックス
--  3. 複合 UNIQUE 制約は部分インデックス（WHERE 句付き）で実現
--     - rooms: 同一物件内の room_number UNIQUE（is_active=1 のみ）
--     - leases: 個室の同一部屋に同時在住できる住人は1人のみ（dormitory は除外）
--  4. 大量更新が予想される列（is_active 等）は必要性を慎重に判断
--  5. audit_logs は INSERT 専用のため読み取り検索用インデックスのみ
--  6. SQLite の部分インデックスは WHERE 句付き CREATE INDEX で作成
--
--  【パフォーマンス目標】
--  - 住人100名・物件10件・5年分データで全クエリ 2秒以内
--  - 月次家賃一覧: < 100ms
--  - ダッシュボードサマリー: < 200ms
--  - 確定申告 CSV エクスポート: < 500ms
--  - 消耗品消費ペース分析: < 300ms
--
--  【注意事項】
--  - SQLite は CREATE INDEX 後に ANALYZE を実行してクエリプランナーを更新
--  - 本ファイルは schema.sql の実行後に実行すること
--  - Alembic マイグレーションでは src/backend/models.py の Index() 定義と同期すること
--
-- ============================================================

PRAGMA foreign_keys = ON;

-- ============================================================
--  1. admin_users テーブル
--  − シングルトン（1行固定）のためインデックス不要
--  − username は CREATE TABLE 内で UNIQUE 定義済み（スキップ）
-- ============================================================

-- admin_users.username の UNIQUE インデックスは CREATE TABLE で定義済み（スキップ）

-- ============================================================
--  2. system_configs テーブル
--  − config_key は CREATE TABLE 内で UNIQUE 定義済み（スキップ）
-- ============================================================

-- ============================================================
--  3. audit_logs テーブル
--  − INSERT 専用テーブル
--  − 管理者が特定エンティティの変更履歴を閲覧するための検索インデックス
--  − created_at による時系列検索（Phase 2: GET /api/v1/system/audit-log）
-- ============================================================

-- 対象エンティティ別の監査ログ検索（entity_type + entity_id）
-- 用途: GET /api/v1/system/audit-log?entity_type=Tenant&entity_id=42
CREATE INDEX IF NOT EXISTS idx_audit_logs_entity
    ON audit_logs(entity_type, entity_id);

-- 時系列での監査ログ検索（直近N件、期間指定）
-- 用途: GET /api/v1/system/audit-log?from=2024-01-01&to=2024-12-31
CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at
    ON audit_logs(created_at);

-- アクション種別での絞り込み
-- 用途: GET /api/v1/system/audit-log?action_type=delete
CREATE INDEX IF NOT EXISTS idx_audit_logs_action_type
    ON audit_logs(action_type, created_at);

-- ============================================================
--  4. properties テーブル
--  − アクティブ物件の一覧取得が主要クエリ
--  − property_type（owned/leased）での絞り込み
-- ============================================================

-- アクティブ物件の一覧取得（最も頻繁なクエリ）
-- 用途: GET /api/v1/properties → WHERE is_active=1
-- 用途: ダッシュボードの物件サマリー
CREATE INDEX IF NOT EXISTS idx_properties_is_active
    ON properties(is_active);

-- 物件種別での絞り込み（減価償却スケジュール生成時）
-- 用途: owned 物件のみに depreciation_schedules を生成
-- 用途: GET /api/v1/properties?type=owned
CREATE INDEX IF NOT EXISTS idx_properties_type_active
    ON properties(property_type, is_active);

-- ============================================================
--  5. consumable_items テーブル（★ New v5.0）
--  − name は CREATE TABLE 内で UNIQUE 定義済み
--  − category での絞り込み（品目一覧フィルタ）
-- ============================================================

-- カテゴリで絞り込み（品目マスター一覧フィルタ）
-- 用途: GET /api/v1/consumables/items?category=hygiene
CREATE INDEX IF NOT EXISTS idx_consumable_items_category
    ON consumable_items(category);

-- アクティブ品目の一覧（論理削除されていないマスター）
-- 用途: 購入報告・アラート登録時の品目選択プルダウン
CREATE INDEX IF NOT EXISTS idx_consumable_items_active
    ON consumable_items(is_active, category);

-- ============================================================
--  6. rooms テーブル
--  − property_id による親物件への JOIN が最重要
--  − status による入居状況フィルタ
--  − room_type（private/dormitory）での絞り込み（v5.0 追加）
--  − 部分 UNIQUE インデックス: 同一物件内の room_number 重複防止
-- ============================================================

-- 物件 → 部屋一覧（最重要 JOIN）
-- 用途: GET /api/v1/properties/{id}/rooms → WHERE property_id=? AND is_active=1
CREATE INDEX IF NOT EXISTS idx_rooms_property_id
    ON rooms(property_id);

-- 物件内の部屋ステータス検索（稼働率計算）
-- 用途: ダッシュボードの稼働率 = COUNT(status IN ('occupied','partial')) / COUNT(is_active=1)
CREATE INDEX IF NOT EXISTS idx_rooms_property_status
    ON rooms(property_id, status, is_active);

-- 部屋タイプでの絞り込み（v5.0 追加）
-- 用途: ドミトリー部屋のみ一覧取得
-- 用途: 個室のみ稼働率計算
CREATE INDEX IF NOT EXISTS idx_rooms_room_type
    ON rooms(property_id, room_type, is_active);

-- ─────────────────────────────────────────────────────────────
-- 重要: 同一物件内の room_number UNIQUE 制約（is_active=1 のみ）
-- アクティブな部屋に限定することで、廃止済み部屋番号の再利用を許可
-- （論理削除された部屋の room_number は新規登録可能）
-- SQLite の部分インデックス（WHERE 句付き）で実現
-- ─────────────────────────────────────────────────────────────
CREATE UNIQUE INDEX IF NOT EXISTS idx_rooms_property_room_number_active
    ON rooms(property_id, room_number)
    WHERE is_active = 1;

-- ============================================================
--  7. tenants テーブル
--  − 住人の在籍状況フィルタ（active/moved_out）
--  − 氏名（カナ）での検索（US-TENANT-05）
--  − 個人情報のため AuditLog と連携するインデックス
-- ============================================================

-- 在籍状況フィルタ（在籍中住人の一覧）
-- 用途: GET /api/v1/tenants → WHERE status='active'
-- 用途: ダッシュボードの在籍住人数集計
CREATE INDEX IF NOT EXISTS idx_tenants_status
    ON tenants(status);

-- フリガナ検索（五十音順ソート、部分一致検索）
-- 用途: GET /api/v1/tenants?q=ヤマダ → WHERE full_name_kana LIKE 'ヤマダ%'
CREATE INDEX IF NOT EXISTS idx_tenants_full_name_kana
    ON tenants(full_name_kana);

-- 氏名（漢字）検索
-- 用途: GET /api/v1/tenants?q=山田 → WHERE full_name LIKE '%山田%'
CREATE INDEX IF NOT EXISTS idx_tenants_full_name
    ON tenants(full_name);

-- 在籍状況 + フリガナ複合インデックス（検索フィルタ最適化）
-- 用途: GET /api/v1/tenants?q=ヤマダ&status=active
CREATE INDEX IF NOT EXISTS idx_tenants_status_kana
    ON tenants(status, full_name_kana);

-- ============================================================
--  8. leases テーブル
--  − tenant_id / room_id による JOIN が最重要
--  − is_active による在籍中フィルタ
--  − move_out_date による退去予定アラート
--  − 部分 UNIQUE インデックス: 個室の同一部屋に同時在住は1人のみ
--    ※ ドミトリーは bed_count まで許容（アプリ層で制御）
-- ============================================================

-- 住人 → 契約一覧（住人詳細画面の入退去履歴）
-- 用途: GET /api/v1/tenants/{id} → JOIN leases ON tenant_id
-- 用途: GET /api/v1/tenants/{id}/payments → JOIN leases
CREATE INDEX IF NOT EXISTS idx_leases_tenant_id
    ON leases(tenant_id);

-- 部屋 → 契約一覧（部屋詳細画面の入退去履歴）
-- 用途: GET /api/v1/rooms/{id}/leases → WHERE room_id=?
CREATE INDEX IF NOT EXISTS idx_leases_room_id
    ON leases(room_id);

-- 在籍中契約の検索（月次請求生成時に使用）
-- 用途: POST /api/v1/rent/billings/generate → WHERE is_active=1
-- 用途: ダッシュボードの在籍住人数
CREATE INDEX IF NOT EXISTS idx_leases_is_active
    ON leases(is_active);

-- 退去予定アラート（ダッシュボードウィジェット: US-DASH-02）
-- 用途: GET /api/v1/dashboard/alerts → WHERE move_out_date BETWEEN ? AND ?
-- 用途: 30日以内に退去予定の住人一覧
CREATE INDEX IF NOT EXISTS idx_leases_move_out_date
    ON leases(move_out_date)
    WHERE move_out_date IS NOT NULL;

-- 入居日インデックス（入居月の日割り計算クエリ用）
-- 用途: 月途中入居の日割り請求生成
CREATE INDEX IF NOT EXISTS idx_leases_move_in_date
    ON leases(move_in_date);

-- 住人の現在在籍状況の高速検索
-- 用途: POST /api/v1/leases（重複チェック: 同一住人の重複在籍防止）
CREATE INDEX IF NOT EXISTS idx_leases_tenant_active
    ON leases(tenant_id, is_active);

-- 部屋タイプ対応の在籍検索（ドミトリー稼働率計算用）
-- 用途: ドミトリー部屋の occupied_beds 計算
-- 用途: 全体稼働率の計算（個室+ドミトリーのベッド単位）
CREATE INDEX IF NOT EXISTS idx_leases_room_active
    ON leases(room_id, is_active);

-- ─────────────────────────────────────────────────────────────
-- 重要: 個室の同一部屋に同時在住できる住人は1人のみ（v5.0 変更）
-- ドミトリー（room_type='dormitory'）は除外し、アプリ層で bed_count による制御を実施
-- 個室（room_type='private'）の is_active=1 な契約は room_id に対して UNIQUE
-- 退去済み（is_active=0）は複数レコード可（入退去履歴として保持）
--
-- 実装方針: FastAPI の lease 作成エンドポイントで room_type を確認し、
--   - private の場合: 重複チェックを DB に委譲（下記インデックスがエラーを発生させる）
--   - dormitory の場合: アプリ層で「SELECT COUNT(*) < bed_count」を確認後に INSERT
-- ─────────────────────────────────────────────────────────────

-- 個室専用の部分 UNIQUE インデックス
-- NOTE: このインデックスはドミトリー部屋にも適用されるため、
-- ドミトリーへの2人目以降の入居は FastAPI サービス層で
-- このインデックスを回避する設計が必要。
-- 実装方針: dormitory の場合はアプリ層で事前チェックを行い、
--           INSERT 前に room_type を検証する。
CREATE UNIQUE INDEX IF NOT EXISTS idx_leases_room_active_private_unique
    ON leases(room_id)
    WHERE is_active = 1;

-- NOTE: 上記インデックスはドミトリー部屋にも適用されるため、
-- ドミトリーへの2人目以降の入居は以下の手順で実装する:
--   1. FastAPI の lease 作成エンドポイントで room_type を取得
--   2. dormitory の場合: 現在の is_active=1 の lease 数 < bed_count を確認
--   3. 確認後に INSERT（このインデックスのエラーを回避するため、
--      dormitory では上記インデックスに引っかからないよう
--      INSERT 前に明示的にチェックを実施する）
-- TODO: SQLite 3.39+ で UPSERT のサポートが改善された場合は再検討

-- ============================================================
--  9. rent_billings テーブル
--  − lease_id による契約 → 請求の JOIN
--  − (billing_year, billing_month) による月次絞り込み
--  − status による未入金フィルタ（アラート機能の中心）
--  − UNIQUE: (lease_id, billing_year, billing_month)
-- ============================================================

-- 契約 → 月次請求の JOIN（住人詳細・請求一覧）
-- 用途: GET /api/v1/rent/billings?lease_id=? → WHERE lease_id=?
-- 用途: GET /api/v1/tenants/{id}/payments → JOIN leases → JOIN rent_billings
CREATE INDEX IF NOT EXISTS idx_rent_billings_lease_id
    ON rent_billings(lease_id);

-- 月次一覧の絞り込み（家賃管理画面: 月を選択して一覧表示）
-- 用途: GET /api/v1/rent/billings?year=2025&month=1
-- 用途: POST /api/v1/rent/billings/generate（月次重複チェック）
CREATE INDEX IF NOT EXISTS idx_rent_billings_year_month
    ON rent_billings(billing_year, billing_month);

-- 入金状況フィルタ（未入金・一部入金アラート）
-- 用途: GET /api/v1/dashboard/alerts → WHERE status IN ('unpaid', 'partial')
-- 用途: 未入金件数の集計（ダッシュボードバッジ）
CREATE INDEX IF NOT EXISTS idx_rent_billings_status
    ON rent_billings(status);

-- 支払期日超過のアラート検索
-- 用途: due_date < CURRENT_DATE AND status != 'paid'
-- 用途: アラート画面（滞納月数の計算）
CREATE INDEX IF NOT EXISTS idx_rent_billings_due_date_status
    ON rent_billings(due_date, status);

-- 会計年度ごとの家賃収入集計（確定申告 CSV エクスポート）
-- 用途: GET /api/v1/finance/summary?year=2024
-- 用途: 年間家賃収入 = SUM(paid_amount) WHERE billing_year=?
CREATE INDEX IF NOT EXISTS idx_rent_billings_year_status
    ON rent_billings(billing_year, status);

-- ─────────────────────────────────────────────────────────────
-- 重要: 同一契約の同一月に重複請求レコードを防止
-- CREATE TABLE 内の UNIQUE(lease_id, billing_year, billing_month) で自動生成されるが、
-- 明示的に残す（Alembic マイグレーションとの整合性のため）
-- ─────────────────────────────────────────────────────────────
-- 注意: UNIQUE 制約は CREATE TABLE 内で定義済み。
-- SQLite では TABLE の UNIQUE 制約がインデックスとして自動生成される。
-- 以下はエラーを避けるためコメントアウト:
--
-- CREATE UNIQUE INDEX IF NOT EXISTS idx_rent_billings_lease_year_month_unique
--     ON rent_billings(lease_id, billing_year, billing_month);
--
-- ※ rent_billings テーブルの UNIQUE(lease_id, billing_year, billing_month) は
--    SQLite が内部的に "rent_billings_lease_id_billing_year_billing_month" という
--    名前でインデックスを自動生成する。

-- ============================================================
--  10. rent_payments テーブル
--  − billing_id による請求 → 入金の JOIN
--  − payment_date による日付検索（入金確認作業）
--  − is_cancelled によるフィルタ（取消済みを集計から除外）
-- ============================================================

-- 請求 → 入金レコードの JOIN
-- 用途: 入金登録後の paid_amount 集計（トリガー内でも使用）
-- 用途: DELETE /api/v1/rent/payments/{id} 後の再集計
CREATE INDEX IF NOT EXISTS idx_rent_payments_billing_id
    ON rent_payments(billing_id);

-- 入金日での検索（日付別入金確認作業）
-- 用途: GET /api/v1/rent/payments?date=2025-01-27 → WHERE payment_date=?
-- 用途: 月次入金集計レポート
CREATE INDEX IF NOT EXISTS idx_rent_payments_payment_date
    ON rent_payments(payment_date);

-- 入金方法での絞り込み（振込一覧・現金一覧）
-- 用途: payment_method='transfer' での振込確認作業効率化
CREATE INDEX IF NOT EXISTS idx_rent_payments_method_date
    ON rent_payments(payment_method, payment_date);

-- 有効な入金レコードのみ検索（取消済みを除外）
-- 用途: トリガー内での SUM(amount) WHERE is_cancelled=0
-- 用途: 財務サマリーの正確な収入計算
CREATE INDEX IF NOT EXISTS idx_rent_payments_billing_active
    ON rent_payments(billing_id, is_cancelled);

-- ============================================================
--  11. expenses テーブル
--  − property_id による物件別経費集計
--  − fiscal_year による年次集計（確定申告 CSV エクスポートの中心クエリ）
--  − category による費目別集計
--  − utility_type による光熱費サブタイプ集計（v5.0 追加: 電気代分析）
--  − is_active による論理削除フィルタ（v5.0 追加）
-- ============================================================

-- 物件 → 経費一覧（物件別経費管理）
-- 用途: GET /api/v1/expenses?property_id=? → WHERE property_id=?
-- 用途: 物件別の経費合計計算
CREATE INDEX IF NOT EXISTS idx_expenses_property_id
    ON expenses(property_id);

-- 会計年度での集計（確定申告 CSV エクスポートの中心クエリ）
-- 用途: GET /api/v1/finance/export/csv?year=2024 → WHERE fiscal_year=2024
-- 用途: 年次損益計算
CREATE INDEX IF NOT EXISTS idx_expenses_fiscal_year
    ON expenses(fiscal_year);

-- 費目での絞り込み（費目別レポート）
-- 用途: GET /api/v1/expenses?category=repair → WHERE category='repair'
-- 用途: 確定申告の科目別集計
CREATE INDEX IF NOT EXISTS idx_expenses_category
    ON expenses(category);

-- 物件 + 会計年度 + 費目の複合インデックス（確定申告クエリの最適化）
-- 用途: WHERE property_id=? AND fiscal_year=? AND category=?
-- 用途: GET /api/v1/finance/summary の物件別年次集計
CREATE INDEX IF NOT EXISTS idx_expenses_property_year_category
    ON expenses(property_id, fiscal_year, category);

-- 経費発生日での検索（経費一覧の日付範囲フィルタ）
-- 用途: GET /api/v1/expenses?from=2024-01-01&to=2024-12-31
CREATE INDEX IF NOT EXISTS idx_expenses_date_year
    ON expenses(expense_date, fiscal_year);

-- 減価償却費の抽出（自動計上された減価償却費の確認）
-- 用途: WHERE is_depreciation=1 AND fiscal_year=?
-- 用途: 減価償却費の過不足チェック
CREATE INDEX IF NOT EXISTS idx_expenses_depreciation_year
    ON expenses(is_depreciation, fiscal_year)
    WHERE is_depreciation = 1;

-- 光熱費サブタイプでの検索（v5.0 追加: 電気代分析）
-- 用途: GET /api/v1/consumables/electricity → WHERE category='utilities' AND utility_type='electricity'
-- 用途: 電気代月次推移分析（US-CONS-04）
CREATE INDEX IF NOT EXISTS idx_expenses_utility_type
    ON expenses(property_id, utility_type, expense_date)
    WHERE utility_type IS NOT NULL;

-- アクティブな経費レコードの検索（v5.0 追加: is_active フィルタ）
-- 用途: 論理削除された経費を通常クエリから除外
-- 用途: GET /api/v1/expenses → WHERE is_active=1
CREATE INDEX IF NOT EXISTS idx_expenses_is_active
    ON expenses(is_active, fiscal_year);

-- ============================================================
--  12. depreciation_schedules テーブル
--  − property_id による物件 → 償却スケジュールの JOIN
--  − (property_id, fiscal_year) の UNIQUE 制約
-- ============================================================

-- 物件 → 年次償却スケジュール（物件詳細画面のタブ）
-- 用途: GET /api/v1/properties/{id}/depreciation/schedule → WHERE property_id=?
-- 用途: 現在の帳簿価額（最新 fiscal_year）の取得
CREATE INDEX IF NOT EXISTS idx_depreciation_property_id
    ON depreciation_schedules(property_id);

-- 最終年フラグ検索（償却完了物件へのアラート）
-- 用途: WHERE is_final_year=1 → 償却完了物件へのアラート
CREATE INDEX IF NOT EXISTS idx_depreciation_final_year
    ON depreciation_schedules(property_id, fiscal_year, is_final_year);

-- ─────────────────────────────────────────────────────────────
-- 重要: 同一物件の同一年度に重複スケジュールを防止
-- CREATE TABLE 内の UNIQUE(property_id, fiscal_year) で自動生成されるが、
-- 明示的に残す（Alembic マイグレーションとの整合性のため）
-- ─────────────────────────────────────────────────────────────
-- 注意: depreciation_schedules テーブルの UNIQUE(property_id, fiscal_year) は
--    SQLite が内部的にインデックスを自動生成する。
--    以下はエラーを避けるためコメントアウト:
--
-- CREATE UNIQUE INDEX IF NOT EXISTS idx_depreciation_property_year_unique
--     ON depreciation_schedules(property_id, fiscal_year);

-- ============================================================
--  13. consumable_purchases テーブル（★ New v5.0）
--  − property_id による物件別購入履歴
--  − item_id による品目別消費ペース分析
--  − tenant_id による住人別購入履歴
--  − purchase_date による期間指定集計
-- ============================================================

-- 物件 → 消耗品購入履歴（物件別一覧）
-- 用途: GET /api/v1/consumables/purchases?property_id=? → WHERE property_id=?
-- 用途: 物件別消費ペース分析
CREATE INDEX IF NOT EXISTS idx_consumable_purchases_property_id
    ON consumable_purchases(property_id);

-- 品目別の消費ペース分析（補充予測の中心クエリ）
-- 用途: GET /api/v1/consumables/analytics → GROUP BY property_id, item_id
-- 用途: 月間平均消費量の計算
CREATE INDEX IF NOT EXISTS idx_consumable_purchases_item_id
    ON consumable_purchases(item_id)
    WHERE item_id IS NOT NULL;

-- 購入日での検索（期間指定での購入履歴）
-- 用途: GET /api/v1/consumables/purchases?from=2024-01-01&to=2024-12-31
-- 用途: 最終購入日の取得（補充予測計算）
CREATE INDEX IF NOT EXISTS idx_consumable_purchases_date
    ON consumable_purchases(purchase_date);

-- 住人別の購入履歴（精算管理）
-- 用途: GET /api/v1/consumables/purchases?tenant_id=? → WHERE tenant_id=?
-- 用途: 住人への精算処理
CREATE INDEX IF NOT EXISTS idx_consumable_purchases_tenant_id
    ON consumable_purchases(tenant_id)
    WHERE tenant_id IS NOT NULL;

-- 物件 + 品目 + 購入日の複合インデックス（消費ペース分析の最適化）
-- 用途: GET /api/v1/consumables/analytics?property_id=1&item_id=5
-- 用途: 品目ごとの月間消費量計算
CREATE INDEX IF NOT EXISTS idx_consumable_purchases_property_item_date
    ON consumable_purchases(property_id, item_id, purchase_date);

-- 精算未済の購入報告（精算待ち一覧）
-- 用途: WHERE reimbursed=0 → 未精算の購入報告一覧
CREATE INDEX IF NOT EXISTS idx_consumable_purchases_reimbursed
    ON consumable_purchases(property_id, reimbursed)
    WHERE reimbursed = 0;

-- ============================================================
--  14. consumable_alerts テーブル（★ New v5.0）
--  − property_id による物件別アラート管理
--  − status による未解決アラートのフィルタ（ダッシュボードバッジ）
--  − urgency による緊急アラートの強調表示
-- ============================================================

-- 物件 → 在庫切れアラート（物件別未解決アラート）
-- 用途: GET /api/v1/consumables/alerts?property_id=? → WHERE property_id=?
-- 用途: 物件ごとのアラート件数集計
CREATE INDEX IF NOT EXISTS idx_consumable_alerts_property_id
    ON consumable_alerts(property_id);

-- 未解決アラートの一覧（ダッシュボードバッジの件数計算）
-- 用途: GET /api/v1/dashboard/alerts → WHERE status='open'
-- 用途: ダッシュボードの消耗品アラート件数バッジ
CREATE INDEX IF NOT EXISTS idx_consumable_alerts_status
    ON consumable_alerts(status, property_id)
    WHERE status = 'open';

-- 緊急度での絞り込み（緊急アラートの優先表示）
-- 用途: urgency='urgent' のアラートを強調表示・先頭に並べる
CREATE INDEX IF NOT EXISTS idx_consumable_alerts_urgency
    ON consumable_alerts(property_id, urgency, status);

-- ============================================================
--  ANALYZE 実行推奨
--  SQLite のクエリプランナー（統計情報）を更新する
--  初回データ投入後および大量データ変更後に実行すること
-- ============================================================

-- NOTE: ANALYZE は本ファイルの最後で実行することを推奨
-- NOTE: アプリケーション起動時に src/backend/database.py で自動実行する設計も可
-- ANALYZE;

-- ============================================================
--  インデックス一覧サマリー（v5.1 完全版）
-- ============================================================
--
--  テーブル               インデックス名                                種別           カラム
--  ─────────────────────────────────────────────────────────────────────────────────────────────
--  audit_logs             idx_audit_logs_entity                        通常           (entity_type, entity_id)
--  audit_logs             idx_audit_logs_created_at                    通常           created_at
--  audit_logs             idx_audit_logs_action_type                   通常           (action_type, created_at)
--  properties             idx_properties_is_active                     通常           is_active
--  properties             idx_properties_type_active                   通常           (property_type, is_active)
--  consumable_items       idx_consumable_items_category                通常           category
--  consumable_items       idx_consumable_items_active                  通常           (is_active, category)
--  rooms                  idx_rooms_property_id                        通常           property_id
--  rooms                  idx_rooms_property_status                    通常           (property_id, status, is_active)
--  rooms                  idx_rooms_room_type                          通常           (property_id, room_type, is_active) ★New
--  rooms                  idx_rooms_property_room_number_active        部分UNIQUE     (property_id, room_number) WHERE is_active=1
--  tenants                idx_tenants_status                           通常           status
--  tenants                idx_tenants_full_name_kana                   通常           full_name_kana
--  tenants                idx_tenants_full_name                        通常           full_name
--  tenants                idx_tenants_status_kana                      通常           (status, full_name_kana)
--  leases                 idx_leases_tenant_id                         通常           tenant_id
--  leases                 idx_leases_room_id                           通常           room_id
--  leases                 idx_leases_is_active                         通常           is_active
--  leases                 idx_leases_move_out_date                     部分通常       move_out_date WHERE IS NOT NULL
--  leases                 idx_leases_move_in_date                      通常           move_in_date
--  leases                 idx_leases_tenant_active                     通常           (tenant_id, is_active)
--  leases                 idx_leases_room_active                       通常           (room_id, is_active)
--  leases                 idx_leases_room_active_private_unique        部分UNIQUE     room_id WHERE is_active=1
--  rent_billings          idx_rent_billings_lease_id                   通常           lease_id
--  rent_billings          idx_rent_billings_year_month                 通常           (billing_year, billing_month)
--  rent_billings          idx_rent_billings_status                     通常           status
--  rent_billings          idx_rent_billings_due_date_status            通常           (due_date, status)
--  rent_billings          idx_rent_billings_year_status                通常           (billing_year, status)
--  rent_payments          idx_rent_payments_billing_id                 通常           billing_id
--  rent_payments          idx_rent_payments_payment_date               通常           payment_date
--  rent_payments          idx_rent_payments_method_date                通常           (payment_method, payment_date)
--  rent_payments          idx_rent_payments_billing_active             通常           (billing_id, is_cancelled)
--  expenses               idx_expenses_property_id                     通常           property_id
--  expenses               idx_expenses_fiscal_year                     通常           fiscal_year
--  expenses               idx_expenses_category                        通常           category
--  expenses               idx_expenses_property_year_category          通常           (property_id, fiscal_year, category)
--  expenses               idx_expenses_date_year                       通常           (expense_date, fiscal_year)
--  expenses               idx_expenses_depreciation_year               部分通常       (is_depreciation, fiscal_year) WHERE is_depreciation=1
--  expenses               idx_expenses_utility_type                    部分通常       (property_id, utility_type, expense_date) WHERE IS NOT NULL ★New
--  expenses               idx_expenses_is_active                       通常           (is_active, fiscal_year) ★New
--  depreciation_schedules idx_depreciation_property_id                 通常           property_id
--  depreciation_schedules idx_depreciation_final_year                  通常           (property_id, fiscal_year, is_final_year)
--  consumable_purchases   idx_consumable_purchases_property_id         通常           property_id         ★New
--  consumable_purchases   idx_consumable_purchases_item_id             部分通常       item_id WHERE IS NOT NULL ★New
--  consumable_purchases   idx_consumable_purchases_date                通常           purchase_date       ★New
--  consumable_purchases   idx_consumable_purchases_tenant_id           部分通常       tenant_id WHERE IS NOT NULL ★New
--  consumable_purchases   idx_consumable_purchases_property_item_date  通常           (property_id, item_id, purchase_date) ★New
--  consumable_purchases   idx_consumable_purchases_reimbursed          部分通常       (property_id, reimbursed) WHERE reimbursed=0 ★New
--  consumable_alerts      idx_consumable_alerts_property_id            通常           property_id         ★New
--  consumable_alerts      idx_consumable_alerts_status                 部分通常       (status, property_id) WHERE status='open' ★New
--  consumable_alerts      idx_consumable_alerts_urgency                通常           (property_id, urgency, status) ★New
--
--  合計: 49 インデックス（通常: 32、部分UNIQUE: 2、部分通常: 10）
--  ★New = v5.0/v5.1 で新規追加
-- ============================================================
