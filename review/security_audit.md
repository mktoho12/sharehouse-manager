# セキュリティ監査レポート
## シェアハウス管理基幹システム

| 項目 | 内容 |
|------|------|
| 監査日 | 2025-01-27 |
| 対象バージョン | v1.0.0 |
| 監査担当 | Security Reviewer |
| 対象範囲 | バックエンド (FastAPI) / フロントエンド (Next.js) / インフラ (Docker) |

---

## エグゼクティブサマリー

シェアハウス管理基幹システムのソースコードをOWASP Top10 2021に基づいて監査した結果、
**Critical: 3件、Major: 5件、Minor: 4件、Suggestion: 0件** の脆弱性・改善点を確認した。

最も深刻な問題は **① PII（住人個人情報）の平文DB保存**、**② JWTシークレットキーのデフォルト値ハードコード**、
**③ JWTトークンのlocalStorage保存** の3点であり、いずれも個人情報漏洩・不正アクセスに直結する。
これらは即時対応が必要である。

| 深刻度 | 件数 |
|--------|------|
| 🔴 Critical | 3 |
| 🟠 Major | 5 |
| 🟡 Minor | 4 |
| 💡 Suggestion | 1 |
| **合計** | **13** |

---

## 良好な実装（評価ポイント）

監査の結果、以下のセキュリティ実装は適切・優秀と評価される。

| 実装 | 評価 |
|------|------|
| bcryptによるパスワードハッシュ化（rounds=12） | ✅ 適切 |
| タイミング攻撃対策の`dummy_verify()`呼び出し | ✅ 良好 |
| アカウントロック機能（5回失敗で30分ロック） | ✅ 適切 |
| SQLAlchemy ORMによるSQLインジェクション防止 | ✅ 適切 |
| Pydanticによる入力バリデーション（allowlistベース） | ✅ 適切 |
| CORSの環境変数による制御（ALLOWED_ORIGINS） | ✅ 良好 |
| セキュリティヘッダーミドルウェア（X-Frame-Options等） | ✅ 良好 |
| 全操作の監査ログ記録（AuditLog） | ✅ 良好 |
| Dockerの非rootユーザー実行（UID:10001） | ✅ 適切 |
| read_onlyコンテナ + cap_drop: ALL | ✅ 優秀 |
| seccompプロファイル適用 | ✅ 優秀 |
| バックアップファイルのFernet暗号化（backup.sh） | ✅ 良好 |
| 電話番号・鍵番号のマスキング（APIレスポンス層） | ✅ 適切 |
| Reactデフォルトエスケープ（dangerouslySetInnerHTML不使用） | ✅ 適切 |
| NEXT_PUBLIC_変数への機密情報なし | ✅ 適切 |
| next.config.tsのリライト設定（オープンリダイレクトなし） | ✅ 適切 |

---

## 脆弱性詳細

### 🔴 CRITICAL-01: PII（住人個人情報）のDBフィールド平文保存

**OWASP分類**: A02:2021 – Cryptographic Failures  
**関連法令**: 個人情報保護法 第20条（安全管理措置）  
**対象ファイル**: `src/backend/models.py`, `src/backend/routers/v1/tenants.py`

**問題の詳細**:

住人テーブル（`tenants`）の以下のPIIフィールドがSQLiteに**平文で保存**されている。

```
full_name               # 氏名
email                   # メールアドレス
phone                   # 電話番号
emergency_contact_name  # 緊急連絡先氏名
emergency_contact_phone # 緊急連絡先電話番号
```

`.env.example` に `FIELD_ENCRYPTION_KEY` の項目が存在し設計上は暗号化が想定されているが、
**実際の暗号化/復号コードがmodels.py・tenants.pyに存在しない**。
DBファイル（`sharehouse.db`）が流出した場合、全住人の個人情報が平文で閲覧可能となる。

**影響範囲**:
- データ侵害時に全住人の個人情報が漏洩
- 個人情報保護法違反リスク
- 管理者の信頼失墜

**推奨対策**:

