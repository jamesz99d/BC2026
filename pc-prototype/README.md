# Voice CSV editor: PC prototype (Python)

Desktop test bed for the same design as the Android app in `../voice-editor/`. Everything runs offline.

- **Wake word:** Porcupine (Picovoice). **Fallback:** push-to-talk (press Enter).
- **Speech-to-text:** Vosk small English model, offline.
- **Commands (fixed grammar, never guesses):**
  - `set <item> [<column>] to <value>`, e.g. "set olive oil unit to bottle"
  - `increase|decrease <item> by <n>`, e.g. "decrease tomatoes by three"
  - `add item <item> [with <n>]`
  - `delete item <item>`, then "confirm" or "cancel"
  - `undo`
- **Safety:** snapshot before every edit, atomic save (temp file + rename), history log.
  History and log live in `~/.voice-editor/history/<file-id>/`.

## Setup (Windows and macOS)

1. Install Python 3.10 or newer (python.org). On macOS you can also use `brew install python`.
2. In this folder:
   ```
   python -m venv .venv
   # Windows:  .venv\Scripts\activate
   # macOS:    source .venv/bin/activate
   pip install -r requirements.txt pytest
   ```
   macOS may also need `brew install portaudio` if `sounddevice` cannot find audio.
3. Download `vosk-model-small-en-us-0.15.zip` from https://alphacephei.com/vosk/models and unzip into `models/` (git-ignored).
4. Create your config at `~/.voice-editor/config.json` (Windows: `C:\Users\<you>\.voice-editor\config.json`)
   by copying `config.example.json`. Put your Picovoice key there, **or** set the env var `PICOVOICE_ACCESS_KEY`.
   Never commit the key. Use an absolute path for `vosk_model_path` if you run from another folder.
5. Allow microphone access for your terminal (macOS: System Settings > Privacy & Security > Microphone).

## Run

```
python -m voice_editor sample-inventory.csv              # typed commands (no mic needed)
python -m voice_editor sample-inventory.csv --mode ptt   # press Enter, then speak
python -m voice_editor sample-inventory.csv --mode wake  # say "porcupine", then speak
```
Built-in keyword is "porcupine". For a custom wake phrase, train a `.ppn` in the Picovoice Console for your OS
and set `wake_keyword_path`. Typed extras: `show`, `log`, `quit`.

## Tests

`python -m pytest tests` covers number words, parsing, edits, delete confirmation, undo, history log and atomic save.

## Not yet tested

Microphone capture, Vosk recognition accuracy and Porcupine detection have not been run: the build machine has no
microphone. Please report what you hear back in `heard: "..."` lines.

## Natural phrasing (Gemini, optional)
Set your key in your shell (never commit it): `export GEMINI_API_KEY=...` (Windows: `set GEMINI_API_KEY=...`),
or put `gemini_api_key` in `~/.voice-editor/config.json`. Then phrases like "I took 3 books", "3 books out" or
"we got 10 more tomatoes" work in every mode, including typed text mode. Exact commands still run offline first.
**What is sent:** the sentence, column names and item names. Never audio or other cell values.
The model's answer is checked against the real file; unclear requests change nothing.

## Desktop UI
`python -m voice_editor.gui [file.csv]` (or double-click `VoiceEditor.exe`) opens a simple window:
Open CSV / Undo / History / Keys buttons, the table, the last result in large text, and a command box
with **Send** and **🎤 Speak** (Speak needs `vosk_model_path` in config). The text-only CLI still works
with `python -m voice_editor`.

