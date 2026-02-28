# 機能一覧と優先度

**システム名**: シェアハウス管理基幹システム  
**作成日**: 2025年  
**バージョン**: 6.0（Next.js App Router + OpenAPI-first 完全準拠版）

---

## 優先度定義

| 優先度 | ラベル | 定義 |
|--------|--------|------|
| P0 | 🔴 Critical | システムの根幹。これなしでは業務が成立しない |
| P1 | 🟠 High | リリース必須。初期リリースに含める |
| P2 | 🟡 Medium | 重要だが第2フェーズでも可 |
| P3 | 🟢 Low | あると便利。余裕があれば実装 |

## 技術スタック定義

| レイヤー | 技術 | 補足 |
|----------|------|------|
| バックエンド API | Python 3.12 + FastAPI | JSON API のみ。HTML レンダリングなし |
| API スキーマ | OpenAPI 3.1（Pydantic 自動生成）| `/openapi.json` エンドポイントで提供 |
| データベース | SQLite + SQLAlchemy 2.x ORM | Alembic でマイグレーション管理 |
| フロントエンド | Next.js 14 (App Router) + TypeScript | Tailwind CSS でスタイリング |
| API クライアント | openapi-fetch + openapi-typescript | OpenAPI スキーマから型安全クライアント自動生成 |
| 認証 | JWT（python-jose）+ bcrypt | httpOnly Cookie でトークン保管 |

## フェーズ構成

| フェーズ | 目標 | 対象優先度 |
|----------|------|-----------|
| Phase 1 (MVP) | 日常業務が回る最小システム | P0, P1 |
| Phase 2 | 税務・財務機能を充実させる | P2 |
| Phase 3 | 利便性・高度化 | P3 |

---

## 機能一覧

### カテゴリ 1: 認証・セキュリティ

| ID | 機能名 | 概要 | エンドポイント | 優先度 | フェーズ | 関連US |
|----|--------|------|---------------|--------|----------|--------|
| F-AUTH-01 | JWT 認証 | `POST /api/v1/auth/token` でアクセストークン発行 | POST /api/v1/auth/token | P0 🔴 | Phase 1 | US-AUTH-01 |
| F-AUTH-02 | ログイン試行制限 | 連続失敗時のアカウントロック（5 回） | — | P0 🔴 | Phase 1 | US-AUTH-01 |
| F-AUTH-03 | パスワード変更 | bcrypt ハッシュ化での安全な更新 | PUT /api/v1/auth/password | P1 🟠 | Phase 1 | US-AUTH-02 |
| F-AUTH-04 | ログアウト | サーバー側トークン無効化 + Cookie 削除 | POST /api/v1/auth/logout | P1 🟠 | Phase 1 | US-AUTH-03 |
| F-AUTH-05 | セッションタイムアウト | 30 分無操作で自動ログアウト | — | P1 🟠 | Phase 1 | US-AUTH-03 |
| F-AUTH-06 | HTTPS 強制 | 本番環境での全通信暗号化 | — | P0 🔴 | Phase 1 | US-AUTH-01 |
| F-AUTH-07 | 操作ログ記録 | 個人情報アクセス・変更の監査ログ | — | P1 🟠 | Phase 1 | US-TENANT-02 |

### カテゴリ 2: ダッシュボード

