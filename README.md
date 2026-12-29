# 奶蛙自习室

苏州大学《B/S 体系软件设计》实验三 · Web 综合实验

奶蛙自习室把任务清单和专注计时放在同一页。比如要写两个 Flask 路由，可以写完第一个就停表，休息后接着计时。两段时间都记在这项任务下，等两个例子都写完，再把任务勾掉。

[启动 Web 端](#快速启动) · [开发与测试](web/README.md) · [macOS 桌宠](#macos-桌宠)

![左侧清单中正在整理课堂笔记，右侧显示本次计时和上一段已结束的专注记录](web/docs/screenshots/study.png)

## 快速启动

使用 Python 3.11。克隆仓库后，从仓库根目录开始，按系统选择一组命令。Web 端使用 Flask 和 SQLite，无需单独安装数据库或启动桌宠。

**Windows PowerShell**

```powershell
cd web
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask --app study init-db
.\.venv\Scripts\python.exe -m flask --app study run
```

**macOS / Linux**

```sh
cd web
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m flask --app study init-db
.venv/bin/python -m flask --app study run
```

打开 [注册页](http://127.0.0.1:5000/register) 创建账号，已有账号可直接[登录](http://127.0.0.1:5000/login)。下次启动时，在 `web/` 目录执行对应的最后一条命令即可。

## 试一次专注计时

1. 添加「写两个路由例子」和「整理课堂笔记」。完成一项后，点「只看未完成」检查清单，右侧也只能选择未完成的任务。
2. 选中剩下的任务，点「开始专注」。刷新页面，计时会从原来的开始时间继续。计时期间不能完成或删除这项任务。
3. 点「结束专注」，查看奶蛙的反馈、今日累计时长和记录。结束计时不会自动勾掉任务，同一项可以分多次做。
4. 换一个账号登录。每个账号都有自己的任务和专注记录。

## 三人分工

| 模块 | 主要工作 | 实现 |
| --- | --- | --- |
| 应用与账号 | Flask 应用工厂、数据库初始化、注册登录、会话管理 | [PR #1](https://github.com/radianceded/SUDA_2026_BS_EXPERIMENT/pull/1) |
| 清单与主页 | 任务增删改、完成与恢复、筛选、主页布局 | [PR #2](https://github.com/radianceded/SUDA_2026_BS_EXPERIMENT/pull/2) |
| 专注与统计 | 计时、刷新恢复、每日统计、奶蛙反馈 | [PR #3](https://github.com/radianceded/SUDA_2026_BS_EXPERIMENT/pull/3) |

Web 端代码在 [web/study](web/study/)，测试在 [web/tests](web/tests/)。路由、数据表和浏览器验收步骤见 [Web 开发说明](web/README.md)。

## macOS 桌宠

仓库根目录还保留了用 Swift 和 AppKit 编写的独立桌宠。它可以拖动，轻点会挥手，约 1.6 秒后回到待机。右键或双指点按奶蛙，选择「退出奶蛙」即可关闭。

已有应用包时可直接打开「奶蛙桌宠.app」。从源码构建需要 macOS 13 或更高版本及 Xcode Command Line Tools。在仓库根目录执行以下命令。

```sh
./build.command
open "build/奶蛙桌宠.app"
```

构建脚本按当前 Mac 的处理器架构编译并进行本地临时签名。在已登录的 macOS 图形桌面运行 `./test.command`，可以验证点击、拖放、挥手和动画复位。

奶蛙素材由 Ti 创作，授权信息见 [Assets/NOTICE.md](Assets/NOTICE.md) 和 [Assets/LICENSE](Assets/LICENSE)。
