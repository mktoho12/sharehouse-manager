"""
main.py — FastAPI アプリケーションエントリーポイント

設計方針（OpenAPI-first JSON API）:
  - HTML レンダリング一切なし（純粋 JSON API）
  - 全エンドポイントは /api/v1/ プレフィックス
  - Pydantic スキーマから OpenAPI 3.1 仕様を自動生成
  - /docs (Swagger UI) / /openapi.json 有効化
  - CORSMiddleware: Next.js 開発サーバー（localhost:3000）許可
  - 本番 origin は環境変数 ALLOWED_ORIGINS で上書き可能
  - グローバル例外ハンドラー（HTTPException / ValidationError / 500）
  - 起動時に DB テーブル自動作成
  - 全リクエストにリクエスト ID を付与（トレーサビリティ）
"""

from __future__ import annotations

import logging
import os
import time
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from src.backend.database import init_db

# ============================================================
#  ロギング設定
# ============================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger("sharehouse")


# ============================================================
#  ルーター imports
# ============================================================
from src.backend.routers.v1 import (
    auth,
    consumables,
    dashboard,
    finance,
    properties,
    rent,
    rooms,
    system,
    tenants,
)

# ============================================================
#  FastAPI アプリケーション定義
# ============================================================
app = FastAPI(
    title="シェアハウス管理基幹システム API",
    description=(
        "シェアハウスを複数物件運営する個人管理人向けの業務管理システム REST API。\n\n"
        "## 主要機能\n"
        "- **物件管理**: 購入・賃貸転貸物件の区別、減価償却情報\n"
        "- **部屋管理**: ドミトリー対応（複数人入居）\n"
        "- **住人管理**: 入退去履歴、個人情報保護法準拠\n"
        "- **家賃管理**: 月次請求・入金確認・未払いアラート\n"
        "- **財務・税務**: 収支管理・確定申告用データ出力\n"
        "- **消耗品管理**: 住人報告・補充リクエスト・消費ペース分析\n"
        "- **電気代分析**: 物件ごとの電気代推移・前年比\n\n"
        "## 認証\n"
        "Bearer Token（JWT）による認証。ログインで取得したトークンを "
        "`Authorization: Bearer <token>` ヘッダーに設定してください。\n\n"
        "## API バージョン\n"
        "全エンドポイントは `/api/v1/` プレフィックス付きです。"
    ),
    version="1.0.0",
    openapi_version="3.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    contact={
        "name": "シェアハウス管理システム",
        "email": "admin@sharehouse.local",
    },
    license_info={
        "name": "Private",
    },
)


# ============================================================
#  CORS ミドルウェア設定
# ============================================================
_ALLOWED_ORIGINS_ENV = os.getenv("ALLOWED_ORIGINS", "")
if _ALLOWED_ORIGINS_ENV:
    allowed_origins = [o.strip() for o in _ALLOWED_ORIGINS_ENV.split(",") if o.strip()]
else:
    # デフォルト: Next.js 開発サーバー + 本番想定オリジン
    allowed_origins = [
        "http://localhost:3000",         # Next.js 開発サーバー
        "http://localhost:3001",         # 予備ポート
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3001",
        "http://localhost:8080",         # nginx プロキシ（ローカル）
    ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,          # Cookie / Bearer 認証のため True
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-Request-ID",
        "Accept",
        "Accept-Language",
    ],
    expose_headers=["X-Request-ID", "X-Total-Count"],
    max_age=600,  # プリフライトキャッシュ 10 分
)


# ============================================================
#  リクエストID ミドルウェア（ログトレーサビリティ）
# ============================================================
@app.middleware("http")
async def add_request_id_and_logging(request: Request, call_next):
    """全リクエストにユニーク ID を付与し、処理時間をログ出力する"""
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    start_time = time.monotonic()

    response = await call_next(request)

    process_time = (time.monotonic() - start_time) * 1000
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time"] = f"{process_time:.2f}ms"

    logger.info(
        "%s %s | status=%d | time=%.2fms | req_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        process_time,
        request_id,
    )
    return response


# ============================================================
#  グローバル例外ハンドラー
# ============================================================
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """HTTPException を JSON 形式で返す"""
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=getattr(exc, "headers", None),
    )


