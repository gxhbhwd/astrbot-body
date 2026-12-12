# 大肥鱼身体（AstrBot + NapCat 单容器）

这是给 Altare 免费应用准备的“整盒”：大肥鱼本体（AstrBot）和
QQ 登录器（NapCat）装在同一个盒子里，因为 Altare 只给一台机器、
一个对外门。

## 盒子里有什么

- **AstrBot**：大肥鱼本体，管理面板在 6185（Altare 对外就开这个门），
  和 QQ 登录器说话的内部通道在 6199（不对公网开）。
- **NapCat**：QQ 登录器，管理页在 6099（不对公网开）。
  扫码登录的二维码会打在 Altare 的运行日志里，用手机 QQ 小号扫。
- 两个零件在盒子内部自动连好，不用手动配地址和口令：
  首次启动自动生成口令并存好，重启不会变。
- 所有数据（大肥鱼配置和记忆、QQ 登录态）都存在 `/data`，
  换盒子、重启都不丢。

## 怎么用（大白话版）

1. 把这个文件夹推到你自己的 GitHub 仓库（仓库名随意，比如 `astrbot-body`）。
2. GitHub 会自动打包，成品放在
   `ghcr.io/<你的GitHub用户名>/astrbot-body:latest`。
   第一次打包完，去 GitHub 个人页的 Packages 里把这个包设为 **Public**
   （公开），不然 Altare 拉不到。
3. 在 Altare 把应用的镜像换成上面那个地址，内部端口填 `6185`，
   数据文件夹保持 `/data`，然后启动。
4. 看 Altare 日志：先出现大肥鱼面板的初始账号密码，
   还会出现 QQ 登录二维码。用小号扫码确认。
5. 打开 Altare 给的网址，进大肥鱼面板，立刻改掉初始密码，
   再填魔搭的 API 钥匙，QQ 里就能聊天了。

## 可选设置（Altare 环境变量里填，不填也能跑）

| 变量 | 作用 |
|---|---|
| `ACCOUNT` | QQ 小号号码。填了能尝试快速登录，重启后少扫码 |
| `ASTRBOT_DASHBOARD_PASSWORD` | 大肥鱼面板密码。不填则用日志里的初始密码 |
| `ONEBOT_TOKEN` | 两个零件之间的内部口令。不填自动生成 |
| `WEBUI_TOKEN` | NapCat 管理页口令。不填自动生成 |

## 注意

- QQ 用小号，非官方登录有封号风险，低频使用、别群发。
- 构建前确认基础镜像 `mlikiowa/napcat-docker:latest` 还能拉到；
  拉不到时改 Dockerfile 第一行的 `NAPCAT_IMAGE` 换可用镜像。
- 本地试跑：`docker build -t astrbot-body .` 后
  `docker run -p 6185:6185 -v ./data:/data astrbot-body`。
