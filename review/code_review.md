# シェアハウス管理基幹システム — コードレビュー報告書

**レビュー日時**: 2025年  
**対象**: `src/backend/` (Python/FastAPI) ・ `src/frontend/` (TypeScript/React/Next.js)  
**レビュアー**: Code Reviewer

---

## エグゼクティブサマリー

全体的に高い品質でシステムが実装されています。セキュリティ対策（JWT 認証・アカウントロック・監査ログ）や OpenAPI スキーマ整合性、ドミトリー対応など、要件に忠実に設計されています。一方で以下の **Critical / Major** 課題が発見されており、本番稼働前に必ず対処が必要です。

| 重要度 | 件数 |
|--------|------|
| Critical | 4 |
| Major | 8 |
| Minor | 7 |
| Suggestion | 5 |

---

## 🔴 Critical Issues

### C-1. JWT シークレットキーのハードコード
**ファイル**: `src/backend/routers/v1/deps.py:28`

```python
_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "CHANGE_ME_IN_PRODUCTION_USE_256BIT_RANDOM_KEY")
```

**問題**: 環境変数が未設定の場合、デフォルトの既知文字列でトークンが署名される。攻撃者が正規のトークンを偽造できる。  
**修正案**:
```python
_SECRET_KEY: str = os.environ["JWT_SECRET_KEY"]  # 必須化、デフォルト削除
```
起動時に未設定なら ValueError で即座にフェイル。`infra/.env.example` に必須フィールドとして明示。

---

### C-2. `GET /api/v1/auth/me` の response_model が `dict` 型
**ファイル**: `src/backend/routers/v1/auth.py:130`

```python
@router.get("/me", summary="現在のユーザー情報取得", response_model=dict)
```

**問題**: `response_model=dict` では OpenAPI スキーマに型情報が出力されず、フロントエンドの型安全性が破綻する。`LoginResponse`(`api.ts`)との不整合も発生。  
**修正案**:
```python
class AdminUserResponse(BaseModel):
    id: int
    username: str
    last_login_at: Optional[datetime] = None
    created_at: datetime

@router.get("/me", response_model=AdminUserResponse)
```

---

### C-3. `GET /api/v1/properties/{id}` の response_model が `dict` 型
**ファイル**: `src/backend/routers/v1/properties.py:162`

```python
@router.get("/{property_id}", response_model=dict, summary="物件詳細取得")
def get_property(...) -> dict:
```

**問題**: `occupancy_summary` を含む詳細レスポンスに型スキーマがない。フロントエンドの `PropertyDetailResponse` 型と実際のレスポンス構造が乖離している。  
**修正案**: 専用の `PropertyDetailResponse` Pydantic スキーマを定義し `response_model` に指定する。

---

### C-4. `database.py` に `create_tables()` / `init_system_configs()` が存在しない
**ファイル**: `src/backend/database.py` ・ `src/backend/main.py:21`

```python
# main.py
from src.backend.database import SessionLocal, create_tables, init_system_configs
```

**問題**: `database.py` には `init_db()` しか定義されておらず `create_tables` / `init_system_configs` が存在しない。アプリ起動時に `ImportError` が発生する。  
**修正案**:
```python
# database.py に追加
def create_tables() -> None:
    from src.backend import models  # noqa
    Base.metadata.create_all(bind=engine)

def init_system_configs(db: Session) -> None:
    defaults = {"rent_due_day": "25", ...}
    for key, value in defaults.items():
        if not db.query(SystemConfig).filter_by(config_key=key).first():
            db.add(SystemConfig(config_key=key, config_value=value))
    db.commit()
```

---

## 🟠 Major Issues

### M-1. フロントエンド `LoginResponse` 型とバックエンドの不整合
**ファイル**: `src/frontend/src/types/api.ts:15` ・ `src/backend/routers/v1/auth.py`

```typescript
// api.ts
export interface LoginResponse {
  message: string;
  username: string;
}
```
```python
# auth.py — 実際のレスポンス
return TokenResponse(access_token=token, token_type="bearer", expires_in=expires_in)
```

**問題**: バックエンドは `TokenResponse`（`access_token`, `token_type`, `expires_in`）を返すが、フロントエンド型は `message` / `username` を期待している。`api-client.ts:96` の `if (res.access_token)` は実際には型的に存在しない可能性。  
**修正案**: `api.ts` の `LoginResponse` を `TokenResponse` に正しくマッピングする。

```typescript
export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}
```

---

### M-2. `TenantListResponse` 型の不整合（items vs tenants フィールド名）
**ファイル**: `src/frontend/src/types/api.ts:161` ・ `src/backend/schemas.py`

