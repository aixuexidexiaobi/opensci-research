# OpenSci Research 本地网页版 v0.4.0

本阶段可查找引用指定论文的后续文献。0.3.2 桌面版保留原有入口，两版的数据库相互独立。

## 在已配置的 Windows 电脑上运行

双击 [run_web.bat](run_web.bat)。程序在本机随机选择一个空闲端口，只监听 `127.0.0.1`，随后使用 Edge WebView2 打开独立网页窗口。关闭窗口时本地服务退出。

要用系统浏览器，可以在项目目录运行 `.\run_web.bat --browser`。请用页面右上角的电源按钮退出服务，或在启动终端按 Ctrl+C。单独关闭浏览器标签页会保留服务。`--server` 仅启动服务并打印网址。

## 试查一篇论文

1. 输入题名、关键词或 DOI，例如 `10.1109/ICCIS.2004.1460396`。也可以导入不超过 32 MB 的 PDF。本机尝试读取元数据和首页，优先列出参考文献标题之前的 DOI。请核对候选内容后再点检索。扫描件和加密 PDF 请手动输入。
2. 核对目标论文的题名、作者和 DOI，点击“查看谁引用了它”。下方列表收录引用这篇论文的其他论文。论文各自的“被引”数是来源对该论文的统计。
3. 在引文分析中选择“下一批”继续获取，每个来源每批最多 50 条。也可以点另一个来源的“查询”来补充记录。列表下方的页码只翻阅本机已加载的数据，每页 10 篇。
4. 可以按年份、来源、开放获取状态、题名、作者、期刊和 DOI 在已加载结果中筛选。排除自引仅使用重合的作者标识，作者同名会单独提示。标识不全或数据库消歧错误会影响判断。
5. “检索记录”可以重新打开保存的引文列表。“刷新”会从对应来源第一批开始更新，保留此前记录并合并新条目。来源顺序和覆盖范围可能变化，刷新后继续获取可能遇到重复项。

## 数据和范围

- 学术查询依赖网络。题名和 DOI 查询发给 OpenAlex 和 Crossref，反向引用来自 OpenAlex 的 `cites` 和 Semantic Scholar 的 `citations` 接口。来源限流时可稍后重试或切换来源。可以选择通过运行环境提供 `OPENALEX_API_KEY` 或 `S2_API_KEY`，请勿将密钥写入项目文件。
- 题名检索每次取 OpenAlex 前 20 条及 Crossref 前 10 条候选。优先按 DOI、OpenAlex ID 或 Semantic Scholar ID 合并。缺少 DOI 时，长标题、首位作者和年份一致也可能合并。不同版本可能分开统计。各库被引总数不能直接相加，期刊出版年、会议年和收录时间可能不同。
- 撤稿提示来自 OpenAlex 或 Crossref 的更新记录，后者可包含 Retraction Watch 数据。未显示提示不代表已经确认论文有效。设置中的 Unpaywall 可选，填写后会向该服务发送邮箱和目标 DOI。邮箱仅在当前页面内存中保留。
- PDF 不会发送给学术平台。搜索记录与引文数据保存在 `%LOCALAPPDATA%\OpenSciResearch\web-v04.sqlite3`。检索结果缓存 24 小时，可手动重新联网查询。引文报告长期保留，打开历史记录默认读取本机缓存。
- v0.4.0 尚未下载施引全文、提取引用语句或分析立场。数据源给出的引用关系不能作为支持或反驳的证据。本阶段没有制作新版安装包。

## 从源码配置开发环境

在 Windows 11 上使用 Python 3.12、Node.js 24 和 Edge WebView2 运行时。已有项目虚拟环境可跳过创建步骤。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-web.txt
npm.cmd --prefix web install
npm.cmd --prefix web run build
.\run_web.bat
```

开发测试使用 `.\.venv\Scripts\python.exe -m pip install -r requirements.txt pytest` 安装旧版回归依赖后，运行 `.\.venv\Scripts\python.exe -m pytest -q`。自动化测试使用本机构造的样本，不需要在线账户。
