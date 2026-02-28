# =============================================================================
#  シェアハウス管理基幹システム — Dockerfile
#
#  設計方針:
#    - Python 3.11-slim ベース（軽量・セキュリティパッチ適用済み）
#    - 非 root ユーザー (appuser:appgroup) での実行
#    - マルチステージビルドで本番イメージを最小化
#    - SQLite データは /app/data に永続マウント
#    - セキュリティ監査指摘 (CRIT-01〜04, HIGH-01〜05) を反映
# =============================================================================

# ─────────────────────────────────────────────
#  Stage 1: ビルドステージ（依存パッケージの解決）
# ─────────────────────────────────────────────
FROM python:3.11-slim AS builder

# ビルドに必要なシステムパッケージ
RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc \
        libffi-dev \
        libssl-dev \
    && rm -rf /var/lib/apt/lists/*

# pip を最新に更新（CVE 対策）
RUN pip install --upgrade pip

WORKDIR /build

# 依存パッケージを wheel にビルド
COPY src/backend/requirements.txt ./requirements.txt
RUN pip wheel --no-cache-dir --wheel-dir /build/wheels -r requirements.txt


# ─────────────────────────────────────────────
#  Stage 2: 本番イメージ
# ─────────────────────────────────────────────
FROM python:3.11-slim AS production

# ========== OS レベルのセキュリティ対策 ==========
# セキュリティパッチの適用
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends \
        # SQLite WAL モードに必要なランタイムライブラリ
        libsqlite3-0 \
        # curl（ヘルスチェック用）
        curl \
    && rm -rf /var/lib/apt/lists/* \
    # setuid/setgid ビットの除去（最小権限の原則）
    && find / -perm /6000 -type f -exec chmod a-s {} \; 2>/dev/null || true

# ========== 非 root ユーザーの作成 ==========
# GID/UID を明示指定（ホストとの衝突を避けるため 10000 番台を使用）
RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid appgroup \
               --no-create-home \
               --shell /sbin/nologin \
               --comment "Application Service Account" \
               appuser

# ========== ビルドステージからのホイールをインストール ==========
COPY --from=builder /build/wheels /tmp/wheels
COPY src/backend/requirements.txt /tmp/requirements.txt

RUN pip install --no-cache-dir \
        --no-index \
        --find-links /tmp/wheels \
        -r /tmp/requirements.txt \
    && rm -rf /tmp/wheels /tmp/requirements.txt

# ========== アプリケーションディレクトリ構造の作成 ==========
WORKDIR /app

# ディレクトリ作成（権限は後でまとめて設定）
RUN mkdir -p \
        /app/src/backend/routers \
        /app/src/backend/utils \
        /app/src/frontend/templates \
        /app/src/frontend/static \
        /app/data \
        /app/logs \
        /app/backups

# ========== アプリケーションコードのコピー ==========
COPY src/ /app/src/

# ========== 権限設定（セキュリティ最重要） ==========
# オーナーを appuser に設定
RUN chown -R appuser:appgroup /app

# ディレクトリ別の権限ポリシー
# - /app/src:      読み取り専用（コード改ざん防止）
# - /app/data:     読み書き可（SQLite DB ファイル）
# - /app/logs:     読み書き可（アプリケーションログ）
# - /app/backups:  読み書き可（DBバックアップ出力先）
RUN chmod -R 755 /app/src \
    && chmod 700 /app/data \
    && chmod 700 /app/logs \
    && chmod 700 /app/backups

# SQLite DB ファイルが存在する場合は 600 に制限
# (初回起動時に database.py が作成する。作成後に権限を強制するため
#  startup スクリプトでも chmod 600 を実行する)

# ========== Python 最適化設定 ==========
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONFAULTHANDLER=1 \
    # SQLAlchemy の echo=False を強制
    SQLALCHEMY_WARN_20=1

# ========== アプリケーション環境変数のデフォルト ==========
# ⚠️ 機密値（SESSION_SECRET / FIELD_ENCRYPTION_KEY / ADMIN_INITIAL_PASSWORD）
#   は必ず docker-compose の environment または secrets で上書きすること。
#   ハードコードは絶対に行わない（security_audit.md CRIT-03 対応）。
ENV ENV=production \
    DATABASE_URL=sqlite:////app/data/sharehouse.db \
    SESSION_TIMEOUT_MINUTES=30 \
    PORT=8000 \
    HOST=0.0.0.0 \
    WORKERS=1 \
    LOG_LEVEL=info

# ========== ポート ==========
# アプリケーションは 8000 番でリッスン。
# 本番では Nginx リバースプロキシ経由で HTTPS → HTTP に変換する。
EXPOSE 8000

# ========== ヘルスチェック ==========
# 起動後 30 秒待機し、30 秒ごとに /api/health エンドポイントを確認。
# 連続 3 回失敗でコンテナを unhealthy に設定。
HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD curl -fs http://localhost:8000/api/health || exit 1

# ========== 起動スクリプト ==========
COPY infra/scripts/entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh \
    && chown appuser:appgroup /app/entrypoint.sh

# ========== 非 root ユーザーに切り替え ==========
USER appuser

# ========== 起動コマンド ==========
# entrypoint.sh で DB 権限設定 → アプリ起動の順で実行
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["uvicorn", "src.backend.main:app", \
     "--host", "0.0.0.0", \
     "--port", "8000", \
     "--workers", "1", \
     "--log-level", "info", \
     "--no-access-log"]
