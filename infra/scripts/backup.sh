#!/bin/sh
# =============================================================================
#  backup.sh — SQLite DB 定期バックアップスクリプト
#
#  設計方針:
#    - SQLite の .backup コマンドを使用してオンラインバックアップ（整合性保証）
#    - WAL チェックポイント後にバックアップを実行
#    - Fernet (AES-128-CBC) でバックアップファイルを暗号化
#      (security_audit.md HIGH-02 対応)
#    - 保持期間を超えた古いバックアップを自動削除
#    - バックアップ結果をログに記録
#
#  呼び出し方法:
#    手動実行:  docker exec sharehouse_backup /app/infra/scripts/backup.sh
#    自動実行:  docker-compose の backup サービスが startup 時に実行
#    cron 設定: ホスト側の crontab から docker exec 経由で呼び出し推奨
#      例) 0 3 * * * docker exec sharehouse_backup /app/infra/scripts/backup.sh
# =============================================================================

set -e
set -u

# ─────────────────────────────────────────────
#  設定
# ─────────────────────────────────────────────
DB_PATH="${DATABASE_URL#sqlite:////}"   # sqlite:////app/data/sharehouse.db → /app/data/sharehouse.db
BACKUP_DIR="/app/backups"
LOG_FILE="/app/logs/backup.log"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"
ENCRYPT="${BACKUP_ENCRYPT:-true}"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_STEM="sharehouse_backup_${TIMESTAMP}"

# ─────────────────────────────────────────────
#  ロギング関数
# ─────────────────────────────────────────────
log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [BACKUP] $*" | tee -a "${LOG_FILE}"
}

log_error() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [BACKUP][ERROR] $*" | tee -a "${LOG_FILE}" >&2
}

# ─────────────────────────────────────────────
#  前提チェック
# ─────────────────────────────────────────────
if [ ! -f "${DB_PATH}" ]; then
    log_error "DB ファイルが見つかりません: ${DB_PATH}"
    exit 1
fi

if [ ! -d "${BACKUP_DIR}" ]; then
    log_error "バックアップディレクトリが見つかりません: ${BACKUP_DIR}"
    exit 1
fi

# ─────────────────────────────────────────────
#  1. SQLite WAL チェックポイント（バックアップ前の整合性確保）
# ─────────────────────────────────────────────
log "WAL チェックポイントを実行中..."
sqlite3 "${DB_PATH}" "PRAGMA wal_checkpoint(TRUNCATE);" 2>/dev/null || {
    log_error "WAL チェックポイントに失敗しました（続行します）"
}

# ─────────────────────────────────────────────
#  2. SQLite オンラインバックアップ
#     .backup コマンドはライブ DB への排他ロックを取らずに整合性を保証する
# ─────────────────────────────────────────────
BACKUP_DB="${BACKUP_DIR}/${BACKUP_STEM}.db"
log "バックアップ作成中: ${BACKUP_DB}"

sqlite3 "${DB_PATH}" ".backup '${BACKUP_DB}'"

# バックアップ DB の整合性チェック
log "整合性チェック実行中..."
INTEGRITY_RESULT=$(sqlite3 "${BACKUP_DB}" "PRAGMA integrity_check;" 2>&1)
if [ "${INTEGRITY_RESULT}" != "ok" ]; then
    log_error "整合性チェック失敗: ${INTEGRITY_RESULT}"
    rm -f "${BACKUP_DB}"
    exit 1
fi
log "整合性チェック OK"

# ─────────────────────────────────────────────
#  3. バックアップファイルの暗号化（Fernet / AES-128-CBC）
#     security_audit.md HIGH-02 対応
# ─────────────────────────────────────────────
if [ "${ENCRYPT}" = "true" ]; then
    if [ -z "${FIELD_ENCRYPTION_KEY:-}" ]; then
        log_error "FIELD_ENCRYPTION_KEY が未設定です。暗号化をスキップします。"
        FINAL_BACKUP="${BACKUP_DB}"
    else
        BACKUP_ENC="${BACKUP_DIR}/${BACKUP_STEM}.db.enc"
        log "バックアップファイルを暗号化中: ${BACKUP_ENC}"

        python3 - <<PYEOF
import os, sys
from pathlib import Path
try:
    from cryptography.fernet import Fernet
except ImportError:
    # cryptography が未インストールの場合はスキップ
    print("[WARN] cryptography パッケージが未インストールです。暗号化をスキップします。")
    sys.exit(0)

key = os.environ.get("FIELD_ENCRYPTION_KEY", "").encode()
if not key:
    print("[WARN] FIELD_ENCRYPTION_KEY が空です。暗号化をスキップします。")
    sys.exit(0)

fernet = Fernet(key)
src = Path("${BACKUP_DB}")
dst = Path("${BACKUP_ENC}")
data = src.read_bytes()
encrypted = fernet.encrypt(data)
dst.write_bytes(encrypted)
print(f"[INFO] 暗号化完了: {dst} ({len(encrypted)} bytes)")
PYEOF

        if [ -f "${BACKUP_ENC}" ]; then
            # 暗号化成功後、平文のバックアップを削除
            rm -f "${BACKUP_DB}"
            FINAL_BACKUP="${BACKUP_ENC}"
        else
            log_error "暗号化ファイルが作成されませんでした。平文バックアップを保持します。"
            FINAL_BACKUP="${BACKUP_DB}"
        fi
    fi
else
    log "暗号化スキップ（BACKUP_ENCRYPT=false）"
    FINAL_BACKUP="${BACKUP_DB}"
fi

# バックアップファイルの権限を制限（所有者のみ読み書き可）
chmod 600 "${FINAL_BACKUP}"

# ─────────────────────────────────────────────
#  4. 古いバックアップの削除（ストレージ保護）
# ─────────────────────────────────────────────
log "保持期間（${RETENTION_DAYS} 日）を超えたバックアップを削除中..."

DELETED_COUNT=0
# .db および .db.enc の両方を対象
for OLD_FILE in $(find "${BACKUP_DIR}" -name "sharehouse_backup_*.db*" -mtime "+${RETENTION_DAYS}" 2>/dev/null); do
    log "削除: ${OLD_FILE}"
    rm -f "${OLD_FILE}"
    DELETED_COUNT=$((DELETED_COUNT + 1))
done

if [ "${DELETED_COUNT}" -eq 0 ]; then
    log "削除対象の古いバックアップはありませんでした"
else
    log "${DELETED_COUNT} 件の古いバックアップを削除しました"
fi

# ─────────────────────────────────────────────
#  5. バックアップ統計ログ
# ─────────────────────────────────────────────
BACKUP_SIZE=$(du -sh "${FINAL_BACKUP}" 2>/dev/null | awk '{print $1}')
BACKUP_COUNT=$(find "${BACKUP_DIR}" -name "sharehouse_backup_*.db*" | wc -l)

log "────────────────────────────────────────────"
log "バックアップ完了"
log "  ファイル    : $(basename "${FINAL_BACKUP}")"
log "  サイズ      : ${BACKUP_SIZE}"
log "  保存数      : ${BACKUP_COUNT} 件"
log "  保持期間    : ${RETENTION_DAYS} 日"
log "  暗号化      : ${ENCRYPT}"
log "────────────────────────────────────────────"
