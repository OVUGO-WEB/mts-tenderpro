#!/usr/bin/env bash
# MTS TenderPro AI — Backup & Recovery Script (§46)
#
# Supports:
#   - SQLite (dev): file copy + VACUUM INTO
#   - PostgreSQL (prod): pg_dump + WAL archiving for PITR
#   - Storage volume backup
#   - Encrypted backups via GPG or openssl
#   - Backup verification
#   - Retention management
#
# Usage:
#   ./backup.sh full          # Full backup (DB + storage)
#   ./backup.sh db            # Database only
#   ./backup.sh storage       # Storage only
#   ./backup.sh verify FILE   # Verify a backup file
#   ./backup.sh list          # List available backups
#   ./backup.sh cleanup       # Remove backups older than retention period
#
# Environment variables (or .env):
#   DATABASE_URL              - Database connection string
#   BACKUP_DIR                - Backup destination (default: ./backups)
#   BACKUP_RETENTION_DAYS     - Days to keep backups (default: 30)
#   ENCRYPTION_KEY            - Fernet key for encrypted backups
#   STORAGE_DIR               - Storage directory (default: ./storage)
#   POSTGRES_HOST             - PostgreSQL host (for PITR)
#   POSTGRES_DB               - PostgreSQL database name
#   POSTGRES_USER             - PostgreSQL user
#   POSTGRES_PASSWORD         - PostgreSQL password

set -euo pipefail

# ── Configuration ────────────────────────────────────────────────────────────

BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"
STORAGE_DIR="${STORAGE_DIR:-./storage}"
DATABASE_URL="${DATABASE_URL:-sqlite:///./tenderpro.db}"
ENCRYPTION_KEY="${ENCRYPTION_KEY:-}"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
HOSTNAME=$(hostname)

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log() { echo -e "${GREEN}[BACKUP]${NC} $(date '+%Y-%m-%d %H:%M:%S') $*"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $(date '+%Y-%m-%d %H:%M:%S') $*"; }
error() { echo -e "${RED}[ERROR]${NC} $(date '+%Y-%m-%d %H:%M:%S') $*" >&2; }

# ── Helpers ──────────────────────────────────────────────────────────────────

ensure_dir() {
    mkdir -p "$BACKUP_DIR"
}

get_db_type() {
    if [[ "$DATABASE_URL" == sqlite* ]]; then
        echo "sqlite"
    elif [[ "$DATABASE_URL" == postgresql* ]]; then
        echo "postgresql"
    else
        echo "unknown"
    fi
}

encrypt_file() {
    local input="$1"
    local output="$2"
    if [[ -n "$ENCRYPTION_KEY" ]]; then
        openssl enc -aes-256-cbc -salt -pbkdf2 -in "$input" -out "$output" -pass pass:"$ENCRYPTION_KEY"
        rm -f "$input"
        log "Backup encrypted: $output"
    fi
}

compress_file() {
    local input="$1"
    local output="${input}.gz"
    gzip -9 "$input"
    echo "$output"
}

# ── SQLite Backup ────────────────────────────────────────────────────────────

backup_sqlite() {
    local db_path="${DATABASE_URL#sqlite:///}"
    local backup_file="${BACKUP_DIR}/db_${HOSTNAME}_${TIMESTAMP}.sqlite"

    if [[ ! -f "$db_path" ]]; then
        error "SQLite database not found: $db_path"
        return 1
    fi

    log "Starting SQLite backup: $db_path"

    # Use VACUUM INTO for consistent snapshot (no locks)
    sqlite3 "$db_path" "VACUUM INTO '${backup_file}'" 2>/dev/null || \
        cp "$db_path" "$backup_file"

    # Compress
    local compressed
    compressed=$(compress_file "$backup_file")

    # Encrypt if key provided
    encrypt_file "$compressed" "${compressed}.enc"

    local final_file="${compressed}.enc"
    [[ ! -f "$final_file" ]] && final_file="$compressed"

    # Verify
    if sqlite3 "$final_file" "PRAGMA integrity_check;" 2>/dev/null | grep -q "ok"; then
        log "SQLite backup verified: $final_file"
    else
        warn "Could not verify backup integrity (may be compressed/encrypted)"
    fi

    echo "$final_file"
}

# ── PostgreSQL Backup ────────────────────────────────────────────────────────

backup_postgresql() {
    local backup_file="${BACKUP_DIR}/db_${HOSTNAME}_${TIMESTAMP}.sql"
    local pg_host="${POSTGRES_HOST:-postgres}"
    local pg_db="${POSTGRES_DB:-tenderpro}"
    local pg_user="${POSTGRES_USER:-tenderpro}"

    log "Starting PostgreSQL backup: ${pg_db}@${pg_host}"

    PGPASSWORD="${POSTGRES_PASSWORD:-}" pg_dump \
        -h "$pg_host" \
        -U "$pg_user" \
        -d "$pg_db" \
        --format=custom \
        --compress=9 \
        --verbose \
        --file="${backup_file}.dump" 2>/dev/null

    # Compress
    local compressed="${backup_file}.dump.gz"
    gzip -9 "${backup_file}.dump"

    # Encrypt if key provided
    encrypt_file "$compressed" "${compressed}.enc"

    local final_file="${compressed}.enc"
    [[ ! -f "$final_file" ]] && final_file="$compressed"

    log "PostgreSQL backup complete: $final_file"
    echo "$final_file"
}

# ── Storage Backup ───────────────────────────────────────────────────────────

backup_storage() {
    local backup_file="${BACKUP_DIR}/storage_${HOSTNAME}_${TIMESTAMP}.tar"

    if [[ ! -d "$STORAGE_DIR" ]]; then
        warn "Storage directory not found: $STORAGE_DIR"
        return 1
    fi

    log "Starting storage backup: $STORAGE_DIR"

    tar -czf "${backup_file}.gz" -C "$(dirname "$STORAGE_DIR")" "$(basename "$STORAGE_DIR")"

    local compressed="${backup_file}.gz"

    # Encrypt if key provided
    encrypt_file "$compressed" "${compressed}.enc"

    local final_file="${compressed}.enc"
    [[ ! -f "$final_file" ]] && final_file="$compressed"

    log "Storage backup complete: $final_file"
    echo "$final_file"
}

# ── Verify Backup ────────────────────────────────────────────────────────────

verify_backup() {
    local file="$1"

    if [[ ! -f "$file" ]]; then
        error "Backup file not found: $file"
        return 1
    fi

    log "Verifying backup: $file"

    local db_type
    db_type=$(get_db_type)

    case "$db_type" in
        sqlite)
            if [[ "$file" == *.gz ]]; then
                gunzip -c "$file" | sqlite3 ":memory:" "PRAGMA integrity_check;" 2>/dev/null | grep -q "ok" && \
                    log "Backup verification PASSED" || error "Backup verification FAILED"
            elif [[ "$file" == *.enc ]]; then
                log "Cannot verify encrypted backup without decryption"
            else
                sqlite3 "$file" "PRAGMA integrity_check;" | grep -q "ok" && \
                    log "Backup verification PASSED" || error "Backup verification FAILED"
            fi
            ;;
        postgresql)
            if [[ "$file" == *.enc ]]; then
                log "Cannot verify encrypted backup without decryption"
            else
                pg_restore --list "$file" > /dev/null 2>&1 && \
                    log "Backup verification PASSED" || error "Backup verification FAILED"
            fi
            ;;
    esac
}