| ID | 機能名 | 概要 | エンドポイント | 優先度 | フェーズ | 関連US |
|----|--------|------|---------------|--------|----------|--------|
| F-DASH-01 | 稼働率サマリー | 全物件の空室率・入居率一覧（ドミトリーはベッド単位）| GET /api/v1/dashboard/summary | P1 🟠 | Phase 1 | US-DASH-01 |
| F-DASH-02 | 家賃入金状況サマリー | 当月の入金済み/未入金件数と金額 | GET /api/v1/dashboard/summary | P1 🟠 | Phase 1 | US-DASH-01 |
| F-DASH-03 | 未入金アラートウィジェット | 未入金住人の一覧（滞納月数付き）| GET /api/v1/dashboard/alerts | P0 🔴 | Phase 1 | US-DASH-01, US-RENT-03 |
| F-DASH-04 | 収支サマリーグラフ | 直近 3〜12 ヶ月の収支折れ線グラフ | GET /api/v1/dashboard/summary | P2 🟡 | Phase 2 | US-DASH-01 |
| F-DASH-05 | 退去予定アラート | 30 日以内退去予定者の一覧 | GET /api/v1/dashboard/alerts | P2 🟡 | Phase 2 | US-DASH-02 |
| F-DASH-06 | 消耗品アラートウィジェット | 在庫切れ通知の未解決件数 | GET /api/v1/dashboard/alerts | P1 🟠 | Phase 1 | US-CONS-02 |

### カテゴリ 3: 物件管理

| ID | 機能名 | 概要 | エンドポイント | 優先度 | フェーズ | 関連US |
|----|--------|------|---------------|--------|----------|--------|
| F-PROP-01 | 物件登録 | 種別（購入/賃貸転貸）・基本情報の登録 | POST /api/v1/properties | P0 🔴 | Phase 1 | US-PROP-01 |
| F-PROP-02 | 物件一覧取得 | アクティブ物件の一覧と稼働状況 | GET /api/v1/properties | P0 🔴 | Phase 1 | US-PROP-01 |
| F-PROP-03 | 物件詳細取得 | 物件の全情報・部屋一覧・収支概要 | GET /api/v1/properties/{id} | P0 🔴 | Phase 1 | US-PROP-02 |
| F-PROP-04 | 物件編集・論理削除 | 情報更新・売却済みフラグ管理 | PUT /api/v1/properties/{id} | P1 🟠 | Phase 1 | US-PROP-02 |
| F-PROP-05 | 購入物件情報管理 | 取得価格・取得日・構造・耐用年数（土地/建物区分） | PUT /api/v1/properties/{id} | P0 🔴 | Phase 1 | US-PROP-01, US-PROP-04 |
| F-PROP-06 | 賃貸物件情報管理 | 支払家賃・賃貸契約期間 | PUT /api/v1/properties/{id} | P0 🔴 | Phase 1 | US-PROP-01 |
| F-PROP-07 | 固定資産税登録 | 年額・課税明細の記録 | POST /api/v1/expenses | P1 🟠 | Phase 1 | US-PROP-03 |
| F-PROP-08 | ランニングコスト記録 | 月次経費の登録（カテゴリ選択式） | POST /api/v1/expenses | P1 🟠 | Phase 1 | US-PROP-03 |
| F-PROP-09 | 減価償却自動計算 | 定額法・法定耐用年数適用・残存価額管理 | GET /api/v1/properties/{id}/depreciation | P1 🟠 | Phase 1 | US-PROP-04 |
| F-PROP-10 | 減価償却スケジュール表示 | 年次一覧・未償却残高表示 | GET /api/v1/properties/{id}/depreciation/schedule | P2 🟡 | Phase 2 | US-FIN-04 |

### カテゴリ 4: 部屋管理

| ID | 機能名 | 概要 | エンドポイント | 優先度 | フェーズ | 関連US |
|----|--------|------|---------------|--------|----------|--------|
| F-ROOM-01 | 部屋登録 | 部屋番号・家賃単価・面積・設備メモ | POST /api/v1/rooms | P0 🔴 | Phase 1 | US-ROOM-01 |
| F-ROOM-02 | 部屋一覧表示 | 入居状況の色分け表示・稼働率 | GET /api/v1/properties/{id}/rooms | P0 🔴 | Phase 1 | US-ROOM-02 |
| F-ROOM-03 | 部屋詳細取得 | 部屋情報・現在の入居者・入退去履歴 | GET /api/v1/rooms/{id} | P1 🟠 | Phase 1 | US-ROOM-02 |
| F-ROOM-04 | 部屋情報編集・削除 | 家賃単価変更・削除時整合性チェック | PUT /api/v1/rooms/{id} | P1 🟠 | Phase 1 | US-ROOM-03 |
| F-ROOM-05 | 家賃単価変更履歴 | 変更前後の価格・変更日を保持 | — | P2 🟡 | Phase 2 | US-ROOM-03 |

