"""Start the local server and open the interface in the browser."""

from __future__ import annotations

import socket
import threading
import time
import webbrowser
from pathlib import Path
from urllib.parse import quote

DEFAULT_PORT = 8760
HOST = "127.0.0.1"


def _port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex((HOST, port)) != 0


def serve(video: Path | None = None, port: int = DEFAULT_PORT, open_browser: bool = True) -> int:
    import uvicorn

    from localsubs.server.app import app, open_video

    while not _port_free(port):
        port += 1

    url = f"http://{HOST}:{port}/"
    if video is not None:
        project = open_video(video)
        url += f"?proyecto={quote(project.id)}"

    print("LocalSubs está abierto en tu navegador.")
    print(f"  Dirección: {url}")
    print("  Para cerrarlo, vuelve aquí y presiona Control + C.")

    if open_browser:
        threading.Thread(target=lambda: (time.sleep(1.2), webbrowser.open(url)), daemon=True).start()

    # The live event stream (SSE) stays open while the page is open; without a
    # timeout, Control + C would wait forever for the browser to let go.
    uvicorn.run(app, host=HOST, port=port, log_level="warning", timeout_graceful_shutdown=1)
    return 0
