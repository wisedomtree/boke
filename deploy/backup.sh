#!/usr/bin/env bash
# Boke 事实源备份脚本
#
# 用法：
#   BOKE_DATA_ROOT=/srv/boke/data ./deploy/backup.sh
#   定时：0 3 * * * BOKE_DATA_ROOT=/srv/boke/data /srv/boke/deploy/backup.sh >> /var/log/boke-backup.log 2>&1
#
# 备份范围（显式清单，不依赖 factsource_roots()，避免该函数范围变化导致漏备）：
#   kb/ collect/ domains/ llmwiki/ memory/ music/ images/ avatars/ showcase/ eval/
#   about.md account.md settings.json
# 明确排除（可重建）：boke.db、collect_md/、web_dist/、.git、__pycache__
#
# settings.json 含 LLM Key（明文），备份文件权限固定 600，请勿放到公开位置。

set -euo pipefail

DATA_ROOT="${BOKE_DATA_ROOT:-/srv/boke/data}"
BACKUP_DIR="${BOKE_BACKUP_DIR:-$DATA_ROOT/backups}"
DAILY_KEEP="${BOKE_BACKUP_DAILY_KEEP:-7}"
WEEKLY_KEEP="${BOKE_BACKUP_WEEKLY_KEEP:-4}"
STAMP="$(date +%Y%m%d-%H%M)"
WEEKDAY="$(date +%u)"   # 1=周一 … 7=周日

if [[ ! -d "$DATA_ROOT" ]]; then
    echo "[backup] 数据根不存在：$DATA_ROOT" >&2
    exit 1
fi

mkdir -p "$BACKUP_DIR"

# 只打包真实存在的路径（新库可能还没有 eval/ 或 showcase/）
SOURCES=()
for name in kb collect domains llmwiki memory music images avatars showcase eval \
            about.md account.md settings.json; do
    [[ -e "$DATA_ROOT/$name" ]] && SOURCES+=("$name")
done
if [[ ${#SOURCES[@]} -eq 0 ]]; then
    echo "[backup] 未找到任何事实源，终止" >&2
    exit 1
fi

ARCHIVE="$BACKUP_DIR/boke-$STAMP.tar.gz"
tar -czf "$ARCHIVE" -C "$DATA_ROOT" "${SOURCES[@]}"
chmod 600 "$ARCHIVE"

# 每周日额外留一份周备份（与日备份内容一致，只是保留周期更长）
if [[ "$WEEKDAY" == "7" ]]; then
    WEEKLY="$BACKUP_DIR/boke-weekly-$(date +%G-W%V).tar.gz"
    cp "$ARCHIVE" "$WEEKLY"
    chmod 600 "$WEEKLY"
fi

# 保留策略：按修改时间倒序，超出保留数的旧备份删除
prune() {
    local glob="$1" keep="$2" files=()
    # shellcheck disable=SC2206
    files=($(ls -1t $BACKUP_DIR/$glob 2>/dev/null || true))
    if (( ${#files[@]} > keep )); then
        printf '%s\n' "${files[@]:keep}" | xargs -r rm -f
    fi
}
prune 'boke-[0-9]*.tar.gz' "$DAILY_KEEP"
prune 'boke-weekly-*.tar.gz' "$WEEKLY_KEEP"

# 可选：顺带导出一份 SQLite 快照加速恢复（WAL 模式下必须用 .backup，不能直接 cp）
if [[ -f "$DATA_ROOT/boke.db" ]] && command -v sqlite3 >/dev/null 2>&1; then
    sqlite3 "$DATA_ROOT/boke.db" ".backup '$BACKUP_DIR/boke-$STAMP.db'"
    chmod 600 "$BACKUP_DIR/boke-$STAMP.db"
fi

echo "[backup] 完成：$ARCHIVE ($(du -h "$ARCHIVE" | cut -f1))"
