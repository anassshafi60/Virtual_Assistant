import sys
from pathlib import Path


def app_base_dir() -> Path:
    """Return a stable folder for app data and logs.

    When frozen (PyInstaller onefile), __file__ points into the ephemeral
    _MEIPASS extraction dir, so we anchor to the directory containing the
    exe instead. From source, __file__ already points into the repo.

    Returns:
        An absolute Path to the directory Jarvis should treat as its root
        for persistent data (logs, index).
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]