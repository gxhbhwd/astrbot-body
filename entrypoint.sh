#!/bin/bash
# 同时拉起 NapCat（QQ 登录器）和 AstrBot（大肥鱼本体）。
# 任一退出 -> 杀掉另一个 -> 容器退出，让 Altare 看到故障并可重启。
set -u

log() { echo "[astrbot-body] $*"; }

# ---------- 数据全部落 /data ----------
mkdir -p /data/astrbot/data /data/napcat/config /data/qq

# 把 NapCat 期望的路径软链到 /data，重启/换镜像不丢登录态和配置
link_data() {
    local target="$1" link="$2"
    mkdir -p "$(dirname "$link")"
    if [ -L "$link" ]; then
        [ "$(readlink "$link")" = "$target" ] && return
        rm -f "$link"
    elif [ -e "$link" ]; then
        rm -rf "$link"
    fi
    ln -s "$target" "$link"
}
link_data /data/napcat/config /app/napcat/config
link_data /data/qq /app/.config/QQ

# ---------- token：环境变量优先，否则生成并持久化 ----------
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
WEBUI_TOKEN="$(persist_token "${WEBUI_TOKEN:-}" /data/.webui_token)"
export ONEBOT_TOKEN WEBUI_TOKEN
# 不用 MODE=astrbot：那是给双容器模板用的，地址指向容器名 astrbot；
# 单容器里我们自己写配置，地址是 127.0.0.1。
unset MODE || true

# ---------- AstrBot 首次初始化 ----------
cd /data/astrbot || exit 1
if [ ! -f /data/astrbot/data/cmd_config.json ]; then
    log "首次启动，初始化 AstrBot…"
    /opt/astrbot-venv/bin/astrbot init -y || true
fi
/opt/astrbot-venv/bin/python /usr/local/bin/seed_config.py || exit 1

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

log "启动 NapCat（扫码二维码会出现在下面的日志里）…"
(cd /app && exec bash /usr/local/bin/napcat-entrypoint.sh) &
pids+=($!)

# 任一退出就收尾：记录退出码，杀掉另一个，容器随之退出
wait -n "${pids[@]}"
status=$?
log "有进程退出了（退出码 $status），关闭另一个并退出容器。"
kill -TERM "${pids[@]}" 2>/dev/null || true
wait "${pids[@]}" 2>/dev/null || true
exit "$status"