```python
# utils/security.py に追加
from cryptography.fernet import Fernet
from sqlalchemy import String
from sqlalchemy.types import TypeDecorator

class EncryptedString(TypeDecorator):
    """Fernet暗号化TypeDecorator"""
    impl = String
    cache_ok = True
    
    def __init__(self, *args, **kwargs):
        self._fernet = None
        super().__init__(*args, **kwargs)
    
    @property
    def fernet(self):
        if self._fernet is None:
            key = os.environ.get("FIELD_ENCRYPTION_KEY", "")
            if not key:
                raise ValueError("FIELD_ENCRYPTION_KEY が設定されていません")
            self._fernet = Fernet(key.encode())
        return self._fernet
    
    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return self.fernet.encrypt(value.encode()).decode()
    
    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return self.fernet.decrypt(value.encode()).decode()
```

---

### 🔴 CRITICAL-02: JWTシークレットキーのデフォルト値ハードコード

**OWASP分類**: A02:2021 – Cryptographic Failures  
**対象ファイル**: `src/backend/routers/v1/deps.py`

**問題の詳細**:

```python
# 現在の実装（危険）
_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "CHANGE_ME_IN_PRODUCTION_USE_256BIT_RANDOM_KEY")
```

`JWT_SECRET_KEY` が未設定の場合に既知の固定値がデフォルトとして使用される。
本番環境でこのデフォルト値のまま起動した場合、攻撃者はこの既知キーで任意のJWTを偽造し、
管理者権限を取得することができる。

**推奨対策**:

```python
# 推奨実装（起動時に強制停止）
_raw_key = os.environ.get("JWT_SECRET_KEY")
if not _raw_key:
    raise ValueError("JWT_SECRET_KEY 環境変数が設定されていません。起動を中止します。")
if len(_raw_key.encode()) < 32:
    raise ValueError("JWT_SECRET_KEY は256bit（32バイト）以上の長さが必要です。")
_SECRET_KEY: str = _raw_key
```

---

### 🔴 CRITICAL-03: JWTトークンのlocalStorage保存（XSSによるトークン窃取リスク）

**OWASP分類**: A07:2021 – Identification and Authentication Failures  
**対象ファイル**: `src/frontend/src/lib/api-client.ts`

**問題の詳細**:

```typescript
// 現在の実装（危険）
function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("access_token");  // XSSで窃取可能
}

function storeToken(token: string): void {
  if (typeof window !== "undefined") {
    localStorage.setItem("access_token", token);  // XSSで窃取可能
  }
}
```

localStorageはJavaScriptから完全にアクセス可能なため、XSS脆弱性が存在した場合に
トークンが窃取されセッションハイジャックに繋がる。個人情報・金融データを扱う本システムでは影響が大きい。

**推奨対策**:

バックエンドがSet-CookieでHttpOnly Cookieを発行する方式に移行する。

```python
# auth.py のloginエンドポイントに追加
from fastapi import Response

@router.post("/login", ...)
def login(request: Request, body: LoginRequest, db: Session = Depends(get_db), response: Response = None):
    ...
    token, expires_in = create_access_token(subject=user.username)
    
    # HttpOnly Cookieでトークンを発行
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=os.getenv("ENV") == "production",  # HTTPS必須
        samesite="strict",
        max_age=expires_in,
        path="/api/v1",
    )
    return TokenResponse(access_token="", token_type="bearer", expires_in=expires_in)
```

---

### 🟠 MAJOR-01: DBバックアップAPIのWAL整合性問題と平文保存

**OWASP分類**: A05:2021 – Security Misconfiguration  
**対象ファイル**: `src/backend/routers/v1/system.py`

**問題の詳細**:

`create_backup()` が `shutil.copy2` でDBファイルをコピーしているが、WALモードでは
`sharehouse.db-wal` のトランザクションが本体DBにコミットされていない状態でコピーすると
不完全なバックアップになる可能性がある。
また、このAPIエンドポイント経由のバックアップは `backup.sh` と異なり**Fernet暗号化されない**。

```python
# 現在の実装（問題あり）
shutil.copy2(db_file, backup_file)  # WAL未考慮、平文
```

**推奨対策**:

