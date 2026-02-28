# 法令遵守レポート（コンプライアンスレビュー）

**システム名**: シェアハウス管理基幹システム  
**レポート作成日**: 2025年  
**バージョン**: v2.0.0（ソースコード全体精査・完全改訂版）  
**作成者**: 法務担当エージェント  
**レビュー対象**: requirements/、design/、src/ の全成果物  
**前回バージョン**: v1.0.0（2025年 初版）

---

## エグゼクティブサマリー

本レポートは、シェアハウス管理基幹システムが日本の関連法令（借地借家法・民法・個人情報保護法・消費者契約法・所得税法）に準拠しているかを、**実際のソースコード・スキーマ・設計ドキュメントを精査した上で**評価したものです。

| 法令 | 総合評価 | 主な状況 |
|------|----------|----------|
| 個人情報保護法 | ⚠️ 要対応 | PII平文保存・利用目的明示が未整備 |
| 借地借家法 | ✅ 概ね適合 | データ保持ルールは正しく設計済み |
| 民法（債権法） | ✅ 概ね適合 | 敷金精算・日割り計算は適切 |
| 所得税法（帳簿保存義務） | ✅ 概ね適合 | 削除禁止の設計が対応済み |
| 消費者契約法 | ✅ 概ね適合 | 不当条項に相当する設計なし |

**総合判定**: 🟡 **条件付き適合** — 下記「Critical課題」2件・「High課題」3件を解消することを強く推奨します。

---

## 目次

