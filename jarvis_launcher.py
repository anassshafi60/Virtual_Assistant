import sys

import main

if __name__ == "__main__":
    # Force background mode: this entry point is used by the PyInstaller
    # build to produce the windowed (no-console) Jarvis.exe launcher.
    sys.argv = [sys.argv[0], "--background"]
    main.main()