# システムアーキテクチャ設計書

**システム名**: シェアハウス管理基幹システム  
**作成日**: 2025年  
**バージョン**: 6.0（OpenAPI-first 2層構成・消耗品管理・ドミトリー対応）  
**作成者**: System Architect

---

## 1. アーキテクチャ概要

### 1.1 設計方針

| 方針 | 内容 |
|------|------|
| **2層分離アーキテクチャ** | バックエンド（FastAPI）は純粋な JSON API に徹し、HTML レンダリングは行わない。フロントエンド（Next.js）が UI を完全に担う |
| **OpenAPI-first 設計** | Pydantic モデルから OpenAPI 3.1 スキーマを自動生成。`/docs` と `/openapi.json` を常時有効化 |
| **スキーマ駆動の型安全通信** | フロントエンドは openapi-typescript で生成した型付きクライアントを使用。バックエンドとの型不整合を排除する |
| **MCP サーバー化対応** | FastAPI の OpenAPI スキーマは将来の Model Context Protocol (MCP) サーバー化を見据えた厳密なスキーマ定義とする |
| **セキュリティファースト** | 個人情報（個人情報保護法）・金融データ（所得税法）を扱うため、認証・暗号化・監査ログを基盤から組み込む |
| **軽量・単一プロセス** | 個人管理人1名の利用に最適化。外部サービス依存ゼロでローカル環境で完結する |
| **ドミトリー対応** | 1部屋に複数住人が入居できるドミトリータイプの部屋管理をコアモデルに組み込む |
| **消耗品管理** | 住人からの消耗品購入報告・在庫切れ通知、管理者向け消費ペース分析・電気代分析を統合 |

### 1.2 全体構成図

