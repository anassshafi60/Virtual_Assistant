import tkinter as tk
from tkinter import messagebox
from typing import Any, Callable

try:
    import keyboard

    _keyboard_available = True
except Exception:
    _keyboard_available = False

HotkeyCallback = Callable[[], None]


def register_global_hotkey(hotkey_str: str, callback: HotkeyCallback) -> bool:
    """Register a system-wide hotkey that triggers `callback`.

    Returns False (without raising) when the keyboard library is missing
    or the hotkey string is invalid, so callers can fall back gracefully.
    """
    if not _keyboard_available:
        return False
    try:
        keyboard.add_hotkey(hotkey_str, callback)
    except Exception:
        return False
    return True


def unregister_global_hotkey(hotkey_str: str) -> None:
    """Remove a previously registered global hotkey (no-op if unavailable)."""
    if not _keyboard_available:
        return
    try:
        keyboard.remove_hotkey(hotkey_str)
    except Exception:
        pass


def orb_available() -> bool:
    """Return True if the pywebview orb popup backend can be used."""
    import importlib.util

    return importlib.util.find_spec("webview") is not None


def show_orb_popup(router: Any, on_close_request: HotkeyCallback | None = None) -> bool:
    """Open the pywebview orb window. Must be called on the main thread.

    Returns True if the orb window ran to completion, False if pywebview
    or the orb module could not be loaded.
    """
    try:
        from jarvis.ui.orb_window import show_orb_window
    except Exception:
        return False
    try:
        return show_orb_window(router, on_close_request=on_close_request)
    except Exception:
        return False


def open_input_box(root: tk.Tk, router: Any) -> None:
    """Phase 5 tkinter fallback input box.

    KEPT (do not remove): this is the intentional fallback for machines
    without pywebview/WebView2. The hotkey normally opens the pywebview
    orb window instead; this box is only shown when orb_available() is
    False. It is deliberately simple and dependency-free.
    """
    def submit(event=None):
        text = entry.get().strip()
        if not text:
            return
        box.withdraw()
        response = "Something went wrong."
        try:
            result = router.route(text)
            response = result.get("response", response)
        except Exception:
            pass
        messagebox.showinfo("Jarvis", response, parent=root)

    box = tk.Toplevel(root)
    box.title("Jarvis")
    box.attributes("-topmost", True)
    box.resizable(False, False)
    frame = tk.Frame(box, padx=12, pady=12)
    frame.pack(fill="both", expand=True)
    entry = tk.Entry(frame, width=60)
    entry.pack()
    entry.bind("<Return>", submit)
    entry.focus_force()