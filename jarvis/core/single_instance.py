import socket
import threading
from typing import Callable

try:
    import win32api
    import win32event
    import pywintypes
except Exception:
    win32event = None
    win32api = None
    pywintypes = None

MUTEX_NAME = "JarvisAssistantSingleInstanceMutex"
SHOW_PORT = 47123
SHOW_TOKEN = b"SHOW"
ERROR_ALREADY_EXISTS = 183

_handle = None

ShowCallback = Callable[[], None]


def acquire_mutex() -> bool:
    """Return True if this process is the first (only) Jarvis instance.

    The returned mutex handle is held open for the rest of the process
    lifetime so the OS keeps the mutex alive until we exit. When the
    win32 bindings are unavailable (non-Windows), every process is
    considered the first instance.
    """
    global _handle
    if win32event is None:
        return True
    try:
        _handle = win32event.CreateMutex(None, False, MUTEX_NAME)
    except pywintypes.error:
        return True
    if win32api.GetLastError() == ERROR_ALREADY_EXISTS:
        try:
            _handle.Close()
        except Exception:
            pass
        _handle = None
        return False
    return True


def notify_running_instance() -> str:
    """Ask the already-running instance to show the orb.

    Sends the fixed SHOW token over the loopback show-listener port and
    returns a human-readable status string describing what happened.
    """
    try:
        with socket.create_connection(("127.0.0.1", SHOW_PORT), timeout=2.0) as conn:
            conn.sendall(SHOW_TOKEN)
            return "Jarvis is already running; brought the orb to the front."
    except OSError:
        return "Jarvis is already running, but the orb could not be reached."


def start_show_listener(on_show: ShowCallback) -> bool:
    """Start a lightweight listener thread for the fixed SHOW port.

    `on_show` runs on the listener thread, so it must only do thread-safe
    work (e.g. push to a queue handled by the main/GUI thread).

    Args:
        on_show: Callable invoked whenever a show request is received.
    Returns:
        True if the listener bound successfully, False if the port is
        already taken (i.e. another instance owns it).
    """
    try:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", SHOW_PORT))
        server.listen(1)
    except OSError:
        return False
    server.settimeout(0.5)
    threading.Thread(
        target=_accept_loop, args=(server, on_show), daemon=True
    ).start()
    return True


def _accept_loop(server: socket.socket, on_show: ShowCallback) -> None:
    """Accept and dispatch SHOW requests until the listener socket fails."""
    while True:
        try:
            conn, _addr = server.accept()
        except OSError:
            continue
        with conn:
            try:
                data = conn.recv(64)
            except OSError:
                data = b""
        if SHOW_TOKEN in data:
            try:
                on_show()
            except Exception:
                pass