"""大肥鱼文件插件：生成文件发 QQ，并可上传到 free-hosting 仓库。

- LLM 工具 create_file：模型想好内容后调用，生成 txt/md/代码/csv/xlsx/docx/pdf
- 指令 /生成文件 兜底：/生成文件 txt 标题 | 内容
- FTP 凭据只读环境变量 FTP_*（见 ftp_upload.py），没配时只发 QQ 文件并明说
- 每 120 秒往仓库传一次 status.json 心跳，字段对齐仓库面板
- 白名单环境变量 ALLOWED_QQ_IDS（逗号分隔 QQ 号），限流、限大小
"""
from __future__ import annotations

import asyncio
import os
import time
from pathlib import Path

from astrbot.api import AstrBotConfig, logger
import astrbot.api.message_components as Comp
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, StarTools

try:  # AstrBot 以包方式加载插件时走相对导入
    from .filegen import FileGenError, generate_file
    from .ftp_upload import FtpNotConfigured, FtpUploadError, FtpUploader
    from .registry import FileRegistry, build_status
except ImportError:  # 直接以模块方式加载时走同目录导入
    from filegen import FileGenError, generate_file
    from ftp_upload import FtpNotConfigured, FtpUploadError, FtpUploader
    from registry import FileRegistry, build_status


class DafeiyuFilesPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        try:
            data_dir = Path(StarTools.get_data_dir())
        except TypeError:
            data_dir = Path(StarTools.get_data_dir("astrbot_plugin_dafeiyu_files"))
        self.data_dir = data_dir
        self.generated_dir = data_dir / "generated"
        self.generated_dir.mkdir(parents=True, exist_ok=True)
        self.registry = FileRegistry(data_dir / "registry.json")
        self._hits: dict[str, list[float]] = {}
        self._heartbeat_task: asyncio.Task | None = None
        self._ftp_warned = False

    # ---------- 配置 ----------
    def _cfg(self, key, default):
        try:
            value = self.config.get(key, default)
        except AttributeError:
            value = default
        return default if value is None else value

    def _allowed_ids(self) -> set[str]:
        ids = {
            x.strip()
            for x in os.environ.get("ALLOWED_QQ_IDS", "").split(",")
            if x.strip()
        }
        for x in self._cfg("allowed_qq_ids", []) or []:
            if str(x).strip():
                ids.add(str(x).strip())
        return ids

    def _check_sender(self, event: AstrMessageEvent) -> str | None:
        """返回拒绝原因；None 表示放行。"""
        sender = str(event.get_sender_id() or "")
        allowed = self._allowed_ids()
        if allowed and sender not in allowed:
            return "你不在大肥鱼的文件白名单里，不能生成文件。"
        limit = int(self._cfg("rate_limit_per_hour", 20) or 20)
        now = time.time()
        hits = [t for t in self._hits.get(sender, []) if now - t < 3600]
        if len(hits) >= limit:
            return f"生成太频繁了，每小时最多 {limit} 个文件，过会儿再试。"
        hits.append(now)
        self._hits[sender] = hits
        return None

    # ---------- 心跳 ----------
    async def initialize(self) -> None:
        self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
        if not self._allowed_ids():
            logger.warning(
                "[大肥鱼文件] 未设置 ALLOWED_QQ_IDS 白名单，"
                "所有能和大肥鱼说话的人都能生成文件。"
            )

    async def terminate(self) -> None:
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
            self._heartbeat_task = None

    async def _heartbeat_loop(self) -> None:
        interval = max(30, int(self._cfg("heartbeat_seconds", 120) or 120))
        await asyncio.sleep(5)
        while True:
            try:
                await self._push_status()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # 心跳失败不能拖垮插件
                logger.warning(f"[大肥鱼文件] 心跳上传失败：{type(e).__name__}: {e}")
            await asyncio.sleep(interval)

    async def _push_status(self) -> None:
        uploader = FtpUploader()
        if not uploader.configured:
            if not self._ftp_warned:
                self._ftp_warned = True
                logger.warning(
                    "[大肥鱼文件] FTP 未配置（缺 "
                    + "、".join(uploader.missing())
                    + "），心跳和仓库上传暂停，文件只发 QQ。"
                )
            return
        status = build_status(
            self.registry,
            qq=(self._cfg("qq_status", "") or None),
            brain=(self._cfg("brain_status", "") or None),
        )
        await asyncio.to_thread(uploader.upload_status, status)

    # ---------- 生成核心 ----------
    async def _create(
        self, event: AstrMessageEvent, title: str, fmt: str, content: str, upload: bool
    ) -> str:
        """生成+发送，返回给用户/模型看的说明文字。"""
        denied = self._check_sender(event)
        if denied:
            return denied
        try:
            path = await asyncio.to_thread(
                generate_file,
                title,
                fmt,
                content,
                self.generated_dir,
                max_chars=int(self._cfg("max_content_chars", 200_000) or 200_000),
                max_bytes=int(self._cfg("max_file_kb", 5120) or 5120) * 1024,
            )
        except FileGenError as e:
            return str(e)

        self._prune_generated()
        # 先把文件本体发到 QQ，仓库链接随后补
        await event.send(event.chain_result([Comp.File(file=str(path), name=path.name)]))

        if not upload:
            return f"文件「{path.name}」已生成并发送到 QQ（未上传仓库）。"
        uploader = FtpUploader()
        if not uploader.configured:
            return (
                f"文件「{path.name}」已生成并发送到 QQ。"
                "仓库还没配置 FTP（缺 " + "、".join(uploader.missing()) + "），"
                "所以没有上传到仓库、没有仓库链接。"
                "在 Altare 环境变量里配好 FTP 后重启即可。"
            )
        try:
            remote_name, url = await asyncio.to_thread(uploader.upload_file, path)
        except (FtpNotConfigured, FtpUploadError) as e:
            return f"文件「{path.name}」已发送到 QQ，但上传仓库失败：{e}"
        self.registry.add(path.name, url, remote_name, path.stat().st_size)
        try:
            await self._push_status()
        except Exception as e:
            logger.warning(f"[大肥鱼文件] 上传后刷新状态失败：{e}")
        return f"文件「{path.name}」已生成并发送到 QQ，仓库链接：{url}"

    def _prune_generated(self, keep: int = 100) -> None:
        try:
            files = sorted(
                self.generated_dir.iterdir(), key=lambda p: p.stat().st_mtime
            )
            for old in files[:-keep]:
                old.unlink(missing_ok=True)
        except OSError:
            pass

    # ---------- LLM 工具 ----------
    @filter.llm_tool(name="create_file")
    async def create_file(
        self,
        event: AstrMessageEvent,
        title: str,
        format: str,
        content: str,
        upload: bool = True,
    ) -> str:
        """生成一个文件并发送给用户，可选上传到文件仓库并返回链接。
        当用户要求生成/保存/导出文件、文档、表格、代码文件时调用。
        csv/xlsx 的 content 用逗号分隔的表格文本，第一行是表头。
        Args:
            title(string): 文件标题，不要带扩展名
            format(string): 格式，txt/md/csv/xlsx/docx/pdf 或代码扩展名如 py/js/java/go/rs/json/yaml/sql
            content(string): 文件完整内容
            upload(boolean): 是否同时上传到文件仓库并返回公开链接，默认 true
        """
        if isinstance(upload, str):
            upload = upload.strip().lower() not in ("false", "0", "no", "")
        return await self._create(event, title, format, content, bool(upload))

    # ---------- 指令兜底 ----------
    @filter.command("生成文件", alias={"create_file"})
    async def create_file_cmd(self, event: AstrMessageEvent):
        """用法：/生成文件 格式 标题 | 内容，例如 /生成文件 txt 备忘 | 明天开会"""
        text = (event.message_str or "").strip()
        # 去掉指令本身（带不带 / 都处理）
        for prefix in ("/生成文件", "生成文件", "/create_file", "create_file"):
            if text.startswith(prefix):
                text = text[len(prefix):].strip()
                break
        if not text:
            yield event.plain_result(
                "用法：/生成文件 格式 标题 | 内容\n"
                "例如：/生成文件 txt 备忘录 | 明天上午开会\n"
                "格式可选 txt/md/csv/xlsx/docx/pdf 或 py/js 等代码扩展名。"
            )
            return
        parts = text.split(None, 1)
        fmt = parts[0]
        rest = parts[1] if len(parts) > 1 else ""
        if "|" in rest:
            title, _, content = rest.partition("|")
            title, content = title.strip(), content.strip()
        elif "\n" in rest:
            title, _, content = rest.partition("\n")
            title, content = title.strip(), content.strip()
        else:
            title, content = "大肥鱼文件", rest.strip()
        upload = bool(self._cfg("upload_by_default", True))
        result = await self._create(event, title or "大肥鱼文件", fmt, content, upload)
        yield event.plain_result(result)
