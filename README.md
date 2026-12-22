# OpenSci Research 1.0.0

Windows 11 x64 本地科研工作台。软件在电脑上启动仅绑定 127.0.0.1 的服务，用独立 WebView2 窗口显示中文网页。每次启动自动选择空闲端口，无需自己配置服务器。

[下载安装包](https://github.com/aixuexidexiaobi/opensci-research/releases/download/v1.0.0/OpenSciResearch_Setup_1.0.0_x64.exe) · [发行说明与 SHA-256](https://github.com/aixuexidexiaobi/opensci-research/releases/tag/v1.0.0)

## 发给同学

只需发送上面的安装包或下载链接。下载后核对发布页中的 SHA-256，再运行安装包。当前安装包没有代码签名。安装后从开始菜单或桌面打开 **OpenSci Research Web**。不需要另外安装 Python、Node.js、数据库或自建公网服务。仅使用原文检索时不需要模型和密钥。

## 先看谁引用了这篇论文

1. 在 **文献检索** 中粘贴 DOI，例如 `10.1038/nature14539`。也可输入题名，或从 PDF 首页识别候选题名与 DOI。
2. 核对题名、作者和年份，点击 **查看谁引用了它**。按需继续查询 OpenAlex、OpenAlex 开放获取子集、Semantic Scholar 或 Europe PMC。每个来源每批最多 50 篇，可继续翻批。
3. 在 **被引分析** 点击 **查找引文**，每批检查最多 5 篇。软件尝试取得可公开访问的施引全文，匹配目标论文与文末题录，定位正文引用，显示原句及前后最多各三句。
4. 在 **引文原文** 查看引文位置、来源与上下文。可逐条人工复核，或选择模型逐条或批量判读。支持、质疑、提及、不确定和待判定分开统计。人工复核优先。可导出带证据的 HTML 报告。
5. 在 **引用关系网络** 查看一层关系。左侧是目标论文引用过的文献，最多查询前 50 条。右侧是已加载的施引论文。点击节点可看详情、继续检索。

论文被引用的次数不能说明研究结论已得到验证。只有实际定位到的引文参与立场统计。未能获取的全文、成组引用、错误题录和模型误判都会影响结果。所有评价均需回到原文核实。本软件独立实现，不包含 Scite 专有数据或授权全文。

## 文献工作台

- **我的文献** 支持从检索结果收藏题录，附加或批量导入本地 PDF，通过文件内容去重，编辑元数据、标签和项目，收藏并记录阅读进度。
- **PDF 精读** 支持目录、缩略图、查找页码、缩放、选文高亮和笔记。编辑后点 **保存笔记**。每份 PDF 限 32 MB、350 页。无文本层的扫描件可阅读，不提供 OCR。
- **AI 助手** 默认从本机 PDF 搜索原文，点页码可核实。可在精读页按选区、当前页或全文提问。跨篇问答默认使用当前范围内最近添加的 12 份 PDF，可手动勾选。模型回答要求可匹配的逐字引句，匹配成功也须核对推理。
- **对比矩阵** 在文献库勾选 2 至 12 篇后打开。按研究目标、方法、实验、结果和局限匹配原文摘录，保留页码，支持 Excel 导出。匹配依据是关键词，未找到证据的单元格会标明。
- **参考文献检查** 支持每行一条粘贴，或从含参考文献标题的 PDF、DOCX 提取，最多 300 条。按 DOI 或完整题名查询，与 Crossref、OpenAlex 记录对照。可导出 CSV。撤稿依据为来源的撤稿标记或更新关系，未标记不保证没有撤稿或更正。请查看出版商通知。

## 数据与联网

文献、附加的 PDF 副本、研究记录、笔记和问答存入 `%LOCALAPPDATA%\OpenSciResearch\web-v04.sqlite3`。该文件沿用早期网页版的路径，和旧桌面版的 `library.db` 分开。关闭程序后再备份。卸载默认保留个人数据。分享时请只发送发行文件，避免带出文献库、个人凭据和包含论文内容的报告。

- 文献检索、被引数据、开放全文和撤稿核查需要联网。服务可能限流、缺少收录或暂时不可达。查询会发送检索词或标识符。无 DOI 的参考文献核查还会向 Crossref 发送该条题录。可选的 Unpaywall 查询发送联系人邮箱与 DOI。
- 默认原文检索在本机完成。需要生成式分析时，选择已运行的本机 Ollama 并填写已安装的模型，或自行选择 DeepSeek / OpenAI，填写模型名及自己的 API Key 并确认发送。云端将收到相应问题、题名和引文上下文或相关片段，可能产生费用。发送前请确认有权分享这些内容。
- 网页输入的 API Key 仅随当次请求使用，不写入文献库或安装包。云端密钥留空时可读取旧版已保存的 Windows 凭据。ChatGPT Plus 不含 API 额度。安装包不附带模型、账号和个人密钥。
- 关闭独立窗口即停止服务。使用浏览器模式时，请用右上角 **退出服务** 停止后台进程。

## 源码与构建

在 Windows x64 安装 Python 3.12、Node.js 和 Inno Setup 6。完整构建执行 `build_exe.bat`。脚本安装测试和构建依赖、检查 Python 环境、执行 pytest、构建前端、运行 PyInstaller 和 Inno Setup。每次使用新的时间戳目录。

|产物|位置|
|---|---|
|主程序|`dist/<版本-时间戳>/OpenSciResearch/OpenSciResearch.exe`|
|安装程序|`installer_output/<版本-时间戳>/OpenSciResearch_Setup_1.0.0_x64.exe`|

直接使用主程序时必须保留同目录下的 `_internal`。仅在本地运行网页源码可执行以下命令。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-web.txt
npm.cmd --prefix web install --ignore-scripts
npm.cmd --prefix web run build
.\run_web.bat
```

可在最后一条命令后加 `--browser` 使用默认浏览器，或加 `--server` 仅启动本机服务并打印地址。旧版 PySide6 入口保留在 `main.py`，其依赖列于 `requirements.txt`，不随 1.0 网页版分发。

[项目许可](LICENSE.txt) · [第三方组件声明](THIRD_PARTY.md) · [Windows 构建说明](CODEX_WINDOWS_BUILD.md)
