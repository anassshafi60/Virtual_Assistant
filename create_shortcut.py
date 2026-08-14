import os
import sys
from pathlib import Path

import win32com.client

ROOT = Path(__file__).resolve().parent
EXE = ROOT / "dist" / "Jarvis.exe"
ICON = ROOT / "assets" / "icon.ico"


def _desktop_dir() -> Path:
    """Return the desktop folder, handling OneDrive-redirected desktops."""
    desktop = Path(os.environ.get("USERPROFILE", "")) / "Desktop"
    if desktop.exists():
        return desktop
    onedrive = Path(os.environ.get("OneDrive", ""))
    if (onedrive / "Desktop").exists():
        return onedrive / "Desktop"
    return desktop


def main() -> None:
    """Create a Jarvis.lnk desktop shortcut pointing at dist/Jarvis.exe.

    Exits non-zero with a clear message when the exe or icon hasn't been
    built yet.
    """
    if not EXE.exists():
        sys.exit(f"Missing {EXE} - run build_exe.py first.")
    if not ICON.exists():
        sys.exit(f"Missing {ICON} - run python jarvis/assets/make_icon.py first.")

    lnk = _desktop_dir() / "Jarvis.lnk"
    shell = win32com.client.Dispatch("WScript.Shell")
    shortcut = shell.CreateShortcut(str(lnk))
    shortcut.TargetPath = str(EXE)
    shortcut.WorkingDirectory = str(ROOT)
    shortcut.IconLocation = str(ICON)
    shortcut.Description = "Jarvis Assistant"
    shortcut.Save()
    print(f"Created shortcut: {lnk}")


if __name__ == "__main__":
    main()