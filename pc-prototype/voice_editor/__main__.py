"""PC prototype CLI.  python -m voice_editor FILE.csv [--mode text|ptt|wake]"""
import argparse
import json
import os
import sys
from pathlib import Path

from .engine import EditEngine
from .parser import parse

HELP = """Commands: set <item> [<column>] to <value> | increase/decrease <item> by <n>
          add item <item> [with <n>] | delete item <item> (then confirm/cancel) | undo
Typed extras: 'show' prints the file, 'log' prints history, 'quit' exits."""


def load_config() -> dict:
    p = Path(os.environ.get("VOICE_EDITOR_CONFIG", Path.home() / ".voice-editor" / "config.json"))
    cfg = json.loads(p.read_text()) if p.exists() else {}
    if os.environ.get("PICOVOICE_ACCESS_KEY"):
        cfg["picovoice_access_key"] = os.environ["PICOVOICE_ACCESS_KEY"]
    return cfg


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
        cmd = parse(text, engine.doc.header)
        if cmd is None:
            print(f'  ? Not understood: "{text}" (nothing changed)')
        else:
            r = engine.execute(cmd, text)
            print(("  OK  " if r.ok else "  !!  ") + r.message)
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description="Offline voice CSV editor (PC prototype)")
    ap.add_argument("file")
    ap.add_argument("--mode", choices=["text", "ptt", "wake"], default="text")
    a = ap.parse_args(argv)
    engine = EditEngine(a.file)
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

    cfg = load_config()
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
