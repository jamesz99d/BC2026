"""PC prototype CLI.  python -m voice_editor FILE.csv [--mode text|ptt|wake]"""
import argparse
import json
import os
import sys
from pathlib import Path

from .engine import EditEngine
from .llm import GeminiParser
from .parser import parse

LLM = None  # set in main() when a Gemini key is configured

HELP = """Commands: set <item> [<column>] to <value> | increase/decrease <item> by <n>
          add item <item> [with <n>] | delete item <item> (then confirm/cancel) | undo
Typed extras: 'show' prints the file, 'log' prints history, 'quit' exits."""


def load_config() -> dict:
    p = Path(os.environ.get("VOICE_EDITOR_CONFIG", Path.home() / ".voice-editor" / "config.json"))
    cfg = json.loads(p.read_text()) if p.exists() else {}
    if os.environ.get("GEMINI_API_KEY"):
        cfg["gemini_api_key"] = os.environ["GEMINI_API_KEY"]
    if os.environ.get("PICOVOICE_ACCESS_KEY"):
        cfg["picovoice_access_key"] = os.environ["PICOVOICE_ACCESS_KEY"]
    return cfg


def save_config(cfg: dict) -> None:
    """Stored only on this PC, in the user's home folder (never in the repo or the .exe)."""
    p = Path(os.environ.get("VOICE_EDITOR_CONFIG", Path.home() / ".voice-editor" / "config.json"))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cfg, indent=2))


def show(engine):
    for r in engine.doc.rows:
        print("  " + " | ".join(r))


def handle(engine, text) -> bool:
    t = text.strip().lower()
    if t in ("quit", "exit"):
        return False
    if t == "show":
        show(engine)
    elif t == "log":
        print("\n".join(engine.log) or "(empty)")
    elif t == "help":
        print(HELP)
    else:
        cmd = parse(text, engine.doc.header)          # exact commands: offline
        if cmd is None and LLM is not None:              # anything else: Gemini (text only)
            try:
                cmd = LLM.parse(text, engine.doc)
            except Exception as e:  # network down, bad key, quota...
                print(f"  !! Online parser unavailable: {e}\n     Nothing changed. Exact commands still work offline.")
                return True
        if cmd is None:
            print(f'  ? Not understood: "{text}" (nothing changed)')
        else:
            r = engine.execute(cmd, text)
            print(("  OK  " if r.ok else "  !!  ") + r.message)
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description="Offline voice CSV editor (PC prototype)")
    ap.add_argument("file", nargs="?", help="CSV file (asked for if omitted, e.g. when double-clicking the .exe)")
    ap.add_argument("--mode", choices=["text", "ptt", "wake"], default="text")
    a = ap.parse_args(argv)
    if not a.file:
        a.file = input("CSV file to edit (path, or drag the file here): ").strip().strip('"') or "sample-inventory.csv"
    engine = EditEngine(a.file)
    cfg = load_config()
    if not cfg.get("gemini_api_key") and sys.stdin.isatty():
        key = input("Gemini API key for natural phrasing (Enter to skip): ").strip()
        if key:
            cfg["gemini_api_key"] = key
            if input("Save it in ~/.voice-editor/config.json for next time? [y/N] ").strip().lower() == "y":
                save_config(cfg)
    global LLM
    if cfg.get("gemini_api_key"):
        LLM = GeminiParser(cfg["gemini_api_key"], cfg.get("gemini_model", "gemini-3.5-flash-lite"))
        print(f"Natural phrasing ON (Gemini {LLM.model}). Sends sentence + column/item names, never audio.")
    else:
        print("Natural phrasing OFF (set GEMINI_API_KEY to enable). Exact commands only.")
    print(HELP)
    show(engine)
    if a.mode == "text":
        while True:
            try:
                line = input("> ")
            except EOFError:
                break
            if not handle(engine, line):
                break
        return

    from .voice import Listener, WakeWord
    model = cfg.get("vosk_model_path")
    if not model or not Path(model).exists():
        sys.exit("Set vosk_model_path in config.json (see README).")
    listener = Listener(model)
    wake = None
    if a.mode == "wake":
        key = cfg.get("picovoice_access_key")
        if not key:
            sys.exit("No Picovoice key. Set PICOVOICE_ACCESS_KEY or config.json (see README), or use --mode ptt.")
        wake = WakeWord(key, cfg.get("wake_keyword", "porcupine"), cfg.get("wake_keyword_path"))
    try:
        while True:
            if wake:
                print("Waiting for wake word... (Ctrl+C to quit)")
                wake.wait()
            else:
                line = input("Press Enter and speak (or type a command / 'quit'): ")
                if line.strip():
                    if not handle(engine, line):
                        break
                    continue
            print("Listening...")
            text = listener.transcribe()
            print(f'  heard: "{text}"')
            if text and not handle(engine, text):
                break
    except KeyboardInterrupt:
        pass
    finally:
        if wake:
            wake.close()


if __name__ == "__main__":
    main()
