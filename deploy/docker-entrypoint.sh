#!/bin/sh
# 首启把镜像内前端产物复制进数据根（数据根随后可能被卷挂载覆盖），已有产物则保留用户版本。
set -e
mkdir -p "$BOKE_DATA_ROOT"
if [ ! -d "$BOKE_DATA_ROOT/web_dist" ]; then
  cp -r /opt/boke/web_dist "$BOKE_DATA_ROOT/web_dist"
fi
exec uvicorn app.main:app --host "${BOKE_HOST:-0.0.0.0}" --port "${BOKE_PORT:-8765}" --workers 1
