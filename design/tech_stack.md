# 技術選定理由書

**システム名**: シェアハウス管理基幹システム  
**作成日**: 2025年  
**バージョン**: 1.0  
**作成者**: System Architect

---

## 1. 選定方針

以下の4軸を技術選定の評価基準とする。

| 評価軸 | 重み | 説明 |
|--------|------|------|
| **セキュリティ** | ◎ 最重要 | 個人情報・金融データを扱うため妥協不可 |
| **軽量・単純性** | ◎ 最重要 | 単一管理人利用。外部サービス依存ゼロが必須 |
| **保守性** | ○ 重要 | 税制改正・機能追加への対応力 |
| **日本法準拠** | ○ 重要 | 所得税法・個人情報保護法・借地借家法への対応 |

---

## 2. バックエンドフレームワーク: **FastAPI**

### 選定理由

| 観点 | 評価 | 詳細 |
|------|------|------|
| 型安全性 | ◎ | Pydantic による入力バリデーションが組み込み。型ヒントで仕様が自明になる |
| 非同期対応 | ○ | async/await ネイティブ対応。将来的な非同期処理拡張が容易 |
| 自動ドキュメント | ○ | OpenAPI（Swagger UI）が自動生成。API仕様の確認・テストが容易 |
| 学習コスト | ○ | Pythonistaには直感的。公式ドキュメントが充実 |
| セキュリティ | ◎ | 依存性注入（Depends）でセッション・CSRF検証を宣言的に実装 |
| 実績 | ○ | Netflix、Uber等の採用実績あり。Python Webフレームワークで急速にシェア拡大 |

### 比較検討した代替案

| 候補 | 不採用理由 |
|------|-----------|
| **Django** | フル機能すぎる。ORM・管理画面・認証が全て組み込まれており、本システムには過剰。カスタマイズの柔軟性が低い |
| **Flask** | FastAPIより低レベルすぎる。バリデーション・型チェックを別途追加する必要があり、セキュリティホールのリスクが上がる |
| **Starlette** | FastAPIの基盤。FastAPIが上位互換として機能するため選択不要 |

```python
# FastAPI の依存性注入によるセッション認証の例
async def get_current_user(
    request: Request,
    db: Session = Depends(get_db)
) -> AdminUser:
    session_id = request.cookies.get("session_id")
    if not session_id:
        raise HTTPException(status_code=401)
    user = auth_service.get_session_user(session_id, db)
    if not user:
        raise HTTPException(status_code=401)
    return user

# ルーターへの適用
@router.get("/tenants", dependencies=[Depends(get_current_user)])
async def list_tenants(...):
    ...
```

---

## 3. データベース: **SQLite（WALモード）**

### 選定理由

| 観点 | 評価 | 詳細 |
|------|------|------|
| ゼロ管理 | ◎ | データベースサーバー不要。単一ファイルで完結。個人管理人のローカル環境で即稼働 |
| バックアップ容易性 | ◎ | DBファイル（.db）をコピーするだけでバックアップ完了。管理人が自力で実施可能 |
| セキュリティ | ◎ | ファイル暗号化・OS権限で保護可能。ネットワーク経由のアクセス口がない |
| パフォーマンス | ○ | 住人100名・物件10件・5年分データ程度ならSQLiteで十分。インデックス設計で2秒以内のレスポンスを達成 |
| 並行性 | ○ | WALモード（Write-Ahead Logging）で読み取りと書き込みの競合を最小化。単一ユーザー利用では問題なし |
| 法令対応 | ◎ | データが単一ファイルに収まるため、7年間の保存義務（所得税法）への対応が明確 |

### WALモード採用理由

```sql
-- SQLite接続時に設定
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;       -- 外部キー制約の有効化（デフォルトOFF）
PRAGMA synchronous = NORMAL;    -- WAL時の推奨設定（パフォーマンス最適化）
```