### カテゴリ 5: ドミトリー（多人数部屋）管理 ※New

| ID | 機能名 | 概要 | エンドポイント | 優先度 | フェーズ | 関連US |
|----|--------|------|---------------|--------|----------|--------|
| F-DORM-01 | ドミトリー部屋登録 | `room_type=dormitory` + `bed_count` + `capacity` 設定 | POST /api/v1/rooms | P0 🔴 | Phase 1 | US-DORM-01 |
| F-DORM-02 | ドミトリー複数入居管理 | 同一部屋への複数 Lease 許可（room_type による制御） | POST /api/v1/leases | P0 🔴 | Phase 1 | US-DORM-01, US-DORM-02 |
| F-DORM-03 | ドミトリー個別家賃設定 | 住人ごとに `monthly_rent` を個別設定 | POST /api/v1/leases | P0 🔴 | Phase 1 | US-DORM-02 |
| F-DORM-04 | ドミトリー空きベッド管理 | `occupied_beds` / `vacant_beds` / `status(partial)` 表示 | GET /api/v1/rooms/{id} | P0 🔴 | Phase 1 | US-DORM-03 |
| F-DORM-05 | ドミトリー稼働率算出 | ベッド単位での稼働率をダッシュボードに反映 | GET /api/v1/dashboard/summary | P1 🟠 | Phase 1 | US-DORM-03 |
| F-DORM-06 | ベッド番号管理 | `Lease.bed_number` でベッド割り当て管理 | POST/PUT /api/v1/leases | P2 🟡 | Phase 2 | US-DORM-04 |
| F-DORM-07 | ドミトリー退去処理 | 当該住人のみ退去、他住人継続 | PUT /api/v1/leases/{id}/move-out | P0 🔴 | Phase 1 | US-TENANT-03 |

### カテゴリ 6: 住人管理

| ID | 機能名 | 概要 | エンドポイント | 優先度 | フェーズ | 関連US |
|----|--------|------|---------------|--------|----------|--------|
| F-TENANT-01 | 住人登録 | 個人情報・連絡先・緊急連絡先 | POST /api/v1/tenants | P0 🔴 | Phase 1 | US-TENANT-01 |
| F-TENANT-02 | 入居手続き（Lease 作成） | 入居日・部屋割り・敷金礼金の記録 | POST /api/v1/leases | P0 🔴 | Phase 1 | US-TENANT-01 |
| F-TENANT-03 | 住人一覧取得 | 在籍中住人の一覧（検索・フィルタ対応） | GET /api/v1/tenants | P0 🔴 | Phase 1 | US-TENANT-05 |
| F-TENANT-04 | 住人詳細取得 | 個人情報・入居中契約・入金履歴 | GET /api/v1/tenants/{id} | P0 🔴 | Phase 1 | US-TENANT-02 |
| F-TENANT-05 | 住人情報編集 | 連絡先等の変更・変更ログ記録 | PUT /api/v1/tenants/{id} | P1 🟠 | Phase 1 | US-TENANT-02 |
| F-TENANT-06 | 退去処理 | 退去日・敷金精算・部屋ステータス更新 | PUT /api/v1/leases/{id}/move-out | P0 🔴 | Phase 1 | US-TENANT-03 |
| F-TENANT-07 | 入退去履歴閲覧 | 部屋単位・住人単位の履歴一覧 | GET /api/v1/rooms/{id}/leases | P1 🟠 | Phase 1 | US-TENANT-04 |
| F-TENANT-08 | 住人検索・フィルタリング | 氏名部分一致・物件・在籍状況 | GET /api/v1/tenants?q=&status= | P2 🟡 | Phase 2 | US-TENANT-05 |
| F-TENANT-09 | 個人情報マスキング表示 | 画面非アクティブ時の自動マスキング | — | P3 🟢 | Phase 3 | US-AUTH-01 |

