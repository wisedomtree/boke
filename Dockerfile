# C-10/D-1：单镜像部署（前端构建产物 + FastAPI），数据根挂卷。
# 构建：docker build -t boke:local .
# 运行：docker run --rm -p 8765:8765 -v boke-data:/data boke:local
# 说明：只跑单 worker（SQLite 单写者 + 进程内增量重建），与 deploy/boke.service 约束一致。

# ---- 前端构建 ----
FROM node:20-alpine AS web
WORKDIR /build/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# ---- 后端运行 ----
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    BOKE_DATA_ROOT=/data \
    BOKE_HOST=0.0.0.0 \
    BOKE_PORT=8765
WORKDIR /app
COPY server/requirements.txt ./
RUN pip install -r requirements.txt
COPY server/app ./app
# 前端产物放在镜像内固定位置，由 entrypoint 在首次启动时复制进数据根（挂卷会覆盖数据根）
COPY --from=web /build/web/dist /opt/boke/web_dist
COPY deploy/docker-entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8765/api/health',timeout=2).status==200 else 1)"
ENTRYPOINT ["/entrypoint.sh"]
