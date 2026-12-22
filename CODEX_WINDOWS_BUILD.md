# OpenSci Research 1.1.0 Windows 本地网页版

当前发行使用 `web_main.py`，旧版 `main.py` 继续保留。下方 0.3.2 清单记录旧版要求。1.1 的构建按相同的依赖、安全、窗口及安装卸载检查流程执行，针对新架构做以下调整。

1. 在 Windows 11 x64 准备 Python 3.12、Node.js、Git 和 Inno Setup 6。运行 `build_exe.bat`。脚本调用 `build_windows.py` 在新的时间戳目录执行测试和构建。PySide6 和 PyMuPDF 用于旧入口与开发测试。正式版使用 React、FastAPI、pywebview、PDF.js 与 pypdf。
2. 测试源码可另行执行 `npm.cmd --prefix web run build` 和 `run_web.bat`。检查原生 WebView2 窗口，检查文献检索、施引全文证据、文献库和 PDF 精读，再验证独立 EXE。用无文本层样本检查本机中英文 OCR、页码和原 PDF 字节。窗口关闭后主进程应正常退出。
3. 主程序位于 `dist/<版本-时间戳>/OpenSciResearch`，安装程序位于 `installer_output/<版本-时间戳>/`。脚本自动将同一批次的文件目录传给 Inno Setup。避免在用户已有安装目录测试。
4. 在单独目录验证桌面和开始菜单快捷方式、启动、导入、退出、卸载。测试程序使用独立的 LOCALAPPDATA。确认卸载后 `OpenSciResearch/web-v04.sqlite3` 的内容保留。
5. 按下方安全要求审查提交和包内文件。源码与安装包分开分发，公开发布时注明校验值、模型要求和数据覆盖范围。不要上传测试库、原始样本和本机日志。

---

# 给 Codex Desktop 的 Windows 原生构建任务

请在当前项目目录中直接执行以下任务，不要只给出建议或伪造成功结果。

## 目标

在当前 Windows 11 x64 主机上验证并构建 OpenSci Research 0.3.2，产出：

1. `dist\\OpenSciResearch\\OpenSciResearch.exe`（PyInstaller onedir 主程序）
2. `installer_output\\OpenSciResearch_Setup_0.3.2_x64.exe`（Inno Setup 安装包）
3. 完整构建日志和测试结果。

## 安全要求

- 本仓库准备公开发布。提交前检查并确保没有 API Key、密码、个人 PDF、SQLite 数据库、`settings.json`、`.env`、个人路径或令牌。
- 不要把用户的 DeepSeek/OpenAI API Key 写入源码、测试、命令行参数、Git 历史或 GitHub Actions 日志。
- 不要把 ChatGPT Plus 登录态、Codex OAuth 凭据或任何个人订阅凭据打包给软件使用者。
- 不要声称 ChatGPT Plus 是 OpenAI API 额度。
- 如发现安全或许可证问题，先报告并修复，不要直接公开推送。

## 执行步骤

1. 检查 Windows、Python Launcher、Python 3.11/3.12 x64、Git、Inno Setup 是否可用。
2. 检查所有 Python 源码，执行：
   - `python -m compileall -q .`
   - `python -m pytest -q`
   - `python -m pip check`
3. 创建独立 `.venv`，安装 `requirements.txt`、`pytest`、`pyinstaller`。
4. 在 Windows 上启动 `python main.py`，确认 PySide6 界面能实际显示；若 GUI 启动失败，先修复并重测。
5. 用 `build_exe.bat` 构建 onedir 程序。检查 Qt 平台插件、PyMuPDF/fitz 依赖是否完整。
6. 对生成的 `dist\\OpenSciResearch\\OpenSciResearch.exe` 做启动测试。至少确认进程正常启动、主窗口出现、关闭无崩溃。
7. 安装 Inno Setup 6，运行 `ISCC.exe installer.iss`，生成安装包。
8. 在独立测试目录安装，验证开始菜单快捷方式、桌面快捷方式（若选择）、启动、卸载。不要覆盖用户已有文献库。
9. 检查安装后数据是否写入 `%LOCALAPPDATA%\\OpenSciResearch`，卸载默认不应删除用户数据。
10. 检查公开仓库内容和 `.gitignore`。创建 GitHub **public** 仓库 `opensci-research`，提交源码和构建说明；不要提交 `dist/`、`build/`、`.venv/`、数据库、API Key、PDF 或生成的个人配置。
11. 若 GitHub CLI 已安装且已登录，可用 `gh repo create opensci-research --public --source . --remote origin --push`；否则使用已登录的 Git Credential Manager / GitHub 网页流程。推送前再次检查 `git diff --cached`。
12. 完成后给出真实的构建结果：仓库 URL、测试通过数量、EXE 路径、安装包路径、安装测试结果、已知缺陷。任何未实际完成的步骤必须明确标记为未完成。

## 当前已知限制

- 本版本是早期 MVP，不是完整 Scite 替代品。
- 引文 Supporting / Contrasting / Mentioning 是启发式候选分类，不是经过验证的 Scite 统计。
- PDF 扫描件 OCR、作者-年份引用格式、完整 RAG、撤稿/更正监控和引用网络仍需继续开发。
- Windows 版已改用 Windows Credential Manager。发布前须验证密钥不落入 settings.json，并检查旧配置的迁移。
- 不得把“构建成功”描述成“产品功能完整”。