### カテゴリ 7: 家賃管理

| ID | 機能名 | 概要 | エンドポイント | 優先度 | フェーズ | 関連US |
|----|--------|------|---------------|--------|----------|--------|
| F-RENT-01 | 月次家賃請求生成 | 在籍住人への請求レコード自動/手動バッチ生成 | POST /api/v1/rent/billings/generate | P0 🔴 | Phase 1 | US-RENT-05 |
| F-RENT-02 | 日割り計算 | 月途中の入退去時の家賃自動按分 | — | P1 🟠 | Phase 1 | US-RENT-05 |
| F-RENT-03 | 家賃入金状況一覧 | 月次・物件別の入金ステータス一覧 | GET /api/v1/rent/billings | P0 🔴 | Phase 1 | US-RENT-01 |
| F-RENT-04 | 入金記録 | 入金日・金額・方法・振込名義の登録 | POST /api/v1/rent/payments | P0 🔴 | Phase 1 | US-RENT-02 |
| F-RENT-05 | 一部入金対応 | 残額自動計算・複数回入金の累計管理 | POST /api/v1/rent/payments | P1 🟠 | Phase 1 | US-RENT-02 |
| F-RENT-06 | 未入金アラート | 期限超過のアラート表示・滞納月数カウント | GET /api/v1/dashboard/alerts | P0 🔴 | Phase 1 | US-RENT-03 |
| F-RENT-07 | 入金履歴閲覧 | 住人別・期間指定の入金履歴 | GET /api/v1/tenants/{id}/payments | P1 🟠 | Phase 1 | US-RENT-04 |
| F-RENT-08 | 入金期限日設定 | 物件/全体単位での期限日カスタマイズ | PUT /api/v1/system/config | P2 🟡 | Phase 2 | US-SYS-01 |

### カテゴリ 8: 財務・税務管理

| ID | 機能名 | 概要 | エンドポイント | 優先度 | フェーズ | 関連US |
|----|--------|------|---------------|--------|----------|--------|
| F-FIN-01 | 月次収支集計 | 家賃収入 − 経費 の月次損益 | GET /api/v1/finance/summary | P1 🟠 | Phase 1 | US-FIN-01 |
| F-FIN-02 | 年次収支集計 | 年間損益・物件別内訳 | GET /api/v1/finance/summary?year= | P1 🟠 | Phase 1 | US-FIN-01 |
| F-FIN-03 | 経費記録 | 日付・費目・金額・物件紐付け | POST /api/v1/expenses | P1 🟠 | Phase 1 | US-FIN-02 |
| F-FIN-04 | 経費一覧・絞り込み | 年度・費目・物件でのフィルタ | GET /api/v1/expenses | P1 🟠 | Phase 1 | US-FIN-02 |
| F-FIN-05 | 確定申告 CSV エクスポート | 不動産所得計算用データの CSV 出力 | GET /api/v1/finance/export/csv | P1 🟠 | Phase 1 | US-FIN-03 |
| F-FIN-06 | 減価償却費自動計上 | 年次/月次経費への自動計上 | — | P1 🟠 | Phase 1 | US-PROP-04 |
| F-FIN-07 | 収支レポート PDF 出力 | 任意期間の収支一覧 PDF | GET /api/v1/finance/export/pdf | P3 🟢 | Phase 3 | US-FIN-05 |
| F-FIN-08 | 領収書画像添付 | 経費への領収書画像アップロード・管理 | POST /api/v1/expenses/{id}/receipt | P3 🟢 | Phase 3 | US-FIN-02 |

