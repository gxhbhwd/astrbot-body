# AstrBot + NapCat 单容器合并镜像（给 Altare 免费应用用）
#
# 为什么以 NapCat 镜像为底、而不是 AstrBot 镜像：
# NapCat 镜像里已经配好了无头 QQ 客户端、虚拟显示和启动脚本，
# 这些最难配；AstrBot 只是一个 Python 包，用 uv 装 Python 3.12 即可。
# 反过来（AstrBot 镜像里装 QQ 客户端）要自己补一堆系统库，容易翻车。
#
# 注意：mlikiowa/napcat-docker 的可用性请在构建前确认
# （有资料称该仓库曾从 Docker Hub 下架，也有资料仍在引用 latest）。
# 若拉不到，把 NAPCAT_IMAGE 换成可用的 NapCat 镜像即可，
# 前提是它同样提供 /app/entrypoint.sh、/app/napcat/config、/app/.config/QQ。

ARG NAPCAT_IMAGE=mlikiowa/napcat-docker:latest
ARG ASTRBOT_VERSION=4.30.3

FROM ghcr.io/astral-sh/uv:latest AS uvbin

FROM ${NAPCAT_IMAGE}
ARG ASTRBOT_VERSION

# 保存 NapCat 原入口脚本，我们的 entrypoint 会调用它
RUN test -f /app/entrypoint.sh \
    && cp /app/entrypoint.sh /usr/local/bin/napcat-entrypoint.sh \
    && chmod +x /usr/local/bin/napcat-entrypoint.sh

# 装 Python 3.12 + AstrBot（AstrBot 4.30 起要求 Python >= 3.12）
COPY --from=uvbin /uv /uvx /usr/local/bin/
ENV UV_PYTHON_INSTALL_DIR=/opt/uv-python \
    UV_CACHE_DIR=/tmp/uv-cache
RUN uv python install 3.12 \
    && uv venv /opt/astrbot-venv --python 3.12 \
    && uv pip install --python /opt/astrbot-venv/bin/python \
        "astrbot==${ASTRBOT_VERSION}" \
    && rm -rf /tmp/uv-cache \
    && /opt/astrbot-venv/bin/astrbot --version

COPY entrypoint.sh /usr/local/bin/astrbot-body-entrypoint.sh
COPY seed_config.py /usr/local/bin/seed_config.py
RUN chmod +x /usr/local/bin/astrbot-body-entrypoint.sh

ENV TZ=Asia/Shanghai \
    NAPCAT_UID=0 \
    NAPCAT_GID=0 \
    PYTHONUNBUFFERED=1

# 6185 = AstrBot 管理面板（Altare 唯一对外端口设这个）
# 6199 = OneBot 反向 WS，只在容器内用，不对外
# 6099 = NapCat 管理页，只在容器内用，不对外（扫码看日志二维码）
EXPOSE 6185

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD /opt/astrbot-venv/bin/python -c \
        "import urllib.request; urllib.request.urlopen('http://127.0.0.1:6185/', timeout=3)" \
        || exit 1

ENTRYPOINT ["/usr/local/bin/astrbot-body-entrypoint.sh"]
