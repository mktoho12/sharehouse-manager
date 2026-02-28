# シェアハウス管理基幹システム

> 複数物件を運営する個人管理人のための、オールインワン業務管理システムです。

---

## システム概要

このシステムは、シェアハウスを複数物件運営する個人管理人が、日々の業務をパソコンのブラウザだけで完結できるように設計されています。住人の管理から家賃の入金確認、経費の記録、確定申告用データの出力まで、一元的に管理することができます。

### こんな方にお勧めです

- シェアハウスを複数棟運営している個人大家さん
- Excel や紙の管理台帳から脱却したい方
- 確定申告の時期に収支計算で苦労している方
- ドミトリー（多人数部屋）を含む物件を管理している方

---

## 主な機能

| 機能カテゴリ | 概要 |
|---|---|
| **物件管理** | 購入物件・賃貸物件の登録、減価償却・固定資産税の管理 |
| **部屋管理** | 部屋の入居状況一覧、家賃単価設定、ドミトリー対応 |
| **住人管理** | 住人情報・入退去日・緊急連絡先の管理、入退去履歴の保持 |
| **家賃管理** | 月次請求の自動生成、入金確認、未入金アラート |
| **財務・税務** | 収支管理、減価償却自動計算、確定申告用 CSV 出力 |
| **消耗品管理** | 住人からの購入報告・在庫切れ通知、消費ペース分析 |
| **ダッシュボード** | 稼働率・家賃サマリー・収支グラフの一覧表示 |
| **監査ログ** | 個人情報へのアクセス・変更の全記録 |

---

## システム構成

```
ブラウザ（管理人が使用）
    ↓ HTTP（開発）/ HTTPS（本番）
Nginx（ポート 80 / 443）
  ├─ /api/*  → バックエンド（FastAPI）  ポート 8000
  └─ /*      → フロントエンド（Next.js） ポート 3000
                        ↓
                   SQLite データベース
                   data/sharehouse.db
```

### 使用技術

| 区分 | 技術 | バージョン |
|---|---|---|
| バックエンド | Python + FastAPI | Python 3.11+, FastAPI 0.104+ |
| フロントエンド | Next.js (React / TypeScript) | Next.js 14+, React 18+ |
| データベース | SQLite（WAL モード） | — |
| スタイリング | Tailwind CSS | v3 |
| グラフ描画 | Recharts | v2 |
| コンテナ | Docker / Docker Compose | — |
| Web サーバー | Nginx | 1.25 |

---

## ディレクトリ構成

```
シェアハウス管理基幹システム/
├── data/                    ← SQLite データベースファイル
├── backups/                 ← DB バックアップ（自動生成）
├── logs/                    ← アプリケーションログ
├── design/                  ← 設計ドキュメント
│   ├── architecture.md
│   ├── api_spec.md
│   ├── er_diagram.md
│   └── tech_stack.md
├── docs/                    ← ユーザー向けドキュメント（本ファイル）
│   ├── README.md            ← プロジェクト全体概要（本ファイル）
│   ├── setup_guide.md       ← セットアップ手順
│   ├── user_manual.md       ← 管理人向けユーザーマニュアル
│   └── api_reference.md     ← API リファレンス
├── infra/                   ← インフラ設定
│   ├── docker-compose.yml
│   ├── Dockerfile.backend
│   ├── Dockerfile.frontend
│   ├── nginx.conf
│   ├── .env.example         ← 環境変数テンプレート
│   └── scripts/
│       ├── backup.sh        ← DB バックアップスクリプト
│       └── entrypoint.sh    ← コンテナ起動スクリプト
├── src/
│   ├── backend/             ← FastAPI アプリケーション
│   │   ├── main.py          ← エントリーポイント
│   │   ├── models.py        ← データベースモデル
│   │   ├── schemas.py       ← API スキーマ（Pydantic）
│   │   ├── database.py      ← DB 接続設定
│   │   ├── requirements.txt ← Python 依存パッケージ
│   │   ├── routers/v1/      ← API エンドポイント
│   │   └── utils/           ← ユーティリティ（減価償却計算等）
│   └── frontend/            ← Next.js アプリケーション
│       ├── package.json
│       ├── src/app/         ← App Router ページ
│       ├── src/components/  ← 共通コンポーネント
│       └── src/lib/         ← API クライアント
└── tests/                   ← テストコード
```

---

## セキュリティ設計

本システムは住人の個人情報（氏名・連絡先）や金融データ（家賃・収支）を扱うため、以下のセキュリティ対策を組み込んでいます。

| 脅威 | 対策 |
|---|---|
| 不正ログイン（ブルートフォース） | 5 回失敗でアカウント 30 分ロック |
| セッションハイジャック | HttpOnly + SameSite=Strict Cookie |
| CSRF 攻撃 | SameSite=Strict Cookie + JSON API |
| SQL インジェクション | SQLAlchemy ORM のパラメータバインド |
| 個人情報漏洩 | 鍵番号のマスキング、監査ログ全記録 |
| 通信傍受 | 本番環境 HTTPS 強制、HSTS ヘッダー |
| XSS | Next.js の JSX 自動エスケープ、CSP ヘッダー |

---

## 日本法準拠

- **個人情報保護法**: 住人情報へのアクセス・変更を全て監査ログに記録
- **借地借家法**: 入退去日・契約条件を正確に管理
- **所得税法**: 不動産所得の確定申告用データ出力（定額法による減価償却自動計算）
- **帳簿書類保存義務**: 確定申告用データは 7 年分の保存を推奨

---

## ドキュメント一覧

| ドキュメント | 対象読者 | 内容 |
|---|---|---|
| [setup_guide.md](./setup_guide.md) | 構築担当者 | インストール・起動手順 |
| [user_manual.md](./user_manual.md) | 管理人 | 日常操作のマニュアル |
| [api_reference.md](./api_reference.md) | 開発者 | API エンドポイント仕様 |

---

## クイックスタート（Docker）

Docker と Docker Compose がインストール済みであれば、以下の 4 ステップで起動できます。

```bash
# 1. 環境変数ファイルを作成
cp infra/.env.example infra/.env

# 2. .env を編集（SESSION_SECRET と ADMIN_INITIAL_PASSWORD を必ず設定）
vi infra/.env

# 3. 必要なディレクトリを作成
mkdir -p data logs backups

# 4. 起動
docker compose -f infra/docker-compose.yml up -d
```

起動後、ブラウザで `http://localhost` にアクセスするとログイン画面が表示されます。

詳しいセットアップ手順は [setup_guide.md](./setup_guide.md) を参照してください。

---

## バージョン情報

| 項目 | 内容 |
|---|---|
| システムバージョン | 2.0.0 |
| API バージョン | v1 |
| 作成年 | 2025 年 |
| ライセンス | プライベート（個人利用） |