WAL（Write-Ahead Logging）を選択した理由：
- 読み取りトランザクションが書き込みをブロックしない（ダッシュボード表示中に入金登録が可能）
- クラッシュ耐性が向上
- デフォルトのDELETEモードより最大3倍の書き込みパフォーマンス

### 比較検討した代替案

| 候補 | 不採用理由 |
|------|-----------|
| **PostgreSQL** | 別途サーバープロセスが必要。個人管理人のPCでの運用には複雑すぎる。バックアップも手順が複雑化 |
| **MySQL** | 同上。単一管理人・ローカル運用の要件に対してオーバースペック |
| **SQLCipher** | SQLiteの暗号化拡張。Phase 2以降での検討候補（データ暗号化強化が必要になった場合） |

---

## 4. ORM: **SQLAlchemy 2.x**

### 選定理由

| 観点 | 評価 | 詳細 |
|------|------|------|
| SQLインジェクション対策 | ◎ | パラメータバインドがデフォルト。生SQLを書く必要がない |
| 型安全 | ◎ | SQLAlchemy 2.0 の Mapped[] 型でORMモデルが型安全 |
| マイグレーション | ○ | Alembic との組み合わせで将来のスキーマ変更に対応可能 |
| 実績 | ◎ | Pythonで最も実績のあるORM。ドキュメントが充実 |
| SQLite対応 | ◎ | SQLiteのPartial Indexなど特殊構文も対応 |

```python
# SQLAlchemy 2.x の型安全なモデル定義例
class Tenant(Base):
    __tablename__ = "tenants"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    full_name_kana: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow
    )
```

### 比較検討した代替案

| 候補 | 不採用理由 |
|------|-----------|
| **Tortoise ORM** | asyncio専用ORM。FastAPIとの親和性は高いが、SQLAlchemyほどドキュメントが充実していない |
| **Peewee** | 軽量ORMだが、SQLAlchemy 2.xと比較して型安全性・機能が劣る |
| **生SQL（sqlite3モジュール）** | SQLインジェクションリスクが高く、セキュリティ要件を満たせない。保守性も低い |

---

## 5. テンプレートエンジン: **Jinja2**

### 選定理由

| 観点 | 評価 | 詳細 |
|------|------|------|
| XSS対策 | ◎ | `autoescape=True` で全変数が自動エスケープ。手動でエスケープを忘れる事故がない |
| FastAPI統合 | ◎ | `fastapi.templating.Jinja2Templates` で標準統合。追加設定不要 |
| サーバーサイドレンダリング | ◎ | JavaScriptなしで動作する安全なUI。SEO不要、シングルユーザーのため最適 |
| 学習コスト | ◎ | Django テンプレートに似た構文。Python開発者には親しみやすい |
| CSRF統合 | ○ | テンプレートマクロでCSRFトークンを全フォームに自動挿入可能 |

```html
<!-- autoescape による XSS対策の例 -->
{# autoescape=True のため、悪意のある入力も安全 #}
<td>{{ tenant.full_name }}</td>  {# <script> 等は自動エスケープ #}

{# CSRFトークン自動挿入マクロ #}
{% macro csrf_input() %}
<input type="hidden" name="csrf_token" value="{{ csrf_token }}">
{% endmacro %}
```

### 比較検討した代替案

| 候補 | 不採用理由 |
|------|-----------|
| **React / Vue.js（SPA）** | フロントエンドビルド環境が必要。Node.js依存が追加される。XSS対策がより複雑になる。個人管理ツールにはオーバースペック |
| **HTMX** | 興味深い選択肢だが、学習コストとデバッグの複雑さを考慮して見送り。Phase 3での検討候補 |
| **Mako** | Jinja2より autoescapeの設定が複雑。FastAPIとの統合事例も少ない |

---

## 6. CSS フレームワーク: **Bootstrap 5**

### 選定理由

