"""Start the app and open it in the browser.

`uv run report-generator` from source, or double-clicking Boletines.exe in the packaged app.
Starting it again while it's running only opens the browser again; if another program holds
the port, a free one is used.
"""

import json
import socket
import sys
import urllib.request
import webbrowser
from contextlib import closing

import uvicorn

from report_generator.config import ConfigError, load_config
from report_generator.settings import Settings, is_frozen
from report_generator.web.app import create_app
from report_generator.web.routes.health import APP_ID


def already_running(host: str, port: int) -> bool:
    """Is this app (not some other program) answering on host:port?"""
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/healthz", timeout=1) as response:
            return json.load(response).get("app") == APP_ID
    except (OSError, ValueError):
        return False


def port_free(host: str, port: int) -> bool:
    with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
        try:
            sock.bind((host, port))
        except OSError:
            return False
        return True


def free_port(host: str) -> int:
    with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
        sock.bind((host, 0))
        return sock.getsockname()[1]


def choose_port(host: str, port: int) -> int | None:
    """None if the app already runs on `port`; else `port`, or a free one if it's taken."""
    if already_running(host, port):
        return None
    return port if port_free(host, port) else free_port(host)


class _Server(uvicorn.Server):
    """Opens the browser once the server is actually listening."""

    def __init__(self, config: uvicorn.Config, url: str) -> None:
        super().__init__(config)
        self.url = url

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        if self.started:
            webbrowser.open(self.url)


def _fail(message: str, wait_text: str | None) -> None:
    """Show a startup error. The packaged app's window would close at once, so wait first."""
    print(message, file=sys.stderr)
    if is_frozen() and wait_text:
        input(wait_text)
    sys.exit(1)


def main() -> None:
    settings = Settings()
    try:
        texts = load_config(settings.config_path).texts
    except ConfigError as e:
        _fail(str(e), "")  # no config, no texts: still wait in the packaged app
        return
    port = choose_port(settings.host, settings.port)
    if port is None:
        webbrowser.open(f"http://{settings.host}:{settings.port}/")
        return
    try:
        app = create_app(settings)
    except ConfigError as e:
        _fail(str(e), texts.console_error_wait)
        return
    url = f"http://{settings.host}:{port}/"
    print(texts.console_running.format(url=url), flush=True)
    log_level = "warning" if is_frozen() else "info"
    config = uvicorn.Config(app, host=settings.host, port=port, log_level=log_level)
    _Server(config, url).run()


if __name__ == "__main__":
    main()
