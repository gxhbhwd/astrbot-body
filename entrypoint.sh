#!/bin/bash
# 同时拉起 LLBot（QQ 小号登录器，纯协议直连）和 AstrBot（大肥鱼本体）。
# 任一退出 -> 杀掉另一个 -> 容器退出，让 Altare 看到故障并可重启。
set -u

log() { echo "[astrbot-body] $*"; }

# ---------- 数据全部落 /data ----------
mkdir -p /data/astrbot/data /data/llbot

# 把 LLBot 期望的数据路径软链到 /data，重启/换镜像不丢
# 登录态（qq-session-*.json + session-key.bin）、配置和插件数据
link_data() {
    local target="$1" link="$2"
    mkdir -p "$(dirname "$link")"
    if [ -L "$link" ]; then
        [ "$(readlink "$link")" = "$target" ] && return
        rm -f "$link"
    elif [ -e "$link" ]; then
        # 镜像里预置的空 data 目录：先把已有内容搬过去再软链
        cp -a "$link"/. "$target"/ 2>/dev/null || true
        rm -rf "$link"
    fi
    ln -s "$target" "$link"
}
link_data /data/llbot /app/llbot/data

# ---------- OneBot 内部口令：环境变量优先，否则生成并持久化 ----------
persist_token() {
    local env_value="$1" file="$2"
    if [ -n "$env_value" ]; then
        echo "$env_value"
    elif [ -s "$file" ]; then
        cat "$file"
    else
        local generated
        generated="$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')"
        (umask 077; echo "$generated" > "$file")
        echo "$generated"
    fi
}
ONEBOT_TOKEN="$(persist_token "${ONEBOT_TOKEN:-}" /data/.onebot_token)"
export ONEBOT_TOKEN

# ---------- LLBot 运行参数 ----------
# 纯协议直连，不需要 QQ 客户端；WebUI 只绑容器内部 3080，不对外
export NTQQ_MODE="${NTQQ_MODE:-direct}"
export LLBOT_WEBUI_HOST="127.0.0.1"
export LLBOT_WEBUI_PORT="3080"
# ACCOUNT 是我们对外统一的名字，翻译成 LLBot 认的 NTQQ_ACCOUNT
if [ -n "${ACCOUNT:-}" ] && [ -z "${NTQQ_ACCOUNT:-}" ]; then
    export NTQQ_ACCOUNT="$ACCOUNT"
fi
# AUTH_TOKEN（签名授权）只从 Altare 环境变量注入，不写进仓库；
# seed_config.py 会把它同步到插件的 auth_token.txt 作为双保险
if [ -z "${AUTH_TOKEN:-}" ]; then
    log "警告：未设置 AUTH_TOKEN，LLBot 纯协议登录会被签名服务拒绝。"
    log "请先在 auth.luckylillia.com 微信注册审核拿到 Token，填到 Altare 环境变量 AUTH_TOKEN 后重启。"
fi

# ---------- AstrBot 首次初始化 ----------
cd /data/astrbot || exit 1
if [ ! -f /data/astrbot/data/cmd_config.json ]; then
    log "首次启动，初始化 AstrBot…"
    /opt/astrbot-venv/bin/astrbot init -y || true
fi
/opt/astrbot-venv/bin/python /usr/local/bin/seed_config.py || exit 1

# ---------- 同步自带插件 ----------
# 镜像里的插件代码覆盖到 /data（AstrBot 从 data/plugins 加载），
# 只覆盖代码文件，不删插件自己的数据目录；清掉旧字节码防串版本。
if [ -d /opt/astrbot-plugins ]; then
    mkdir -p /data/astrbot/data/plugins
    cp -a /opt/astrbot-plugins/. /data/astrbot/data/plugins/
    find /data/astrbot/data/plugins/astrbot_plugin_dafeiyu_files \
        -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true
    log "自带插件已同步到 /data/astrbot/data/plugins/"
fi

# ---------- 拉起两个进程 ----------
pids=()
cleanup() {
    trap - TERM INT
    log "收到停止信号，关闭两个进程…"
    kill -TERM "${pids[@]}" 2>/dev/null || true
    wait "${pids[@]}" 2>/dev/null || true
    exit 0
}
trap cleanup TERM INT

log "启动 AstrBot（面板 6185，反向 WS 6199）…"
(cd /data/astrbot && exec /opt/astrbot-venv/bin/astrbot run) &
pids+=($!)

# OneBot 反向 WS：用官方插件声明的环境变量配置（与
# --onebot-ws-reverse-url/-token 对应），宿主会自动新建/选中
# ws-reverse 连接并启用它，指向同容器 AstrBot 的 6199。
# 口令与 AstrBot 侧共用上面持久化的 ONEBOT_TOKEN。
export ONEBOT_WS_REVERSE_URL="ws://127.0.0.1:6199/ws"
export ONEBOT_WS_REVERSE_TOKEN="$ONEBOT_TOKEN"

# 一次性重装 LLBot 插件：删掉已装插件目录，让宿主启动时
# 重新从市场安装（修原生模块完整性校验失败之类的问题）。
# 只删 plugins，保留同级的 plugin-data（auth_token 等）、
# instances（配置/登录态）；标记文件保证只做这一次，
# 之后每次重启直接用已装好的插件，不再重装。
# v2：换 Debian/glibc 底座后必须再清一次，让插件市场按 glibc
# 重新选变体安装；musl 变体残留在 Debian 上照样报错。
if [ ! -e /data/.llbot-plugins-reset-v2 ]; then
    log "一次性清理 LLBot 插件目录，启动时将重新安装插件…"
    rm -rf /data/llbot/plugins
    touch /data/.llbot-plugins-reset-v2
fi

log "启动 LLBot（纯协议直连，扫码二维码会出现在下面的日志里）…"
# 显式安装并启用 NTQQ 协议 + OneBot 11 两个插件；
# 只启动本体不会自动装插件，QQ 登录和 OneBot 连接都不会发生。
(cd /app/llbot && exec /bin/sh /usr/local/bin/llbot-entrypoint.sh \
    --plugin @luckylillia-dev/plugin-nt-protocol \
    --plugin @luckylillia-dev/plugin-onebot11) &
pids+=($!)

# 任一退出就收尾：记录退出码，杀掉另一个，容器随之退出
wait -n "${pids[@]}"
status=$?
log "有进程退出了（退出码 $status），关闭另一个并退出容器。"
kill -TERM "${pids[@]}" 2>/dev/null || true
wait "${pids[@]}" 2>/dev/null || true
exit "$status"
