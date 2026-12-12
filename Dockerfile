# AstrBot + LLBot 单容器合并镜像（给 Altare 免费应用用）
#
# 为什么换 Debian 底座：LLBot 官方镜像是 Alpine(musl)，NTQQ 插件的
# 原生签名组件在 musl 下自检失败（native protection integrity check
# failed），干净重装插件后仍报同一错误。改多阶段：第一阶段只从官方
# 镜像取 /app/llbot 与 /startup.sh，最终阶段用 node:24-bookworm-slim
# （glibc，Node 版本与官方一致），让插件市场按 glibc 重新选变体安装。
# AstrBot 是 Python 包，用 uv 装 Python 3.12 即可。
# NapCat 已删库下架，官方 QQ 机器人实测回不了文件/图片，
# 故走 LLBot 小号扫码路线。
#
# 版本固定 tag + digest，避免 latest 漂移；升级时改这两处并重新打包。
ARG LLBOT_IMAGE=linyuchen/llbot:9.0.13@sha256:24e9a9e37773391769a78e4f67d195f39a07e2ea6890cf8825760622daba4f71
ARG ASTRBOT_VERSION=4.30.3

FROM ghcr.io/astral-sh/uv:latest AS uvbin

# 第一阶段：只取 LLBot 本体文件，不用它的 Alpine 系统
FROM ${LLBOT_IMAGE} AS llbot-src
RUN test -f /startup.sh && test -f /app/llbot/llbot.js

FROM node:24-bookworm-slim
ARG ASTRBOT_VERSION

# bash 底座自带（entrypoint 用）；ffmpeg 给语音转码；
# fonts-noto-cjk 给大肥鱼文件插件生成中文 PDF；tzdata 给时区。
# glibc 下 AstrBot 依赖基本都有 manylinux 预编译包，
# 不再需要 Alpine 时的 build-base/cargo/rust 现场编译。
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates ffmpeg tzdata fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

# LLBot 本体 + 原入口脚本（它负责把旧变量翻译成
# NTQQ_MODE/NTQQ_ACCOUNT，并 exec node ./llbot.js），
# 路径与 Alpine 版保持一致，entrypoint 不用改调用方式。
COPY --from=llbot-src /app/llbot /app/llbot
COPY --from=llbot-src /startup.sh /usr/local/bin/llbot-entrypoint.sh
RUN chmod +x /usr/local/bin/llbot-entrypoint.sh \
    && test -f /app/llbot/llbot.js

# 装 Python 3.12 + AstrBot（AstrBot 4.30 起要求 Python >= 3.12）
COPY --from=uvbin /uv /uvx /usr/local/bin/
ENV UV_PYTHON_INSTALL_DIR=/opt/uv-python \
    UV_CACHE_DIR=/tmp/uv-cache
RUN uv python install 3.12 \
    && uv venv /opt/astrbot-venv --python 3.12 \
    && uv pip install --python /opt/astrbot-venv/bin/python \
        "astrbot==${ASTRBOT_VERSION}" \
        "python-docx>=1.1" "openpyxl>=3.1" "fpdf2>=2.8" \
    && rm -rf /tmp/uv-cache \
    && /opt/astrbot-venv/bin/astrbot --version

COPY entrypoint.sh /usr/local/bin/astrbot-body-entrypoint.sh
COPY seed_config.py /usr/local/bin/seed_config.py
# 自带插件（大肥鱼文件）：先放镜像里，entrypoint 启动前同步到
# /data/astrbot/data/plugins/，换镜像时插件代码随镜像更新、数据不丢
COPY plugins /opt/astrbot-plugins
RUN chmod +x /usr/local/bin/astrbot-body-entrypoint.sh

ENV TZ=Asia/Shanghai \
    PYTHONUNBUFFERED=1 \
    LLBOT_CONTAINER=1 \
    NTQQ_MODE=direct \
    LLBOT_WEBUI_HOST=127.0.0.1 \
    LLBOT_WEBUI_PORT=3080

# 6185 = AstrBot 管理面板（Altare 唯一对外端口设这个）
# 6199 = OneBot 反向 WS，只在容器内用，不对外
# 3080 = LLBot 管理页，只在容器内用，不对外（扫码看日志二维码）
EXPOSE 6185

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD /opt/astrbot-venv/bin/python -c \
        "import urllib.request; urllib.request.urlopen('http://127.0.0.1:6185/', timeout=3)" \
        || exit 1

ENTRYPOINT ["/usr/local/bin/astrbot-body-entrypoint.sh"]
