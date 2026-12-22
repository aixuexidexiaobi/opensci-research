"""Windows 11 x64. Build each release in fresh directories and preserve previous builds."""
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from importlib import metadata
from pathlib import Path

root = Path(__file__).resolve().parent
version = (root / 'VERSION').read_text(encoding='utf-8').strip()
tag = version + '-' + datetime.now().strftime('%Y%m%d-%H%M%S')
work = root / 'build' / tag
dist = root / 'dist' / tag
package = root / 'installer_output' / tag
web = work / 'frontend'
notices = work / 'notices'
name = 'OpenSciResearch'


def run(*args):
    subprocess.run(args, cwd=root, check=True)


def collect_licenses():
    notices.mkdir()
    for lib in ('annotated-doc annotated-types anyio bottle cffi click clr_loader colorama defusedxml '
                'fastapi fonttools h11 idna opentelemetry-api packaging setuptools pycparser pydantic pydantic_core pypdf pythonnet pywebview '
                'starlette typing_extensions typing-inspection uvicorn xlsxwriter winrt-runtime '
                'winrt-Windows.Media.Ocr winrt-Windows.Data.Pdf winrt-Windows.Foundation '
                'winrt-Windows.Foundation.Collections winrt-Windows.Graphics.Imaging '
                'winrt-Windows.Globalization winrt-Windows.Storage.Streams').split():
        dep = metadata.distribution(lib)
        files = [p for p in dep.files if '.dist-info/' in str(p) and
                 p.name.lower().startswith(('license','notice','copying')) and '_vendor' not in str(p)]
        if not files:
            raise RuntimeError('Missing license for ' + lib)
        for path in files:
            shutil.copyfile(path.locate(), notices / f'{lib}-{dep.version}-{path.name}')
    for lib in ('react', 'react-dom', 'scheduler', 'lucide-react', 'pdfjs-dist'):
        directory = root / 'web' / 'node_modules' / lib
        info = json.loads((directory / 'package.json').read_text(encoding='utf-8'))
        shutil.copyfile(directory / 'LICENSE', notices / f"{lib}-{info['version']}-LICENSE.txt")


def build():
    work.mkdir(parents=True)
    dist.mkdir(parents=True)
    package.mkdir(parents=True)
    run(sys.executable, '-m', 'compileall', '-q', 'app', 'tests', 'web_main.py', 'build_windows.py')
    run(sys.executable, '-m', 'pip', 'check')
    run(sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider')
    run('npm.cmd', '--prefix', 'web', 'run', 'build', '--', '--outDir', web)
    collect_licenses()
    args = ['--windowed', '--onedir', '--collect-submodules', 'fontTools.ttLib.tables', '--name', name, '--workpath', work / 'work',
            '--specpath', work, '--distpath', dist, '--additional-hooks-dir', root / 'hooks', '--add-data', str(web) + ';web/dist',
            '--add-data', str(notices) + ';notices']
    for file in ('licenses', 'LICENSE.txt', 'THIRD_PARTY.md'):
        args += ['--add-data', str(root / file) + (';licenses' if file == 'licenses' else ';.')]
    for module in ('webview.platforms.winforms', 'webview.platforms.edgechromium', 'clr',
                   'pythonnet', 'win32cred', 'pydantic'):
        args += ['--hidden-import', module]
    for module in ('pythonnet', 'clr_loader', 'winrt'):
        args += ['--collect-all', module]
    for module in ('PySide6', 'PyQt5', 'PyQt6', 'pymupdf', 'fitz', 'pytest', 'tkinter'):
        args += ['--exclude-module', module]
    run(sys.executable, '-m', 'PyInstaller', *args, root / 'web_main.py')
    exe = dist / name / (name + '.exe')
    for path in (exe, exe.parent / '_internal/web/dist/index.html',
                 exe.parent / '_internal/web/dist/pdf/cmaps'):
        if not path.exists():
            raise FileNotFoundError(path)
    compiler = shutil.which('ISCC.exe') or Path(os.environ['LOCALAPPDATA']) / 'Programs/Inno Setup 6/ISCC.exe'
    run(compiler, '/Qp', '/DBuildRoot=' + str(exe.parent), '/DPackageDir=' + str(package), 'installer.iss')
    setup = package / f'OpenSciResearch_Setup_{version}_x64.exe'
    if not setup.exists():
        raise FileNotFoundError(setup)
    print(exe, setup, sep='\n')


if __name__ == '__main__':
    build()
