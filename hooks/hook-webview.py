"""The Windows client needs the webview bridge and native DLLs only."""
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

datas = collect_data_files('webview', subdir='js')
binaries = collect_dynamic_libs('webview')
