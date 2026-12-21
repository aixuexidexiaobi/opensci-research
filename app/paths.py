"""跨平台用户数据目录。Windows 正式版使用 %LOCALAPPDATA%。"""
import os
from pathlib import Path


def app_data_dir() -> Path:
    if os.name == 'nt' and os.environ.get('LOCALAPPDATA'):
        base = Path(os.environ['LOCALAPPDATA'])
    else:
        base = Path.home() / '.local' / 'share'
    path = base / 'OpenSciResearch'
    path.mkdir(parents=True, exist_ok=True)
    return path


APP_DIR = app_data_dir()
DB_PATH = APP_DIR / 'library.db'
CONFIG_PATH = APP_DIR / 'settings.json'
