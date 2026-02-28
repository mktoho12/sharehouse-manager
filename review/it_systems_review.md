# IT システム（情シス）レビュー結果

| 項目 | 内容 |
|------|------|
| レビュアー | IT システム担当（情シス） |
| 対象イテレーション | 1 |
| レビュー日時 | 2025年 |
| 対象ファイル | infra/docker-compose.yml, infra/Dockerfile, infra/Dockerfile.backend, infra/Dockerfile.frontend, infra/scripts/backup.sh, infra/scripts/entrypoint.sh, infra/.env.example, infra/README.md, src/backend/main.py, src/backend/requirements.txt, src/backend/routers/v1/system.py, src/frontend/package.json |

---

## 総評

全体的に Docker セキュリティ設定（非 root 実行、read_only、cap_drop: ALL、Seccomp プロファイル、リソース制限）が丁寧に実装されており、バックアップスクリプト（backup.sh）の SQLite `.backup` コマンドによる整合性保証と Fernet 暗号化の実装は適切です。しかし、**マルチコンテナ構成（frontend + Nginx）の Compose 定義が欠落している**という致命的な問題と、**法定保存義務を満たさないバックアップ保持期間の設定**という運用上重大な問題が検出されました。

---

## フィードバック一覧

### 🔴 Critical（運用不能またはデータ損失リスク）

#### #1 docker-compose.yml にフロントエンド・Nginx が未定義
- **ファイル**: `infra/docker-compose.yml`
- **概要**: `app`（FastAPI）と `backup` の2サービスのみで、`frontend`（Next.js）サービスと Nginx リバースプロキシが Compose 定義に含まれていない。Dockerfile.frontend・Dockerfile.backend は存在するが、Compose に統合されていない。
- **修正案**:
  - `frontend` サービス: `infra/Dockerfile.frontend` を使用
  - `nginx` サービス: `/api/*` → backend:8000、`/*` → frontend:3000 のリバースプロキシ
  - nginx ヘルスチェックと depends_on（service_healthy）の連鎖設定

#### #2 バックアップ保持 30 日では法定保存義務（7年・5年）に違反
- **ファイル**: `infra/scripts/backup.sh`, `infra/.env.example`, `infra/docker-compose.yml`
- **概要**: `BACKUP_RETENTION_DAYS=30` のデフォルト値で自動削除が実行される。README.md 自身が所得税法（7年）・個人情報保護法（5年）を記載しており、30日削除は法的違反となる。
- **修正案**:
  - デフォルト値を 2555 日（7年）以上に変更
  - 日次（30日）と月次（長期保管）の2層バックアップ構成を採用
  - 外部ストレージへの転送手順をドキュメント化

---

### 🟠 Major（運用に大きな支障がある問題）

#### #3 バックアップコンテナが定期実行できない（sleep infinity 待機のみ）
- **ファイル**: `infra/docker-compose.yml`
- **概要**: backup サービスのコマンドが `backup.sh && sleep infinity` で、起動時1回のみ実行。定期スケジューリング機能がない。
- **修正案**: supercronic/crond の組み込み、またはホスト crontab からの `docker exec` 方式に統一

#### #4 uvicorn の --no-access-log でアクセスログが無効化されている
- **ファイル**: `infra/Dockerfile`, `infra/Dockerfile.backend`
- **概要**: Nginx を使用しない構成ではアクセスログが全く記録されない。個人情報を扱うシステムとして不適切。
- **修正案**: `--no-access-log` を除去し `/app/logs/access.log` へのログ出力を設定

#### #5 POST /api/v1/system/backup が shutil.copy2 で整合性保証なし
- **ファイル**: `src/backend/routers/v1/system.py`
- **概要**: SQLite WAL モードで -wal/-shm ファイルが分離した状態での単純コピーは整合性が保証されない。backup.sh では正しく `sqlite3 .backup` を使用しているが API 経由では未対応。バックアップ暗号化も行われない。
- **修正案**: `sqlite3.connect().backup()` API を使用し、integrity_check と Fernet 暗号化を追加

#### #6 ヘルスチェックのパスが Dockerfile と docker-compose.yml で不一致
- **ファイル**: `infra/Dockerfile.backend`, `infra/docker-compose.yml`, `src/backend/main.py`
- **概要**: Dockerfile.backend は `/health`、docker-compose.yml は `/api/health`、main.py は `/health`（プレフィックスなし）を定義。docker-compose.yml の `/api/health` は実際には 404 になり、コンテナが常時 unhealthy になる可能性がある。
- **修正案**: 全3箇所で `/api/health` または `/health` に統一

