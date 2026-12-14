"""Simple desktop UI for the voice CSV editor (Tkinter, part of Python, no extra install).

Plain black-on-white layout so it carries over to the e-ink Android app later.
"""
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from .__main__ import load_config, save_config
from .engine import EditEngine
from .llm import make_parser
from .parser import Undo, parse

FONT = ("Segoe UI", 12)
BIG = ("Segoe UI", 14, "bold")


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg = load_config()
        self.engine: EditEngine | None = None
        self.llm = None
        self.listener = None
        self._make_llm()

        root.title("Voice Editor")
        root.geometry("820x600")
        root.configure(bg="white")
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", background="white", foreground="black", font=FONT)
        style.configure("TButton", padding=6, relief="solid", borderwidth=1)
        style.configure("Treeview", rowheight=28, font=FONT)
        style.configure("Treeview.Heading", font=("Segoe UI", 12, "bold"))

        bar = ttk.Frame(root, padding=8)
        bar.pack(fill="x")
        for text, cmd in [("Open CSV", self.open_file), ("Undo", self.undo),
                          ("History", self.show_history), ("Keys", self.ask_keys), ("Model", self.ask_model)]:
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=4)
        self.file_label = ttk.Label(bar, text="No file open")
        self.file_label.pack(side="right")

        self.table = ttk.Treeview(root, show="headings")
        self.table.pack(fill="both", expand=True, padx=8)

        self.result = tk.Label(root, text="", font=BIG, bg="white", fg="black", anchor="w", justify="left", wraplength=780)
        self.result.pack(fill="x", padx=8, pady=(8, 0))

        cmdbar = ttk.Frame(root, padding=8)
        cmdbar.pack(fill="x")
        self.entry = ttk.Entry(cmdbar, font=FONT)
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.entry.bind("<Return>", lambda _e: self.submit())
        ttk.Button(cmdbar, text="Send", command=self.submit).pack(side="left", padx=2)
        self.speak_btn = ttk.Button(cmdbar, text="🎤 Speak", command=self.speak)
        self.speak_btn.pack(side="left", padx=2)

        self.status = ttk.Label(root, text="", padding=(8, 0, 8, 8))
        self.status.pack(fill="x")
        self._update_status()
        self.say("Open a CSV file, then type or speak a command, e.g. \"I took 3 tomatoes\".")

    # ---------- helpers ----------
    def _make_llm(self):
        key = self.cfg.get("gemini_api_key")
        self.llm = make_parser(key, self.cfg.get("gemini_model", "gemini-3.5-flash-lite")) if key else None

    def _update_status(self):
        phr = f"Natural phrasing: ON ({self.llm.model})" if self.llm else "Natural phrasing: OFF (add a Gemini key)"
        self.status.config(text=phr + "  ·  Sent online: sentence + column/item names only, never audio")

    def say(self, text: str, ok: bool = True):
        self.result.config(text=("" if ok else "✗ ") + text)

    def render(self):
        rows = self.engine.doc.rows if self.engine else []
        self.table.delete(*self.table.get_children())
        if not rows:
            return
        cols = [f"c{i}" for i in range(max(len(r) for r in rows))]
        self.table["columns"] = cols
        for i, c in enumerate(cols):
            self.table.heading(c, text=rows[0][i] if i < len(rows[0]) else "")
            self.table.column(c, width=150, anchor="w")
        for r in rows[1:]:
            self.table.insert("", "end", values=r)

    # ---------- actions ----------
    def open_file(self, path: str | None = None):
        path = path or filedialog.askopenfilename(filetypes=[("CSV files", "*.csv"), ("All files", "*.*")])
        if not path:
            return
        try:
            self.engine = EditEngine(path)
        except Exception as e:
            return self.say(f"Can't open file: {e}", ok=False)
        self.file_label.config(text=Path(path).name)
        self.render()
        self.say("Opened. Columns: " + ", ".join(self.engine.doc.header))

    def submit(self):
        text = self.entry.get().strip()
        if text:
            self.entry.delete(0, "end")
            self.handle(text)

    def handle(self, text: str):
        if not self.engine:
            return self.say("Open a CSV file first.", ok=False)
        cmd = parse(text, self.engine.doc.header)              # exact commands: offline
        if cmd is not None:
            return self._apply(cmd, text)
        if not self.llm:
            return self.say(f'Didn\'t understand "{text}". Nothing changed. (Add a Gemini key for natural phrasing.)', ok=False)
        self.say(f'Thinking about "{text}"…')
        doc = self.engine.doc

        def work():
            try:
                c, err = self.llm.parse(text, doc), None
            except Exception as e:
                c, err = None, e
            self.root.after(0, lambda: self._after_llm(text, c, err))
        threading.Thread(target=work, daemon=True).start()

    def _after_llm(self, text, cmd, err):
        if err:
            return self.say(f"Online parser unavailable: {err}\nNothing changed. Exact commands still work.", ok=False)
        if cmd is None:
            return self.say(f'Didn\'t understand "{text}". Nothing changed.', ok=False)
        self._apply(cmd, text)

    def _apply(self, cmd, text):
        r = self.engine.execute(cmd, text)
        self.render()
        self.say(r.message, ok=r.ok)

    def undo(self):
        if self.engine:
            self._apply(Undo(), "[button] undo")

    def show_history(self):
        if not self.engine:
            return
        win = tk.Toplevel(self.root, bg="white")
        win.title("History")
        ttk.Label(win, text="Saved versions (newest first). Select one and press Restore.", padding=8).pack(anchor="w")
        versions = list(reversed(self.engine.versions()))
        lb = tk.Listbox(win, font=FONT, height=10, width=60)
        for v in versions:
            lb.insert("end", v.name)
        lb.pack(fill="both", expand=True, padx=8)

        def restore():
            if lb.curselection():
                r = self.engine.restore(versions[lb.curselection()[0]])
                self.render(); self.say(r.message); win.destroy()
        ttk.Button(win, text="Restore", command=restore).pack(pady=6)
        ttk.Label(win, text="Edit log (this session):", padding=8).pack(anchor="w")
        log = tk.Text(win, font=FONT, height=8, width=60)
        log.insert("end", "\n".join(reversed(self.engine.log)) or "(empty)")
        log.config(state="disabled")
        log.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def ask_keys(self):
        key = simpledialog.askstring("Gemini API key", "Paste your Gemini API key (leave empty to remove it).\n"
                                     "It is stored only on this PC in ~/.voice-editor/config.json.", show="•", parent=self.root)
        if key is None:
            return
        if key.strip():
            self.cfg["gemini_api_key"] = key.strip()
        else:
            self.cfg.pop("gemini_api_key", None)
        save_config(self.cfg)
        self._make_llm()
        self._update_status()
        self.say("Key saved." if key.strip() else "Key removed. Exact commands only.")

    def ask_model(self):
        cur = self.cfg.get("gemini_model", "gemini-3.5-flash-lite")
        m = simpledialog.askstring("Gemini model", "Model name exactly as in AI Studio, e.g.\n"
                                   "gemini-3.5-flash-lite  or  gemini-3.1-flash-live-preview (Live models are supported)",
                                   initialvalue=cur, parent=self.root)
        if not m or not m.strip():
            return
        self.cfg["gemini_model"] = m.strip()
        save_config(self.cfg)
        self._make_llm()
        self._update_status()
        self.say(f"Model set to {m.strip()}.")

    def speak(self):
        model = self.cfg.get("vosk_model_path")
        if not model or not Path(model).exists():
            return messagebox.showinfo("Speech model needed",
                "Voice needs the offline Vosk model. Download vosk-model-small-en-us-0.15, unzip it, and set\n"
                "\"vosk_model_path\" in ~/.voice-editor/config.json (see README). Typing works without it.")
        self.speak_btn.state(["disabled"])
        self.say("Listening… speak now")

        def work():
            try:
                if self.listener is None:
                    from .voice import Listener
                    self.listener = Listener(model)
                text, err = self.listener.transcribe(), None
            except Exception as e:
                text, err = "", e
            self.root.after(0, lambda: self._after_speak(text, err))
        threading.Thread(target=work, daemon=True).start()

    def _after_speak(self, text, err):
        self.speak_btn.state(["!disabled"])
        if err:
            return self.say(f"Microphone/speech error: {err}", ok=False)
        if not text:
            return self.say("Didn't hear anything.", ok=False)
        self.entry.delete(0, "end"); self.entry.insert(0, text)
        self.handle(text)


def main(path: str | None = None):
    root = tk.Tk()
    app = App(root)
    if path:
        app.open_file(path)
    root.mainloop()


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else None)