```
┌───────────────────────────────────────────────────────────────────────┐
│                   クライアント（ブラウザ）                              │
│                                                                       │
│        Next.js 14+ (React/TypeScript) App Router                      │
│        Tailwind CSS  ─  型付き API クライアント                        │
│                   ポート: 3000                                        │
└────────────────────────────────┬──────────────────────────────────────┘
                                 │ HTTPS (本番) / HTTP (開発)
                                 │ Content-Type: application/json
                                 │ Authorization: Bearer <JWT>
                                 │ Cookie: session_id=...; HttpOnly
                                 │
┌────────────────────────────────▼──────────────────────────────────────┐
│                    バックエンド API サーバー                            │
│                                                                       │
│               FastAPI (Python 3.12+) + Uvicorn                        │
│                        ポート: 8000                                    │
│                                                                       │
│  ┌────────────────────────────────────────────────────────────────┐   │
│  │              CORS ミドルウェア                                   │   │
│  │  allow_origins=["http://localhost:3000"] (開発)                  │   │
│  │  allow_origins=["https://example.com"]  (本番)                  │   │
│  │  allow_credentials=True                                         │   │
│  └────────────────────────────────────────────────────────────────┘   │
│                                                                       │
│  ┌────────────────────────────────────────────────────────────────┐   │
│  │              API ルーター層 (routers/v1/)                       │   │
│  │  POST /api/v1/auth/token    GET /api/v1/dashboard/summary       │   │
│  │  /api/v1/properties         /api/v1/rooms                       │   │
│  │  /api/v1/tenants            /api/v1/leases                      │   │
│  │  /api/v1/rent/billings      /api/v1/rent/payments               │   │
│  │  /api/v1/expenses           /api/v1/finance/summary             │   │
│  │  /api/v1/consumables/*      /api/v1/system/*                    │   │
│  │                                                                  │   │
│  │  GET /docs          → Swagger UI (開発・本番共有効)              │   │
│  │  GET /openapi.json  → OpenAPI 3.1 スキーマ                      │   │
│  └────────────────────────────────────────────────────────────────┘   │
│                                                                       │
│  ┌────────────────┐  ┌─────────────────┐  ┌──────────────────┐       │
│  │  Auth Service  │  │ Security Headers│  │  Audit Service   │       │
│  │ (bcrypt/JWT)   │  │ X-Frame: DENY   │  │ 個人情報追跡     │       │
│  │ ブルート対策   │  │ CSP, HSTS       │  │ AuditLog 記録    │       │
│  └────────────────┘  └─────────────────┘  └──────────────────┘       │
│                                                                       │
│  ┌────────────────┐  ┌─────────────────┐  ┌──────────────────┐       │
│  │ Property Svc   │  │  Tenant Svc     │  │ Rent Billing Svc │       │
│  │(物件・減価償却)│  │(住人・入退去)   │  │(月次請求・入金)  │       │
│  └────────────────┘  └─────────────────┘  └──────────────────┘       │
│                                                                       │
│  ┌────────────────┐  ┌─────────────────┐  ┌──────────────────┐       │
│  │ Finance Svc    │  │ Consumable Svc  │  │  Export Service   │       │
│  │(収支・確定申告)│  │(消耗品・電気代) │  │ (CSV・DB Backup)  │       │
│  └────────────────┘  └─────────────────┘  └──────────────────┘       │
│                                                                       │
│  ┌────────────────────────────────────────────────────────────────┐   │
│  │           Repository Layer (SQLAlchemy 2.x + Alembic)           │   │
│  └────────────────────────────────────────────────────────────────┘   │
│                                                                       │
└────────────────────────────────┬──────────────────────────────────────┘
                                 │
┌────────────────────────────────▼──────────────────────────────────────┐
│                          データ層                                      │
│                                                                       │
│  ┌────────────────────────────────────────────────────────────────┐   │
│  │               SQLite (WAL モード)                               │   │
│  │   data/sharehouse.db                                            │   │
│  │   - PRAGMA foreign_keys = ON                                    │   │
│  │   - PRAGMA journal_mode = WAL                                   │   │
│  │   - PRAGMA synchronous = NORMAL                                 │   │
│  └────────────────────────────────────────────────────────────────┘   │
│                                                                       │
│  ┌────────────────────────────────────────────────────────────────┐   │
│  │               ファイルストレージ（ローカル）                     │   │
│  │   backups/     （DB バックアップファイル）                       │   │
│  │   uploads/     （領収書画像 ※Phase 3）                          │   │
│  └────────────────────────────────────────────────────────────────┘   │
│                                                                       │
└───────────────────────────────────────────────────────────────────────┘
```

---

## 2. フロントエンドアーキテクチャ（Next.js）

### 2.1 技術方針

```
フロントエンド: Next.js 14+ (App Router)
言語: TypeScript (strict モード)
スタイリング: Tailwind CSS v3
状態管理: React Server Components + Client Components
APIクライアント: openapi-fetch + openapi-typescript で自動生成した型付きクライアント
認証: httpOnly Cookie セッション（バックエンドが発行）
グラフ描画: recharts（React ネイティブ）
```

### 2.2 ディレクトリ構成