#### #7 FIELD_ENCRYPTION_KEY 紛失時の鍵バックアップ・ローテーション手順が不十分
- **ファイル**: `infra/.env.example`
- **概要**: 鍵紛失時にデータが完全に復元不能になるにも関わらず、具体的な鍵バックアップ手順書・キーローテーション手順が存在しない。バックアップファイルと鍵を同じ場所に保管するリスクへの言及もない。
- **修正案**: `docs/key_management.md` を作成し、鍵生成・バックアップ・ローテーション・紛失時対応手順を文書化

---

### 🟡 Minor（改善が望ましい）

#### #8 Next.js ビルド時のメモリ使用量制限が未設定
- **ファイル**: `infra/Dockerfile.frontend`
- **概要**: Next.js ビルドは 1GB 超のメモリを消費することがある。ビルドステージにメモリ制限がなくホストが枯渇するリスクがある。
- **修正案**: `ENV NODE_OPTIONS="--max-old-space-size=1536"` をビルドステージに追加

#### #9 アップデート手順にローリングアップデートとロールバックが未記載
- **ファイル**: `infra/README.md`
- **概要**: アップデート手順がフル停止・再起動のみで、ダウンタイムが発生する。ロールバック手順も未記載。
- **修正案**: `--no-deps` オプションによるサービス個別更新手順とロールバック手順を追加

#### #10 Nginx セキュリティヘッダーに CSP・Permissions-Policy が未設定
- **ファイル**: `infra/README.md`
- **概要**: Nginx 設定例に `Content-Security-Policy`、`Permissions-Policy`、`Cross-Origin-Opener-Policy` が未設定。
- **修正案**: 上記ヘッダーを Nginx 設定に追加し、`infra/nginx.conf` として実ファイルを作成

#### #11 Python・npm 依存パッケージのバージョンが範囲指定でパッチ方針が未定義
- **ファイル**: `src/backend/requirements.txt`
- **概要**: `>=` 指定のみでロックファイルがなく、脆弱性スキャン（pip-audit, npm audit）の実施方針も未記載。
- **修正案**: ロックファイル管理と定期脆弱性スキャンの導入

---

### 💡 Suggestion（あると嬉しい改善提案）

#### #12 Alembic マイグレーション手順がドキュメントに未記載
- **ファイル**: `docs/setup_guide.md`
- **概要**: requirements.txt に alembic が含まれているが、運用手順書がない。本番スキーマ変更時の手順が不明確。
- **修正案**: `docs/migration_guide.md` を作成し、migration 適用・ロールバック・事前バックアップ手順を文書化

---

## 良かった点（ポジティブフィードバック）

| 項目 | 評価 |
|------|------|
| Docker セキュリティ設定（非 root、read_only、cap_drop: ALL） | ✅ 丁寧に実装されている |
| Seccomp プロファイル（seccomp-profile.json）の利用 | ✅ 適切 |
| backup.sh の SQLite `.backup` コマンドによる整合性保証 | ✅ 正しい実装 |
| backup.sh の Fernet 暗号化によるバックアップファイル保護 | ✅ security_audit.md 対応済み |
| entrypoint.sh での必須環境変数チェック（SESSION_SECRET等）| ✅ 起動時に検出可能 |
| コンテナリソース制限（memory: 512m, cpus: 1.0） | ✅ 適切 |
| `restart: unless-stopped` によるプロセス自動復旧 | ✅ 適切 |
| Docker ログローテーション（max-size: 10m, max-file: 5） | ✅ 適切 |
| マルチステージビルドによるイメージ最小化 | ✅ backend・frontend 両方で実施 |
| .env.example による機密情報の環境変数管理体制の確立 | ✅ CRIT-03 対応済み |
| infra/README.md のリストア手順（暗号化バックアップの復号含む） | ✅ 詳細で実用的 |
| app サービスのヘルスチェック定義と backup サービスの depends_on 連鎖 | △ URL の不一致修正が必要 |

---

## 優先対応事項まとめ

```
1. [Critical] docker-compose.yml に frontend・nginx サービスを追加
2. [Critical] BACKUP_RETENTION_DAYS を法定保存期間（2555日以上）に変更
3. [Major]    バックアップの定期実行スケジューリングを実装
4. [Major]    uvicorn の --no-access-log を除去してアクセスログを有効化
5. [Major]    API バックアップエンドポイントを sqlite3.backup() API に修正
6. [Major]    ヘルスチェック URL を全ファイルで統一
7. [Major]    FIELD_ENCRYPTION_KEY 鍵管理手順書を作成
```
