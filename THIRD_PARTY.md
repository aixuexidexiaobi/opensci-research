# Windows 构建的第三方组件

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
