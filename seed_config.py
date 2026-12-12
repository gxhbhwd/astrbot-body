#!/usr/bin/env python3
"""首次启动时生成/补齐两边配置，之后每次启动只做幂等校正。

- AstrBot: /data/astrbot/data/cmd_config.json 里确保有 aiocqhttp 平台
  （反向 WS 0.0.0.0:6199 + token），面板监听 0.0.0.0:6185。
- LLBot: 配置在数据目录的 instances/default/settings.json
  （旧版是 config_<QQ号>.json，两个位置都写，兼容迁移）。
  确保 ob11 开启且有一条 ws-reverse 连接指向
  ws://127.0.0.1:6199/ws（同 token），WebUI 只绑 127.0.0.1:3080。
- AUTH_TOKEN: 若环境变量已填，同步写入 NTQQ 协议插件的
  auth_token.txt（实例目录与共享 plugin-data 两个位置），
  与环境变量注入双保险；不打印、不写进仓库。
已有配置不覆盖其他字段，只校正我们负责的这几项。
"""
import hashlib
import json
import os
import sys

TOKEN = os.environ.get("ONEBOT_TOKEN", "")
ACCOUNT = (os.environ.get("ACCOUNT") or os.environ.get("NTQQ_ACCOUNT") or "").strip()
AUTH_TOKEN = os.environ.get("AUTH_TOKEN", "").strip()
LLBOT_DATA = "/data/llbot"


def load(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def seed_astrbot():
    path = "/data/astrbot/data/cmd_config.json"
    cfg = load(path)
    platforms = cfg.setdefault("platform", [])
    entry = next((p for p in platforms if p.get("type") == "aiocqhttp"), None)
    if entry is None:
        entry = {"id": "qq", "type": "aiocqhttp"}
        platforms.append(entry)
    entry.update(
        enable=True,
        ws_reverse_host="0.0.0.0",
        ws_reverse_port=6199,
        ws_reverse_token=TOKEN,
    )
    dash = cfg.setdefault("dashboard", {})
    dash.update(enable=True, host="0.0.0.0", port=6185)
    password = os.environ.get("ASTRBOT_DASHBOARD_PASSWORD", "")
    if password:
        # 环境变量是面板密码的唯一来源：强制用户名并写旧版 MD5 哈希，
        # 同时清掉 AstrBot 新版 PBKDF2 存储字段。否则首次启动随机生成的
        # pbkdf2_password 仍会优先参与校验，环境变量里设的新密码登不上；
        # 清掉后 AstrBot 走 MD5 兼容校验，登录后再自行升级存储。
        dash["username"] = "astrbot"
        dash["password"] = hashlib.md5(password.encode()).hexdigest()
        for field in (
            "pbkdf2_password",
            "password_storage_upgraded",
            "password_change_required",
        ):
            dash.pop(field, None)
    save(path, cfg)


def seed_llbot_file(path):
    cfg = load(path)
    webui = cfg.setdefault("webui", {})
    webui.update(enable=True, host="127.0.0.1", port=3080)
    ob11 = cfg.setdefault("ob11", {})
    ob11["enable"] = True
    connect = ob11.setdefault("connect", [])
    entry = next((c for c in connect if c.get("type") == "ws-reverse"), None)
    if entry is None:
        entry = {"type": "ws-reverse"}
        connect.append(entry)
    entry.update(
        enable=True,
        url="ws://127.0.0.1:6199/ws",
        heartInterval=60000,
        token=TOKEN,
        reportSelfMessage=False,
        reportOfflineMessage=False,
        messageFormat="array",
        debug=False,
    )
    save(path, cfg)


def seed_auth_token():
    if not AUTH_TOKEN:
        return
    rel = "plugin-data/@luckylillia-dev+plugin-nt-protocol/auth_token.txt"
    for path in (
        os.path.join(LLBOT_DATA, "instances/default", rel),
        os.path.join(LLBOT_DATA, rel),
    ):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(AUTH_TOKEN)


if __name__ == "__main__":
    seed_astrbot()
    seed_llbot_file(os.path.join(LLBOT_DATA, "instances/default/settings.json"))
    if ACCOUNT:
        seed_llbot_file(os.path.join(LLBOT_DATA, f"config_{ACCOUNT}.json"))
    seed_auth_token()
    print("[astrbot-body] 配置已就绪（AstrBot 平台 + LLBot 反向 WS）", flush=True)
    sys.exit(0)
