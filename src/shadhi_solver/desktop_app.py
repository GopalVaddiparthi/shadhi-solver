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


class DesktopApi:
    """JS-to-Python bridge exposed to the pywebview frontend."""

    def __init__(self) -> None:
        self._window: webview.Window | None = None

    def save_file(self, filename: str, content: str) -> dict[str, object]:
        try:
            target_window = self._window or webview.active_window()
            if target_window is None:
                return {"saved": False, "error": "Desktop window is not ready"}

            dialog_type = (
                webview.FileDialog.SAVE
                if hasattr(webview, "FileDialog") and hasattr(webview.FileDialog, "SAVE")
                else getattr(webview, "SAVE_DIALOG", 1)
            )
            ext = Path(filename).suffix.lower()
            if ext == ".json":
                file_types = ("JSON Files (*.json)", "All files (*.*)")
            elif ext == ".csv":
                file_types = ("CSV Files (*.csv)", "All files (*.*)")
            else:
                file_types = ("All files (*.*)",)

            downloads_dir = str(Path.home() / "Downloads")
            result = target_window.create_file_dialog(
                dialog_type,
                directory=downloads_dir,
                save_filename=filename,
                file_types=file_types,
            )
            if not result:
                return {"saved": False, "cancelled": True}

            chosen = result[0] if isinstance(result, (list, tuple)) else str(result)
            if not chosen or not str(chosen).strip():
                return {"saved": False, "cancelled": True}

            target_path = Path(str(chosen))
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(content, encoding="utf-8")
            if not target_path.is_file():
                return {"saved": False, "error": f"Failed to verify saved file at {target_path}"}

            return {"saved": True, "path": str(target_path)}
        except Exception as exc:
            return {"saved": False, "error": str(exc)}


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

    api = DesktopApi()
    window = webview.create_window(
        title="Shaadi Seating Solver",
        url=url,
        width=1400,
        height=900,
        min_size=(1100, 720),
        resizable=True,
        js_api=api,
    )
    api._window = window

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