### カテゴリ 9: 消耗品管理 ※New

| ID | 機能名 | 概要 | エンドポイント | 優先度 | フェーズ | 関連US |
|----|--------|------|---------------|--------|----------|--------|
| F-CONS-01 | 消耗品購入報告登録 | 物件・品目・購入者・金額・数量の記録 | POST /api/v1/consumables/purchases | P0 🔴 | Phase 1 | US-CONS-01 |
| F-CONS-02 | 消耗品購入履歴一覧 | 物件・品目・期間でのフィルタ表示 | GET /api/v1/consumables/purchases | P1 🟠 | Phase 1 | US-CONS-01 |
| F-CONS-03 | 在庫切れアラート登録 | 物件・品目・緊急度の通知登録 | POST /api/v1/consumables/alerts | P0 🔴 | Phase 1 | US-CONS-02 |
| F-CONS-04 | アラート一覧・解除 | 未解決アラートの管理・対応済みマーク | GET/PATCH /api/v1/consumables/alerts | P0 🔴 | Phase 1 | US-CONS-02 |
| F-CONS-05 | 消費ペース分析 | 品目ごとの月間平均消費・補充予測 | GET /api/v1/consumables/analytics | P1 🟠 | Phase 1 | US-CONS-03 |
| F-CONS-06 | 電気代推移分析 | 物件別電気代の月次推移・前年比・住人数あたりコスト | GET /api/v1/consumables/electricity | P2 🟡 | Phase 2 | US-CONS-04 |
| F-CONS-07 | 品目マスター管理 | 消耗品品目の CRUD | GET/POST/PUT/DELETE /api/v1/consumables/items | P2 🟡 | Phase 2 | US-CONS-05 |
| F-CONS-08 | 購入報告レシート添付 | 消耗品購入報告へのレシート画像紐付け | POST /api/v1/consumables/purchases/{id}/receipt | P3 🟢 | Phase 3 | US-CONS-01 |

### カテゴリ 10: システム管理

| ID | 機能名 | 概要 | エンドポイント | 優先度 | フェーズ | 関連US |
|----|--------|------|---------------|--------|----------|--------|
| F-SYS-01 | システム設定画面 | 各種パラメータ設定 | GET/PUT /api/v1/system/config | P1 🟠 | Phase 1 | US-SYS-01 |
| F-SYS-02 | DB バックアップ | SQLite ファイルのダウンロード機能 | GET /api/v1/system/backup | P1 🟠 | Phase 1 | US-SYS-02 |
| F-SYS-03 | 初期セットアップウィザード | 初回起動時の管理人・物件設定ガイド | — | P2 🟡 | Phase 2 | — |
| F-SYS-04 | マスターデータ管理 | 費目・建物構造等のマスター編集 | GET/PUT /api/v1/system/master | P2 🟡 | Phase 2 | — |
| F-SYS-05 | OpenAPI スキーマ提供 | Pydantic モデルから自動生成した OpenAPI 3.1 | GET /openapi.json | P0 🔴 | Phase 1 | US-API-01 |
| F-SYS-06 | 監査ログ閲覧 | 個人情報・金融データへのアクセスログ閲覧 | GET /api/v1/system/audit-log | P2 🟡 | Phase 2 | US-LEGAL-01 |

---

## フェーズ別サマリー

### Phase 1 (MVP) — 必須機能

| カテゴリ | P0 件数 | P1 件数 | 小計 |
|----------|--------|--------|------|
| 認証・セキュリティ | 3 | 4 | 7 |
| ダッシュボード | 1 | 3 | 4 |
| 物件管理 | 5 | 4 | 9 |
| 部屋管理 | 2 | 2 | 4 |
| ドミトリー管理 | 5 | 1 | 6 |
| 住人管理 | 4 | 3 | 7 |
| 家賃管理 | 4 | 3 | 7 |
| 財務・税務 | 0 | 6 | 6 |
| 消耗品管理 | 3 | 2 | 5 |
| システム管理 | 1 | 2 | 3 |
| **合計** | **28** | **30** | **58** |

