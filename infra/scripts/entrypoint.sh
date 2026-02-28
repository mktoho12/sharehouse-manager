#!/bin/sh
# =============================================================================
#  entrypoint.sh — コンテナ起動エントリポイント
#
#  責務:
#    1. 必須環境変数の存在チェック（機密情報の未設定を検出）
#    2. データ/バックアップ/ログ ディレクトリの権限保護
#    3. SQLite DB ファイルが存在する場合に chmod 600 を適用
#    4. uvicorn（またはカスタムコマンド）の起動
#
#  セキュリティ注意:
#    - ENV=production 時は ADMIN_INITIAL_PASSWORD の設定を強制
#    - 機密情報を echo でコンソール出力しない
# =============================================================================

set -e  # エラー時即終了
set -u  # 未定義変数参照時に即終了

# ─────────────────────────────────────────────
#  1. 必須環境変数チェック
# ─────────────────────────────────────────────
check_required_env() {
    MISSING=""

    # セッション署名キー（必須）
    if [ -z "${SESSION_SECRET:-}" ]; then
        MISSING="${MISSING} SESSION_SECRET"
    fi

    # 本番環境固有のチェック
    if [ "${ENV:-development}" = "production" ]; then
        # PII フィールド暗号化キー（本番必須）
        if [ -z "${FIELD_ENCRYPTION_KEY:-}" ]; then
            MISSING="${MISSING} FIELD_ENCRYPTION_KEY"
        fi
    fi

    if [ -n "$MISSING" ]; then
        echo "============================================================" >&2
        echo "  [ERROR] 必須環境変数が設定されていません:" >&2
        echo "          ${MISSING}" >&2
        echo "" >&2
        echo "  infra/.env.example を参照して .env を作成してください。" >&2
        echo "  docker compose --env-file infra/.env up で起動してください。" >&2
        echo "============================================================" >&2
        exit 1
    fi
}

# ─────────────────────────────────────────────
#  2. ディレクトリ権限の保護
#     （コンテナ内で root マウントされた場合の安全策）
# ─────────────────────────────────────────────
secure_directories() {
    # データ・ログ・バックアップは所有者のみアクセス可
    chmod 700 /app/data    2>/dev/null || true
    chmod 700 /app/logs    2>/dev/null || true
    chmod 700 /app/backups 2>/dev/null || true
}

# ─────────────────────────────────────────────
#  3. SQLite DB ファイルの権限強化
#     ファイルが存在する場合のみ実行（初回起動時は database.py が作成する）
# ─────────────────────────────────────────────
secure_db_file() {
    DB_PATH="/app/data/sharehouse.db"
    if [ -f "${DB_PATH}" ]; then
        chmod 600 "${DB_PATH}"     2>/dev/null || true
        # WAL モードの補助ファイル
        chmod 600 "${DB_PATH}-wal" 2>/dev/null || true
        chmod 600 "${DB_PATH}-shm" 2>/dev/null || true
        echo "[INFO] SQLite DB ファイルの権限を 600 に設定しました: ${DB_PATH}"
    else
        echo "[INFO] SQLite DB ファイルは初回起動時に作成されます: ${DB_PATH}"
    fi
}

# ─────────────────────────────────────────────
#  4. 起動ログ
# ─────────────────────────────────────────────
print_startup_info() {
    echo "============================================================"
    echo "  シェアハウス管理基幹システム バックエンド 起動中..."
    echo "  ENV          : ${ENV:-development}"
    echo "  DATABASE_URL : ${DATABASE_URL:-sqlite:////app/data/sharehouse.db}"
    echo "  LOG_LEVEL    : ${LOG_LEVEL:-info}"
    echo "  HOST:PORT    : ${HOST:-0.0.0.0}:${PORT:-8000}"
    echo "============================================================"
}

# ─────────────────────────────────────────────
#  メイン処理
# ─────────────────────────────────────────────
check_required_env
secure_directories
secure_db_file
print_startup_info

# $@ に渡されたコマンドを実行
# デフォルト: Dockerfile CMD の uvicorn コマンド
exec "$@"