```python
# 推奨実装（SQLite backup API使用）
import sqlite3
conn = sqlite3.connect(str(db_file))
backup_conn = sqlite3.connect(str(backup_file))
conn.backup(backup_conn)
backup_conn.close()
conn.close()

# Fernet暗号化
if os.getenv("FIELD_ENCRYPTION_KEY"):
    from cryptography.fernet import Fernet
    key = os.getenv("FIELD_ENCRYPTION_KEY").encode()
    f = Fernet(key)
    encrypted = f.encrypt(backup_file.read_bytes())
    backup_enc = backup_file.with_suffix(".db.enc")
    backup_enc.write_bytes(encrypted)
    backup_file.unlink()
```

---

### 🟠 MAJOR-02: OpenAPIドキュメントの本番環境での公開

**OWASP分類**: A05:2021 – Security Misconfiguration  
**対象ファイル**: `src/backend/main.py`

**問題の詳細**:

`FastAPI()` インスタンス生成時に `docs_url="/docs"`, `redoc_url="/redoc"`, `openapi_url="/openapi.json"` が
環境変数による制御なしに**常に有効**になっている。
本番環境でAPIスキーマが公開されると、攻撃者に全エンドポイント・パラメータ・レスポンス構造が開示される。

**推奨対策**:

```python
_is_production = os.getenv("ENV", "development") == "production"

app = FastAPI(
    ...
    docs_url=None if _is_production else "/docs",
    redoc_url=None if _is_production else "/redoc", 
    openapi_url=None if _is_production else "/openapi.json",
)
```

---

### 🟠 MAJOR-03: init-adminエンドポイントの認証なし公開

**OWASP分類**: A05:2021 – Security Misconfiguration  
**対象ファイル**: `src/backend/routers/v1/system.py`

**問題の詳細**:

`POST /api/v1/system/init-admin` は **認証なし**でアクセス可能なエンドポイントとして、
本番環境でも公開されている。`AdminUser` テーブルが空の場合（初回デプロイ直後や
DBリセット後）、このエンドポイントに任意のユーザー名・パスワードでPOSTすることで
**管理者アカウントを奪取**できる。

**推奨対策**:

```python
# system.py: 本番環境では無効化
@router.post("/init-admin", ...)
def init_admin(...):
    if os.getenv("ENV") == "production":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="このエンドポイントは本番環境では無効です。",
        )
    ...
```

---

### 🟠 MAJOR-04: X-Forwarded-ForヘッダーによるIPアドレス偽装

**OWASP分類**: A09:2021 – Security Logging and Monitoring Failures  
**対象ファイル**: `src/backend/routers/v1/deps.py`

**問題の詳細**:

```python
def get_client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()  # クライアントが任意に設定可能
```

リバースプロキシを経由しない直接接続や、信頼されていないプロキシ経由の場合、
クライアントが `X-Forwarded-For` を任意の値に設定できる。
これにより監査ログの `ip_address` が偽造可能となり、ブルートフォース対策も機能しない。

**推奨対策**:

```python
# uvicorn起動時に信頼するプロキシを設定
# entrypoint.sh等でproxies_countを設定するか、
# StarletteのProxyHeadersMiddlewareを使用する

from starlette.middleware.trustedhost import TrustedHostMiddleware

app.add_middleware(
    ProxyHeadersMiddleware,
    trusted_hosts=os.getenv("TRUSTED_PROXIES", "127.0.0.1").split(",")
)
```

---

### 🟠 MAJOR-05: ログイン失敗時の残試行回数の情報漏洩

**OWASP分類**: A07:2021 – Identification and Authentication Failures  
**対象ファイル**: `src/backend/routers/v1/auth.py`

**問題の詳細**:

```python
# 現在の実装（情報漏洩あり）
raise HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail=f"ユーザー名またはパスワードが正しくありません（残り{_MAX_FAILED_ATTEMPTS - user.failed_login_count}回）",
)
```

残試行回数を開示することで、攻撃者がロックアウト直前の残試行回数を把握できる。
アカウント存在確認と組み合わせた攻撃が容易になる。

**推奨対策**:

```python
# 推奨実装（情報を最小限に）
raise HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="ユーザー名またはパスワードが正しくありません",
)
```

---

