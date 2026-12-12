# AstrBot + LLBot 单容器合并镜像（给 Altare 免费应用用）
#
# 为什么以 LLBot 镜像为底：LLBot 是 QQ 小号登录器（纯协议直连，
# 不需要 QQ 客户端），官方镜像 linyuchen/llbot 已配好 Node 运行时、
# WebUI（3080）和启动脚本 /startup.sh；AstrBot 只是一个 Python 包，
# 用 uv 装 Python 3.12 即可。NapCat 已删库下架，官方 QQ 机器人
# 实测回不了文件/图片，故改走 LLBot 小号扫码路线。
#
# 版本固定 tag + digest，避免 latest 漂移；升级时改这两处并重新打包。
ARG LLBOT_IMAGE=linyuchen/llbot:9.0.13@sha256:24e9a9e37773391769a78e4f67d195f39a07e2ea6890cf8825760622daba4f71
ARG ASTRBOT_VERSION=4.30.3

FROM ghcr.io/astral-sh/uv:latest AS uvbin

FROM ${LLBOT_IMAGE}
ARG ASTRBOT_VERSION

# 保存 LLBot 原入口脚本，我们的 entrypoint 会调用它
# （它负责把 PROTOCOL_MODE/AUTO_LOGIN_QQ 等旧变量翻译成
#   NTQQ_MODE/NTQQ_ACCOUNT，并 exec node ./llbot.js）
RUN test -f /startup.sh \
    && cp /startup.sh /usr/local/bin/llbot-entrypoint.sh \
    && chmod +x /usr/local/bin/llbot-entrypoint.sh \
    && test -f /app/llbot/llbot.js

# LLBot 底座是 Alpine(musl)。bash 给我们的 entrypoint 用；
# ffmpeg 给语音转码；build-base 等是给 AstrBot 依赖里
# 没有 musl 预编译包、需要现场编译的包用的，装完即删。
RUN apk add --no-cache bash ca-certificates ffmpeg \
    && apk add --no-cache --virtual .build-deps \
        build-base linux-headers libffi-dev openssl-dev cargo rust

# 装 Python 3.12 + AstrBot（AstrBot 4.30 起要求 Python >= 3.12）
COPY --from=uvbin /uv /uvx /usr/local/bin/
ENV UV_PYTHON_INSTALL_DIR=/opt/uv-python \
    UV_CACHE_DIR=/tmp/uv-cache
RUN uv python install 3.12 \
    && uv venv /opt/astrbot-venv --python 3.12 \
    && uv pip install --python /opt/astrbot-venv/bin/python \
        "astrbot==${ASTRBOT_VERSION}" \
    && rm -rf /tmp/uv-cache \
    && apk del .build-deps \
    && /opt/astrbot-venv/bin/astrbot --version

COPY entrypoint.sh /usr/local/bin/astrbot-body-entrypoint.sh
COPY seed_config.py /usr/local/bin/seed_config.py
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
