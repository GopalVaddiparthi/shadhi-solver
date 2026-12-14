import ctypes
import inspect
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import webview

if __package__:
    from .local_server import LocalLambdaHandler, REPO_ROOT
else:
    src_dir = str(Path(__file__).resolve().parents[1])
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)
    from shadhi_solver.local_server import LocalLambdaHandler, REPO_ROOT

ICON_PATH = REPO_ROOT / "assets" / "shaadi_solver.ico"


def _set_windows_app_id() -> None:
    """Assign an explicit AppUserModelID so Windows groups the taskbar icon cleanly."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "ShaadiSeatingSolver.DesktopApp.1"
        )
    except Exception:
        pass


def _start_loopback_server() -> tuple[ThreadingHTTPServer, int]:
    """Start the internal loopback HTTP server for SPA assets and /health + /solve."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), LocalLambdaHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


def main() -> None:
    _set_windows_app_id()
    server, port = _start_loopback_server()
    url = f"http://127.0.0.1:{port}/"

    webview.create_window(
        title="Shaadi Seating Solver",
        url=url,
        width=1400,
        height=900,
        min_size=(1100, 720),
        resizable=True,
    )

    start_kwargs: dict[str, object] = {}
    if ICON_PATH.exists():
        sig = inspect.signature(webview.start)
        if "icon" in sig.parameters:
            start_kwargs["icon"] = str(ICON_PATH)

    try:
        webview.start(**start_kwargs)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