```
src/frontend/                        ← Next.js プロジェクトルート
├── src/
│   ├── app/                         ← App Router
│   │   ├── layout.tsx               ← ルートレイアウト
│   │   ├── page.tsx                 ← ダッシュボード（/）
│   │   ├── login/page.tsx           ← ログイン
│   │   ├── properties/
│   │   │   ├── page.tsx             ← 物件一覧
│   │   │   ├── new/page.tsx         ← 物件登録
│   │   │   └── [id]/
│   │   │       ├── page.tsx         ← 物件詳細
│   │   │       ├── edit/page.tsx    ← 物件編集
│   │   │       └── rooms/new/page.tsx ← 部屋登録
│   │   ├── rooms/[id]/
│   │   │   ├── page.tsx             ← 部屋詳細（ドミトリー対応）
│   │   │   └── edit/page.tsx        ← 部屋編集
│   │   ├── tenants/
│   │   │   ├── page.tsx             ← 住人一覧
│   │   │   ├── new/page.tsx         ← 住人登録（入居手続き）
│   │   │   └── [id]/
│   │   │       ├── page.tsx         ← 住人詳細
│   │   │       ├── edit/page.tsx    ← 住人情報編集
│   │   │       ├── move-out/page.tsx ← 退去処理
│   │   │       └── payments/page.tsx ← 住人別入金履歴
│   │   ├── rent/
│   │   │   ├── page.tsx             ← 家賃管理（当月）
│   │   │   └── [year]/[month]/page.tsx ← 家賃管理（指定月）
│   │   ├── finance/
│   │   │   ├── summary/page.tsx     ← 収支サマリー
│   │   │   ├── expenses/
│   │   │   │   ├── page.tsx         ← 経費一覧
│   │   │   │   ├── new/page.tsx     ← 経費登録
│   │   │   │   └── [id]/edit/page.tsx ← 経費編集
│   │   │   ├── depreciation/page.tsx ← 減価償却スケジュール
│   │   │   └── export/page.tsx      ← 確定申告 CSV 出力
│   │   ├── consumables/             ← 消耗品管理
│   │   │   ├── purchases/
│   │   │   │   ├── page.tsx         ← 消耗品購入履歴一覧
│   │   │   │   └── new/page.tsx     ← 消耗品購入報告
│   │   │   ├── alerts/page.tsx      ← 在庫切れアラート一覧
│   │   │   ├── analytics/page.tsx   ← 消費ペース分析
│   │   │   ├── electricity/page.tsx ← 電気代分析
│   │   │   └── items/page.tsx       ← 品目マスター管理
│   │   └── system/
│   │       ├── settings/page.tsx    ← システム設定
│   │       └── audit-log/page.tsx   ← 監査ログ閲覧
│   │
│   ├── components/                  ← 共通コンポーネント
│   │   ├── ui/                      ← 汎用 UI 部品（Tailwind）
│   │   │   ├── Button.tsx
│   │   │   ├── Badge.tsx
│   │   │   ├── Table.tsx
│   │   │   ├── Modal.tsx
│   │   │   ├── Alert.tsx
│   │   │   └── FormField.tsx
│   │   ├── layout/
│   │   │   ├── Navbar.tsx
│   │   │   └── Sidebar.tsx
│   │   ├── dashboard/
│   │   │   ├── OccupancyCard.tsx    ← 稼働率カード（ドミトリーベッド単位対応）
│   │   │   ├── RentSummaryCard.tsx  ← 家賃サマリー
│   │   │   ├── OverdueAlert.tsx     ← 未入金アラート
│   │   │   ├── ConsumableAlert.tsx  ← 消耗品アラート
│   │   │   └── MonthlyTrendChart.tsx ← 収支グラフ（recharts）
│   │   ├── properties/
│   │   │   └── PropertyForm.tsx
│   │   ├── rooms/
│   │   │   └── RoomForm.tsx         ← ドミトリータイプ対応
│   │   ├── tenants/
│   │   │   └── TenantForm.tsx
│   │   ├── rent/
│   │   │   └── PaymentModal.tsx
│   │   └── consumables/             ← 消耗品コンポーネント
│   │       ├── PurchaseForm.tsx
│   │       ├── AlertForm.tsx
│   │       └── AnalyticsChart.tsx
│   │
│   ├── lib/                         ← ユーティリティ
│   │   ├── api-client.ts            ← 型付き API クライアント（自動生成）
│   │   ├── auth.ts                  ← 認証ヘルパー
│   │   └── formatters.ts            ← 日付・金額フォーマット
│   │
│   └── types/                       ← 型定義
│       └── api.ts                   ← openapi-typescript 自動生成
│
├── next.config.mjs
├── tailwind.config.js
├── tsconfig.json
└── package.json
```

### 2.3 API クライアント生成フロー