| 観点 | 評価 | 詳細 |
|------|------|------|
| レスポンシブ | ◎ | グリッドシステムとユーティリティクラスでスマートフォン対応が容易 |
| コンポーネント | ◎ | テーブル・モーダル・バッジ・アラート等、業務画面に必要な部品が揃っている |
| 学習コスト | ◎ | Webエンジニアには最もなじみ深いCSSフレームワーク |
| CDN利用 | ○ | ローカル環境でも CDN からロードするか、ベンダーファイルをコピーして外部依存なし運用が可能 |
| JavaScript依存最小化 | ○ | モーダル等の一部機能はBootstrap JSが必要だが、Popper.jsとのバンドルで1ファイル化 |

### カラーコーディング方針

| 状態 | Bootstrapクラス | 用途 |
|------|---------------|------|
| 入金済み | `text-success` / `badge bg-success` | 家賃ステータス・稼働中部屋 |
| 未入金 | `text-danger` / `badge bg-danger` | 未入金アラート・空室 |
| 一部入金 | `text-warning` / `badge bg-warning` | 一部入金状態 |
| メンテナンス中 | `text-secondary` / `badge bg-secondary` | 清掃・修繕中の部屋 |
| 滞納2ヶ月以上 | `table-danger` | テーブル行の強調 |

---

## 7. 認証・セキュリティライブラリ

### 7.1 パスワードハッシュ: **bcrypt (`passlib`)**

```python
# requirements.txt
passlib[bcrypt]==1.7.4
```

| 観点 | 評価 | 詳細 |
|------|------|------|
| ハッシュ強度 | ◎ | コストファクター調整可能（デフォルト12）。ブルートフォース耐性が高い |
| 標準準拠 | ◎ | bcryptは最も広く採用されているパスワードハッシュアルゴリズム |
| Python統合 | ◎ | `passlib` ライブラリで簡潔に扱える |

```python
# utils/security.py
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)

def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)
```

### 7.2 セッション管理: **itsdangerous（サーバーサイドセッション）**

```python
# requirements.txt
itsdangerous==2.1.2
```

- セッションIDを `secrets.token_hex(32)` で生成（暗号論的乱数）
- セッションデータはサーバーサイドのSQLiteに保存（Cookieにはセッションキーのみ）
- `HttpOnly=True`, `SameSite=Strict`, `Secure=True`（本番環境）

### 7.3 CSRFトークン: **カスタム実装**

- ダブルサブミットクッキーパターンを採用
- トークンは `secrets.token_hex(32)` で生成し、セッションに紐付け
- Jinja2マクロで全フォームに自動挿入

```python
# middleware/csrf.py
async def csrf_protect(request: Request, call_next):
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        token_cookie = request.cookies.get("csrf_token")
        token_form = (await request.form()).get("csrf_token")
        if not token_cookie or token_cookie != token_form:
            return Response("CSRF validation failed", status_code=403)
    return await call_next(request)
```

---

## 8. 減価償却計算: **カスタム実装（法令準拠）**

### 選定理由

外部ライブラリを使用せず、所得税法施行令に準拠したカスタム実装とする。

**法令根拠**:
- 所得税法施行令 第120条（減価償却資産の償却の方法）
- 同 第120条の2（定額法の計算）
- 減価償却資産の耐用年数等に関する省令（別表第一）

**実装仕様**:

