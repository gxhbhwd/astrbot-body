# 大肥鱼文件插件

让大肥鱼（AstrBot）能生成文件：发到 QQ，并可上传到 free-hosting
「大肥鱼仓库」给公开链接，仓库面板还能看到大肥鱼在不在线。

## 怎么用

- 直接说话：让大肥鱼「把这段做成 Word 文件」等，模型会调用
  `create_file` 工具（标题、格式、内容、是否上传仓库）。
- 指令兜底：`/生成文件 txt 备忘录 | 明天上午开会`
- 格式：`txt`、`md`、`csv`、`xlsx`、`docx`、`pdf`，
  以及代码扩展名 `py/js/ts/java/c/cpp/cs/go/rs/rb/swift/kt/scala/lua/pl/r/jl/dart/groovy/sql/css/json/yaml/yml/toml/xml/ini` 等。
- `csv`/`xlsx` 的内容用逗号分隔的表格文本，第一行是表头。
- 禁止生成 `php/html/svg/htaccess/sh/bat` 等能在网页空间执行或渲染的类型。

## 仓库上传与心跳

FTP 凭据**只读环境变量**，不要填进插件配置或代码：

| 环境变量 | 说明 |
| --- | --- |
| `FTP_HOST` | FTP 服务器 |
| `FTP_PORT` | 默认 21 |
| `FTP_USER` | FTP 用户名 |
| `FTP_PASSWORD` | FTP 密码（只放 Altare 环境变量） |
| `FTP_REMOTE_DIR` | 文件远程目录，默认 `htdocs/files` |
| `FTP_STATUS_PATH` | 状态文件远程路径，默认 `htdocs/status.json` |
| `FTP_PUBLIC_BASE_URL` | 文件链接前缀，默认 `https://gxhbhwd.yzz.me/files` |
| `FTP_TLS` | `1` 时用 FTPS，默认关 |

没配 FTP 时：文件照样生成并直接发 QQ，但不上传仓库，
回复里会明确说明缺哪几项，心跳也暂停。

远程文件名随机化（时间+随机串），链接谁拿到谁能打开，
重要文件不要让大肥鱼上传。每 120 秒上传一次 `status.json`
（字段 `online/updated_at/qq/brain/note/files`，与仓库面板对齐），
面板据此显示在线状态和最近生成的文件。

## 白名单与限流

- `ALLOWED_QQ_IDS`：逗号分隔的 QQ 号，只有名单内能生成文件；
  留空表示不限制（启动日志会警告）。插件配置里也能填，两者合并。
- 每人每小时默认最多 20 个，单次内容默认最多 20 万字，
  生成文件默认最大 5 MB，均可在插件配置里改。

## 安装方式（本仓库）

镜像构建时把 `plugins/` 拷进镜像，`entrypoint.sh` 启动前同步到
`/data/astrbot/data/plugins/`，重启/换镜像不丢插件数据
（登记表和生成文件在 AstrBot 插件数据目录）。
依赖 `python-docx/openpyxl/fpdf2` 已装进镜像 venv，
PDF 中文用镜像里的 `font-noto-cjk` 字体。