```
バックエンド GET /openapi.json
    │
    ▼
openapi-typescript (npx openapi-typescript)
    │ 自動生成
    ▼
src/frontend/src/types/api.ts  ← OpenAPI スキーマ由来の型定義
    │
    ▼
src/frontend/src/lib/api-client.ts  ← openapi-fetch ラッパー（型付き）
    │
    ▼
各ページ・コンポーネント  ← 型安全な API 呼び出し
```

```bash
# フロントエンド型生成コマンド
npx openapi-typescript http://localhost:8000/openapi.json -o src/types/api.d.ts
```

### 2.4 認証フロー（JWT Bearer + httpOnly Cookie）

```
[ログインフォーム] → POST /api/v1/auth/token (JSON: {username, password})
                            │
                            ▼
                   FastAPI が認証を検証
                            │ 成功
                            ▼
               JSON: {access_token: "...", token_type: "bearer"}
               + Set-Cookie: session_id=...; HttpOnly; SameSite=Strict; Secure
                            │
                            ▼
               Next.js が Cookie を受信・保持（JS からアクセス不可）
                            │
                            ▼
               以降の API リクエストに Authorization: Bearer <token> ヘッダー
                            │
                            ▼
               FastAPI Depends(get_current_user) でセッション検証
```

---

## 3. バックエンドアーキテクチャ（FastAPI）

### 3.1 ディレクトリ構成

```
src/backend/                         ← FastAPI プロジェクトルート
├── main.py                          ← FastAPI アプリエントリーポイント
│                                       （CORS ミドルウェア、ルーター登録）
├── config.py                        ← pydantic_settings による設定管理
├── database.py                      ← SQLAlchemy エンジン・セッション設定
├── requirements.txt
│
├── models/                          ← SQLAlchemy ORM モデル（データ層）
│   ├── __init__.py
│   ├── admin_user.py               ← AdminUser
│   ├── property.py                 ← Property
│   ├── room.py                     ← Room（ドミトリー対応: room_type, bed_count）
│   ├── tenant.py                   ← Tenant
│   ├── lease.py                    ← Lease（ドミトリー: bed_number, 個別家賃）
│   ├── rent_billing.py             ← RentBilling
│   ├── rent_payment.py             ← RentPayment
│   ├── expense.py                  ← Expense（utility_type, consumables カテゴリ）
│   ├── depreciation.py             ← DepreciationSchedule
│   ├── consumable_item.py          ← ConsumableItem
│   ├── consumable_purchase.py      ← ConsumablePurchase
│   ├── consumable_alert.py         ← ConsumableAlert
│   ├── system_config.py            ← SystemConfig
│   └── audit_log.py                ← AuditLog
│
├── schemas/                         ← Pydantic v2 スキーマ（API 層）
│   ├── __init__.py
│   ├── auth.py                     ← LoginRequest, TokenResponse
│   ├── property.py                 ← PropertyCreate, PropertyRead, ...
│   ├── room.py                     ← RoomCreate, RoomRead（ドミトリー対応）
│   ├── tenant.py                   ← TenantCreate, TenantRead, ...
│   ├── lease.py                    ← LeaseCreate, LeaseRead, MoveOutRequest
│   ├── rent.py                     ← BillingRead, PaymentCreate, ...
│   ├── finance.py                  ← ExpenseCreate, FinanceSummaryRead, ...
│   ├── consumable.py               ← ConsumableItemCreate, PurchaseCreate, ...
│   ├── dashboard.py                ← DashboardSummaryRead（消耗品アラート統合）
│   └── system.py                   ← SystemConfigUpdate, AuditLogRead
│
├── routers/                         ← FastAPI ルーター（プレゼンテーション層）
│   └── v1/
│       ├── __init__.py
│       ├── auth.py                 ← /api/v1/auth/*
│       ├── dashboard.py            ← /api/v1/dashboard/*
│       ├── properties.py           ← /api/v1/properties/*
│       ├── rooms.py                ← /api/v1/rooms/*
│       ├── tenants.py              ← /api/v1/tenants/*
│       ├── leases.py               ← /api/v1/leases/*
│       ├── rent.py                 ← /api/v1/rent/*
│       ├── finance.py              ← /api/v1/finance/*
│       ├── consumables.py          ← /api/v1/consumables/*
│       └── system.py               ← /api/v1/system/*
│
├── services/                        ← ビジネスロジック層
│   ├── auth_service.py             ← 認証・セッション管理
│   ├── property_service.py         ← 物件管理・減価償却計算
│   ├── tenant_service.py           ← 住人管理・入退去処理
│   ├── rent_service.py             ← 家賃請求・入金・日割り計算
│   ├── finance_service.py          ← 収支集計・CSV 出力
│   ├── consumable_service.py       ← 消耗品管理・消費ペース分析・電気代分析
│   └── audit_service.py            ← 監査ログ記録
│
├── repositories/                    ← データアクセス層
│   ├── property_repo.py
│   ├── room_repo.py
│   ├── tenant_repo.py
│   ├── lease_repo.py
│   ├── rent_repo.py
│   ├── expense_repo.py
│   ├── consumable_repo.py
│   └── audit_repo.py
│
├── middleware/
│   └── auth_guard.py              ← 認証チェック依存性注入
│
└── utils/
    ├── depreciation.py             ← 減価償却計算（定額法・法令準拠）
    ├── prorate.py                  ← 日割り計算ユーティリティ
    ├── csv_export.py               ← 確定申告 CSV 生成
    └── security.py                 ← パスワードハッシュ・トークン生成
```

