import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ICON = ROOT / "assets" / "icon.ico"
ENTRY = ROOT / "jarvis_launcher.py"
CONFIG = ROOT / "config.yaml"
UI_ASSETS = ROOT / "jarvis" / "ui" / "assets"
DIST_EXE = ROOT / "dist" / "Jarvis.exe"


def main() -> None:
    """Build dist/Jarvis.exe via PyInstaller (one-file, windowed).

    Exits non-zero with a clear message if a required input is missing or
    the build itself fails.
    """
    if not ICON.exists():
        sys.exit(f"Missing {ICON} - run: python jarvis/assets/make_icon.py")
    if not ENTRY.exists():
        sys.exit(f"Missing {ENTRY} - run this from the jarvis project root")
    if not CONFIG.exists():
        sys.exit(f"Missing {CONFIG}")
    if not UI_ASSETS.exists():
        sys.exit(f"Missing {UI_ASSETS}")

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--windowed",
        f"--icon={ICON}",
        "--name",
        "Jarvis",
        f"--add-data={CONFIG}{';'}{'.'}",
        f"--add-data={UI_ASSETS}{';'}{UI_ASSETS.relative_to(ROOT)}",
        str(ENTRY),
    ]
    print("Running:", " ".join(cmd))
    subprocess.check_call(cmd, cwd=ROOT)

    if not DIST_EXE.exists():
        sys.exit(f"Build finished but {DIST_EXE} was not produced.")
    print(f"SUCCESS: {DIST_EXE}")


if __name__ == "__main__":
    main()