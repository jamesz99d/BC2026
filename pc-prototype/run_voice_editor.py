"""Entry point for the Windows .exe (PyInstaller): opens the desktop UI."""
import sys

from voice_editor.gui import main

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