### 3.2 main.py の構成

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    # DB 初期化・起動時処理
    create_tables()
    init_system_configs(db)
    yield
    # シャットダウン処理

app = FastAPI(
    title="シェアハウス管理基幹システム API",
    description="個人シェアハウス管理人向け業務管理 JSON API",
    version="1.0.0",
    openapi_version="3.1.0",
    docs_url="/docs",              # Swagger UI 有効化
    redoc_url="/redoc",            # ReDoc 有効化
    openapi_url="/openapi.json",   # OpenAPI スキーマ有効化
    lifespan=lifespan,
)

# CORS ミドルウェア（フロントエンドからのアクセスを許可）
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,   # ["http://localhost:3000"]
    allow_credentials=True,                 # Cookie 送信を許可
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
)

# ルーター登録（全エンドポイントに /api/v1 プレフィックス）
app.include_router(auth_router,        prefix="/api/v1")
app.include_router(dashboard_router,   prefix="/api/v1")
app.include_router(properties_router,  prefix="/api/v1")
app.include_router(rooms_router,       prefix="/api/v1")
app.include_router(tenants_router,     prefix="/api/v1")
app.include_router(leases_router,      prefix="/api/v1")
app.include_router(rent_router,        prefix="/api/v1")
app.include_router(finance_router,     prefix="/api/v1")
app.include_router(consumables_router, prefix="/api/v1")
app.include_router(system_router,      prefix="/api/v1")
```

### 3.3 レイヤー責任定義

| レイヤー | ディレクトリ | 責任 |
|---------|------------|------|
| **プレゼンテーション** | `routers/v1/` | HTTP リクエスト受付、Pydantic バリデーション、JSON レスポンス返却、認証チェック（Depends） |
| **アプリケーション** | `services/` | ビジネスルール、トランザクション管理、複数テーブルを跨ぐ処理 |
| **データアクセス** | `repositories/` | SQLAlchemy Session 管理、CRUD 操作、論理削除 |
| **ドメイン** | `models/` + `schemas/` | ORM モデル定義、Pydantic スキーマ（バリデーション・シリアライズ）、OpenAPI スキーマ自動生成 |

---

## 4. セキュリティアーキテクチャ

### 4.1 認証フロー

```
[POST /api/v1/auth/token] (JSON: {username, password})
    │
    ▼
