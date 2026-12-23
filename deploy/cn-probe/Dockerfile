# 国内测速节点镜像：python + ffmpeg + 探针服务
# 构建（在仓库根目录执行）：
#   docker build -f deploy/cn-probe/Dockerfile -t cn-probe .
# 运行：
#   docker run -d --name cn-probe -p 8080:8080 \
#     -e CN_PROBE_TOKEN=换一个长随机串 \
#     -e PORT=8080 \
#     --restart unless-stopped cn-probe
FROM python:3.11-slim

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY deploy/cn-probe/server.py /app/server.py
COPY scripts/probe_lib.py /app/scripts/probe_lib.py

ENV PORT=8080 HOST=0.0.0.0
EXPOSE 8080
CMD ["python3", "/app/server.py", "--threads", "32"]
