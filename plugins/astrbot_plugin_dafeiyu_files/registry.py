"""已上传文件登记表 + status.json 组装。

status.json 字段与现有仓库面板
（~/workspace/dafeiyu-sites/free-hosting/index.html）对齐：
  online(bool) / updated_at(ISO时间) / qq(str) / brain(str) /
  note(str) / files([{name, url, time}])
面板 10 分钟内没收到新 updated_at 就显示可能离线，
所以心跳 120 秒传一次。
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")
MAX_FILES_IN_STATUS = 30
MAX_REGISTRY_ENTRIES = 200


class FileRegistry:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._entries: list[dict] = self._load()

    def _load(self) -> list[dict]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [e for e in data if isinstance(e, dict) and e.get("url")]
        except (OSError, json.JSONDecodeError):
            pass
        return []

    def _save_locked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(self._entries, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp, self.path)

    def add(self, name: str, url: str, remote_name: str = "", size: int = 0) -> dict:
        now = datetime.now(TZ)
        entry = {
            "name": name,
            "url": url,
            "time": now.strftime("%Y-%m-%d %H:%M"),
            "remote_name": remote_name,
            "size": size,
            "created_at": now.isoformat(timespec="seconds"),
        }
        with self._lock:
            self._entries.insert(0, entry)
            self._entries = self._entries[:MAX_REGISTRY_ENTRIES]
            self._save_locked()
        return entry

    def recent(self, limit: int = MAX_FILES_IN_STATUS) -> list[dict]:
        with self._lock:
            return [
                {"name": e.get("name", ""), "url": e.get("url", ""), "time": e.get("time", "")}
                for e in self._entries[:limit]
            ]


def build_status(
    registry: FileRegistry,
    *,
    qq: str | None = None,
    brain: str | None = None,
    note: str = "",
) -> dict:
    if qq is None:
        qq = os.environ.get("QQ_STATUS", "").strip() or "未知（大肥鱼插件运行中）"
    if brain is None:
        brain = os.environ.get("BRAIN_STATUS", "").strip() or (
            "魔搭已配置" if os.environ.get("MODELSCOPE_API_KEY", "").strip() else "未接通"
        )
    return {
        "online": True,
        "updated_at": datetime.now(TZ).isoformat(timespec="seconds"),
        "qq": qq,
        "brain": brain,
        "note": note,
        "files": registry.recent(),
    }