[AuthService.authenticate()]
    ├─ AdminUser 取得（存在しない → 401）
    ├─ locked_until チェック（ロック中 → 423）
    ├─ bcrypt.verify(password, password_hash)
    │   ├─ 失敗: failed_login_count++（5回超でロック30分）→ 401
    │   └─ 成功: failed_login_count=0, last_login_at 更新
    │
    ▼（認証成功）
[JWT トークン生成]
    ├─ JWT access_token 生成（python-jose, HS256, 有効期限30分）
    ├─ Set-Cookie: session_id=...; HttpOnly; SameSite=Strict; Secure; Path=/
    └─ JSON: {access_token: "...", token_type: "bearer"}
```

### 4.2 セキュリティ対策一覧

| 脅威 | 対策 | 実装箇所 |
|------|------|---------  |
| ブルートフォース | 5回失敗でアカウントロック30分 | `AuthService` |
| セッション固定化 | ログイン後にセッション ID 再生成 | `auth_service.py` |
| セッションハイジャック | HttpOnly + SameSite=Strict Cookie | `auth.py` |
| セッションタイムアウト | 30分無操作で自動ログアウト | `auth_guard.py` |
| CSRF | SameSite=Strict Cookie + JSON API（Content-Type: application/json） | Cookie 設定 |
| SQL インジェクション | SQLAlchemy ORM パラメータバインド必須 | `repositories/` |
| 個人情報漏洩 | 鍵番号のマスキング、監査ログ記録 | `routers/v1/` |
| 通信傍受 | HTTPS 強制（本番環境）、HSTS ヘッダー | Nginx / 設定 |
| XSS | Next.js の JSX エスケープ（自動）、CSP ヘッダー | フロントエンド |
| クリックジャッキング | X-Frame-Options: DENY | セキュリティヘッダー |

### 4.3 セキュリティヘッダー（FastAPI ミドルウェア）

```python
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = "default-src 'none'"
    if settings.HTTPS_ENABLED:
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
    return response
```

### 4.4 個人情報保護法対応

```
取得制限    : 業務上必要な最小限の項目のみ取得（登録画面に注意書き表示）
利用目的    :「シェアハウス管理のみに利用」をログイン画面・登録画面で明示
アクセス制御 : 認証済みの管理人のみがアクセス可能（マルチユーザー不可）
監査ログ    : Tenant（個人情報）への参照・変更は AuditLog に全記録
保持期間    : 退去後5年を目安とした論理削除運用（ガイドに記載）
```

---

## 5. データベースアーキテクチャ

### 5.1 SQLite 設定

```python
# database.py
SQLALCHEMY_DATABASE_URL = "sqlite:///./data/sharehouse.db"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 30},
    echo=False,
)

@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_conn, connection_record):
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")    # 外部キー制約有効化
    cursor.execute("PRAGMA journal_mode = WAL")   # WAL モード
    cursor.execute("PRAGMA synchronous = NORMAL") # WAL 時の推奨設定
    cursor.close()
```

### 5.2 エンティティ関連図

```
AdminUser (1レコード固定)
    └── [セキュリティ: ロックアウト管理]

Property ──────────────────────────────────────────────────────┐
    │  1:N                                                     │
    ├──► Room (room_type: private/dormitory)                   │
    │       │  1:N                                              │
    │       └──► Lease ────────────────────────────────────┐   │
    │               │  N:1          1:N               │    │   │
    │               │           Tenant                │    │   │
    │               │  1:N                            │    │   │
    │               └──► RentBilling ──► RentPayment  │    │   │
    │                                                  │    │   │
    ├──► Expense (category / utility_type)             │    │   │
    ├──► DepreciationSchedule (owned物件のみ)           │    │   │
    ├──► ConsumablePurchase                            │    │   │
    └──► ConsumableAlert                               │    │   │
                                                       │    │   │
ConsumableItem (品目マスター)                           │    │   │
    ├──► ConsumablePurchase ◄──────────────────────────┘    │   │
    └──► ConsumableAlert                                     │   │
                                                              │   │
