"""大肥鱼文件生成：把标题+内容做成 txt/md/代码/csv/xlsx/docx/pdf。

只做纯本地生成，不碰网络、不碰凭据。扩展名走白名单，
php/html/svg/htaccess 等能在网页空间被执行/渲染的类型一律拒绝。
"""
from __future__ import annotations

import csv
import io
import os
import re
from pathlib import Path

# 格式 -> 实际扩展名。代码类只收常见源码/配置扩展名，
# 不收 php/html/htm/svg/htaccess/sh/bat/ps1 等可执行或可渲染类型。
FORMAT_EXT = {
    "txt": "txt",
    "md": "md",
    "csv": "csv",
    "xlsx": "xlsx",
    "docx": "docx",
    "pdf": "pdf",
    # 代码
    "py": "py", "js": "js", "ts": "ts", "jsx": "jsx", "tsx": "tsx",
    "java": "java", "c": "c", "h": "h", "cpp": "cpp", "hpp": "hpp",
    "cs": "cs", "go": "go", "rs": "rs", "rb": "rb", "swift": "swift",
    "kt": "kt", "scala": "scala", "lua": "lua", "pl": "pl", "r": "r",
    "jl": "jl", "dart": "dart", "groovy": "groovy", "sql": "sql",
    "css": "css", "json": "json", "yaml": "yaml", "yml": "yml",
    "toml": "toml", "xml": "xml", "ini": "ini",
}

ALIASES = {
    "text": "txt", "plain": "txt", "markdown": "md",
    "excel": "xlsx", "xls": "xlsx", "word": "docx", "doc": "docx",
    "python": "py", "javascript": "js", "typescript": "ts",
    "c++": "cpp", "c#": "cs", "golang": "go", "rust": "rs",
    "ruby": "rb", "kotlin": "kt",
}

BANNED_EXTS = {
    "php", "phtml", "html", "htm", "shtml", "svg", "htaccess",
    "sh", "bash", "bat", "cmd", "ps1", "exe", "dll", "so",
    "jsp", "asp", "aspx", "cgi", "pl.cgi",
}


class FileGenError(ValueError):
    """生成失败，消息可直接回给用户。"""


def normalize_format(fmt: str) -> str:
    f = (fmt or "").strip().lower().lstrip(".")
    f = ALIASES.get(f, f)
    if f in BANNED_EXTS or f not in FORMAT_EXT:
        raise FileGenError(
            f"不支持的格式：{fmt or '（空）'}。"
            "可用：txt、md、csv、xlsx、docx、pdf，或代码扩展名如 py/js/java/go/rs/json/yaml/sql。"
        )
    return f


def sanitize_title(title: str, fallback: str = "大肥鱼文件") -> str:
    t = (title or "").strip()
    # 去路径、控制字符和文件名非法字符
    t = t.replace("\\", "/").split("/")[-1]
    t = re.sub(r'[\x00-\x1f\x7f<>:"|?*]', "", t)
    t = t.strip(" .")
    # 标题自带扩展名时去掉，避免出现 名字.php.txt 这类混淆
    if "." in t:
        stem, _, ext = t.rpartition(".")
        if stem and (ext.lower() in FORMAT_EXT or ext.lower() in BANNED_EXTS):
            t = stem.strip(" .")
    t = t[:60].strip(" .")
    return t or fallback


def _check_content(content: str, max_chars: int) -> str:
    if content is None:
        content = ""
    if not isinstance(content, str):
        content = str(content)
    if len(content) > max_chars:
        raise FileGenError(f"内容太长（{len(content)} 字），上限 {max_chars} 字，请分段生成。")
    return content


def _parse_rows(content: str) -> list[list[str]]:
    try:
        rows = list(csv.reader(io.StringIO(content)))
    except csv.Error:
        rows = [[line] for line in content.splitlines()]
    rows = [r for r in rows if any(c.strip() for c in r)]
    return rows or [[""]]


def _guard_formula(cell: str) -> str:
    # 防表格公式注入：以 = + - @ 开头的单元格加单引号前缀
    if cell and cell[0] in "=+@":
        return "'" + cell
    if cell.startswith("-") and len(cell) > 1 and not cell[1].isdigit():
        return "'" + cell
    return cell


def _gen_text(path: Path, title: str, content: str, fmt: str) -> None:
    if fmt == "md" and not content.lstrip().startswith("#"):
        text = f"# {title}\n\n{content}\n"
    elif fmt == "txt":
        text = f"{title}\n{'=' * min(len(title), 40)}\n\n{content}\n"
    else:  # 代码类原样写入，不加标题污染源码
        text = content if content.endswith("\n") else content + "\n"
    # utf-8-sig 带 BOM，Windows 记事本/Excel 打开中文不乱码
    path.write_text(text, encoding="utf-8-sig")


def _gen_csv(path: Path, content: str) -> None:
    rows = _parse_rows(content)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        for row in rows:
            writer.writerow([_guard_formula(c) for c in row])