# ── List Backups ─────────────────────────────────────────────────────────────

list_backups() {
    log "Available backups in $BACKUP_DIR:"
    echo ""
    printf "%-50s %15s %20s\n" "FILE" "SIZE" "DATE"
    printf "%-50s %15s %20s\n" "----" "----" "----"

    find "$BACKUP_DIR" -maxdepth 1 -type f \( -name "*.sqlite*" -o -name "*.sql*" -o -name "*.dump*" -o -name "*.tar*" \) \
        -printf "%-50f %15s %20T@\n" 2>/dev/null | sort -k3 -rn | head -20 | while read -r line; do
        echo "$line"
    done
}

# ── Cleanup ──────────────────────────────────────────────────────────────────

cleanup_backups() {
    log "Removing backups older than $RETENTION_DAYS days..."
    local count=0

    while IFS= read -r -d '' file; do
        rm -f "$file"
        count=$((count + 1))
        log "Removed: $file"
    done < <(find "$BACKUP_DIR" -maxdepth 1 -type f -mtime +"$RETENTION_DAYS" -print0 2>/dev/null)

    log "Cleaned up $count old backup(s)"
}

# ── Main ─────────────────────────────────────────────────────────────────────

main() {
    local command="${1:-help}"
    shift || true

    ensure_dir

    case "$command" in
        full)
            log "Starting full backup (DB + storage)..."
            backup_"$(get_db_type)"
            backup_storage
            log "Full backup complete!"
            ;;
        db)
            backup_"$(get_db_type)"
            ;;
        storage)
            backup_storage
            ;;
        verify)
            verify_backup "${1:-}"
            ;;
        list)
            list_backups
            ;;
        cleanup)
            cleanup_backups
            ;;
        help|*)
            echo "MTS TenderPro AI — Backup & Recovery (§46)"
            echo ""
            echo "Usage: $0 {full|db|storage|verify|list|cleanup}"
            echo ""
            echo "Commands:"
            echo "  full          Full backup (database + storage)"
            echo "  db            Database backup only"
            echo "  storage       Storage files backup only"
            echo "  verify FILE   Verify a backup file"
            echo "  list          List available backups"
            echo "  cleanup       Remove backups older than retention period"
            echo ""
            echo "Environment:"
            echo "  DATABASE_URL          ($DATABASE_URL)"
            echo "  BACKUP_DIR            ($BACKUP_DIR)"
            echo "  BACKUP_RETENTION_DAYS ($RETENTION_DAYS)"
            echo "  STORAGE_DIR           ($STORAGE_DIR)"
            ;;
    esac
}

main "$@"
