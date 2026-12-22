# Windows 网页版第三方组件

OpenSci Research 自有源码采用 [MIT 许可](LICENSE.txt)。第三方组件沿用各自的许可证。

## 1.1.0

安装目录的 `_internal/notices` 存放由构建脚本从实际安装的依赖提取的许可文件。运行库包括 FastAPI、Starlette、Pydantic、Uvicorn、pywebview、pythonnet、pypdf、FontTools、defusedxml 和 XlsxWriter。前端使用 React、React DOM、scheduler、Lucide 和 PDF.js。PDF.js 内附资源的许可还位于 `_internal/web/dist/pdf` 的相应子目录。

- [Python](licenses/Python.txt)、[pywin32](licenses/pywin32.txt)、[PyInstaller 引导程序及例外](licenses/PyInstaller.txt)。
- 使用 [PyWinRT](https://github.com/pywinrt/pywinrt) 的 winrt-runtime 与 Windows.Data.Pdf、Windows.Media.Ocr 等投影访问已安装的 Windows 识别语言。对应许可随包附在 `_internal/notices` 中。安装包不包括语言包。
- WebView2 SDK 1.0.3856.49 随 pywebview 提供，含 [Microsoft 许可](licenses/WebView2-LICENSE.txt) 和 [第三方声明](licenses/WebView2-NOTICE.txt)。使用操作系统已有 WebView2 Runtime。
- pywebview 依赖 proxy_tools 0.1.0。Proxy extracted from Werkzeug. Copyright (c) 2013 by Armin Ronacher (adapted by Jonathan Tushman 2014). [Werkzeug 许可](licenses/Werkzeug.txt)。[proxy_tools 项目](https://github.com/jtushman/proxy_tools) 的发行元数据标注 MIT。
- Qt、PySide6 和 PyMuPDF 仅供旧版入口和开发测试使用，已从 1.1 网页版二进制构建排除。

## 旧版 0.3.2 的组件说明

[MIT 许可](LICENSE.txt)适用于 OpenSci Research 自有源码。第三方依赖保留各自的许可证。下列版本对应本次 0.3.2 x64 验证环境。重新构建时请按实际版本复核。

| 组件 | 版本 | 许可与上游源码 |
|---|---|---|
| Python | 3.12.10 | [随附许可](licenses/Python.txt) · [CPython](https://github.com/python/cpython/tree/v3.12.10) |
| PySide6、Shiboken6、Qt | 6.12.1 | [LGPLv3](licenses/lgpl-3.0.txt) 和所引用的 [GPLv3](licenses/gpl-3.0.txt) · [Qt for Python](https://code.qt.io/cgit/pyside/pyside-setup.git/) · [Qt](https://download.qt.io/archive/qt/) |
| PyMuPDF、MuPDF | PyMuPDF 1.28.2 | [AGPLv3](licenses/agpl-3.0.txt) · [PyMuPDF](https://github.com/pymupdf/PyMuPDF) · [MuPDF](https://github.com/ArtifexSoftware/mupdf) |
| pywin32 | 312 | [随附许可](licenses/pywin32.txt) · [源码](https://github.com/mhammond/pywin32) |
| PyInstaller 引导程序 | 6.22.3 | [GPL 及引导程序例外](licenses/PyInstaller.txt) · [源码](https://github.com/pyinstaller/pyinstaller) |

Qt 与 PySide6 由 The Qt Company Ltd. 和贡献者开发。本构建使用可替换的动态库，允许为调试修改后的库进行逆向工程。Qt 各模块与其内含的第三方代码可能另有许可要求。

PyMuPDF 和 MuPDF 由 Artifex Software, Inc. 及贡献者开发。本构建使用开源许可。分发包含它们的组合程序时须按 AGPLv3 履行相关义务，包含提供对应完整源码和构建脚本。商业授权须向 Artifex 另行取得。

本仓库发布源码。EXE 和安装包仅供本地验证。对外分发二进制文件前，请核对所有实际打包组件及其版权声明，按适用许可提供与该构建匹配的完整对应源码和获取说明。上游地址用于定位组件，不能代替分发者的义务。