### Phase 2 — 拡張機能: 16 件
ダッシュボード強化、検索機能、家賃単価履歴、ベッド番号管理、電気代分析、品目マスター、初期ウィザード、マスター管理、監査ログ閲覧

### Phase 3 — 高度化機能: 5 件
PDF 出力、領収書画像添付、個人情報マスキング、レシート添付（消耗品）

---

## API エンドポイント一覧（Phase 1）

### 認証
| メソッド | パス | 機能 | 認証 |
|----------|------|------|------|
| POST | /api/v1/auth/token | ログイン（JWT 発行） | 不要 |
| POST | /api/v1/auth/logout | ログアウト | 要 |
| PUT | /api/v1/auth/password | パスワード変更 | 要 |

### ダッシュボード
| メソッド | パス | 機能 | 認証 |
|----------|------|------|------|
| GET | /api/v1/dashboard/summary | ダッシュボードサマリー | 要 |
| GET | /api/v1/dashboard/alerts | 未入金・退去予定・消耗品アラート | 要 |

### 物件
| メソッド | パス | 機能 | 認証 |
|----------|------|------|------|
| GET | /api/v1/properties | 物件一覧 | 要 |
| POST | /api/v1/properties | 物件登録 | 要 |
| GET | /api/v1/properties/{id} | 物件詳細 | 要 |
| PUT | /api/v1/properties/{id} | 物件更新 | 要 |
| DELETE | /api/v1/properties/{id} | 物件論理削除 | 要 |
| GET | /api/v1/properties/{id}/rooms | 物件内部屋一覧 | 要 |
| GET | /api/v1/properties/{id}/depreciation | 減価償却計算結果 | 要 |
| GET | /api/v1/properties/{id}/depreciation/schedule | 減価償却スケジュール | 要 |

### 部屋
| メソッド | パス | 機能 | 認証 |
|----------|------|------|------|
| GET | /api/v1/rooms/vacant | 空室一覧（入居登録フォーム用） | 要 |
| GET | /api/v1/rooms/{id} | 部屋詳細（ドミトリー情報含む） | 要 |
| POST | /api/v1/rooms | 部屋登録（ドミトリー対応） | 要 |
| PUT | /api/v1/rooms/{id} | 部屋更新 | 要 |
| DELETE | /api/v1/rooms/{id} | 部屋論理削除 | 要 |
| PATCH | /api/v1/rooms/{id}/status | 部屋ステータス更新 | 要 |
| GET | /api/v1/rooms/{id}/leases | 部屋の入退去履歴 | 要 |

### 住人
| メソッド | パス | 機能 | 認証 |
|----------|------|------|------|
| GET | /api/v1/tenants | 住人一覧（検索・フィルタ） | 要 |
| POST | /api/v1/tenants | 住人登録 | 要 |
| GET | /api/v1/tenants/{id} | 住人詳細 | 要 |
| PUT | /api/v1/tenants/{id} | 住人情報更新 | 要 |
| GET | /api/v1/tenants/{id}/payments | 住人の入金履歴 | 要 |

### リース（入居契約）
| メソッド | パス | 機能 | 認証 |
|----------|------|------|------|
| GET | /api/v1/leases | 入居契約一覧 | 要 |
| POST | /api/v1/leases | 入居契約作成（ドミトリー対応） | 要 |
| GET | /api/v1/leases/{id} | 入居契約詳細 | 要 |
| PUT | /api/v1/leases/{id}/move-out | 退去処理 | 要 |

