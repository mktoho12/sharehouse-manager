"""
database.py — SQLAlchemy エンジン・セッション設定

設計方針:
  - SQLite WAL モードで読み書き競合を最小化
  - check_same_thread=False（FastAPI の非同期ワーカー対応）
  - 環境変数 DATABASE_URL で本番 DB パスを上書き可能
  - get_db() は FastAPI の Depends() で使用するジェネレーター
"""

import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

# ============================================================
#  DB パス設定
# ============================================================
_BASE_DIR = Path(__file__).parent.parent.parent  # プロジェクトルート
_DB_PATH = _BASE_DIR / "data" / "sharehouse.db"

DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{_DB_PATH}")

# ============================================================
#  エンジン設定
# ============================================================
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},  # SQLite 固有
    echo=os.getenv("SQL_ECHO", "false").lower() == "true",
    pool_pre_ping=True,
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    """SQLite 接続時に WAL モードと外部キー制約を有効化"""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


# ============================================================
#  セッションファクトリ
# ============================================================
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


# ============================================================
#  Base クラス（ORM モデルの親クラス）
# ============================================================
class Base(DeclarativeBase):
    pass


# ============================================================
#  依存性注入用ジェネレーター
# ============================================================
def get_db():
    """FastAPI Depends() で使用する DB セッションジェネレーター"""
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ============================================================
#  テーブル初期化ユーティリティ
# ============================================================
def init_db() -> None:
    """全テーブルを作成（存在しない場合のみ）"""
    from src.backend import models  # noqa: F401 — モデル登録のため
    Base.metadata.create_all(bind=engine)