```python
# utils/depreciation.py
from decimal import Decimal, ROUND_DOWN

# 法定耐用年数テーブル（所得税法施行令別表第一）
USEFUL_LIFE_TABLE = {
    "wood": 22,          # 木造
    "light_steel": {     # 軽量鉄骨
        "thin": 19,      # 3mm以下
        "medium": 27,    # 3mm超4mm以下
    },
    "steel": 34,         # 重量鉄骨
    "rc": 47,            # 鉄筋コンクリート
    "src": 47,           # 鉄骨鉄筋コンクリート
}

def get_depreciation_rate(useful_life: int) -> Decimal:
    """
    定額法 償却率 = 1 ÷ 耐用年数（小数点以下3位、端数切り捨て）
    根拠: 減価償却資産の耐用年数等に関する省令 別表第九
    """
    rate = Decimal(1) / Decimal(useful_life)
    return rate.quantize(Decimal("0.001"), rounding=ROUND_DOWN)

def calculate_annual_depreciation(
    purchase_price: Decimal,
    land_price: Decimal,
    useful_life: int,
    purchase_date: date,
    fiscal_year: int,
) -> Decimal:
    """
    定額法による年間減価償却費計算
    - 取得価額（建物のみ）= 取得価格 - 土地価格
    - 取得初年度: 月割り計算（取得月〜12月）
    - 最終年: 帳簿価額が1円になるよう調整
    """
    depreciable_cost = purchase_price - land_price
    rate = get_depreciation_rate(useful_life)
    full_year_amount = (depreciable_cost * rate).quantize(
        Decimal("1"), rounding=ROUND_DOWN
    )
    
    # 初年度月割り
    if fiscal_year == purchase_date.year:
        months = 13 - purchase_date.month
        return (full_year_amount * months / 12).quantize(
            Decimal("1"), rounding=ROUND_DOWN
        )
    
    return full_year_amount
```

---

## 9. CSV出力: **Python標準 `csv` モジュール**

**選定理由**: 外部依存なし。確定申告ツール（国税庁e-Taxや市販の税務ソフト）が読み込める標準CSV形式（UTF-8 BOM付き）で出力。

```python
# utils/csv_export.py
import csv
import io

def generate_tax_report_csv(year: int, data: dict) -> bytes:
    """
    不動産所得収支内訳書 準拠フォーマットのCSV生成
    UTF-8 BOM付き（Excelでの文字化け防止）
    """
    output = io.StringIO()
    writer = csv.writer(output)
    
    # ヘッダー行
    writer.writerow(["物件名", "住所", "構造", "取得日", ...])
    
    # データ行
    for row in data["properties"]:
        writer.writerow([...])
    
    # UTF-8 BOM付きで返却（Excelで開いた際の文字化け防止）
    return ('\ufeff' + output.getvalue()).encode('utf-8')
```

---

## 10. テスト: **pytest**

```python
# requirements-dev.txt
pytest==7.4.0
pytest-asyncio==0.21.0
httpx==0.24.0   # FastAPI TestClient用
```

**テスト重点領域**:

| テスト対象 | 理由 |
|-----------|------|
| 減価償却計算 | 法令準拠の数値計算。境界値（初年度・最終年）を重点テスト |
| 日割り計算 | 月末・月初・うるう年等の境界値 |
| 入金状況更新 | 一部入金・完済・過入金の状態遷移 |
| CSRF検証 | トークン有無・不一致のケース |
| セッション認証 | タイムアウト・ロックアウトのケース |
| CSV出力 | 不動産所得計算の正確性 |

---

## 11. 依存ライブラリ一覧

### `requirements.txt`（本番）

```text
# Web フレームワーク
fastapi==0.104.1
uvicorn[standard]==0.24.0
python-multipart==0.0.6    # フォームデータ解析

# テンプレート
jinja2==3.1.2

# データベース・ORM
sqlalchemy==2.0.23
alembic==1.12.0            # マイグレーション（将来対応）

# 認証・セキュリティ
passlib[bcrypt]==1.7.4     # パスワードハッシュ
itsdangerous==2.1.2        # セッション署名
python-dotenv==1.0.0       # 環境変数管理

# バリデーション（FastAPIに内包）
pydantic==2.4.2

# 日付処理
python-dateutil==2.8.2

# 標準ライブラリのみ（外部依存なし）
# csv, io, secrets, hashlib, logging, decimal
```

### `requirements-dev.txt`（開発・テスト）

```text
pytest==7.4.0
pytest-asyncio==0.21.0
httpx==0.24.0
black==23.10.0             # コードフォーマッター
flake8==6.1.0              # リンター
mypy==1.6.0                # 型チェッカー
```

---

## 12. セキュリティチェックリスト