### 家賃
| メソッド | パス | 機能 | 認証 |
|----------|------|------|------|
| GET | /api/v1/rent/billings | 家賃請求一覧（月次） | 要 |
| POST | /api/v1/rent/billings/generate | 月次請求一括生成 | 要 |
| GET | /api/v1/rent/billings/{id} | 家賃請求詳細 | 要 |
| POST | /api/v1/rent/payments | 入金記録 | 要 |
| DELETE | /api/v1/rent/payments/{id} | 入金記録取消 | 要 |

### 経費・財務
| メソッド | パス | 機能 | 認証 |
|----------|------|------|------|
| GET | /api/v1/expenses | 経費一覧 | 要 |
| POST | /api/v1/expenses | 経費登録 | 要 |
| PUT | /api/v1/expenses/{id} | 経費更新 | 要 |
| DELETE | /api/v1/expenses/{id} | 経費削除 | 要 |
| GET | /api/v1/finance/summary | 収支サマリー | 要 |
| GET | /api/v1/finance/export/csv | 確定申告 CSV エクスポート | 要 |

### 消耗品管理 ※New
| メソッド | パス | 機能 | 認証 |
|----------|------|------|------|
| GET | /api/v1/consumables/purchases | 消耗品購入履歴一覧 | 要 |
| POST | /api/v1/consumables/purchases | 消耗品購入報告登録 | 要 |
| PUT | /api/v1/consumables/purchases/{id} | 消耗品購入報告更新 | 要 |
| DELETE | /api/v1/consumables/purchases/{id} | 消耗品購入報告削除 | 要 |
| GET | /api/v1/consumables/alerts | 在庫切れアラート一覧 | 要 |
| POST | /api/v1/consumables/alerts | 在庫切れアラート登録 | 要 |
| PATCH | /api/v1/consumables/alerts/{id}/resolve | アラート対応済みマーク | 要 |
| GET | /api/v1/consumables/analytics | 消費ペース分析 | 要 |
| GET | /api/v1/consumables/electricity | 電気代分析 | 要 |
| GET | /api/v1/consumables/items | 品目マスター一覧 | 要 |
| POST | /api/v1/consumables/items | 品目マスター登録 | 要 |
| PUT | /api/v1/consumables/items/{id} | 品目マスター更新 | 要 |
| DELETE | /api/v1/consumables/items/{id} | 品目マスター削除 | 要 |

### システム
| メソッド | パス | 機能 | 認証 |
|----------|------|------|------|
| GET | /api/v1/system/config | システム設定取得 | 要 |
| PUT | /api/v1/system/config | システム設定更新 | 要 |
| GET | /api/v1/system/backup | DB バックアップダウンロード | 要 |
| GET | /api/v1/system/audit-log | 監査ログ閲覧 | 要 |
| GET | /openapi.json | OpenAPI スキーマ | 不要 |
| GET | /docs | Swagger UI | 不要 |

---

## 非機能要件

| 区分 | 要件 | 優先度 |
|------|------|--------|
| セキュリティ | パスワードは bcrypt でハッシュ化保存 | P0 🔴 |
| セキュリティ | セッション固定化攻撃対策（ログイン後トークン再生成） | P0 🔴 |
| セキュリティ | SQL インジェクション対策（ORM のパラメータバインド）| P0 🔴 |
| セキュリティ | CORS 設定（許可オリジン制限）| P0 🔴 |
| セキュリティ | JWT の適切な有効期限管理 | P0 🔴 |
| セキュリティ | XSS 対策（Next.js の JSX 自動エスケープ + CSP ヘッダー）| P0 🔴 |
| 法令準拠 | 個人情報保護法: 取得は必要最小限、目的外使用禁止の通知 | P0 🔴 |
| 法令準拠 | 借地借家法: 退去済み住人データの適切な保持期間管理 | P1 🟠 |
| 法令準拠 | 所得税法: 定額法減価償却・不動産所得の計算の正確な実装 | P1 🟠 |
| 可用性 | ローカル環境での単独稼働（外部依存なし）| P1 🟠 |
| 保守性 | SQLite データの手動バックアップ機能 | P1 🟠 |
| パフォーマンス | 住人 100 名・物件 10 件・5 年分データで 2 秒以内のレスポンス | P2 🟡 |
| UI/UX | モバイルブラウザでの基本操作対応（レスポンシブ）| P2 🟡 |
| API | OpenAPI 3.1 スキーマの自動生成・維持 | P1 🟠 |
| 型安全性 | フロントエンドは openapi.json から型付きクライアントを自動生成 | P1 🟠 |
| 可観測性 | FastAPI アクセスログ・エラーログの出力 | P1 🟠 |

