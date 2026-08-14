import difflib
import errno
import os
import shutil
from pathlib import Path

from jarvis.core.logger import setup_logger

PROGRAMDATA = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
APPDATA = os.environ.get("APPDATA", "")

COMMON_ALIASES = {
    "calculator": "calc",
    "calc": "calc",
    "notepad": "notepad.exe",
    "cmd": "cmd.exe",
    "command prompt": "cmd.exe",
    "powershell": "powershell.exe",
    "terminal": "wt.exe",
    "windows terminal": "wt.exe",
    "settings": "ms-settings:",
    "control panel": "control",
    "task manager": "taskmgr",
    "paint": "mspaint.exe",
    "file explorer": "explorer.exe",
    "explorer": "explorer.exe",
    "this pc": "explorer.exe",
    "wordpad": "write.exe",
    "snipping tool": "snippingtool",
}

START_MENU_FOLDERS = [
    Path(PROGRAMDATA) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
    Path(APPDATA) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
]

_logger = None


def _log():
    global _logger
    if _logger is None:
        _logger = setup_logger()
    return _logger


def _aliases(config) -> dict:
    """Merge user aliases from config over the built-in common aliases.

    Keys are lowercased so matching is case-insensitive throughout.
    """
    raw = config.get("app_aliases") if isinstance(config, dict) else getattr(config, "app_aliases", None)
    if not raw:
        return {}
    merged = dict(COMMON_ALIASES)
    merged.update({str(key).lower(): str(value) for key, value in raw.items()})
    return merged


def _launch(target: str) -> None:
    """Resolve `target` (aliases/PATH/abs path) and launch it via os.startfile."""
    target = os.path.expandvars(target).strip()
    if not os.path.isabs(target) and not os.path.isfile(target):
        resolved = shutil.which(target)
        if resolved:
            target = resolved
    os.startfile(target)


def _find_lnk(name: str) -> Path | None:
    """Return the Start Menu .lnk whose base name best matches `name`.

    Uses fuzzy matching, so "visual studio" finds
    "Visual Studio 2022.lnk". Returns None when nothing matches.
    """
    requested = name.strip().lower()
    candidates = []
    for folder in START_MENU_FOLDERS:
        if not folder.is_dir():
            continue
        candidates.extend((lnk, lnk.stem.lower()) for lnk in folder.rglob("*.lnk"))
    if not candidates:
        return None
    match = difflib.get_close_matches(requested, [stem for _, stem in candidates], n=1, cutoff=0.6)
    if not match:
        return None
    for lnk, stem in candidates:
        if stem == match[0]:
            return lnk
    return None


def is_known_app(name: str, config: dict) -> bool:
    """Return True if `name` looks like an app Jarvis can open directly.

    Checks config aliases (merged with built-in common ones), executables on
    PATH, and Start Menu shortcuts. Used to let the user just say an app name
    without an 'open' prefix.
    """
    requested = name.strip().lower()
    if not requested:
        return False
    requested = requested.rstrip(".exe")
    if not requested:
        return False

    aliases = _aliases(config)
    if requested in aliases:
        return True
    partial = next((key for key in aliases if requested in key or key in requested), None)
    if partial is not None:
        return True
    if difflib.get_close_matches(requested, list(aliases), n=1, cutoff=0.6):
        return True

    if shutil.which(requested):
        return True

    try:
        lnk = _find_lnk(requested)
        if lnk is not None:
            return True
    except Exception:
        pass

    return False


def open_app(name: str, config: dict) -> dict:
    """Open an application by alias, path, PATH entry, or Start Menu shortcut.

    Returns a dict with {"success": bool, "message": str} describing the
    outcome; failures are recoverable and never raise.
    """
    requested = name.strip()
    if not requested:
        return {"success": False, "message": "Couldn't tell what app you want opened."}

    error = ""
    not_found = True
    try:
        aliases = _aliases(config)
        req = requested.lower()
        if req in aliases:
            _launch(aliases[req])
            _log().info("Launched known alias %r -> %r", name, aliases[req])
            return {"success": True, "message": f"Opening {name}."}

        partial = next((key for key in aliases if req in key or key in req), None)
        if partial is None:
            close = difflib.get_close_matches(req, list(aliases), n=1, cutoff=0.6)
            partial = close[0] if close else None
        if partial is not None:
            _launch(aliases[partial])
            _log().info("Launched fuzzy alias %r -> %r", name, aliases[partial])
            return {"success": True, "message": f"Opening {name}."}

        _launch(requested)
        _log().info("Launched %r directly.", requested)
        return {"success": True, "message": f"Opening {name}."}
    except Exception as exc:
        error = str(exc) or type(exc).__name__
        not_found = isinstance(exc, FileNotFoundError) or getattr(exc, "errno", None) == errno.ENOENT

    if not error:
        try:
            lnk = _find_lnk(requested)
            if lnk is not None:
                _launch(str(lnk))
                _log().info("Launched via Start Menu shortcut %r.", lnk)
                return {"success": True, "message": f"Opening {name}."}
        except Exception as exc:
            error = str(exc) or type(exc).__name__
            not_found = False

    _log().warning("Failed to open %r: %s", name, error or "not found")
    if not error or not_found:
        return {"success": False, "message": f"I couldn't find an app called '{name}'."}
    return {"success": False, "message": f"Sorry, I couldn't open '{name}': {error}"}


if __name__ == "__main__":
    from jarvis.core.config_loader import load_config

    result = open_app("notepad", vars(load_config()))
    print(result)
    if not result["success"]:
        raise SystemExit("Notepad failed to launch.")