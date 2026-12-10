```bash
ch
uv init flet_pckj

uv python pin 3.12

```



```bash
uv add flet

```

```python
import flet as ft

def main(page: ft.Page):
    page.title = "Hello Flet"
    page.add(ft.Text("Hello, Flet!"))

ft.run(main)

```

```bash
uv run flet run main.py

```

```bash
uv run flet run --web main.py

```

## 在别的电脑上跑

- **Mac**：双击 `start.command`（或者 `uv run python main.py`）
- **Ubuntu Server / Linux**：`./start.sh`，第一次会自己 `uv sync`；
  重启用 `./restart.sh`（会自动处理旧进程、端口释放和 systemd 服务）；
  做成开机自启的常驻服务：`sudo ./scripts/install-service.sh`，
  完整步骤见 [docs/UbuntuServer-deploy.md](docs/UbuntuServer-deploy.md)
- **从 Windows WSL 迁到树莓派**：按
  [docs/RaspberryPi-from-WSL.md](docs/RaspberryPi-from-WSL.md) 先备份数据，
  再在树莓派上装代码、导入 `data/`，最后配置开机自启
- **Windows（WSL）后台静默跑**：`./scripts/wsl-silent-start.sh`，
  不弹窗口、开机自动起：见 [docs/WSL-silent-run.md](docs/WSL-silent-run.md)

跑起来以后：这台电脑开 `http://localhost:8550`，手机连同一个 WiFi
用终端里打印的那个地址。

代码托管到 GitHub 的话，服务器上用 `git clone` 拉代码 + 部署包搬一次 `data/`，
以后更新跑 `./scripts/update-service.sh` 就行（`data/` 不在 git 里，不会被覆盖）。

我需要一个记录课时的平台

他能满足多端访问

填写上课计划 记录课时 和孩子们的积分

- 缴费 孩子们缴费的记录
- 兑换积分的记录
- 上课表现
- 补课记录
- 试听记录

## 代码结构

- `main.py` —— 启动入口（起 Web 服务、打印手机访问地址）
- `app_ui.py` —— 界面组合入口：定义 `ClassHoursApp`，把 `ui/` 里各功能模块拼起来
- `ui/` —— 界面代码，按功能拆分：
  - `common.py` 常量与小工具、`auth.py` 登录、`shell.py` 导航外壳、`dashboard.py` 员工今日工作台、`widgets.py` 卡片与对话框
  - `students.py` 学员、`schedule.py` 课表、`lessons.py` / `lesson_detail.py` / `lesson_dialogs.py` 上课与点名
  - `payments.py` 缴费、`points.py` 积分、`trials.py` 试听、`hours.py` 课时流水、`enrollment.py` 报名
  - `reports.py` 报表导出、`settings.py` 课程设置
  - `quiz.py` 答题工具：图文题库、组卷发布、学生作答和自动判分
- `db.py` —— 数据层（SQLite）
- `xlsx_writer.py` —— 极简 .xlsx 生成
- `tests/smoke_test.py` —— 自检脚本，跑法：`.venv/bin/python tests/smoke_test.py`