@app.exception_handler(ValidationError)
async def validation_exception_handler(request: Request, exc: ValidationError) -> JSONResponse:
    """Pydantic ValidationError を 422 JSON 形式で返す"""
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": exc.errors()},
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """予期せぬ例外を 500 として返す（スタックトレースはログのみ）"""
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "内部サーバーエラーが発生しました。管理者に連絡してください。"},
    )


# ============================================================
#  起動・終了ライフサイクル
# ============================================================
@app.on_event("startup")
async def startup_event() -> None:
    """アプリケーション起動時処理"""
    logger.info("=== シェアハウス管理基幹システム API 起動 ===")
    # DB テーブル初期化（存在しない場合のみ作成）
    init_db()
    logger.info("DB 初期化完了")
    # 初期管理者アカウントのシード処理
    _seed_initial_admin()


def _seed_initial_admin() -> None:
    """初回起動時に admin ユーザーを作成する（既存の場合はスキップ）"""
    from src.backend.database import SessionLocal
    from src.backend.models import AdminUser
    from src.backend.utils.security import hash_password

    db = SessionLocal()
    try:
        if db.query(AdminUser).count() == 0:
            default_password = os.getenv("ADMIN_DEFAULT_PASSWORD", "changeme123!")
            admin = AdminUser(
                username="admin",
                password_hash=hash_password(default_password),
            )
            db.add(admin)
            db.commit()
            logger.info(
                "初期管理者アカウント作成完了（username=admin）。"
                "必ず初回ログイン後にパスワードを変更してください。"
            )
    except Exception as e:
        logger.warning("初期管理者アカウント作成をスキップ（エラー: %s）", e)
        db.rollback()
    finally:
        db.close()


@app.on_event("shutdown")
async def shutdown_event() -> None:
    logger.info("=== シェアハウス管理基幹システム API 終了 ===")


# ============================================================
#  API ルーター登録（全エンドポイント /api/v1/ プレフィックス）
# ============================================================
API_V1_PREFIX = "/api/v1"

# 認証
app.include_router(auth.router, prefix=API_V1_PREFIX, tags=["認証"])

# ダッシュボード
app.include_router(dashboard.router, prefix=API_V1_PREFIX, tags=["ダッシュボード"])

# 物件管理
app.include_router(properties.router, prefix=API_V1_PREFIX, tags=["物件管理"])

# 部屋管理
app.include_router(rooms.router, prefix=API_V1_PREFIX, tags=["部屋管理"])

# 住人管理
app.include_router(tenants.router, prefix=API_V1_PREFIX, tags=["住人管理"])

# 家賃管理
app.include_router(rent.router, prefix=API_V1_PREFIX, tags=["家賃管理"])

# 財務・税務
app.include_router(finance.router, prefix=API_V1_PREFIX, tags=["財務・税務"])

# 消耗品管理
app.include_router(consumables.router, prefix=API_V1_PREFIX, tags=["消耗品管理"])

# システム設定・監査ログ
app.include_router(system.router, prefix=API_V1_PREFIX, tags=["システム管理"])


# ============================================================
#  ルートエンドポイント（ヘルスチェック）
# ============================================================
@app.get(
    "/",
    summary="ヘルスチェック",
    response_model=dict,
    tags=["ヘルスチェック"],
)
async def root() -> dict[str, Any]:
    """API サーバーの生存確認エンドポイント"""
    return {
        "status": "ok",
        "service": "シェアハウス管理基幹システム API",
        "version": app.version,
        "docs": "/docs",
        "openapi": "/openapi.json",
    }


@app.get(
    "/health",
    summary="詳細ヘルスチェック",
    response_model=dict,
    tags=["ヘルスチェック"],
)
async def health_check() -> dict[str, Any]:
    """DB 接続を含む詳細なヘルスチェック"""
    from src.backend.database import engine
    db_status = "ok"
    try:
        with engine.connect() as conn:
            from sqlalchemy import text
            conn.execute(text("SELECT 1"))
    except Exception as e:
        db_status = f"error: {e}"

    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "database": db_status,
        "version": app.version,
    }
