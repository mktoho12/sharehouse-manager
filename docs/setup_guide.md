# セットアップガイド

> シェアハウス管理基幹システムのインストールと起動手順を説明します。  
> **推奨方法は「Docker での一括起動」** です。エンジニア向けに個別起動手順も記載しています。

---

## 目次

1. [前提条件の確認](#1-前提条件の確認)
2. [Docker での一括起動（推奨）](#2-docker-での一括起動推奨)
3. [バックエンドの個別起動（開発者向け）](#3-バックエンドの個別起動開発者向け)
4. [フロントエンドの個別起動（開発者向け）](#4-フロントエンドの個別起動開発者向け)
5. [初回ログイン](#5-初回ログイン)
6. [トラブルシューティング](#6-トラブルシューティング)

---

## 1. 前提条件の確認

### Docker での起動に必要なもの

| ソフトウェア | 最低バージョン | 確認コマンド |
|---|---|---|
| Docker | 24.0 以上 | `docker --version` |
| Docker Compose | 2.20 以上 | `docker compose version` |

### 個別起動に必要なもの（開発者向け）

| ソフトウェア | 最低バージョン | 確認コマンド |
|---|---|---|
| Python | 3.11 以上 | `python3 --version` |
| Node.js | 18.0 以上 | `node --version` |
| npm | 9.0 以上 | `npm --version` |

---

## 2. Docker での一括起動（推奨）

### 2-1. プロジェクトのファイルを準備する

プロジェクトのフォルダをサーバー（または自分のパソコン）に配置します。

```
シェアハウス管理基幹システム/
├── infra/
│   ├── docker-compose.yml
│   └── .env.example
├── src/
├── data/       ← ★ 手動で作成が必要
├── logs/       ← ★ 手動で作成が必要
└── backups/    ← ★ 手動で作成が必要
```

### 2-2. データ保存用フォルダを作成する

ターミナル（コマンドプロンプト）でプロジェクトフォルダに移動し、以下を実行します。

```bash
mkdir -p data logs backups
```

### 2-3. 環境変数ファイルを作成する

設定テンプレートをコピーして、実際の設定ファイルを作成します。

```bash
cp infra/.env.example infra/.env
```

次に `.env` ファイルをテキストエディタで開き、以下の項目を必ず設定してください。

#### ① SESSION_SECRET（必須）

セッションの暗号化に使うランダムな文字列です。以下のコマンドで生成し、その出力をコピーして貼り付けてください。

```bash
python3 -c "import secrets; print(secrets.token_hex(64))"
```

設定例：
```
SESSION_SECRET=a1b2c3d4e5f6...（64文字以上のランダム文字列）
```

#### ② FIELD_ENCRYPTION_KEY（必須）

住人の個人情報（氏名・電話番号等）を暗号化するキーです。以下のコマンドで生成します。

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

> ⚠️ **重要**: このキーを紛失すると、暗号化済みの個人情報が復元できなくなります。  
> 必ず別の安全な場所（パスワードマネージャー等）にも保管してください。

#### ③ ADMIN_INITIAL_PASSWORD（必須）

初回ログイン時のパスワードです。12 文字以上で、大文字・小文字・数字・記号をそれぞれ 1 文字以上含めてください。

```
ADMIN_INITIAL_PASSWORD=MySecret2025!
```

> ⚠️ **重要**: ログイン後、必ずパスワードを変更してください。

#### 設定例（`.env` ファイル全体）

```env
ENV=production
DATABASE_URL=sqlite:////app/data/sharehouse.db
SESSION_SECRET=（上記コマンドで生成した文字列）
FIELD_ENCRYPTION_KEY=（上記コマンドで生成した文字列）
ADMIN_USERNAME=admin
ADMIN_INITIAL_PASSWORD=（初回ログイン用パスワード）
SESSION_TIMEOUT_MINUTES=30
LOG_LEVEL=info
UVICORN_WORKERS=1
NODE_ENV=production
ALLOWED_ORIGINS=http://localhost:3000,http://localhost:80
ENABLE_HSTS=false
NGINX_HOST=0.0.0.0
NGINX_PORT=80
BACKEND_HOST=127.0.0.1
BACKEND_PORT=8000
FRONTEND_HOST=127.0.0.1
FRONTEND_PORT=3000
DATA_DIR=./data
LOGS_DIR=./logs
BACKUPS_DIR=./backups
BACKUP_RETENTION_DAYS=30
BACKUP_ENCRYPT=true
APP_VERSION=2.0.0
```

### 2-4. ファイルのアクセス権を制限する

`.env` には機密情報が含まれるため、他のユーザーから読めないよう権限を設定します。

```bash
chmod 600 infra/.env
```

### 2-5. コンテナをビルドして起動する

```bash
docker compose -f infra/docker-compose.yml up -d --build
```

> `--build` オプションは初回と、ソースコードを変更した後に必要です。  
> 2 回目以降の通常起動は `docker compose -f infra/docker-compose.yml up -d` で大丈夫です。

### 2-6. 起動状態を確認する

```bash
docker compose -f infra/docker-compose.yml ps
```

以下のように全サービスが `healthy` または `running` になっていれば成功です。

```
NAME                    STATUS
sharehouse_nginx        Up (healthy)
sharehouse_frontend     Up (healthy)
sharehouse_backend      Up (healthy)
sharehouse_backup       Up
```

### 2-7. 各サービスへのアクセス URL

| サービス | URL | 説明 |
|---|---|---|
| **管理画面（推奨）** | `http://localhost` | Nginx 経由のメイン画面 |
| フロントエンド（直接） | `http://localhost:3000` | Next.js（開発確認用） |
| バックエンド API | `http://localhost:8000` | FastAPI（開発確認用） |
| API ドキュメント | `http://localhost:8000/docs` | Swagger UI |

### 2-8. 停止・再起動

```bash
# 停止（データは保持）
docker compose -f infra/docker-compose.yml down

# 再起動
docker compose -f infra/docker-compose.yml restart

# ログを見ながら起動（問題確認時）
docker compose -f infra/docker-compose.yml up
```

---

## 3. バックエンドの個別起動（開発者向け）

Docker を使わず、Python を直接起動する場合の手順です。

### 3-1. Python 仮想環境を作成する

```bash
# プロジェクトルートに移動
cd シェアハウス管理基幹システム/

# 仮想環境を作成（初回のみ）
python3 -m venv .venv

# 仮想環境を有効化
# macOS / Linux の場合:
source .venv/bin/activate
# Windows の場合:
.venv\Scripts\activate
```

仮想環境が有効になると、ターミナルのプロンプトが `(.venv)` で始まるようになります。

### 3-2. 依存パッケージをインストールする

```bash
pip install -r src/backend/requirements.txt
```

主要パッケージ:

| パッケージ | 用途 |
|---|---|
| `fastapi` | Web フレームワーク |
| `uvicorn` | ASGI サーバー |
| `sqlalchemy` | データベース ORM |
| `pydantic` | データバリデーション |
| `passlib[bcrypt]` | パスワードハッシュ |
| `python-dotenv` | 環境変数管理 |

### 3-3. 環境変数を設定する

```bash
# .env ファイルを作成
cp infra/.env.example infra/.env

# 内容を編集（「2-3. 環境変数ファイルを作成する」を参照）
```

### 3-4. データ保存フォルダを作成する

```bash
mkdir -p data logs backups
```

### 3-5. 開発サーバーを起動する

```bash
cd src/backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

| オプション | 意味 |
|---|---|
| `--reload` | ソースコードを変更すると自動で再起動（開発時のみ） |
| `--host 0.0.0.0` | ネットワーク上の全インターフェースで待ち受け |
| `--port 8000` | ポート番号 8000 で起動 |

以下のようなメッセージが表示されれば起動成功です。

```
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
INFO:     Started reloader process ...
INFO:     Started server process ...
INFO:     Application startup complete.
```

### 3-6. API ドキュメントを確認する

ブラウザで `http://localhost:8000/docs` を開くと、Swagger UI が表示されます。  
全 API エンドポイントの仕様を確認でき、画面上から直接 API を試すこともできます。

また `http://localhost:8000/openapi.json` では OpenAPI 3.1 スキーマを JSON 形式で取得できます。

### 3-7. 開発サーバーを停止する

ターミナルで `Ctrl + C` を押します。

---

## 4. フロントエンドの個別起動（開発者向け）

### 4-1. Node.js のバージョンを確認する

```bash
node --version
# v18.0.0 以上であること
```

Node.js が入っていない場合は [nodejs.org](https://nodejs.org/) から LTS 版をインストールしてください。

### 4-2. 依存パッケージをインストールする

```bash
cd src/frontend
npm install
```

インストールが完了すると `node_modules/` フォルダが作成されます（初回は数分かかります）。

主要パッケージ:

| パッケージ | 用途 |
|---|---|
| `next` | Next.js フレームワーク |
| `react`, `react-dom` | React ライブラリ |
| `tailwindcss` | CSS ユーティリティ |
| `recharts` | グラフ描画ライブラリ |
| `typescript` | TypeScript コンパイラ |

### 4-3. 開発サーバーを起動する

```bash
npm run dev
```

以下のようなメッセージが表示されれば起動成功です。

```
  ▲ Next.js 14.x.x
  - Local:        http://localhost:3000
  - Ready in 2.5s
```

ブラウザで `http://localhost:3000` を開くと管理画面が表示されます。  
（バックエンドも同時に起動していることが必要です）

ソースコードを変更すると、ブラウザが自動的に更新されます。

### 4-4. 本番用ビルドを作成する

本番環境への配置には、最適化されたビルドを作成します。

```bash
# ビルドの実行（数分かかります）
npm run build
```

ビルドが成功すると `.next/` フォルダに成果物が出力されます。

### 4-5. 本番モードで起動する

```bash
npm start
```

`npm run dev` と異なり、ホットリロードなしの最適化された状態で動作します。

### 4-6. 開発サーバーを停止する

ターミナルで `Ctrl + C` を押します。

### 4-7. API クライアントの型を再生成する（高度な操作）

バックエンドの API に変更があった場合、フロントエンドの型定義を更新します。  
（バックエンドが起動している状態で実行してください）

```bash
npx openapi-typescript http://localhost:8000/openapi.json -o src/types/api.d.ts
```

---

## 5. 初回ログイン

### 5-1. ブラウザで管理画面を開く

- Docker 使用時: `http://localhost`
- 個別起動時: `http://localhost:3000`

ログイン画面が表示されます。

### 5-2. ログイン情報を入力する

| 項目 | 入力値 |
|---|---|
| ユーザー名 | `admin`（ADMIN_USERNAME の設定値） |
| パスワード | `.env` の `ADMIN_INITIAL_PASSWORD` に設定した値 |

「ログイン」ボタンをクリックします。

### 5-3. パスワードを変更する

初回ログイン後、すぐにパスワードを変更してください。

1. 画面右上のメニューまたはサイドバーから「システム設定」を開く
2. 「パスワード変更」を選択する
3. 現在のパスワード・新しいパスワード・確認用パスワードを入力する
4. 新しいパスワードは 8 文字以上、英数字混在で設定する
5. 「変更する」ボタンをクリックする

変更後は自動的にログアウトされます。新しいパスワードで再度ログインしてください。

---

## 6. トラブルシューティング

### 問題①: `docker compose up` でエラーが出る

**原因と対処法**:

```
Error: .env file not found
```
→ `infra/.env` ファイルが存在しない。`cp infra/.env.example infra/.env` を実行する。

```
Error: SESSION_SECRET is not set
```
→ `.env` の `SESSION_SECRET` が空欄のまま。「2-3. 環境変数ファイルを作成する」を参照して設定する。

```
Error: bind: address already in use (port 80)
```
→ ポート 80 が他のアプリで使用中。以下を試す:
```bash
# どのプロセスがポートを使っているか確認
sudo lsof -i :80
# そのプロセスを停止するか、.env の NGINX_PORT を別のポート（例: 8080）に変更する
```

### 問題②: ログイン画面が表示されない

**確認手順**:

1. コンテナが正常に起動しているか確認する
```bash
docker compose -f infra/docker-compose.yml ps
```
2. ログを確認する
```bash
docker compose -f infra/docker-compose.yml logs backend
docker compose -f infra/docker-compose.yml logs frontend
```
3. バックエンドが正常に動作しているか確認する
```bash
curl http://localhost:8000/health
# {"status": "ok"} と返れば正常
```

### 問題③: ログインできない（パスワードが通らない）

- `.env` の `ADMIN_INITIAL_PASSWORD` を確認する
- 5 回連続でパスワードを間違えると 30 分間ロックされる
- 30 分待ってから再度試す
- ロックを手動で解除したい場合は以下を実行する:
```bash
docker compose -f infra/docker-compose.yml exec backend python3 -c "
from database import SessionLocal
from models import AdminUser
db = SessionLocal()
user = db.query(AdminUser).first()
user.failed_login_count = 0
user.locked_until = None
db.commit()
print('ロックを解除しました')
"
```

### 問題④: `pip install` でエラーが出る

```
error: Microsoft Visual C++ 14.0 or greater is required
```
→ Windows 環境で C++ ビルドツールが不足している。  
[Microsoft C++ Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/) をインストールする。

```
ModuleNotFoundError: No module named 'pip'
```
→ 仮想環境が有効になっていない。`source .venv/bin/activate` を再実行する。

### 問題⑤: `npm install` でエラーが出る

```
EACCES: permission denied
```
→ 権限の問題。`sudo` は使わず、以下の方法で解決する:
```bash
npm config set prefix '~/.npm-global'
export PATH=~/.npm-global/bin:$PATH
```

```
npm WARN deprecated ...
```
→ 警告は無視して問題ありません。エラー（`npm ERR!`）でなければ続行できます。

### 問題⑥: データが消えた

- Docker を `docker compose down -v` で停止するとボリュームごとデータが削除される
  - 通常の停止は `docker compose down`（`-v` なし）を使う
- `data/sharehouse.db` が存在するか確認する
- `backups/` フォルダ内のバックアップから復元できる:
```bash
# バックアップ一覧を確認
ls -la backups/

# バックアップをリストア（例）
cp backups/sharehouse_backup_20250101_120000.db data/sharehouse.db
```

### 問題⑦: 画面の動作が遅い

- ブラウザのキャッシュをクリアする（Ctrl + Shift + R）
- バックエンドのログレベルが `debug` になっている場合、`.env` で `LOG_LEVEL=info` に変更する
- Docker のメモリ割り当てを増やす（Docker Desktop の設定 → Resources → Memory）

### 問題⑧: バックアップが取れていない

```bash
# バックアップサービスのログを確認
docker compose -f infra/docker-compose.yml logs backup

# 手動でバックアップを実行
docker compose -f infra/docker-compose.yml exec backup sh /app/infra/scripts/backup.sh
```

---

## 付録: よく使う Docker コマンド

```bash
# 全サービスの状態確認
docker compose -f infra/docker-compose.yml ps

# 全サービスのログをリアルタイムで見る
docker compose -f infra/docker-compose.yml logs -f

# バックエンドのログだけ見る
docker compose -f infra/docker-compose.yml logs -f backend

# コンテナを再ビルドして再起動
docker compose -f infra/docker-compose.yml up -d --build

# 全サービスを停止（データは保持）
docker compose -f infra/docker-compose.yml down

# バックエンドコンテナ内でコマンドを実行
docker compose -f infra/docker-compose.yml exec backend bash

# 未使用の Docker リソースを削除（ディスク容量を確保）
docker system prune
```
