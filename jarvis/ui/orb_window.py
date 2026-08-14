import ctypes
import json
import threading
from pathlib import Path

from jarvis.core.logger import setup_logger

UI_DIR = Path(__file__).resolve().parent
ORB_HTML = (UI_DIR / "assets" / "orb.html").resolve()

_logger = None


def _log():
    global _logger
    if _logger is None:
        _logger = setup_logger()
    return _logger


class OrbAPI:
    """JS-accessible bridge exposing `submit_command` and `close` to the orb.

    The pywebview page calls these synchronously from JS; they route the
    typed command and push state/response updates back via evaluate_js.
    """

    def __init__(self, router, on_close_request=None) -> None:
        self.router = router
        self.on_close_request = on_close_request
        self.window = None

    def _evaluate(self, js: str) -> None:
        if self.window is None:
            return
        try:
            self.window.evaluate_js(js)
        except Exception as exc:
            _log().warning("evaluate_js(%r) failed: %r", js, exc)

    def submit_command(self, text: str):
        """Route one typed command and reflect the result in the orb UI."""
        _log().info("Orb command: %r", text)
        self._evaluate("window.setOrbState('thinking'); window.setOrbResponse('');")
        try:
            result = self.router.route(text)
            response = result.get("response", "")
            action = result.get("action", "unknown")
        except Exception as exc:
            response = f"Something went wrong: {exc}"
            action = "error"
        _log().info("Orb result action=%r response=%r", action, response)
        self._evaluate(
            "window.setOrbState('speaking'); window.setOrbResponse(%s);"
            % json.dumps(response)
        )
        if action == "sleep":
            if self.on_close_request is not None:
                try:
                    self.on_close_request()
                except Exception:
                    pass
            threading.Timer(1.0, self.close).start()
        return "ok"

    def close(self):
        """Close the orb window (called from JS on Escape)."""
        try:
            if self.window is not None:
                self.window.destroy()
        except Exception:
            pass


def _screen_size() -> tuple[int, int]:
    """Return the primary working-area size as (width, height) pixels."""
    try:
        user32 = ctypes.windll.user32
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    except Exception:
        return 1920, 1080


def _start_webview(api, prefer_gui) -> bool:
    """Run the pywebview event loop, trying candidate backends in order."""
    import time

    import webview

    if api.window is None:
        window = webview.windows[0] if webview.windows else None
        if window is not None:
            api.window = window

    candidates = [prefer_gui] if prefer_gui else ["edgechromium", "mshtml"]
    for gui in candidates:
        t0 = time.monotonic()
        try:
            webview.start(gui=gui)
        except Exception as exc:
            _log().warning("pywebview gui=%r failed to start: %r", gui, exc)
            continue
        if time.monotonic() - t0 >= 1.5:
            return True
        _log().warning(
            "pywebview gui=%r ended without a visible window; trying next backend.",
            gui,
        )
    return False


def show_orb_window(router, gui: str | None = None, on_close_request=None) -> bool:
    """Open the frameless, always-on-top orb popup and run its event loop.

    Blocks until the window is closed. Returns True when the window ran
    to completion, False if pywebview is unavailable or creation fails.
    """
    try:
        import webview
    except Exception as exc:
        _log().warning("pywebview is not available: %r", exc)
        return False

    api = OrbAPI(router, on_close_request=on_close_request)

    width, height = 310, 320
    frame_off_w, frame_off_h = 14, 38
    sw, sh = _screen_size()
    x, y = max(0, sw - width - 24), max(0, sh - height - 72)

    def _create_window():
        return webview.create_window(
            "Jarvis",
            str(ORB_HTML),
            js_api=api,
            width=width + frame_off_w,
            height=height + frame_off_h,
            x=x,
            y=y,
            frameless=True,
            on_top=True,
        )

    window = None
    try:
        window = _create_window()
    except Exception as exc:
        _log().warning("Orb window creation failed: %r", exc)
        return False
    api.window = window

    try:
        import pythoncom
    except Exception:
        pythoncom = None
    if pythoncom is not None:
        try:
            pythoncom.CoInitialize()
        except Exception:
            pass

    ok = _start_webview(api, gui)

    try:
        webview.windows.clear()
    except Exception:
        pass

    if pythoncom is not None:
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass

    _log().info("Orb window closed (ok=%s).", ok)
    return ok