### 🟡 MINOR-01: SQLiteデータベースファイルが平文（DBレベル暗号化なし）

**OWASP分類**: A02:2021 – Cryptographic Failures  
**対象ファイル**: `src/backend/database.py`

**問題の詳細**:

`sharehouse.db` ファイル自体は暗号化されていないSQLiteファイルとして保存される。
フィールドレベルの暗号化（CRITICAL-01対応）が実装されれば最低限の保護は達成できるが、
DBファイルが物理的に流出した場合に非PIIデータ（家賃・経費・物件情報）は平文で閲覧可能。

**推奨対策**:

- CRITICAL-01のフィールド暗号化を優先実装する
- さらに高いセキュリティが必要であればSQLCipher等のDBレベル暗号化を検討
- backups/配下のファイルは `backup.sh` でFernet暗号化されているため、バックアップからの漏洩リスクは低い

---

### 🟡 MINOR-02: レート制限（Rate Limiting）の未実装

**OWASP分類**: A04:2021 – Insecure Design  
**対象ファイル**: `src/backend/main.py`

**問題の詳細**:

全APIエンドポイントにレート制限が設定されていない。アカウントロック機能（5回/30分）はあるが、
複数IPからの分散型ブルートフォース攻撃や、その他のエンドポイントへのDoS攻撃に対して脆弱。

**推奨対策**:

```bash
pip install slowapi
```

```python
# main.py
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# auth.py のloginに適用
@limiter.limit("10/minute")
def login(request: Request, ...):
```

---

### 🟡 MINOR-03: パスワード強度要件が不十分

**OWASP分類**: A07:2021 – Identification and Authentication Failures  
**対象ファイル**: `src/backend/schemas.py`

**問題の詳細**:

現在の要件: 英数字混在、8文字以上のみ。大文字小文字の区別・記号なし。
`.env.example` では「12文字以上、大文字・小文字・数字・記号を含む」を推奨しているが、
コードレベルでは8文字英数字混在のみで受け付けてしまう。

**推奨対策**:

```python
@field_validator("new_password")
@classmethod
def validate_password_strength(cls, v: str) -> str:
    if len(v) < 12:
        raise ValueError("パスワードは12文字以上が必要です")
    if not any(c.isupper() for c in v):
        raise ValueError("大文字を1文字以上含める必要があります")
    if not any(c.islower() for c in v):
        raise ValueError("小文字を1文字以上含める必要があります")
    if not any(c.isdigit() for c in v):
        raise ValueError("数字を1文字以上含める必要があります")
    if not any(c in "!@#$%^&*()_+-=[]{}|;:,.<>?" for c in v):
        raise ValueError("記号を1文字以上含める必要があります")
    return v
```

---

### 🟡 MINOR-04: フロントエンドのContent-Security-Policy（CSP）未設定

**OWASP分類**: A05:2021 – Security Misconfiguration  
**対象ファイル**: `src/frontend/next.config.ts`

**問題の詳細**:

`next.config.ts` の `headers()` 設定に `X-Frame-Options`・`X-Content-Type-Options` 等は設定されているが、
`Content-Security-Policy` が未設定。Reactのデフォルトエスケープは有効だが、
CSPによる多層防御が欠如している。

**推奨対策**:

```typescript
// next.config.ts
{
  key: "Content-Security-Policy",
  value: [
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",  // Tailwind CSS対応
    "img-src 'self' data:",
    "connect-src 'self'",
    "font-src 'self'",
    "frame-ancestors 'none'",
  ].join("; "),
},
```

---

### 💡 SUGGESTION-01: JWT有効期限とトークン無効化の強化

**対象ファイル**: `src/backend/routers/v1/auth.py`

**詳細**:

現在の実装では、JWTはステートレスのためサーバー側での明示的な無効化ができない。
パスワード変更後のセッション無効化はコメントに記載されているが実装されていない。

**推奨対策**:

- パスワード変更時にJWT発行時刻（`iat`）をDBに記録し、`get_current_user` 時に確認する
- または短いアクセストークン（15分）+ リフレッシュトークン（Cookie）の組み合わせを採用

---

## OWASP Top10 2021 対応状況マトリクス

