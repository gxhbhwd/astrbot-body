#!/usr/bin/env python3
"""首次启动时生成/补齐两边配置，之后每次启动只做幂等校正。

- AstrBot: /data/astrbot/data/cmd_config.json 里确保有 aiocqhttp 平台
  （反向 WS 0.0.0.0:6199 + token），面板监听 0.0.0.0:6185。
- NapCat: /data/napcat/config/onebot11.json 公共模板里确保有
  WebSocket 客户端指向 ws://127.0.0.1:6199/ws（同 token）。
  NapCat 按账号找 onebot11_<QQ号>.json，找不到时回退到这个模板。
  若环境变量 ACCOUNT 已填，同时写一份账号专属文件。
已有配置不覆盖其他字段，只校正我们负责的这一项。
"""
import hashlib
import json
import os
import sys

TOKEN = os.environ["ONEBOT_TOKEN"]
ACCOUNT = os.environ.get("ACCOUNT", "").strip()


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
        dash["username"] = dash.get("username") or "astrbot"
        dash["password"] = hashlib.md5(password.encode()).hexdigest()
    save(path, cfg)


def seed_napcat_file(path):
    cfg = load(path)
    network = cfg.setdefault("network", {})
    for key in ("httpServers", "httpClients", "websocketServers"):
        network.setdefault(key, [])
    clients = network.setdefault("websocketClients", [])
    entry = next((c for c in clients if c.get("name") == "astrbot"), None)
    if entry is None:
        entry = {"name": "astrbot"}
        clients.append(entry)
    entry.update(
        enable=True,
        url="ws://127.0.0.1:6199/ws",
        messagePostFormat="array",
        reportSelfMessage=False,
        reconnectInterval=5000,
        token=TOKEN,
        debug=False,
        heartInterval=30000,
    )
    cfg.setdefault("musicSignUrl", "")
    cfg.setdefault("enableLocalFile2Url", False)
    cfg.setdefault("parseMultMsg", False)
    save(path, cfg)


if __name__ == "__main__":
    seed_astrbot()
    seed_napcat_file("/data/napcat/config/onebot11.json")
    if ACCOUNT:
        seed_napcat_file(f"/data/napcat/config/onebot11_{ACCOUNT}.json")
    print("[astrbot-body] 配置已就绪（AstrBot 平台 + NapCat 反向 WS）", flush=True)
    sys.exit(0)
