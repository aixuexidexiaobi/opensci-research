"""Run the local web edition without changing the 0.3 desktop entry point."""
import argparse
import os
import sys
import socket
import threading
import time
import webbrowser

# The windowed PyInstaller bootloader provides no console streams.
if sys.stdout is None:
    sys.stdout = open(os.devnull, 'w')
if sys.stderr is None:
    sys.stderr = open(os.devnull, 'w')

import uvicorn

from app.paths import APP_DIR
from app.web_api import create_app


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--browser', action='store_true', help='在默认浏览器中打开')
    mode.add_argument('--server', action='store_true', help='只启动本机服务并打印地址')
    args = parser.parse_args()
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        host = '127.0.0.1:' + str(sock.getsockname()[1])
        url = 'http://' + host + '/'
        finished = threading.Event()
        app = create_app(APP_DIR / 'web-v04.sqlite3', host, finished.set)
        config = uvicorn.Config(app, log_config=None, access_log=False, proxy_headers=False)
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
        thread.start()
        while not server.started:
            if not thread.is_alive():
                raise RuntimeError('本地服务未能启动。')
            time.sleep(.05)
        print(url, flush=True)
        try:
            if args.server:
                finished.wait()
            elif args.browser:
                webbrowser.open(url)
                finished.wait()
            else:
                import webview
                from webview.platforms import winforms
                if winforms.renderer != 'edgechromium':
                    webbrowser.open(url)
                    finished.wait()
                    return
                webview.settings['ALLOW_DOWNLOADS'] = True
                window = webview.create_window('OpenSci Research', url, width=1360, height=880,
                                               min_size=(900, 620))
                def close_on_request():
                    finished.wait()
                    window.destroy()
                threading.Thread(target=close_on_request, daemon=True).start()
                webview.start(gui='edgechromium', private_mode=True)
        except KeyboardInterrupt:
            pass
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == '__main__':
    main()
