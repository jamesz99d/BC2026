"""Natural-phrasing parser using the Gemini API (mirrors Android LlmParser.kt).

What leaves the machine: the transcribed sentence, column names and item names. Never audio, never other cells.
"""
import json
import urllib.error
import urllib.request
from typing import Callable, Optional

from .csvdoc import CsvDocument
from .parser import AddRow, Adjust, Cancel, Command, Confirm, DeleteRow, SetValue, Undo, normalize

DEFAULT_MODEL = "gemini-3.5-flash-lite"
ACTIONS = ["set", "adjust", "add_row", "delete_row", "undo", "confirm", "cancel", "unknown"]

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "action": {"type": "STRING", "enum": ACTIONS},
        "item": {"type": "STRING"},
        "column": {"type": "STRING"},
        "value": {"type": "STRING"},
        "delta": {"type": "NUMBER"},
    },
    "required": ["action"],
}


def build_prompt(spoken: str, doc: CsvDocument) -> str:
    items = [r[0].strip() for r in doc.rows[1:] if r and r[0].strip()]
    default_col = doc.header[1] if len(doc.header) > 1 else "none"
    return f"""You convert a spoken inventory instruction into one structured edit of a CSV table.
Columns: {", ".join(doc.header)}
Existing items (first column): {", ".join(items)}
Default quantity column: {default_col}

Rules:
- Taking, using, selling, removing, "out", "gone" -> action "adjust" with a NEGATIVE delta.
- Receiving, buying, restocking, delivered, "in", "added" -> action "adjust" with a POSITIVE delta.
- "We have N", "now N", "set to N", "count is N" -> action "set" with value N.
- A new item not in the list being added -> "add_row" with value = quantity if given.
- Deleting/removing an item entirely from the list -> "delete_row".
- "undo", "go back", "that's wrong" -> "undo". "yes"/"confirm" -> "confirm". "no"/"cancel" -> "cancel".
- "item" MUST be copied exactly from the existing items list (match plurals/synonyms), except for add_row.
- "column" is the column name to change for "set", or "" for the default quantity column.
- If the request is unclear or matches no item, use action "unknown". Never guess.

Instruction: "{spoken}\""""


class GeminiError(Exception):
    """Gemini's own error, e.g. which quota was hit and when to retry."""


def explain_error(status: int, raw: str) -> str:
    """Turns Gemini's JSON error body into one readable line (quota name, limit, retry delay)."""
    try:
        err = json.loads(raw)["error"]
    except (ValueError, KeyError, TypeError):
        return f"HTTP {status}: {raw[:200]}"
    msg = " ".join(str(err.get("message", "")).split())
    retry = next((d.get("retryDelay") for d in err.get("details", []) if "retryDelay" in d), None)
    hint = ""
    if status == 429:
        hint = (" (limit: 0 means this model has no free quota for your key; otherwise the free per-minute"
                " or per-day quota is used up. Check aistudio.google.com/rate-limit)")
    elif status in (401, 403):
        hint = " (check the API key)"
    elif status == 404:
        hint = " (model name not available; set gemini_model in config)"
    return f"HTTP {status} {err.get('status', '')}: {msg[:300]}" + (f" Retry in {retry}." if retry else "") + hint


def _http_post(url: str, headers: dict, body: dict, timeout: float = 10) -> dict:
    """One request, no automatic retries (so a quota problem can't snowball into more calls)."""
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise GeminiError(explain_error(e.code, e.read().decode("utf-8", "replace"))) from None


class GeminiParser:
    def __init__(self, api_key: str, model: str = DEFAULT_MODEL, post: Callable = _http_post):
        self.api_key, self.model, self._post = api_key, model, post

    def parse(self, spoken: str, doc: CsvDocument) -> Optional[Command]:
        body = {
            "contents": [{"parts": [{"text": build_prompt(spoken, doc)}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseSchema": SCHEMA},
        }
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        # Key goes in a header, never in the URL, so it doesn't end up in logs.
        resp = self._post(url, {"Content-Type": "application/json", "x-goog-api-key": self.api_key}, body)
        text = resp["candidates"][0]["content"]["parts"][0]["text"]
        return to_command(json.loads(text), doc)


def to_command(j: dict, doc: CsvDocument) -> Optional[Command]:
    """Validates the model's answer against the real file before trusting it."""
    items = [r[0].strip() for r in doc.rows[1:] if r and r[0].strip()]
    item = str(j.get("item") or "").strip()
    known = next((i for i in items if i.lower() == item.lower()), None)
    col = str(j.get("column") or "").strip() or None
    if col and not any(h.strip().lower() == col.lower() for h in doc.header):
        col = None
    value = str(j.get("value") or "").strip()
    delta = j.get("delta")
    action = j.get("action")
    if action == "set":
        return SetValue(known, col, normalize(value)) if known and value else None
    if action == "adjust":
        return Adjust(known, float(delta)) if known and isinstance(delta, (int, float)) and delta != 0 else None
    if action == "add_row":
        return AddRow(item, normalize(value) if value else None) if item and not known else None
    if action == "delete_row":
        return DeleteRow(known) if known else None
    return {"undo": Undo, "confirm": Confirm, "cancel": Cancel}.get(action, lambda: None)()
