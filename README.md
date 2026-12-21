# OpenSci Research

面向 Windows 10/11 x64 的免费本地文献管理与 AI 科研助手。项目采用开源组件，不收取软件订阅费。

## 当前功能

- PySide6 桌面界面；
- PDF 导入、分页文本提取和本地 SQLite 文献库；
- DOI 候选提取、参考文献候选解析；
- 常见数字型引文上下文提取，保留 PDF 页码；
- Supporting / Contrasting / Mentioning 启发式候选分类；
- DeepSeek API、OpenAI API、Ollama 三种模型接口；
- Crossref DOI 元数据查询与本地缓存。

## 重要边界

- 引文立场标签是启发式候选分类，不等于 Scite 官方 Smart Citations 数据。
- 参考文献解析结果是候选项；必须进一步核对 DOI、作者、题目和出版信息。
- 当前 AI 对话属于基础接口，不代表已经实现完整的 PDF RAG、可靠页码级问答或跨论文证据图谱。
- ChatGPT Plus 订阅不等于 OpenAI API 额度。GPT API 需要独立 API Key；也可以使用 DeepSeek API 或 Ollama 本地模型。
- DeepSeek/OpenAI 模式需要联网并按服务商规则计费；Ollama 不收 API 费用，但需要本地安装 Ollama 和下载模型。
- 本项目不包含任何开发者 API Key、账号或订阅凭据。

## Windows 10/11 开发运行

建议使用 Python 3.11 或 3.12 x64：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

也可以双击 `run_windows.bat` 自动建立虚拟环境并启动程序。

## Windows 原生打包

1. 安装 Python 3.11 或 3.12 x64。
2. （推荐）安装 Inno Setup 6：<https://jrsoftware.org/isinfo.php>。
3. 双击 `build_exe.bat`。
4. 脚本会安装依赖、运行 pytest、调用 PyInstaller 生成 onedir 程序。
5. 检测到 `ISCC.exe` 时会继续生成安装程序。

输出：

- 免安装程序：`dist/OpenSciResearch/`
- 安装程序：`installer_output/OpenSciResearch_Setup_0.3.2_x64.exe`

必须在 Windows 上原生构建 Windows EXE；不要在 Linux/macOS 上尝试交叉打包。

## 数据位置

Windows：`%LOCALAPPDATA%\OpenSciResearch\`，包含 `library.db` 和 `settings.json`。请勿将该目录提交到公开 GitHub 仓库。

## 测试

```powershell
python -m pip install pytest
python -m pytest -q
```

## 公开仓库安全注意事项

- 不要提交 API Key、`settings.json`、个人 PDF、数据库、`.env` 文件。
- Windows 版将 API Key 保存在当前用户的 Windows 凭据管理器中。首次读取旧配置时会迁移明文密钥。清空密钥并保存可移除对应凭据。卸载保留数据和凭据。
- 使用联网模型时，所选文献的部分正文或引文上下文将连同提问发给服务商。请先确认有权发送这些内容。
- 发布前应检查第三方依赖许可证，并保留相应许可证文本。

## 分发说明

本项目自有源码采用 [MIT 许可](LICENSE.txt)。本地构建包含 PyMuPDF、Qt 等组件。请在分发前阅读[第三方许可及源码说明](THIRD_PARTY.md)。免安装版需要保留整个 OpenSciResearch 目录，包括 _internal 子目录。