SystemConfig (Key-Value 設定)                                 │   │
AuditLog (追記専用ログ)                                       │   │
```

---

## 6. MCP サーバー化への準備

将来、本システムの API を [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) サーバーとして公開することを見据え、以下の設計方針を採用する。

### 6.1 スキーマ駆動設計

| 方針 | 詳細 |
|------|------|
| **全レスポンスに Pydantic スキーマを定義** | `response_model` を全エンドポイントに指定し、OpenAPI スキーマを完全に自動生成 |
| **説明文（description）の充実** | 各フィールドに `Field(description="...")` で日本語説明を付与。MCP ツール説明に利用可能 |
| **一貫したエラーレスポンス** | `{"detail": "エラーメッセージ"}` 形式を統一し、MCP のエラーハンドリングに対応 |
| **リソース指向 URL** | `/api/v1/{resource}` のRESTful 設計。MCP ツール名への自然なマッピングが可能 |
| **冪等性の確保** | POST のバッチ生成（家賃請求）は既存レコードのスキップにより冪等性を保証 |

### 6.2 OpenAPI スキーマの品質基準

```python
# 全スキーマにおける Field 定義の方針
class PropertyCreate(BaseModel):
    """物件登録リクエスト"""
    name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="物件名（例: シェアハウス渋谷）",
        json_schema_extra={"examples": ["シェアハウス渋谷"]}
    )
    property_type: Literal["owned", "leased"] = Field(
        ...,
        description="物件種別: owned=購入物件, leased=賃貸転貸物件"
    )
```

---

## 7. デプロイメントアーキテクチャ

### 7.1 開発環境

```
開発者 PC
├── バックエンド: uvicorn src.backend.main:app --reload --port 8000
├── フロントエンド: npm run dev (Next.js, port 3000)
└── DB: data/sharehouse.db (SQLite)
```

### 7.2 本番環境（Docker Compose）

```
┌─────────────────────────────────────────────────┐
│  Nginx (リバースプロキシ + HTTPS 終端)           │
│  ├── / → Next.js (port 3000)                    │
│  └── /api/ → FastAPI (port 8000)                │
│  └── /docs → FastAPI (port 8000)                │
└───────────────┬───────────────┬─────────────────┘
                │               │
     ┌──────────▼──┐   ┌───────▼────────┐
     │  Next.js    │   │   FastAPI       │
     │  Container  │   │   Container     │
     │  port 3000  │   │   port 8000     │
     └─────────────┘   └───────┬────────┘
                                │
                        ┌───────▼────────┐
                        │  SQLite Volume │
                        │  /data/        │
                        └────────────────┘
```

---

## 8. パフォーマンス設計

| 項目 | 目標 | 実現手段 |
|------|------|---------|
| API レスポンス | 2秒以内 | SQLite インデックス最適化、WAL モード |
| 一覧表示 | 50件/ページ | ページネーション（offset/limit） |
| ダッシュボード | 1秒以内 | 集計クエリの最適化 |
| バックアップ | 5秒以内 | SQLite VACUUM + ファイルコピー |
| 初回起動 | 3秒以内 | テーブル作成 + 初期データ投入 |

---

## 9. 将来拡張への考慮

| 検討事項 | 現在の判断 | 将来の選択肢 |
|---------|-----------|-------------|
| DBの暗号化 | SQLiteファイルはOS権限で保護 | SQLCipher（Phase 3）への移行可能 |
| PDF出力 | Phase 3の機能 | `reportlab` または `weasyprint` |
| 領収書画像管理 | Phase 3の機能 | `Pillow` でサムネイル生成 |
| MCP サーバー化 | OpenAPI スキーマ品質を維持 | fastapi-mcp 等の統合 |
| マルチテナント対応 | 要件外 | PostgreSQL移行が前提条件 |
| 自動バックアップ | 手動で十分 | `APScheduler` + クラウドストレージ |