| OWASP分類 | 状態 | 主要な問題・対策 |
|-----------|------|-----------------|
| A01: アクセス制御の不備 | ✅ 概ね良好 | 全エンドポイントにBearer認証を要求 |
| A02: 暗号化の失敗 | ❌ 要対応 | CRIT-01（PII平文）、CRIT-02（JWTキー）|
| A03: インジェクション | ✅ 良好 | SQLAlchemy ORM使用、パラメータ化クエリ |
| A04: 安全でない設計 | 🟡 要改善 | レート制限未実装（MINOR-02） |
| A05: セキュリティ設定ミス | ❌ 要対応 | /docs本番公開（MAJOR-02）、init-admin（MAJOR-03） |
| A06: 脆弱なコンポーネント | ✅ 概ね良好 | 最新バージョン使用、定期的な更新が必要 |
| A07: 認証・認可の失敗 | ❌ 要対応 | CRIT-03（localStorage）、MAJOR-05（残回数漏洩）|
| A08: データとソフトウェアの整合性 | ✅ 良好 | 監査ログ実装済み |
| A09: セキュリティログとモニタリングの失敗 | 🟡 要改善 | IPアドレス偽装リスク（MAJOR-04）|
| A10: サーバーサイドリクエストフォージェリ | ✅ 該当なし | 外部URL取得APIなし |

---

## 個人情報保護法・日本法準拠状況

| 条文 | 要求事項 | 現状 | 対応要否 |
|------|----------|------|---------|
| 第20条 | 安全管理措置 | ❌ PIIの平文保存 | **要対応（CRIT-01）** |
| 第21条 | 利用目的の特定 | - | アプリ要件外 |
| 第23条 | 第三者提供の制限 | ✅ APIは内部のみ | 問題なし |
| 所得税法 第231条 | 帳簿書類の保存（7年） | ✅ 論理削除・監査ログ | 問題なし |
| 借地借家法 | 定期借家・普通借家の管理 | ✅ contract_type実装 | 問題なし |

---

## 優先対応ロードマップ

### フェーズ1 - 即時対応（1週間以内）

| 優先度 | 対象 | 対応内容 |
|--------|------|---------|
| P0 | CRIT-01 | PIIフィールド暗号化実装（Fernet TypeDecorator） |
| P0 | CRIT-02 | JWTキーのデフォルト値除去と起動時バリデーション |
| P0 | CRIT-03 | localStorage→HttpOnly Cookie移行 |
| P1 | MAJOR-02 | 本番環境でのOpenAPIドキュメント非公開化 |
| P1 | MAJOR-03 | init-adminエンドポイントの本番無効化 |

### フェーズ2 - 短期対応（1ヶ月以内）

| 優先度 | 対象 | 対応内容 |
|--------|------|---------|
| P2 | MAJOR-01 | バックアップAPIのSQLite backup API使用・暗号化対応 |
| P2 | MAJOR-04 | 信頼できるプロキシからのみX-Forwarded-For受け入れ |
| P2 | MAJOR-05 | ログイン失敗メッセージから残回数削除 |
| P3 | MINOR-02 | レート制限実装（slowapi or Nginx） |

### フェーズ3 - 中期対応（3ヶ月以内）

| 優先度 | 対象 | 対応内容 |
|--------|------|---------|
| P4 | MINOR-03 | パスワード強度要件強化（12文字、記号必須） |
| P4 | MINOR-04 | フロントエンドCSP設定 |
| P5 | SUGGESTION-01 | パスワード変更後のセッション無効化 |

---

## 監査ツール・手法

| 手法 | 内容 |
|------|------|
| コードレビュー | src/配下の全ソースコードを手動レビュー |
| OWASP Top10 2021 | 各カテゴリに基づくチェック |
| 設計文書レビュー | design/, infra/, docs/の全ドキュメント確認 |
| セキュリティヘッダー確認 | HTTPレスポンスヘッダーの設定確認 |
| 環境変数管理確認 | .env.example, docker-compose.ymlの確認 |

---

## 変更履歴

| 日付 | バージョン | 変更内容 |
|------|-----------|---------|
| 2025-01-27 | 1.0.0 | 初版作成 |