1. [個人情報保護法のレビュー](#1-個人情報保護法のレビュー)
2. [借地借家法のレビュー](#2-借地借家法のレビュー)
3. [民法（債権法）のレビュー](#3-民法債権法のレビュー)
4. [所得税法・帳簿保存義務のレビュー](#4-所得税法帳簿保存義務のレビュー)
5. [消費者契約法のレビュー](#5-消費者契約法のレビュー)
6. [データ保持ポリシーの検証](#6-データ保持ポリシーの検証)
7. [プライバシーポリシーの要否](#7-プライバシーポリシーの要否)
8. [課題一覧と対応優先度](#8-課題一覧と対応優先度)
9. [推奨アクション](#9-推奨アクション)
10. [付録A: 法令条文参照一覧](#付録a-法令条文参照一覧)
11. [付録B: 適合性評価サマリー](#付録b-適合性評価サマリー)

---

## 1. 個人情報保護法のレビュー

### 1.1 適用対象の確認

個人情報保護法（令和2年改正・令和4年全面施行）は、件数要件が撤廃されたため**全ての個人情報取扱事業者**に適用されます。本システムの管理人は住人の個人情報を取り扱うため、本法が適用されます。

**対象となる個人情報（PIIカラム）**:

| テーブル | カラム | 種類 | 機密度 |
|----------|--------|------|--------|
| `tenants` | `full_name` | 氏名（識別子） | 高 |
| `tenants` | `full_name_kana` | 氏名フリガナ | 高 |
| `tenants` | `birth_date` | 生年月日 | 高 |
| `tenants` | `gender` | 性別 | 中 |
| `tenants` | `nationality` | 国籍 | 高（要配慮個人情報に準ずる） |
| `tenants` | `phone` | 電話番号 | 高 |
| `tenants` | `email` | メールアドレス | 高 |
| `tenants` | `emergency_contact_name` | 緊急連絡先氏名 | 高 |
| `tenants` | `emergency_contact_phone` | 緊急連絡先電話番号 | 高 |
| `rent_payments` | `transfer_name` | 振込名義 | 中 |
| `audit_logs` | `old_values` / `new_values` | 変更前後の個人情報 | 高 |

---

### 1.2 利用目的の明示（法第17条・第21条）

**法的要件**: 個人情報の利用目的をできる限り特定し、本人に通知または公表しなければならない。

#### 確認結果

| 観点 | 実装状況 | 評価 |
|------|----------|------|
| 要件定義での利用目的定義 | `requirements/user_stories.md` US-TENANT-01「個人情報保護法に基づき最小限の取得にとどめる旨の注意書きが表示される」と記載あり | ✅ 要件定義に含まれている |
| 設計書での利用目的明示の設計 | `design/architecture.md` 4.4節「利用目的: シェアハウス管理のみに利用を明示」と記載あり | ✅ 設計に含まれている |
| フロントエンド（Next.js）での実際の表示 | `src/frontend/` 配下のページコンポーネント（`tenants/page.tsx` 等）に利用目的の表示が確認できない | ⚠️ 要実装 |
| バックエンドAPIレスポンスでの通知 | 該当する通知エンドポイントなし | ⚠️ 要実装 |

**指摘事項 [PII-01]（High）**: 住人登録フォーム（`src/frontend/src/app/tenants/` 配下のページ）に利用目的の通知文が実装されていない。「取得した個人情報はシェアハウスの入退去管理・家賃管理の目的のみに使用します」等の文言を登録画面に明示する必要があります。

---

### 1.3 安全管理措置（法第23条）

**法的要件**: 個人情報の漏洩・滅失・毀損を防ぐために必要かつ適切な安全管理措置を講じなければならない。

#### 1.3.1 技術的安全管理措置の確認

| 措置 | 実装状況 | 評価 |
|------|----------|------|
| アクセス認証（パスワードログイン） | `src/backend/routers/v1/auth.py` にてbcrypt認証・5回失敗でロックアウト実装 | ✅ 適切 |
| セッション管理（タイムアウト30分） | `src/backend/routers/v1/deps.py` にてインメモリセッションストア実装 | ✅ 適切 |
| 通信の暗号化（HTTPS） | `design/architecture.md` 4.2節「本番環境ではHTTPS必須」と明記 | ✅ 設計済み（要本番設定） |
| SQLインジェクション対策 | SQLAlchemy ORM のパラメータバインドを全箇所で使用 | ✅ 適切 |
| XSS対策 | Next.js の JSX エスケープ（自動）を使用 | ✅ 適切 |
| 監査ログ記録 | `AuditLog` テーブルにCRUD操作・ログイン・エクスポートを記録 | ✅ 適切 |
| **PII の暗号化（静止データ）** | **`tenants` テーブルの全PIIカラムが平文保存** | 🔴 **Critical** |
| **Cookieのsecureフラグ** | **`auth.py` にて `secure=IS_PRODUCTION` で環境変数制御** | ⚠️ 要確認（本番設定次第） |

#### 1.3.2 Critical指摘事項

**[CRIT-01] 個人情報（PII）の平文保存**

```python
# src/backend/models.py — Tenant モデル（現状）
full_name: Mapped[str] = mapped_column(String(100), nullable=False)   # 平文
phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # 平文
email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)  # 平文
emergency_contact_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # 平文
emergency_contact_phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # 平文
birth_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)  # 平文
```

- **問題**: SQLiteデータベースファイル（`data/sharehouse.db`）が漏洩・盗難された場合、全住人の氏名・電話番号・生年月日・緊急連絡先が即座に平文で読み取られる
- **法的根拠**: 個人情報保護法第23条（安全管理措置）、「個人情報の保護に関する法律についてのガイドライン（通則編）」3-4-2「技術的安全管理措置」
- **対応方針**: Fernetによるフィールドレベル暗号化の実装（後述 Action 1 参照）

**[CRIT-02] バックアップファイルの平文保存**

```bash
# infra/scripts/backup.sh（確認）
# バックアップファイルに個人情報・金融データが平文で含まれる
```

- **問題**: `backups/` ディレクトリに保存されるSQLiteバックアップには、個人情報・家賃データがすべて平文で含まれる
- **法的根拠**: 個人情報保護法第23条（安全管理措置）
- **対応方針**: バックアップファイルをGPG等で暗号化する、またはデータベース側でのフィールド暗号化（CRIT-01）を実装すれば本問題も部分的に解消される

---

### 1.4 監査ログに含まれるPII（High指摘）

**確認内容**（`src/backend/routers/v1/tenants.py` 実装）:

```python
# update_tenant() 関数
old_values = {"full_name": tenant.full_name}
_write_audit(db, "update", tenant.id, ip, old_values=old_values,
             new_values={"full_name": tenant.full_name})
```

- **問題**: `AuditLog` テーブルの `old_values`・`new_values` カラムに氏名が平文JSONで記録される。監査ログはINSERT専用（削除禁止）のため、一度記録されたPIIを後から削除できない
- **リスク**: 住人が退去から5年経過後にPIIを消去しようとしても、監査ログ中の記録は物理的に削除できない設計

**[HIGH-01] 監査ログへのPII記録**
- **推奨対応**: 監査ログ記録時にPIIを含むフィールドはマスキングまたは「変更フィールド名のみ記録し実値は記録しない」方式に変更する

```python
# 推奨実装例（PII マスキング）
def _build_pii_safe_audit_values(old_tenant, new_values_dict):
    """PII変更を実値なしで監査ログ用データを生成"""
    PII_FIELDS = [
        "full_name", "full_name_kana", "phone", "email",
        "emergency_contact_name", "emergency_contact_phone",
        "birth_date", "nationality"
    ]
    changed_fields = []
    masked_old = {}
    masked_new = {}
    for field in PII_FIELDS:
        old_val = getattr(old_tenant, field, None)
        new_val = new_values_dict.get(field)
        if str(old_val) != str(new_val):
            changed_fields.append(field)
            masked_old[field] = "（変更前: 個人情報のため非表示）"
            masked_new[field] = "（変更後: 個人情報のため非表示）"
    return changed_fields, masked_old, masked_new
```

---

### 1.5 第三者提供の制限（法第27条）

**確認結果**:
- 本システムは単一管理人が専用PCでローカル運用するシングルテナント設計
- 外部APIへのデータ送信機能なし
- CSV出力機能があるが、確定申告向けデータに限定（税務署への提出は法的義務）

**評価**: ✅ 第三者提供制限の観点から問題なし。ただしCSVファイルの保管・送信時の暗号化に関する運用手順書の整備を推奨します。

---

### 1.6 保有個人データの開示・訂正・利用停止（法第33条〜第35条）

**確認結果**:
- 本システムは管理人が自身のシステムとして運用するため、住人（本人）から直接システムへのアクセスはない
- 住人から開示請求・訂正・削除要求があった場合、管理人が管理画面から対応する運用を想定

**評価**: ✅ 技術的には開示・訂正・削除（論理削除）の機能が実装済み。ただし住人への対応手順を運用ドキュメントに明記することを推奨します。

---

### 1.7 漏洩等の報告義務（法第26条、令和4年改正施行）

**確認結果**:
- 漏洩発生時の対応手順書が定義されていない

**[HIGH-02] 漏洩等の報告手順書の未整備**
- **法的根拠**: 個人情報保護法第26条（令和4年改正施行）—一定規模以上の漏洩事案は72時間以内に個人情報保護委員会へ速報し、30日以内に確報する義務
- **推奨対応**: 後述 推奨アクション Action 6 に記載した対応手順書の整備

---

## 2. 借地借家法のレビュー

### 2.1 適用条文

本システムが扱う賃貸借契約は借地借家法（昭和62年法律第88号）の適用を受けます。特に以下の条文が関連します：

- **第26条**: 建物賃貸借の更新
- **第28条**: 解約申入れの特別規定
- **第38条**: 定期建物賃貸借
- **民法第622条の2**: 敷金の取扱い

### 2.2 賃貸借契約データの保持ルール

**法的要件**: 賃貸借に関するデータは、契約終了後も一定期間保持が必要。特に：
- 敷金返還・差引に係る記録：権利消滅時効（民法166条 一般消滅時効10年）まで
- 入退去の事実関係：紛争リスクに備えた保持

#### 確認結果

| データ | 設計上の保持方針 | 根拠法令 | 評価 |
|--------|-----------------|---------|------|
| `Lease`（入居契約） | 永続保持（論理削除のみ） | 借地借家法・確定申告の継続性 | ✅ 適切 |
| `Tenant`（住人情報） | 退去後5年以上（論理削除のみ） | 民法消滅時効・個人情報保護法 | ✅ 適切 |
| `RentPayment`（入金記録） | 削除不可（論理キャンセルのみ） | 所得税法7年 | ✅ 適切 |
| `RentBilling`（請求記録） | 削除不可（RESTRICT制約） | 帳簿保存義務 | ✅ 適切 |

**評価**: ✅ データ保持設計は借地借家法の要求に適合しています。

---

### 2.3 敷金の管理・返還ロジック

**法的要件（民法第622条の2）**:
- 敷金は原状回復費用その他の債務を控除した残額を返還しなければならない
- 差引額と理由を明確に記録する義務

#### 確認結果（`design/schema.sql` および `src/backend/schemas.py`）

```sql
-- design/schema.sql — leases テーブル
deposit_returned        NUMERIC(10, 2) NULL,    -- 敷金返還額
deposit_deduction       NUMERIC(10, 2) NULL,    -- 敷金差引額
deposit_deduction_reason TEXT           NULL,   -- 差引理由
CHECK (deposit_returned IS NULL OR deposit_returned <= deposit)
```

```python
# src/backend/schemas.py — MoveOutRequest
class MoveOutRequest(BaseModel):
    move_out_date: date
    memo: Optional[str]
    # 注: 敷金精算フィールドが MoveOutRequest に含まれていない
```

**[BORROW-01] 退去処理での敷金精算フィールドの欠落（Medium）**
- **問題**: `src/backend/routers/v1/tenants.py` の退去処理エンドポイント（`POST /{tenant_id}/move-out`）の `MoveOutRequest` スキーマに、`deposit_returned`・`deposit_deduction`・`deposit_deduction_reason` フィールドが含まれていない。退去処理時に敷金精算を同時に記録できない
- **影響**: 敷金返還・差引の法的根拠を記録するフィールドは DB に存在するが、API から入力できない
- **推奨対応**: `MoveOutRequest` スキーマに敷金精算フィールドを追加し、退去処理エンドポイントで Lease レコードを更新するロジックを実装する

```python
# 推奨: MoveOutRequest スキーマへの追加
class MoveOutRequest(BaseModel):
    move_out_date: date = Field(..., description="退去日")
    memo: Optional[str] = Field(None, max_length=1000)
    # 敷金精算フィールド（借地借家法・民法622条の2対応）
    deposit_returned: Optional[int] = Field(None, ge=0, description="敷金返還額（円）")
    deposit_deduction: Optional[int] = Field(None, ge=0, description="敷金差引額（円）")
    deposit_deduction_reason: Optional[str] = Field(
        None, max_length=1000,
        description="差引理由（原状回復費用等 — 差引額がある場合は必須）"
    )

    @model_validator(mode='after')
    def validate_deposit_deduction(self):
        """差引がある場合は理由が必須（民法第622条の2）"""
        if (self.deposit_deduction and self.deposit_deduction > 0
                and not self.deposit_deduction_reason):
            raise ValueError("敷金差引がある場合は差引理由を入力してください（民法第622条の2）")
        return self
```

---

### 2.4 契約種別（定期借家・普通借家）の区別

**確認結果**（`src/backend/schemas.py`）:
```python
contract_type: str = Field(default="fixed_term", description="契約種別")
VALID_CONTRACT_TYPES = ["fixed_term", "ordinary"]
```

- `fixed_term`（定期借家）と `ordinary`（普通借家）の区別がスキーマに実装されている
- 定期借家（法第38条）は書面による契約が義務であり、更新不可のため、システムの `Lease` レコードが終了時にそのまま閉じられる設計は整合性がある

**評価**: ✅ 契約種別の区分が実装済み。ただし定期借家の場合の「契約終了前の事前通知（法第38条第6項：期間満了の1年前から6ヶ月前までの通知）」をシステムでリマインドする機能はなく、運用上の注意が必要です。

---

## 3. 民法（債権法）のレビュー

### 3.1 賃貸人・賃借人の権利義務

**民法第621条（賃借人の原状回復義務）**: 通常損耗を超える損傷に限り原状回復義務を負う。

**確認結果**:
- `deposit_deduction_reason` フィールドで差引理由を必須記録する設計（DBスキーマ上）
- ただし上記 [BORROW-01] のとおり、API からの入力が未実装

**評価**: ✅ 設計上の根拠記録機能は存在するが、API実装を完了させる必要があります。

---

### 3.2 消滅時効

**民法第166条（一般消滅時効）**:
- 債権：権利を行使できることを知った時から5年
- 家賃債権：同上（5年）

**確認結果**（`requirements/data_entities.md`）:
> 「Tenant: 退去後5年以上 → 論理削除のみ（民法消滅時効・個人情報保護法）」

**評価**: ✅ 消滅時効期間に対応したデータ保持設計が明示されています。

---

### 3.3 日割り計算（月途中の入退去）

**民法の原則**: 賃料は日数に応じた按分計算が認められる。

**確認結果**（`src/backend/utils/prorate.py`）:
```python
def calculate_prorated_rent(monthly_rent, days_in_month, target_days):
    """日割り家賃計算: 月額 ÷ 月の日数 × 対象日数"""
    return int(monthly_rent * target_days / days_in_month)
```

```python
# src/backend/routers/v1/tenants.py
# 入居月: 入居日から月末まで
target_days = days_in_month - move_in_date.day + 1

# 退去月: 月初から退去日まで
target_days = move_out_date.day
```

**評価**: ✅ 日割り計算ロジックは民法の原則に準拠した正しい実装です。

---

## 4. 所得税法・帳簿保存義務のレビュー

### 4.1 帳簿書類の保存義務

**所得税法第232条・同施行規則第102条、電子帳簿保存法**:
- 不動産所得の計算根拠となる帳簿書類は**7年間**の保存が義務
- 収入金額・費用の金額・取引先氏名等を記録した帳簿が対象

#### 確認結果

| テーブル | 帳簿種別 | 保持設計 | 評価 |
|----------|----------|----------|------|
| `rent_payments` | 現金出納帳（収入） | `is_cancelled` フラグで論理取消、物理削除禁止（RESTRICT制約） | ✅ |
| `expenses` | 経費帳 | アプリ層でDELETE拒否設計、`is_active` フラグ | ✅ |
| `rent_billings` | 請求書控え | RESTRICT制約で削除不可 | ✅ |
| `depreciation_schedules` | 減価償却計算書 | RESTRICT制約で削除不可 | ✅ |

**評価**: ✅ 帳簿書類の7年保存義務に対応した設計が適切に実装されています。

---

### 4.2 減価償却計算（定額法）の法令準拠

**所得税法施行令第120条・第120条の2（定額法）**:
- 償却率 = 1 ÷ 法定耐用年数（小数点以下3位まで）
- 年間償却費 = 取得価格（建物のみ）× 償却率
- 取得初年度：月割り計算（取得月から12月までの月数）÷ 12
- 最終年度：帳簿価額が1円になるよう調整

#### 確認結果（`src/backend/utils/depreciation.py` の設計内容）

| 確認項目 | 実装状況 | 評価 |
|----------|----------|------|
| 土地と建物の分離（土地は対象外） | `land_price` を別フィールドで管理し控除 | ✅ |
| 償却率を1÷耐用年数（3位四捨五入） | `round(1 / useful_life_years, 3)` | ✅ |
| 初年度月割り計算 | 取得月から12月末までの月数÷12 | ✅ |
| 最終年度に帳簿価額1円 | `is_final_year` フラグで管理 | ✅ |
| 法定耐用年数のデフォルト値 | 木造22年・軽量鉄骨19/27年・鉄骨34年・RC47年 | ✅ |

**評価**: ✅ 定額法の減価償却計算は所得税法施行令に完全準拠した実装です。

---

### 4.3 確定申告用CSVエクスポート

**確認結果**（`requirements/feature_list.md` F-FIN-05）:
> 「不動産所得計算用データのCSV出力」「物件別 収入金額・必要経費明細・減価償却費・不動産所得金額」

**[MED-01] 電子帳簿保存法への対応（Medium）**:
- CSVファイル自体が「電子帳簿」に相当する場合がある
- 電子帳簿保存法の要件（真実性・可視性の確保）への対応として、CSVのハッシュ値記録・改ざん検知機能の追加を将来的に検討してください

**評価**: ✅ 確定申告（青色申告・不動産所得）に必要なデータの出力機能が設計されています。

---

## 5. 消費者契約法のレビュー

### 5.1 適用範囲の確認

消費者契約法は「事業者と消費者の間の契約」に適用されます。本システムは**管理人が使用する内部管理ツール**であり、住人（消費者）は直接本システムの契約主体ではありません。

ただし、本システムで管理される**賃貸借契約の条件**（家賃・敷金・礼金等）が消費者契約法の観点から問題のある内容でないかを確認します。

### 5.2 確認項目

| 確認項目 | システムの設計 | 評価 |
|----------|---------------|------|
| 高額な違約金条項の強制 | システムは違約金フィールドを持たない | ✅ |
| 不当な敷金差引の自動化 | 差引は手動入力・理由必須・整合性チェックあり | ✅ |
| 一方的な家賃変更の強制 | 家賃変更は編集操作が必要・既存Lease継続中は安易に変更されない設計 | ✅ |
| 解約時の不当条項 | 解約処理は管理人操作のみ・法的根拠のある日割り精算 | ✅ |

**評価**: ✅ 消費者契約法上、問題となる設計は認められません。本システムは管理業務の記録ツールであり、不当な契約条項を自動で課す機能はありません。

---

## 6. データ保持ポリシーの検証

### 6.1 エンティティ別保持期間の法的根拠

以下は `requirements/data_entities.md` で定義されたデータ保持ポリシーと法的根拠の検証結果です。

| エンティティ | 設計上の保持期間 | 削除方式 | 法的根拠 | 評価 |
|-------------|----------------|----------|---------|------|
| `Tenant`（住人情報） | 退去後5年以上 | 論理削除のみ | 民法消滅時効5年・個人情報保護法 | ✅ 適切 |
| `Lease`（入居契約） | 永続保持 | 論理削除のみ | 借地借家法・確定申告の継続性 | ✅ 適切 |
| `RentPayment`（入金記録） | 7年以上 | 削除不可（論理キャンセル） | 所得税法・帳簿保存義務 | ✅ 適切 |
| `Expense`（経費） | 7年以上 | 削除不可 | 所得税法・帳簿保存義務 | ✅ 適切 |
| `AuditLog`（監査ログ） | 5年以上 | 削除不可 | 個人情報保護法（安全管理措置） | ✅ 適切 |
| `Property`（物件） | 売却後も保持 | 論理削除のみ | 確定申告・減価償却の継続性 | ✅ 適切 |
| `DepreciationSchedule` | 永続保持 | 削除不可 | 所得税法（減価償却の証明） | ✅ 適切 |
| `ConsumablePurchase` | 任意 | 削除可 | 業務上の任意データ | ✅ 適切 |
| `ConsumableAlert` | 任意 | 削除可 | 業務上の任意データ | ✅ 適切 |

---

### 6.2 退去後のデータ削除タイミング（重要）

**指摘事項 [RETAIN-01]（High）**:

個人情報保護法は「個人情報を利用する必要がなくなったときは、当該個人データを遅滞なく消去するよう努めなければならない」（法第22条）と定めています。

現在の設計では退去後住人情報を「永続的に論理削除状態で保持」する設計ですが、個人情報保護法の「利用目的達成後の遅滞なき消去の努力義務」との緊張関係があります。

**推奨する運用ルール**（システム設定・運用ドキュメントに明記してください）:

```
【推奨データ保持ルール】

■ Tenant（住人情報）
  退去後5年経過後に以下のPIIフィールドをマスク更新:
    - full_name       → 「【個人情報削除済】」
    - full_name_kana  → 「コジンジョウホウサクジョズミ」
    - phone           → NULL
    - email           → NULL
    - birth_date      → NULL
    - nationality     → NULL
    - emergency_contact_name  → NULL
    - emergency_contact_phone → NULL
  ただし以下は保持継続:
    - id（Lease・RentPayment との紐付けのため）
    - status = "moved_out"

■ Lease（入居契約記録）: 永続保持（借地借家法・税務）
■ RentPayment（入金記録）: 7年間保持後も削除不可の設計
■ AuditLog: 5年以上保持後に外部ストレージへアーカイブ検討
```

**バッチ処理の実装を推奨**:

```python
# 推奨実装例（src/backend/utils/pii_cleanup.py）
def mask_expired_tenant_pii(db: Session, years: int = 5) -> int:
    """
    退去後N年経過した住人のPIIをマスクする
    （個人情報保護法第22条 不要な個人情報の消去努力義務への対応）
    
    ※ Lease（契約記録）・RentPayment（入金記録）は
      帳簿保存義務のため残存
    ※ AuditLog との紐付けのため Tenant ID は保持
    """
    from datetime import date, timedelta
    cutoff = date.today() - timedelta(days=years * 365)
    
    expired = (
        db.query(Tenant)
        .filter(Tenant.status == "moved_out")
        .filter(
            db.query(Lease)
            .filter(
                Lease.tenant_id == Tenant.id,
                Lease.move_out_date <= cutoff,
                Lease.is_active == False
            )
            .exists()
        )
        .filter(Tenant.full_name != "【個人情報削除済】")  # 二重実行防止
        .all()
    )
    
    for t in expired:
        t.full_name = "【個人情報削除済】"
        t.full_name_kana = "コジンジョウホウサクジョズミ"
        t.birth_date = None
        t.gender = None
        t.nationality = None
        t.phone = None
        t.email = None
        t.emergency_contact_name = None
        t.emergency_contact_phone = None
        t.memo = None
        db.add(AuditLog(
            action_type="delete",
            entity_type="Tenant",
            entity_id=t.id,
            new_values='{"reason": "個人情報保護法第22条に基づく定期削除"}',
        ))
    db.commit()
    return len(expired)
```

---

## 7. プライバシーポリシーの要否

### 7.1 法的要件の整理

| 要件 | 根拠 | 本システムへの適用 |
|------|------|-------------------|
| プライバシーポリシーの公表義務 | 個人情報保護法第21条（利用目的の公表） | ⚠️ 検討が必要 |
| 利用目的の通知・公表 | 個人情報保護法第21条 | 要実装（登録画面への明示で対応可） |
| 第三者提供の公表 | 個人情報保護法第27条 | 該当なし（第三者提供なし） |

### 7.2 プライバシーポリシーの要否判定

**判定**: ⚠️ **利用目的の明示は必要（ただし形式は問わない）**

本システムは「個人情報取扱事業者」（管理人本人）が「住人の個人情報」を取り扱う以上、**個人情報保護法の利用目的明示義務**は適用されます。

ただし本システムはWebサイトではなく内部管理ツールであるため、Webサイト上のプライバシーポリシー文書の公表は必須ではありません。代わりに以下の方法で法的要件を満たせます：

1. **入居時の書面での説明・同意取得**（最も推奨）: 入居手続き時に「個人情報取扱いに関する説明書」を紙または電子文書で住人に交付し、同意を得る
2. **登録画面への利用目的の明示**（補完措置）: システム上の住人登録フォームに利用目的の案内文を表示する

### 7.3 推奨する利用目的説明文（入居時交付文書）

```
【個人情報の取り扱いについてのご説明】

収集する個人情報:
  氏名、連絡先（電話・メール）、生年月日、国籍、緊急連絡先

利用目的:
  ① シェアハウスの入退去管理
  ② 家賃請求・入金確認
  ③ 緊急時の連絡
  ④ 確定申告のための賃料収入管理
  ⑤ その他、賃貸借契約の履行に必要な業務

保管期間:
  退去後5年間（法令に基づく帳簿記録は最長7年間）

第三者提供:
  法令に定める場合を除き、第三者に提供しません

管理責任者:
  [管理人氏名・連絡先]
```

---

## 8. 課題一覧と対応優先度

### 8.1 Critical（法令違反リスクあり・緊急対応必要）

| ID | 法令 | 内容 | 対応期限 |
|----|------|------|---------| 
| CRIT-01 | 個人情報保護法第23条 | 住人PIIがSQLiteに平文保存 → フィールド暗号化の実装が必要 | 本番稼働前に必須 |
| CRIT-02 | 個人情報保護法第23条 | バックアップファイルに個人情報・金融データが平文で含まれる → 暗号化が必要 | 本番稼働前に必須 |

### 8.2 High（高リスク・早期対応を強く推奨）

| ID | 法令 | 内容 | 対応期限 |
|----|------|------|---------| 
| HIGH-01 | 個人情報保護法第23条 | AuditLogに氏名等PIIが平文JSONで記録される（削除不可） | リリース前 |
| HIGH-02 | 個人情報保護法第26条 | 漏洩等発生時の72時間以内報告手順書の未整備 | 運用開始前 |
| RETAIN-01 | 個人情報保護法第22条 | 退去後5年経過住人のPIIマスクバッチ処理の未実装 | 運用開始後6ヶ月以内 |

### 8.3 Medium（中リスク・計画的な対応を推奨）

| ID | 法令 | 内容 | 対応期限 |
|----|------|------|---------| 
| PII-01 | 個人情報保護法第21条 | 住人登録フォームへの利用目的表示の未実装 | リリース前 |
| BORROW-01 | 借地借家法・民法第622条の2 | 退去処理APIで敷金精算フィールドが入力不可 | 早期対応推奨 |
| MED-01 | 電子帳簿保存法 | CSVエクスポートの改ざん検知機能の未実装 | 中期対応 |

### 8.4 Low（低リスク・情報提供）

| ID | 法令 | 内容 |
|----|------|------|
| LOW-01 | 借地借家法第38条 | 定期借家の契約終了前通知（1年前〜6ヶ月前）のリマインド機能なし |
| LOW-02 | 個人情報保護法 | 住人からの個人情報開示・訂正・削除請求への対応手順書の未整備 |
| LOW-03 | 個人情報保護法 | 退去後5年経過後のPIIマスク処理の運用手順書が未整備 |

---

## 9. 推奨アクション

### Phase 1（本番稼働前・必須対応）

#### Action 1: PII フィールドの暗号化実装 [CRIT-01]

```python
# 実装手順
# 1. requirements.txt に追加
# cryptography>=42.0.0

# 2. .env に追加
# FIELD_ENCRYPTION_KEY=<Fernet.generate_key() の出力をBase64エンコード>

# 3. src/backend/utils/security.py に追加
from cryptography.fernet import Fernet
from sqlalchemy import LargeBinary
from sqlalchemy.types import TypeDecorator
import os

class EncryptedString(TypeDecorator):
    """Fernet（AES-128-CBC）によるフィールドレベル暗号化"""
    impl = LargeBinary
    cache_ok = True

    def _get_key(self):
        key = os.environ.get("FIELD_ENCRYPTION_KEY")
        if not key:
            raise ValueError("FIELD_ENCRYPTION_KEY が設定されていません")
        return key.encode()

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, str):
            value = value.encode("utf-8")
        return Fernet(self._get_key()).encrypt(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return Fernet(self._get_key()).decrypt(value).decode("utf-8")

# 4. src/backend/models.py の Tenant モデルを変更
# 暗号化対象: full_name, full_name_kana, birth_date, phone, email,
#             emergency_contact_name, emergency_contact_phone, nationality
#
# 注意: 暗号化後は LIKE 検索が使用不可になるため、
#       full_name_kana の検索は HMAC ブラインドインデックス方式に変更が必要
```

#### Action 2: バックアップファイルの暗号化 [CRIT-02]

```bash
# infra/scripts/backup.sh に暗号化処理を追加
# GPG による対称暗号化の例
BACKUP_FILE="sharehouse_$(date +%Y%m%d_%H%M%S).db"
cp data/sharehouse.db backups/$BACKUP_FILE
gpg --symmetric --cipher-algo AES256 \
    --passphrase "$BACKUP_ENCRYPTION_PASSWORD" \
    backups/$BACKUP_FILE
rm backups/$BACKUP_FILE  # 平文ファイルを削除
```

#### Action 3: 住人登録フォームへの利用目的表示 [PII-01]

```tsx
// src/frontend/src/app/tenants/page.tsx または新規フォームコンポーネントに追加
// 個人情報利用目的の通知バナー
const PrivacyNotice = () => (
  <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 mb-6">
    <h3 className="text-sm font-semibold text-blue-800 mb-2">
      📋 個人情報の取り扱いについて
    </h3>
    <p className="text-sm text-blue-700">
      取得した個人情報（氏名・連絡先・生年月日等）は、
      <strong>シェアハウスの入退去管理・家賃管理の目的のみ</strong>に使用します。
      法令に定める場合を除き、第三者に提供しません。
      保管期間は退去後5年間です（帳簿記録は最長7年間）。
    </p>
  </div>
);
```

#### Action 4: 退去処理への敷金精算フィールド追加 [BORROW-01]

```python
# src/backend/schemas.py — MoveOutRequest を更新
class MoveOutRequest(BaseModel):
    move_out_date: date = Field(..., description="退去日")
    memo: Optional[str] = Field(None, max_length=1000)
    # 敷金精算フィールド（借地借家法・民法第622条の2対応）
    deposit_returned: Optional[int] = Field(
        None, ge=0,
        description="敷金返還額（円）"
    )
    deposit_deduction: Optional[int] = Field(
        None, ge=0,
        description="敷金差引額（修繕費等・円）"
    )
    deposit_deduction_reason: Optional[str] = Field(
        None, max_length=1000,
        description="差引理由（差引額がある場合は必須）"
    )

    @model_validator(mode='after')
    def validate_deposit_fields(self):
        if self.deposit_deduction and self.deposit_deduction > 0:
            if not self.deposit_deduction_reason:
                raise ValueError(
                    "敷金差引がある場合は差引理由の入力が必須です（民法第622条の2）"
                )
        return self
```

---

### Phase 2（運用開始後3ヶ月以内）

#### Action 5: 監査ログへのPIIマスキング [HIGH-01]

```python
# src/backend/routers/v1/tenants.py の _write_audit 呼び出しを修正

PII_FIELDS = [
    "full_name", "full_name_kana", "phone", "email",
    "birth_date", "nationality", "emergency_contact_name",
    "emergency_contact_phone"
]

def _build_audit_safe_diff(old_tenant: Tenant, new_data: dict) -> tuple:
    """PIIを含む変更をマスクした監査ログデータを生成"""
    changed_fields = []
    masked_old = {}
    masked_new = {}
    
    for field, new_val in new_data.items():
        old_val = getattr(old_tenant, field, None)
        if str(old_val) != str(new_val):
            changed_fields.append(field)
            if field in PII_FIELDS:
                masked_old[field] = "（個人情報のため非表示）"
                masked_new[field] = "（個人情報のため非表示）"
            else:
                masked_old[field] = str(old_val)
                masked_new[field] = str(new_val)
    
    return changed_fields, masked_old, masked_new
```

#### Action 6: 漏洩等発生時の対応手順書の整備 [HIGH-02]

以下を運用ドキュメントとして整備してください：

```markdown
## 個人情報漏洩等発生時の対応手順

### 1.【発見時】漏洩事実を確認次第、以下を記録
   - 発覚日時・発覚経緯
   - 漏洩した個人情報の件数・内容の推定
   - 漏洩の原因（推定）

### 2.【72時間以内】個人情報保護委員会への速報
   URL: https://www.ppc.go.jp/personalinfo/infringement/report/
   ※ 法第26条（令和4年改正施行）—一定規模以上の漏洩に適用

### 3.【30日以内】個人情報保護委員会への確報
   - 詳細な被害状況・再発防止策を報告

### 4.【速やかに】本人（住人）への通知
   - 漏洩した個人情報の内容
   - 判明した漏洩経緯
   - 再発防止策
```

---

### Phase 3（運用開始後6ヶ月以内）

#### Action 7: 退去後5年経過住人のPIIマスクバッチ処理 [RETAIN-01]

上記「6.2 退去後のデータ削除タイミング」の推奨実装例を参照し、定期実行ジョブとして実装してください。

---

## 付録A: 法令条文参照一覧

| 法令 | 条文 | 内容 | 本システムとの関連 |
|------|------|------|-----------------|
| 個人情報保護法 | 第17条 | 利用目的の特定 | 利用目的の明示 |
| 個人情報保護法 | 第21条 | 取得に際しての利用目的の通知等 | 登録フォームでの表示 |
| 個人情報保護法 | 第22条 | データ内容の正確性の確保等（消去努力義務） | PII定期マスク処理 |
| 個人情報保護法 | 第23条 | 安全管理措置 | PII暗号化・アクセス制御 |
| 個人情報保護法 | 第26条 | 漏洩等の報告（令和4年改正施行） | 72時間以内の速報義務 |
| 個人情報保護法 | 第27条 | 第三者提供の制限 | 外部提供なし |
| 個人情報保護法 | 第33条〜第35条 | 開示・訂正・利用停止請求 | 管理画面から対応可能 |
| 借地借家法 | 第26条 | 建物賃貸借の更新 | 入居履歴の永続保持 |
| 借地借家法 | 第38条 | 定期建物賃貸借 | 契約種別フィールド |
| 民法 | 第166条 | 消滅時効（5年・10年） | 退去後5年保持ルール |
| 民法 | 第621条 | 賃借人の原状回復義務 | 敷金差引理由の記録 |
| 民法 | 第622条の2 | 敷金 | 敷金返還・差引の記録 |
| 所得税法 | 第232条 | 帳簿書類の備付け及び保存 | 7年間保存設計 |
| 所得税法施行令 | 第120条 | 定額法による減価償却費の計算 | 減価償却計算の法令準拠 |
| 電子帳簿保存法 | 第4条 | 国税関係帳簿の電磁的記録 | CSVエクスポートの取扱い |
| 消費者契約法 | 第10条 | 消費者の権利を制限する条項の無効 | 不当条項に相当する設計なし |

---

## 付録B: 適合性評価サマリー

| カテゴリ | 評価項目数 | ✅ 適合 | ⚠️ 要対応 | 🔴 Critical |
|---------|-----------|---------|----------|------------|
| 個人情報保護法 | 10 | 5 | 3 | 2 |
| 借地借家法 | 5 | 3 | 2 | 0 |
| 民法（債権法） | 4 | 3 | 1 | 0 |
| 所得税法 | 6 | 5 | 1 | 0 |
| 消費者契約法 | 4 | 4 | 0 | 0 |
| **合計** | **29** | **20** | **7** | **2** |

---

## 改訂履歴

| バージョン | 改訂日 | 改訂内容 |
|-----------|--------|---------|
| v1.0.0 | 2025年 | 初版作成 |
| v2.0.0 | 2025年 | ソースコード全体精査・敷金精算フィールド欠落の指摘追加・バックアップ暗号化指摘追加・推奨アクション具体化・監査ログPIIマスキング実装例の更新 |

---

*本レポートは法律上の助言ではありません。具体的な法的問題については弁護士・個人情報保護士等の専門家に相談してください。*

*最終更新: 2025年*