```typescript
// api.ts — TenantListResponse
export interface TenantListResponse {
  tenants: TenantListItem[];  // TenantListItem 型
  ...
}
```
```python
# schemas.py — バックエンドの実際のレスポンス
class TenantListResponse(BaseModel):
    tenants: List[TenantResponse]  # TenantResponse 型 (フィールド名が異なる)
    total: int
```

**問題**: フロントエンドの `TenantListItem` には `property_name`, `room_number`, `rent_status`, `overdue_months` などのフィールドがあるが、バックエンドの `TenantResponse` にはこれらが存在しない。`tenants/page.tsx` の `tenant.property_name` 等が実行時に `undefined` となる。  
**修正案**: バックエンドで `TenantListItem` に対応するスキーマを定義し、JOIN クエリで必要なフィールドを返すように修正。

---

### M-3. `rentApi.billings()` のエンドポイントパス誤り
**ファイル**: `src/frontend/src/lib/api-client.ts:232`

```typescript
return apiFetch<RentBillingListResponse>(`/api/v1/billings${query}`, {
```

**問題**: バックエンドのルートは `/api/v1/rent/billings` だが、フロントエンドは `/api/v1/billings` を呼んでいる（`/rent/` プレフィックスが欠落）。同様に `generate`, `addPayment`, `cancelPayment` も `/rent/` プレフィックスが欠落。  
**修正案**:
```typescript
return apiFetch<RentBillingListResponse>(`/api/v1/rent/billings${query}`, {
```

---

### M-4. `financeApi.expenses()` / `financeApi.createExpense()` のエンドポイントパス誤り
**ファイル**: `src/frontend/src/lib/api-client.ts:268,278`

```typescript
return apiFetch<ExpenseResponse[]>(`/api/v1/expenses${query}`, {  // 誤
return apiFetch<ExpenseResponse>("/api/v1/expenses", {  // 誤
```

**問題**: バックエンドは `/api/v1/finance/expenses` だが、フロントエンドは `/api/v1/expenses` を呼び出している。404 エラーとなる。  
**修正案**: `/api/v1/finance/expenses` に修正。

---

### M-5. `propertiesApi.deactivate()` のエンドポイントが存在しない
**ファイル**: `src/frontend/src/lib/api-client.ts:199`

```typescript
deactivate: (id: number) =>
  apiFetch<MessageResponse>(`/api/v1/properties/${id}/deactivate`, {
    method: "POST",
  }),
```

**問題**: バックエンドは `DELETE /api/v1/properties/{id}` で論理削除するが、フロントエンドは存在しない `POST /api/v1/properties/{id}/deactivate` を呼んでいる。  
**修正案**: `method: "DELETE"` に変更し、パスを `/api/v1/properties/${id}` にする。

---

### M-6. ドミトリー入居時の `occupied_count` カウントロジックにバグ
**ファイル**: `src/backend/routers/v1/tenants.py:209`

```python
occupied_count = sum(1 for b in all_beds if b.status == "occupied") + 1
if occupied_count >= room.capacity:
    room.status = "occupied"
```

**問題**: `db.flush()` 後にベッドのステータスを `occupied` に更新する前の段階でカウントしているため、今回入居したベッドが二重カウントされる可能性がある。`bed.status = "occupied"` をカウント前に実行するか、コミット後の状態を使う必要がある。  
**修正案**:
```python
bed.status = "occupied"
db.flush()  # ステータス更新を反映してから
all_beds = db.query(DormitoryBed).filter_by(room_id=room.id).all()
occupied_count = sum(1 for b in all_beds if b.status == "occupied")
if occupied_count >= room.capacity:
    room.status = "occupied"
```

---

### M-7. `localStorage` によるトークン管理（XSS リスク）
**ファイル**: `src/frontend/src/lib/api-client.ts:65-77`

```typescript
function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("access_token");
}
```

**問題**: `localStorage` に JWT を保存すると、XSS 攻撃によりトークンを盗取される。個人情報・金融データを扱うシステムとして重大なリスク。  
**修正案**: `httpOnly` Cookie（SameSite=Strict）でトークンを管理し、JS からアクセス不可にする。バックエンドのログイン API で `Set-Cookie` レスポンスヘッダーを返す方式に変更する。

---

### M-8. `_write_audit` 関数が各ルーターに重複定義（DRY 原則違反）
**ファイル**: `src/backend/routers/v1/auth.py`, `tenants.py`, `properties.py`, `rooms.py`, `finance.py`, `rent.py`

**問題**: 6 つのルーターファイルに同一・類似の `_write_audit()` 関数が重複実装されている。メンテナンス性が低く、バグ修正時の漏れリスクがある。  
**修正案**: `src/backend/utils/audit.py` に共通化し、各ルーターからインポートする。

