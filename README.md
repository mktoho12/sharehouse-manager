# Sharehouse Manager / シェアハウス管理システム

シェアハウスを複数物件運営する個人管理人のための業務管理システムです。

> **Note**: このプロジェクトは [try-multi-agent](https://github.com/mktoho12/try-multi-agent) フレームワークにより AI エージェント群が自動生成したコードです。

## 主要機能

- **物件管理** — 購入物件と賃貸物件（転貸）の区別、取得価格・減価償却・固定資産税管理
- **部屋管理** — 部屋一覧・入居状況表示、家賃単価設定
- **住人管理** — 基本情報・入退去日・部屋割り・入退去履歴
- **家賃管理** — 月次家賃の設定・入金確認・未入金アラート
- **財務・税務** — 収支管理、減価償却自動計算（定額法）、確定申告用データ出力
- **消耗品管理** — 購入報告、在庫切れ通知、消費ペース分析、電気代分析
- **ドミトリー対応** — 多人数部屋管理、ベッド数・定員設定、個別家賃設定

## 技術スタック

| Layer | Technology |
|-------|-----------|
| Backend | Python + FastAPI (JSON API) |
| Frontend | Next.js (React/TypeScript) + Tailwind CSS |
| Database | SQLite |
| API Design | OpenAPI 3.1 (Pydantic → 自動生成) |

## セットアップ

### Backend

```bash
cd src/backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend

```bash
cd src/frontend
npm install
npm run dev
```

http://localhost:3000 でアクセスできます。

## プロジェクト構成

```
src/
  backend/         # FastAPI アプリケーション
    main.py        # エントリーポイント
    models.py      # SQLAlchemy モデル
    schemas.py     # Pydantic スキーマ
    routers/       # API ルーター
  frontend/        # Next.js アプリケーション
    src/app/       # App Router ページ
    src/components/ # React コンポーネント
    src/lib/       # API クライアント等
requirements/      # 要件定義書
design/            # システム設計書
tests/             # テストコード
infra/             # Docker / インフラ設定
docs/              # ドキュメント
```

## ライセンス

MIT
