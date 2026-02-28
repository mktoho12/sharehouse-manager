# シェアハウス管理基幹システム — インフラ・デプロイ手順書

| 項目 | 内容 |
|------|------|
| バージョン | 2.0.0 |
| 対象環境 | Linux / macOS / Docker Desktop |
| 作成者 | インフラエンジニア |
| 最終更新 | 2025年 |

---

## 目次

1. [システム構成概要](#1-システム構成概要)
2. [前提条件](#2-前提条件)
3. [ディレクトリ構成](#3-ディレクトリ構成)
4. [初回セットアップ](#4-初回セットアップ)
5. [開発環境の起動（ホットリロード対応）](#5-開発環境の起動ホットリロード対応)
6. [本番環境の起動](#6-本番環境の起動)
7. [環境変数リファレンス](#7-環境変数リファレンス)
8. [バックアップ戦略](#8-バックアップ戦略)
9. [セキュリティ対策一覧](#9-セキュリティ対策一覧)
10. [HTTPS 化（本番推奨）](#10-https-化本番推奨)
11. [トラブルシューティング](#11-トラブルシューティング)
12. [アップデート手順](#12-アップデート手順)

---

## 1. システム構成概要

```
┌─────────────────────────────────────────────────────────────┐
│  ブラウザ（管理人 PC）                                        │
└──────────────────────────┬──────────────────────────────────┘
                           │ HTTP (開発) / HTTPS (本番)
                           ▼
┌─────────────────────────────────────────────────────────────┐
│  nginx コンテナ（外部公開ポート: 80）                          │
│                                                             │
│  /api/*          → backend:8000  （FastAPI JSON API）        │
│  /_next/static/* → frontend:3000 （静的アセット・長期キャッシュ）│
│  /*              → frontend:3000 （Next.js ページ）           │
│                                                             │
│  セキュリティヘッダー / レート制限 / ログ出力                  │
└────────────────┬─────────────────────┬───────────────────────┘
                 │                     │
    /api/*       │                     │  /*
                 ▼                     ▼
┌───────────────────────┐   ┌────────────────────────────────┐
│  backend コンテナ      │   │  frontend コンテナ              │
│  FastAPI + uvicorn    │   │  Next.js (App Router)          │
│  ポート: 8000          │   │  ポート: 3000                  │
│  ユーザー: appuser     │   │  ユーザー: nextjs              │
│  (UID:GID=10001:10001)│   │  (UID:GID=1001:1001)           │
└──────────┬────────────┘   └────────────────────────────────┘
           │ SQLAlchemy ORM (WAL モード)
           ▼
┌──────────────────────────────────────────────────────────────┐
│  SQLite DB (WAL モード)                                       │
│  /app/data/sharehouse.db (chmod 600)                         │
│  ホストにバインドマウント: ./data/                             │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│  backup コンテナ（定期バックアップ）                           │
│  - SQLite .backup コマンドで整合性保証バックアップ             │
│  - Fernet (AES-128-CBC) で暗号化                             │
│  - 保持期間超過ファイルを自動削除                             │
└──────────────────────────────────────────────────────────────┘
```

### コンテナ間通信フロー

```
[ブラウザ]
  ├─ GET /             → nginx → frontend:3000 → Next.js ページ
  ├─ GET /api/v1/...   → nginx → backend:8000  → FastAPI
  │                                               ↓
  │                                            SQLite DB
  │
  └─ (SSR 時の API 呼び出し)
       frontend コンテナ内から直接 → backend:8000 → FastAPI
```

---

## 2. 前提条件

### 必須ソフトウェア

| ソフトウェア | バージョン | 用途 |
|-------------|-----------|------|
| Docker Engine | 24.x 以上 | コンテナ実行 |
| Docker Compose | v2.20 以上 | マルチコンテナ構成 |

### 確認コマンド

```bash
docker --version          # Docker version 24.x.x
docker compose version    # Docker Compose version v2.x.x
```

### ローカル起動（Docker なし）の場合

| ソフトウェア | バージョン |
|-------------|-----------|
| Python | 3.11 以上 |
| Node.js | 20.x 以上 |

---

## 3. ディレクトリ構成

```
project-root/
├── infra/
│   ├── Dockerfile.backend      # FastAPI バックエンド用 Dockerfile（マルチステージ）
│   ├── Dockerfile.frontend     # Next.js フロントエンド用 Dockerfile（マルチステージ）
│   ├── docker-compose.yml      # マルチコンテナ開発環境構成
│   ├── nginx.conf              # Nginx リバースプロキシ設定
│   ├── .env.example            # 環境変数テンプレート（要コピー・編集）
│   ├── README.md               # 本ドキュメント
│   └── scripts/
│       ├── entrypoint.sh       # バックエンドコンテナ起動エントリポイント
│       └── backup.sh           # SQLite バックアップスクリプト
│
├── src/
│   ├── backend/                # FastAPI アプリケーション
│   └── frontend/               # Next.js アプリケーション
│
├── data/                       # SQLite DB（.gitignore 対象）
│   └── sharehouse.db
├── logs/                       # アプリケーションログ（.gitignore 対象）
└── backups/                    # DB バックアップ（.gitignore 対象）
```

> **📌 注意:** `data/`, `logs/`, `backups/` は機密情報を含むため
> 必ず `.gitignore` に追加し、Git 管理から除外してください。

---

## 4. 初回セットアップ

### ステップ 1: 環境変数ファイルの作成

```bash
# プロジェクトルートへ移動
cd <project-root>

# .env.example をコピー
cp infra/.env.example infra/.env

# 他ユーザーから読めないよう権限を制限
chmod 600 infra/.env
```

### ステップ 2: 機密情報の生成と設定

`.env` ファイルをエディタで開き、以下の値を設定してください。

#### SESSION_SECRET（セッション署名キー）

```bash
python3 -c "import secrets; print(secrets.token_hex(64))"
# 出力例: a3f8c2d1e...（128 文字の hex 文字列）
```

#### FIELD_ENCRYPTION_KEY（PII 暗号化キー）

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# 出力例: abc123...（Fernet 形式 44 文字）
```

> **⚠️ 重要:** `FIELD_ENCRYPTION_KEY` は住人の個人情報（氏名・電話番号等）の
> 暗号化に使用します。このキーを紛失すると **データが復元不能** になります。
> パスワードマネージャー等に安全に保管してください。

#### ADMIN_INITIAL_PASSWORD（初回管理者パスワード）

```bash
python3 -c "
import secrets, string
chars = string.ascii_letters + string.digits + '!@#\$%^&*()'
print(''.join(secrets.choice(chars) for _ in range(16)))
"
# 出力例: Xk9@mP2!rQ5#nL8w
```

パスワード要件（security_audit.md HIGH-05 対応）:
- 12 文字以上
- 大文字・小文字・数字・記号をそれぞれ 1 文字以上

### ステップ 3: ディレクトリの作成と権限設定

```bash
# 永続化ディレクトリを作成
mkdir -p data logs backups

# セキュリティ: 所有者のみアクセス可能に設定
chmod 700 data logs backups
```

### ステップ 4: .gitignore の確認

以下が `.gitignore` に含まれていることを確認してください。

```gitignore
# 機密情報・永続データ（必須）
infra/.env
data/
logs/
backups/

# Python キャッシュ
__pycache__/
*.pyc
*.pyo
.pytest_cache/

# Node.js
node_modules/
.next/
```

---

## 5. 開発環境の起動（ホットリロード対応）

開発環境では、ソースコードをコンテナ内にバインドマウントしてホットリロードを実現します。

### 起動

```bash
# プロジェクトルートから実行
cd <project-root>

# イメージのビルドとコンテナ起動（フォアグラウンド）
docker compose -f infra/docker-compose.yml --env-file infra/.env up --build

# バックグラウンド起動
docker compose -f infra/docker-compose.yml --env-file infra/.env up -d --build
```

### アクセス確認

| サービス | URL | 説明 |
|---------|-----|------|
| フロントエンド | http://localhost | Nginx 経由（推奨） |
| フロントエンド（直接） | http://localhost:3000 | 開発時の直接アクセス |
| バックエンド API | http://localhost/api/v1/ | Nginx 経由（推奨） |
| バックエンド（直接） | http://localhost:8000/api/v1/ | 開発時の直接アクセス |
| Swagger UI | http://localhost:8000/docs | API ドキュメント |
| ReDoc | http://localhost:8000/redoc | API ドキュメント（別形式） |

### 開発時のホットリロード確認

```bash
# バックエンド（uvicorn --reload）のログ確認
docker logs -f sharehouse_backend

# フロントエンド（Next.js HMR）のログ確認
docker logs -f sharehouse_frontend

# Nginx のアクセスログ確認
docker logs -f sharehouse_nginx
```

### コンテナの停止

```bash
docker compose -f infra/docker-compose.yml down

# ボリュームごと削除（開発リセット時のみ）
docker compose -f infra/docker-compose.yml down -v
```

---

## 6. 本番環境の起動

本番環境では、ホットリロード用のバインドマウントを無効化し、最適化ビルドを使用します。

### 本番用 `.env` の調整

```bash
# 本番環境設定に変更
ENV=production
NODE_ENV=production

# ポートバインドを localhost のみに制限
BACKEND_HOST=127.0.0.1
FRONTEND_HOST=127.0.0.1

# ホットリロード用マウントをコメントアウト
# BACKEND_SRC_MOUNT=./src
# FRONTEND_SRC_MOUNT=./src/frontend
```

### ビルドと起動

```bash
# イメージをビルド（キャッシュなし）
docker compose -f infra/docker-compose.yml --env-file infra/.env \
  build --no-cache

# バックグラウンドで起動
docker compose -f infra/docker-compose.yml --env-file infra/.env \
  up -d
```

### ヘルスチェックの確認

```bash
# 全コンテナの状態確認
docker compose -f infra/docker-compose.yml ps

# 個別ヘルスチェック確認
docker inspect --format='{{.State.Health.Status}}' sharehouse_backend
docker inspect --format='{{.State.Health.Status}}' sharehouse_frontend
docker inspect --format='{{.State.Health.Status}}' sharehouse_nginx

# API ヘルスエンドポイント
curl http://localhost/health     # Nginx 経由
curl http://localhost:8000/health  # バックエンド直接
```

---

## 7. 環境変数リファレンス

| 変数名 | 必須 | デフォルト | 説明 |
|--------|------|-----------|------|
| `ENV` | ✅ | `production` | 実行環境 (`production`/`development`) |
| `DATABASE_URL` | ✅ | `sqlite:////app/data/sharehouse.db` | DB 接続 URL |
| `SESSION_SECRET` | ✅ | なし | セッション署名用シークレット（64 バイト以上） |
| `FIELD_ENCRYPTION_KEY` | 本番必須 | なし | PII フィールド暗号化キー（Fernet 形式） |
| `ADMIN_INITIAL_PASSWORD` | 初回必須 | なし | 初回管理者パスワード（起動後に変更必須） |
| `ADMIN_USERNAME` | ❌ | `admin` | 管理者ユーザー名 |
| `SESSION_TIMEOUT_MINUTES` | ❌ | `30` | セッションタイムアウト（分） |
| `ALLOWED_ORIGINS` | ❌ | `http://localhost:3000,...` | CORS 許可オリジン（カンマ区切り） |
| `ENABLE_HSTS` | ❌ | `false` | HSTS ヘッダーの有効化（HTTPS 環境のみ） |
| `LOG_LEVEL` | ❌ | `info` | ログレベル |
| `UVICORN_WORKERS` | ❌ | `1` | uvicorn ワーカー数（SQLite は 1 推奨） |
| `NODE_ENV` | ❌ | `production` | Node.js 環境 |
| `NGINX_HOST` | ❌ | `0.0.0.0` | Nginx 公開ホスト IP |
| `NGINX_PORT` | ❌ | `80` | Nginx 公開ポート |
| `BACKEND_HOST` | ❌ | `127.0.0.1` | バックエンド公開ホスト IP |
| `BACKEND_PORT` | ❌ | `8000` | バックエンド公開ポート |
| `FRONTEND_HOST` | ❌ | `127.0.0.1` | フロントエンド公開ホスト IP |
| `FRONTEND_PORT` | ❌ | `3000` | フロントエンド公開ポート |
| `BACKUP_RETENTION_DAYS` | ❌ | `30` | バックアップ保持日数 |
| `BACKUP_ENCRYPT` | ❌ | `true` | バックアップ暗号化の有無 |
| `APP_VERSION` | ❌ | `2.0.0` | Docker イメージタグ |

---

## 8. バックアップ戦略

### バックアップの種類

| 種類 | タイミング | 保存先 | 暗号化 |
|------|-----------|--------|--------|
| 手動バックアップ | 管理画面から随時 | ブラウザダウンロード | — |
| 自動バックアップ | backup コンテナ起動時 | `./backups/` | Fernet |
| ホスト cron バックアップ | crontab（推奨） | 外部ストレージ | Fernet |

### 自動バックアップの設定（推奨）

ホスト OS の crontab に追加して、毎日 AM 3:00 に自動実行します。

```bash
# crontab -e で以下を追加
0 3 * * * docker exec sharehouse_backup /app/infra/scripts/backup.sh \
  >> /var/log/sharehouse_backup.log 2>&1
```

### 手動バックアップの実行

```bash
# backup コンテナ内でバックアップスクリプトを実行
docker exec sharehouse_backup /app/infra/scripts/backup.sh

# バックアップファイルの確認
ls -la backups/
```

### バックアップからの復元手順

```bash
# 1. 暗号化バックアップを復号
python3 - <<EOF
import os
from pathlib import Path
from cryptography.fernet import Fernet

key = os.environ["FIELD_ENCRYPTION_KEY"].encode()
fernet = Fernet(key)

backup_enc = Path("backups/sharehouse_backup_YYYYMMDD_HHMMSS.db.enc")
restored_db = Path("data/sharehouse_restored.db")

data = backup_enc.read_bytes()
decrypted = fernet.decrypt(data)
restored_db.write_bytes(decrypted)
print(f"復元完了: {restored_db}")
EOF

# 2. 整合性チェック
sqlite3 data/sharehouse_restored.db "PRAGMA integrity_check;"

# 3. アプリケーションを停止してファイルを入れ替え
docker compose -f infra/docker-compose.yml stop backend
cp data/sharehouse.db data/sharehouse.db.bak   # 現行 DB のバックアップ
cp data/sharehouse_restored.db data/sharehouse.db
chmod 600 data/sharehouse.db

# 4. アプリケーションを再起動
docker compose -f infra/docker-compose.yml start backend
```

### バックアップ保持期間と法的要件

| データ種別 | 推奨保持期間 | 法的根拠 |
|-----------|-------------|---------|
| 家賃収支記録 | 7 年以上 | 所得税法 第232条（青色申告 帳簿書類 7 年保存） |
| 住人個人情報 | 退去後 5 年 | 民法 消滅時効（民法 第166条）・借地借家法 |
| 監査ログ | 5 年以上 | 個人情報保護法 安全管理措置 |

> **⚠️ 注意:** バックアップのみを 30 日保持する場合、7 年分のデータ保存義務を
> 満たすためには、月次バックアップを別途保管する必要があります。

---

## 9. セキュリティ対策一覧

### Docker セキュリティレイヤー

```
┌─────────────────────────────────────────────────────┐
│  Docker セキュリティレイヤー                          │
│                                                     │
│  ✅ 非 root 実行                                     │
│     backend:  UID/GID = 10001:10001 (appuser)       │
│     frontend: UID/GID = 1001:1001   (nextjs)        │
│                                                     │
│  ✅ read_only ルートファイルシステム（backend）        │
│  ✅ tmpfs による書き込み領域の限定（/tmp, /var/tmp）  │
│  ✅ cap_drop: ALL（Linux Capability を全削除）        │
│  ✅ no-new-privileges（権限昇格防止）                 │
│  ✅ リソース制限（CPU, Memory）                       │
│  ✅ ヘルスチェック（30 秒間隔）                       │
└─────────────────────────────────────────────────────┘
```

### security_audit.md 対応状況

| 監査 ID | 重要度 | 内容 | インフラ対応 |
|---------|--------|------|------------|
| CRIT-01 | 🔴 Critical | PII の平文保存 | `FIELD_ENCRYPTION_KEY` 環境変数で Fernet 暗号化キーを管理 |
| CRIT-02 | 🔴 Critical | Cookie `secure=False` | `ENV=production` 時に自動的に `secure=True` を適用 |
| CRIT-03 | 🔴 Critical | 機密情報のハードコード | `.env.example` による環境変数管理体制の確立 |
| CRIT-04 | 🔴 Critical | 初期管理者アカウント未設定 | `ADMIN_INITIAL_PASSWORD` 環境変数で初回セットアップを強制 |
| HIGH-02 | 🟠 High | バックアップが非暗号化 | `backup.sh` で Fernet 暗号化してからファイル保存 |
| HIGH-03 | 🟠 High | `/docs` が認証なし公開 | `ENV=production` 時に `/docs` `/redoc` を自動無効化 |
| HIGH-04 | 🟠 High | セッションストアがインメモリ | 単一ワーカー（`UVICORN_WORKERS=1`）で問題を回避 |
| MED-02 | 🟡 Medium | ファイルパストラバーサル | DB パスを `DATA_DIR` に限定、コンテナ外アクセスを遮断 |

### ファイル権限

```bash
# 推奨パーミッション設定
chmod 600 infra/.env                # 環境変数ファイル
chmod 700 data/ logs/ backups/      # データディレクトリ
chmod 600 data/sharehouse.db        # SQLite DB ファイル
chmod 600 backups/*.db.enc          # 暗号化バックアップ
```

---

## 10. HTTPS 化（本番推奨）

個人情報・金融データを扱うシステムのため、本番環境では HTTPS を強く推奨します。

### Let's Encrypt を使用した HTTPS 化

```bash
# 1. Certbot のインストール
sudo apt install certbot

# 2. 証明書の取得（事前に nginx を停止）
docker compose -f infra/docker-compose.yml stop nginx
sudo certbot certonly --standalone -d your-domain.example.com

# 3. nginx.conf の HTTPS ブロックのコメントを外す
#    infra/nginx.conf の末尾の HTTPS サーバーブロックを有効化

# 4. docker-compose.yml にポート 443 を追加
#    nginx サービスの ports に以下を追加:
#      - "443:443"

# 5. 証明書ファイルをコンテナにマウント
#    nginx サービスの volumes に以下を追加:
#      - /etc/letsencrypt:/etc/nginx/certs:ro

# 6. nginx を再起動
docker compose -f infra/docker-compose.yml up -d nginx

# 7. HSTS を有効化
#    .env の ENABLE_HSTS を true に変更
ENABLE_HSTS=true
```

### 証明書の自動更新

```bash
# crontab -e で以下を追加（毎月 1 日 AM 2:00 に更新確認）
0 2 1 * * certbot renew --quiet && \
  docker compose -f /path/to/project/infra/docker-compose.yml \
  exec nginx nginx -s reload
```

---

## 11. トラブルシューティング

### よくある問題と解決策

#### ❌ `SESSION_SECRET` が未設定でコンテナが起動しない

```
[ERROR] 必須環境変数が設定されていません: SESSION_SECRET
```

**解決策:**
```bash
# infra/.env を確認して SESSION_SECRET を設定
echo "SESSION_SECRET=$(python3 -c \"import secrets; print(secrets.token_hex(64))\")" \
  >> infra/.env
```

#### ❌ DB ファイルの権限エラー

```
OperationalError: unable to open database file
```

**解決策:**
```bash
# ホスト側の data/ ディレクトリの権限を確認・修正
ls -la data/
chmod 700 data/
chmod 600 data/sharehouse.db 2>/dev/null || true
```

#### ❌ コンテナが `read_only` モードで書き込みエラー

```
OSError: [Errno 30] Read-only file system
```

**解決策:**
`docker-compose.yml` で対象ディレクトリが `volumes` に正しく定義されているか確認してください。
また `tmpfs` の設定が正しいかも確認してください。

#### ❌ ヘルスチェックが `unhealthy` になる

```bash
# コンテナのログを確認
docker logs sharehouse_backend --tail 50
docker logs sharehouse_frontend --tail 50

# ヘルスチェックの詳細を確認
docker inspect --format='{{json .State.Health}}' sharehouse_backend | python3 -m json.tool
```

#### ❌ Next.js ビルドが失敗する

```bash
# ビルドログを確認
docker compose -f infra/docker-compose.yml \
  --env-file infra/.env build --no-cache frontend 2>&1 | tail -50
```

よくある原因:
- `package-lock.json` が存在しない → `cd src/frontend && npm install` を実行
- `next.config.ts` の構文エラー
- TypeScript 型エラー → `cd src/frontend && npm run type-check`

#### ❌ Nginx が 502 Bad Gateway を返す

バックエンドまたはフロントエンドのコンテナが起動していない可能性があります。

```bash
# 全コンテナの状態確認
docker compose -f infra/docker-compose.yml ps

# nginx のエラーログ確認
docker logs sharehouse_nginx --tail 50
```

#### ❌ バックアップの復号に失敗する

```
cryptography.fernet.InvalidToken
```

**解決策:** 復号時の `FIELD_ENCRYPTION_KEY` がバックアップ作成時のキーと一致しているか確認してください。
キーは `.env` ファイルのほか、**別の安全な場所（パスワードマネージャー等）にも保管**することを強く推奨します。

### ログの場所

| ログ種別 | 場所 |
|---------|------|
| バックエンドログ | `logs/app.log` / `docker logs sharehouse_backend` |
| バックアップログ | `logs/backup.log` |
| フロントエンドログ | `docker logs sharehouse_frontend` |
| Nginx アクセスログ | `logs/access.log` / `docker logs sharehouse_nginx` |
| Nginx エラーログ | `logs/error.log` |

---

## 12. アップデート手順

```bash
# 1. 現在の DB のバックアップを手動実行
docker exec sharehouse_backup /app/infra/scripts/backup.sh

# 2. バックアップが作成されたことを確認
ls -la backups/

# 3. ソースコードを更新（git pull 等）

# 4. 新しいイメージをビルド
docker compose -f infra/docker-compose.yml --env-file infra/.env \
  build --no-cache

# 5. サービスを停止して再起動（ダウンタイム: 数秒）
docker compose -f infra/docker-compose.yml --env-file infra/.env \
  up -d

# 6. ヘルスチェックの確認
docker inspect --format='{{.State.Health.Status}}' sharehouse_backend
# → "healthy" であることを確認

# 7. アプリケーションの動作確認
curl http://localhost/health
curl http://localhost:8000/health
```

---

## 付録: クイックリファレンス

```bash
# ─── よく使うコマンド ──────────────────────────────────────

# 起動（開発環境・フォアグラウンド）
docker compose -f infra/docker-compose.yml --env-file infra/.env up --build

# 起動（バックグラウンド）
docker compose -f infra/docker-compose.yml --env-file infra/.env up -d

# 停止
docker compose -f infra/docker-compose.yml down

# ログ確認（リアルタイム）
docker logs -f sharehouse_backend
docker logs -f sharehouse_frontend
docker logs -f sharehouse_nginx

# バックアップ手動実行
docker exec sharehouse_backup /app/infra/scripts/backup.sh

# コンテナ内 shell（デバッグ用）
docker exec -it sharehouse_backend sh
docker exec -it sharehouse_frontend sh

# DB を直接操作（緊急時のみ）
docker exec -it sharehouse_backend sqlite3 /app/data/sharehouse.db

# イメージ再ビルド（キャッシュなし）
docker compose -f infra/docker-compose.yml --env-file infra/.env \
  build --no-cache

# 全サービスの状態確認
docker compose -f infra/docker-compose.yml ps

# リソース使用量の確認
docker stats sharehouse_backend sharehouse_frontend sharehouse_nginx

# OpenAPI 型定義の再生成（フロントエンド開発用）
# バックエンド起動後に実行
cd src/frontend && \
  npx openapi-typescript http://localhost:8000/openapi.json \
  -o src/types/api.ts
```