```python
# utils/audit.py
def write_audit(db: Session, action: str, entity_type: str, entity_id, ip: str, old=None, new=None) -> None:
    ...
```

---

### M-9. `login/page.tsx` での `Metadata` 型インポートが使用されていない
**ファイル**: `src/frontend/src/app/login/page.tsx:4`

```typescript
import type { Metadata } from "next";
```

**問題**: `"use client"` ディレクティブを持つページで `Metadata` をインポートしているが、使用されていない。さらに `"use client"` コンポーネントでは `export const metadata` は動作しない（サーバーコンポーネントのみ）。  
**修正案**: 未使用インポートを削除。メタデータはレイアウトまたは親のサーバーコンポーネントで定義する。

---

## 🟡 Minor Issues

### m-1. `Lease.is_active` が Python プロパティだが `LeaseResponse` では `model_validate` で変換
**ファイル**: `src/backend/models.py:240` ・ `schemas.py`

```python
@property
def is_active(self) -> bool:
    today = date.today()
    if self.move_out_date is None:
        return True
    return self.move_out_date >= today
```

`model_config = ConfigDict(from_attributes=True)` で `Lease` ORM → `LeaseResponse` に変換する際、Python `@property` は SQLAlchemy の `from_attributes` で読み取られるため動作は正しい。ただし、DB クエリでの `filter(Lease.is_active == True)` などは使えない点に注意（`move_out_date IS NULL OR move_out_date >= today` を使う必要がある）。コメントで明示推奨。

---

### m-2. `MoveOutRequest` の `TenantPaymentHistoryResponse` に `history` vs `billing_history` の不整合
**ファイル**: `src/backend/schemas.py` ・ `src/frontend/src/types/api.ts:299`

```python
# schemas.py
class TenantPaymentHistoryResponse(BaseModel):
    history: List[BillingHistoryItem]  # "history" フィールド
```
```typescript
// api.ts
export interface TenantPaymentHistoryResponse {
  billing_history: BillingHistoryItem[];  // "billing_history" フィールド
}
```

**問題**: フィールド名が一致しないため、フロントエンドで `undefined` となる。  
**修正案**: どちらかに統一（`history` を推奨）。

---

### m-3. `get_property` の `response_model=dict` を返す際の `model_dump()` 呼び出し
**ファイル**: `src/backend/routers/v1/properties.py:193`

```python
prop_resp = _property_to_response(prop)
return {
    **prop_resp.model_dump(),
    "rooms": room_items,
    ...
}
```

C-3 で指摘した問題の派生。`prop_resp.model_dump()` の `Decimal` フィールドが JSON シリアライズ不可となる場合がある（FastAPI が `PropertyResponse` 経由なら自動変換するが、`dict` 型として返す際は手動変換が必要）。

---

### m-4. `login/page.tsx` でアカウントロック時の HTTP 423 は標準的ではない
**ファイル**: `src/frontend/src/app/login/page.tsx:33`

```typescript
case 423:
  setError("アカウントがロックされています。...");
```

**問題**: バックエンドはアカウントロック時に `403 Forbidden` を返すが（`auth.py:88`）、フロントエンドは 423 をチェックしている。実際の 403 は汎用エラーハンドリングに落ちてしまう。  
**修正案**: `case 403:` に修正する。

---

### m-5. `finance/page.tsx` の `fetchExpenses` でエラーが無視されている
**ファイル**: `src/frontend/src/app/finance/page.tsx`

```typescript
} catch {
  // エラーは無視（サマリーが主）
}
```

**問題**: 経費データ取得エラーが完全に無視され、ユーザーに通知されない。  
**修正案**: 最低限のエラーログか、控えめな UI 通知（トースト等）を追加する。

---

### m-6. `DepreciationScheduleResponse` に `is_booked` フィールドが欠落
**ファイル**: `src/backend/schemas.py` ・ `src/frontend/src/types/api.ts:254`

バックエンドの `DepreciationSchedule` モデルには `is_booked` フィールドがあるが、`DepreciationScheduleResponse` スキーマおよびフロントエンド型に含まれていない。確定申告での計上済み判定に必要。

---

### m-7. `Navigation.tsx` が `'use client'` で全体の Server Component 化を阻害
**ファイル**: `src/frontend/src/app/layout.tsx` ・ `src/frontend/src/components/Navigation.tsx`

`layout.tsx` がサーバーコンポーネントであるにも関わらず、`Navigation` が `'use client'` のため、子コンポーネントへのサーバーコンポーネントの恩恵（RSC ストリーミング等）が制限される。ルーティングロジックやログアウト処理は必要だが、静的なナビリンク部分をサーバーコンポーネントに分離し、インタラクティブ部分のみを Client Component にする設計が望ましい。

---

