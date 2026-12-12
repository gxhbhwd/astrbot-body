"""FTP 上传到 free-hosting 仓库。凭据只读环境变量，绝不写进代码/配置/日志。

环境变量：
  FTP_HOST            FTP 服务器（必填才算配置好）
  FTP_PORT            默认 21
  FTP_USER            FTP 用户名（必填）
  FTP_PASSWORD        FTP 密码（必填，只从环境变量读）
  FTP_REMOTE_DIR      生成文件放的远程目录，默认 htdocs/files
  FTP_STATUS_PATH     status.json 远程路径，默认 htdocs/status.json
  FTP_PUBLIC_BASE_URL 文件公开链接前缀，默认 https://gxhbhwd.yzz.me/files
  FTP_TLS             1/true 时用 FTPS，默认关（free-hosting 一般明文 FTP）
  FTP_TIMEOUT         连接超时秒，默认 20
"""
from __future__ import annotations

import ftplib
import io
import os
import posixpath
import secrets
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")


class FtpNotConfigured(RuntimeError):
    """FTP 环境变量没配齐。"""


class FtpUploadError(RuntimeError):
    """FTP 上传失败，消息不含凭据。"""


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


class FtpUploader:
    def __init__(self, ftp_factory=None):
        # ftp_factory 仅供本地测试注入假 FTP，不连真实服务器
        self._factory = ftp_factory
        self.host = _env("FTP_HOST")
        self.port = int(_env("FTP_PORT", "21") or "21")
        self.user = _env("FTP_USER")
        self._password = os.environ.get("FTP_PASSWORD", "")
        self.remote_dir = _env("FTP_REMOTE_DIR", "htdocs/files").strip("/")
        self.status_path = _env("FTP_STATUS_PATH", "htdocs/status.json").strip("/")
        self.public_base = _env(
            "FTP_PUBLIC_BASE_URL", "https://gxhbhwd.yzz.me/files"
        ).rstrip("/")
        self.use_tls = _env("FTP_TLS").lower() in ("1", "true", "yes")
        self.timeout = float(_env("FTP_TIMEOUT", "20") or "20")

    @property
    def configured(self) -> bool:
        return bool(self.host and self.user and self._password)

    def missing(self) -> list[str]:
        out = []
        if not self.host:
            out.append("FTP_HOST")
        if not self.user:
            out.append("FTP_USER")
        if not self._password:
            out.append("FTP_PASSWORD")
        return out

    def _connect(self):
        if not self.configured:
            raise FtpNotConfigured(
                "FTP 还没配置（缺 " + "、".join(self.missing()) + "）"
            )
        if self._factory is not None:
            ftp = self._factory()
        elif self.use_tls:
            ftp = ftplib.FTP_TLS(timeout=self.timeout)
        else:
            ftp = ftplib.FTP(timeout=self.timeout)
        ftp.connect(self.host, self.port, timeout=self.timeout)
        ftp.login(self.user, self._password)
        if self.use_tls and hasattr(ftp, "prot_p"):
            ftp.prot_p()
        ftp.set_pasv(True)
        return ftp

    @staticmethod
    def _ensure_remote_dir(ftp, remote_dir: str) -> None:
        parts = [p for p in remote_dir.split("/") if p]
        cur = ""
        for part in parts:
            cur = f"{cur}/{part}" if cur else part
            try:
                ftp.mkd(cur)
            except ftplib.error_perm:
                pass  # 已存在

    def upload_bytes(self, data: bytes, remote_path: str) -> None:
        remote_path = remote_path.strip("/")
        remote_dir = posixpath.dirname(remote_path)
        try:
            ftp = self._connect()
            try:
                if remote_dir:
                    self._ensure_remote_dir(ftp, remote_dir)
                ftp.storbinary(f"STOR {remote_path}", io.BytesIO(data))
            finally:
                try:
                    ftp.quit()
                except Exception:
                    ftp.close()
        except FtpNotConfigured:
            raise
        except Exception as e:
            raise FtpUploadError(f"FTP 上传失败：{type(e).__name__}: {e}") from e

    def upload_file(self, local_path: str | Path) -> tuple[str, str]:
        """上传生成文件，返回 (随机远程文件名, 公开链接)。

        远程文件名随机化：链接谁拿到谁能打开，不能让人猜到其他文件。
        """
        local = Path(local_path)
        ext = local.suffix.lower().lstrip(".")
        stamp = datetime.now(TZ).strftime("%Y%m%d-%H%M%S")
        remote_name = f"{stamp}-{secrets.token_hex(6)}.{ext}"
        remote_path = f"{self.remote_dir}/{remote_name}" if self.remote_dir else remote_name
        self.upload_bytes(local.read_bytes(), remote_path)
        return remote_name, f"{self.public_base}/{remote_name}"

    def upload_status(self, status: dict) -> None:
        import json

        data = json.dumps(status, ensure_ascii=False).encode("utf-8")
        self.upload_bytes(data, self.status_path)