| 項目 | 実装方法 | ステータス |
|------|---------|---------|
| パスワードハッシュ（bcrypt） | `passlib[bcrypt]` | ✅ 設計済み |
| HTTPS強制（本番） | Nginx + Let's Encrypt / 環境設定 | ✅ 設計済み |
| CSRFトークン | カスタムミドルウェア | ✅ 設計済み |
| セッション固定化対策 | ログイン後にID再生成 | ✅ 設計済み |
| セッションタイムアウト（30分） | `auth_guard.py` | ✅ 設計済み |
| ログインロック（5回失敗） | `AuthService` | ✅ 設計済み |
| SQLインジェクション対策 | SQLAlchemy ORM パラメータバインド | ✅ 設計済み |
| XSS対策 | Jinja2 `autoescape=True` | ✅ 設計済み |
| 個人情報監査ログ | `AuditLog` テーブル + `AuditService` | ✅ 設計済み |
| 鍵番号マスキング | テンプレート表示制御 | ✅ 設計済み |
| DBファイル権限管理 | OS権限（`chmod 600`）+ 運用ガイド | ✅ 設計済み |
| Content-Security-Policy | レスポンスヘッダー設定 | ✅ 設計済み |
| X-Frame-Options | `DENY` に設定 | ✅ 設計済み |
| HTTP Strict-Transport-Security | 本番環境でのみ有効 | ✅ 設計済み |

---

## 13. 技術スタック全体サマリー

```
┌────────────────────────────────────────────────────────────────┐
│                      技術スタック一覧                             │
├──────────────────┬─────────────────────┬──────────────────────┤
│ レイヤー          │ 技術                │ バージョン            │
├──────────────────┼─────────────────────┼──────────────────────┤
│ Web サーバー      │ Uvicorn             │ 0.24.0               │
│ API フレームワーク │ FastAPI             │ 0.104.1              │
│ テンプレート      │ Jinja2              │ 3.1.2                │
│ CSS フレームワーク │ Bootstrap           │ 5.3.x                │
│ グラフ描画        │ Chart.js            │ 4.x (CDN)            │
│ ORM              │ SQLAlchemy          │ 2.0.23               │
│ マイグレーション   │ Alembic             │ 1.12.0               │
│ データベース      │ SQLite (WAL)        │ 3.43.x (組み込み)    │
│ パスワードハッシュ │ passlib[bcrypt]     │ 1.7.4                │
│ セッション        │ itsdangerous        │ 2.1.2                │
│ バリデーション    │ Pydantic            │ 2.4.2                │
│ 言語             │ Python              │ 3.11+                │
│ テスト           │ pytest              │ 7.4.0                │
│ CI/CD            │ なし（ローカル運用）  │ —                    │
└──────────────────┴─────────────────────┴──────────────────────┘
```

### 外部サービス依存: **ゼロ**

本システムは以下の外部サービスに一切依存しない。ローカル環境のみで完結する。

| 種別 | 対応 |
|------|------|
| 外部認証サービス（Auth0等） | ❌ 不使用 |
| 外部メール送信サービス | ❌ 不使用（アラートは画面表示のみ） |
| クラウドストレージ | ❌ 不使用（ローカルファイルシステム） |
| CDN（Bootstrap/Chart.js） | ⚠️ 開発時のみ推奨。本番はベンダーファイルをローカルコピー推奨 |
| 外部API | ❌ 不使用 |

---

## 14. 将来拡張への考慮

| 検討事項 | 現在の判断 | 将来の選択肢 |
|---------|-----------|-----------|
| DBの暗号化 | SQLiteファイルはOS権限で保護 | SQLCipher（Phase 3）への移行可能 |
| PDF出力 | Phase 3の機能 | `reportlab` または `weasyprint` |
| 領収書画像管理 | Phase 3の機能 | `Pillow` でサムネイル生成 |
| スマホアプリ化 | 要件外 | FastAPIのJSON APIは既に設計済み |
| マルチテナント対応 | 要件外 | PostgreSQL移行が前提条件 |
| 自動バックアップ | 手動で十分 | `APScheduler` + クラウドストレージ |