## 💡 Suggestions

### S-1. `ExpenseCreate.fiscal_year` の自動算出をクライアント任せにしない
**ファイル**: `src/backend/routers/v1/finance.py`

`fiscal_year = body.fiscal_year or body.expense_date.year` はサーバー側で正しく動作しているが、日本の確定申告は暦年（1月〜12月）のため特に問題はない。ただし将来の会計年度開始月変更（例: 4月〜3月）に備え、`SystemConfig` の `fiscal_year_start_month` を考慮したロジックへの拡張を検討する。

---

### S-2. `X-Forwarded-For` ヘッダーの検証強化
**ファイル**: `src/backend/routers/v1/deps.py:82`

```python
forwarded_for = request.headers.get("X-Forwarded-For")
if forwarded_for:
    return forwarded_for.split(",")[0].strip()
```

**問題**: プロキシを経由しない直接接続でも `X-Forwarded-For` を偽装できる。ロードバランサー/リバースプロキシの IP を信頼済みリストで制限する運用を検討する。

---

### S-3. `update_tenant()` で `None` フィールドをクリアできない
**ファイル**: `src/backend/routers/v1/tenants.py:261`

```python
elif value is not None:
    setattr(tenant, field, value)
```

フィールドを意図的に `null` にクリアしたい場合（例: メモ削除）にできない。`exclude_none=False` で受け取って `None` もセット可能にするか、明示的な `PATCH` の設計を検討する。

---

### S-4. `RentBilling.is_overdue` の重複計算
**ファイル**: `src/backend/models.py:285` ・ `src/backend/routers/v1/rent.py:73`

`RentBilling.is_overdue` は ORM プロパティとして定義されており、`rent.py` の `_billing_to_detail_item` でも同じロジックが再実装されている。ORM プロパティを直接利用するか、どちらかに統一する。

---

### S-5. フロントエンドの `propertiesApi.list()` の戻り値型
**ファイル**: `src/frontend/src/lib/api-client.ts:177`

```typescript
return apiFetch<PropertyListItem[]>(`/api/v1/properties${query}`, {
```

バックエンドは `PropertyListResponse` (`{ properties: [...], total: int }`) を返すが、フロントエンドは `PropertyListItem[]` を期待している。ラッパーオブジェクトの `.properties` を取り出す処理が必要。

---

## ✅ 良い実装

- **セキュリティ設計**: bcrypt + タイミング攻撃対策 (`dummy_verify`)、アカウントロック、セキュリティヘッダーミドルウェア、全エンドポイントに `get_current_user` 依存
- **監査ログ**: 全 CRUD 操作を `AuditLog` に記録し、IP アドレス・変更前後の値を保存
- **個人情報マスキング**: 電話番号（末尾4桁）・鍵番号（末尾2桁）のマスキング実装
- **SQLite WAL モード**: `PRAGMA journal_mode=WAL` + `foreign_keys=ON` で信頼性確保
- **日割り計算**: `_calc_prorate()` の `Decimal` 使用で丸め誤差を防止
- **ドミトリー対応**: ベッド単位の管理・稼働率計算が正確に実装
- **Pydantic v2 バリデーション**: 各スキーマに `@field_validator` で入力値検証
- **CORS 設定**: `ALLOWED_ORIGINS` 環境変数で本番/開発を分離
- **Next.js App Router**: `layout.tsx` でメタデータを正しく Server Component で管理
- **OpenAPI タグ**: 全エンドポイントにタグが付与され、`/docs` が整理されている
- **論理削除**: `is_active` フラグによる削除で帳簿保存義務に対応

---

## 優先対応リスト

| 優先度 | ID | 内容 |
|-------|----|------|
| 🔴 即対応 | C-4 | `create_tables` / `init_system_configs` が存在しない → 起動不可 |
| 🔴 即対応 | C-1 | JWT シークレットの必須化 |
| 🔴 即対応 | C-2,C-3 | `response_model=dict` の型スキーマ修正 |
| 🔴 即対応 | M-1 | `LoginResponse` 型の不整合 → ログイン不能の可能性 |
| 🔴 即対応 | M-3,M-4 | API エンドポイントパス誤り → 家賃・財務機能が全て 404 |
| 🟠 優先対応 | M-7 | localStorage JWT → httpOnly Cookie に移行 |
| 🟠 優先対応 | M-2 | `TenantListItem` の不整合修正 |
| 🟠 優先対応 | M-5 | `deactivate` エンドポイントパス修正 |
| 🟡 通常対応 | m-2 | `history` vs `billing_history` フィールド名統一 |
| 🟡 通常対応 | m-4 | ログイン 403 ハンドリング修正 |
| 🟡 通常対応 | M-8 | `_write_audit` 共通化 |
