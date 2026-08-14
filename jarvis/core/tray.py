import threading
from typing import Callable

import pystray
from PIL import Image, ImageDraw

ICON_SIZE = 64
COLOR_BG = "#0d1117"
COLOR_CIRCLE = "#1f6feb"
COLOR_TEXT = "white"

TrayCallback = Callable[[], None]


def _create_image() -> Image.Image:
    """Render the tray icon: a blue orb with a white 'J' on a dark disc."""
    image = Image.new("RGB", (ICON_SIZE, ICON_SIZE), COLOR_BG)
    draw = ImageDraw.Draw(image)
    draw.ellipse((4, 4, ICON_SIZE - 4, ICON_SIZE - 4), fill=COLOR_CIRCLE)
    draw.text((ICON_SIZE // 2 - 9, ICON_SIZE // 2 - 17), "J", fill=COLOR_TEXT)
    return image


class JarvisTray:
    """System tray icon with Show / Reindex / Exit menu items.

    The icon runs on a background thread so it does not block the main
    event loop; callbacks are fired on that thread and should only do
    thread-safe work (e.g. push onto a queue).
    """

    def __init__(
        self,
        on_show: TrayCallback,
        on_reindex: TrayCallback,
        on_exit: TrayCallback,
    ) -> None:
        menu = pystray.Menu(
            pystray.MenuItem("Show Jarvis", lambda icon, item: on_show()),
            pystray.MenuItem("Reindex Documents", lambda icon, item: on_reindex()),
            pystray.MenuItem("Exit", lambda icon, item: on_exit()),
        )
        self.icon = pystray.Icon(
            "jarvis", _create_image(), "Jarvis Assistant", menu
        )

    def run_detached(self) -> None:
        """Start the tray icon on its own daemon thread (non-blocking)."""
        threading.Thread(target=self.icon.run, daemon=True).start()

    def stop(self) -> None:
        """Remove the tray icon and stop its run loop."""
        self.icon.stop()