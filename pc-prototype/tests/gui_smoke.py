"""CI smoke test for the desktop UI (needs a display; run on the Windows runner). Saves a screenshot."""
import shutil
import sys
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # run as a script from tests/

from voice_editor.gui import App

shutil.copy("sample-inventory.csv", "smoke.csv")
root = tk.Tk()
app = App(root)
app.open_file("smoke.csv")
app.handle("set tomatoes to 5")
root.update()
assert "→ 5" in app.result["text"] or "-> 5" in app.result["text"], app.result["text"]
assert str(app.table.item(app.table.get_children()[0])["values"][1]) == "5"
app.handle("I took 3 chicken")  # no key in CI: must refuse politely, not crash
root.update()
print("result:", ascii(app.result["text"]))
if len(sys.argv) > 1:
    from PIL import ImageGrab
    root.lift(); root.attributes("-topmost", True); root.update(); root.after(500); root.update()
    x, y = root.winfo_rootx(), root.winfo_rooty()
    ImageGrab.grab((x, y, x + root.winfo_width(), y + root.winfo_height())).save(sys.argv[1])
root.destroy()
print("GUI smoke test passed")