---

## 費目（category）の値一覧

確定申告（不動産所得の収支内訳書）の科目に準拠した費目定義:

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

---

## 建物構造と法定耐用年数（所得税法準拠）

| 構造コード | 表示名 | 法定耐用年数 |
|------------|--------|-------------|
| `wood` | 木造 | 22 年 |
| `light_steel` | 軽量鉄骨（3mm 以下）| 19 年 |
| `light_steel_thick` | 軽量鉄骨（3mm 超 4mm 以下）| 27 年 |
| `steel` | 鉄骨造 | 34 年 |
| `rc` | RC 造（鉄筋コンクリート）| 47 年 |
| `src` | SRC 造（鉄骨鉄筋コンクリート）| 47 年 |

*注: 土地は減価償却の対象外。取得価格（建物のみ）に対して償却計算を行う。*

---

## Next.js フロントエンド 画面構成（App Router）

```
src/frontend/src/app/
├── layout.tsx                      ← ルートレイアウト（ナビゲーション）
├── page.tsx                        ← ダッシュボード（/）
├── login/page.tsx                  ← ログイン
├── properties/
│   ├── page.tsx                    ← 物件一覧
│   ├── new/page.tsx                ← 物件登録
│   └── [id]/
│       ├── page.tsx                ← 物件詳細
│       ├── edit/page.tsx           ← 物件編集
│       └── rooms/new/page.tsx      ← 部屋登録
├── rooms/[id]/
│   ├── page.tsx                    ← 部屋詳細（ドミトリー対応）
│   └── edit/page.tsx               ← 部屋編集
├── tenants/
│   ├── page.tsx                    ← 住人一覧
│   ├── new/page.tsx                ← 住人登録（入居手続き）
│   └── [id]/
│       ├── page.tsx                ← 住人詳細
│       ├── edit/page.tsx           ← 住人情報編集
│       ├── move-out/page.tsx       ← 退去処理
│       └── payments/page.tsx       ← 住人別入金履歴
├── rent/
│   ├── page.tsx                    ← 家賃管理（当月）
│   └── [year]/[month]/page.tsx     ← 家賃管理（指定月）
├── finance/
│   ├── summary/page.tsx            ← 収支サマリー
│   ├── expenses/
│   │   ├── page.tsx                ← 経費一覧
│   │   ├── new/page.tsx            ← 経費登録
│   │   └── [id]/edit/page.tsx      ← 経費編集
│   ├── depreciation/page.tsx       ← 減価償却スケジュール
│   └── export/page.tsx             ← 確定申告 CSV 出力
├── consumables/                    ← 消耗品管理 ※New
│   ├── purchases/
│   │   ├── page.tsx                ← 消耗品購入履歴一覧
│   │   └── new/page.tsx            ← 消耗品購入報告
│   ├── alerts/page.tsx             ← 在庫切れアラート一覧
│   ├── analytics/page.tsx          ← 消費ペース分析
│   ├── electricity/page.tsx        ← 電気代分析
│   └── items/page.tsx              ← 品目マスター管理
└── system/
    ├── settings/page.tsx           ← システム設定
    └── audit-log/page.tsx          ← 監査ログ閲覧
```
