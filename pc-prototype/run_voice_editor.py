"""Entry point for the Windows .exe (PyInstaller)."""
from voice_editor.__main__ import main

if __name__ == "__main__":
    try:
        main()
    finally:
        input("\nPress Enter to close...")