def _gen_xlsx(path: Path, title: str, content: str) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    rows = _parse_rows(content)
    wb = Workbook()
    ws = wb.active
    ws.title = sanitize_title(title, "Sheet1")[:31] or "Sheet1"
    for r, row in enumerate(rows, start=1):
        for c, cell in enumerate(row, start=1):
            value = _guard_formula(cell)
            # 纯数字转数值，方便求和
            try:
                value = int(cell) if re.fullmatch(r"-?\d+", cell.strip()) else float(cell)
            except ValueError:
                pass
            ws.cell(row=r, column=c, value=value)
    if rows:
        for cell in ws[1]:
            cell.font = Font(bold=True)
        ws.freeze_panes = "A2"
        for col in ws.columns:
            width = max((len(str(c.value or "")) for c in col), default=8)
            ws.column_dimensions[col[0].column_letter].width = min(max(width + 2, 10), 40)
    wb.save(path)


def _gen_docx(path: Path, title: str, content: str) -> None:
    from docx import Document

    doc = Document()
    doc.add_heading(title, level=0)
    for raw in content.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        m = re.match(r"^(#{1,3})\s+(.*)$", line)
        if m:
            doc.add_heading(m.group(2).strip(), level=len(m.group(1)))
        elif re.match(r"^\s*[-*]\s+", line):
            doc.add_paragraph(re.sub(r"^\s*[-*]\s+", "", line), style="List Bullet")
        elif re.match(r"^\s*\d+[.、)]\s+", line):
            doc.add_paragraph(re.sub(r"^\s*\d+[.、)]\s+", "", line), style="List Number")
        else:
            doc.add_paragraph(line)
    doc.save(path)


_FONT_PATTERNS = (
    "/usr/share/fonts/**/NotoSansCJK-Regular.*",
    "/usr/share/fonts/**/NotoSansCJK*.ttc",
    "/usr/share/fonts/**/NotoSerifCJK-Regular.*",
    "/usr/share/fonts/**/Noto*CJK*.*",
    "/usr/share/fonts/**/wqy*.ttc",
    "/usr/share/fonts/**/WenQuanYi*.*",
)


def _find_cjk_font() -> str | None:
    env = os.environ.get("DAFEIYU_FONT_PATH", "").strip()
    if env and Path(env).is_file():
        return env
    import glob

    for pattern in _FONT_PATTERNS:
        hits = sorted(glob.glob(pattern, recursive=True))
        if hits:
            return hits[0]
    return None


def _gen_pdf(path: Path, title: str, content: str) -> None:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    font = _find_cjk_font()
    if font:
        pdf.add_font("cjk", "", font)
        family = "cjk"
    else:
        family = "helvetica"  # 无中文字体时降级，中文会被替换掉
    def write_line(text: str, height: float) -> None:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(0, height, text)

    pdf.set_font(family, size=16)
    write_line(title if font else title.encode("latin-1", "replace").decode("latin-1"), 9)
    pdf.ln(4)
    pdf.set_font(family, size=11)
    for raw in content.splitlines():
        line = raw.rstrip()
        if not line.strip():
            pdf.ln(4)
            continue
        if not font:
            line = line.encode("latin-1", "replace").decode("latin-1")
        write_line(line, 7)
    pdf.output(str(path))


def generate_file(
    title: str,
    fmt: str,
    content: str,
    out_dir: str | Path,
    *,
    max_chars: int = 200_000,
    max_bytes: int = 5 * 1024 * 1024,
) -> Path:
    """生成文件并返回本地路径。失败抛 FileGenError。"""
    fmt = normalize_format(fmt)
    ext = FORMAT_EXT[fmt]
    if ext in BANNED_EXTS:  # 双保险
        raise FileGenError(f"格式 {fmt} 不允许生成。")
    clean_title = sanitize_title(title)
    content = _check_content(content, max_chars)
    if not content.strip():
        raise FileGenError("内容是空的，没有可生成的东西。")

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{clean_title}.{ext}"
    # 同名不覆盖，加序号
    n = 2
    while path.exists():
        path = out / f"{clean_title}({n}).{ext}"
        n += 1

    try:
        if fmt == "csv":
            _gen_csv(path, content)
        elif fmt == "xlsx":
            _gen_xlsx(path, clean_title, content)
        elif fmt == "docx":
            _gen_docx(path, clean_title, content)
        elif fmt == "pdf":
            _gen_pdf(path, clean_title, content)
        else:
            _gen_text(path, clean_title, content, fmt)
    except FileGenError:
        path.unlink(missing_ok=True)
        raise
    except Exception as e:  # 依赖缺失/字体问题等
        path.unlink(missing_ok=True)
        raise FileGenError(f"生成 {fmt} 文件失败：{type(e).__name__}: {e}") from e

    size = path.stat().st_size
    if size > max_bytes:
        path.unlink(missing_ok=True)
        raise FileGenError(f"生成的文件太大（{size // 1024} KB），上限 {max_bytes // 1024} KB。")
    return path
