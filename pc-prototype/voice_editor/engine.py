"""Applies commands to a CSV file: snapshot before each edit, atomic save, history log, undo."""
import hashlib
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from .csvdoc import CsvDocument
from .parser import AddRow, Adjust, Cancel, Confirm, DeleteRow, SetValue, Undo, fmt


@dataclass
class EditResult:
    ok: bool
    message: str
    needs_confirm: bool = False


def atomic_write(path: Path, text: str) -> None:
    """Write to a temp file in the same folder, flush to disk, then rename over the original."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


class EditEngine:
    def __init__(self, path, history_root=None):
        self.path = Path(path).resolve()
        root = Path(history_root) if history_root else Path.home() / ".voice-editor" / "history"
        key = hashlib.sha1(str(self.path).encode()).hexdigest()[:12]
        self.history_dir = root / key
        self.history_dir.mkdir(parents=True, exist_ok=True)
        self.log_file = self.history_dir / "log.txt"
        self.doc = CsvDocument.parse(self.path.read_text(encoding="utf-8"))
        self.log: list[str] = []
        self._pending = None
        self._seq = 0

    def versions(self) -> list[Path]:
        return sorted(self.history_dir.glob("*.csv"))

    def restore(self, version: Path) -> EditResult:
        """Bring back an earlier version; the current state is snapshotted first, so Undo reverses it."""
        text = version.read_text(encoding="utf-8")
        self._snapshot()
        self._save(CsvDocument.parse(text))
        r = EditResult(True, f"Restored {version.name}")
        self.log.append(f"[restore] -> {r.message}")
        return r

    def execute(self, cmd, spoken: str) -> EditResult:
        r = self._run(cmd)
        line = f'"{spoken}" -> {r.message}'
        self.log.append(line)
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {line}\n")
        return r

    def _run(self, cmd) -> EditResult:
        if isinstance(cmd, Undo):
            return self._undo()
        if isinstance(cmd, Cancel):
            self._pending = None
            return EditResult(True, "Cancelled")
        if isinstance(cmd, Confirm):
            if self._pending is None:
                return EditResult(False, "Nothing to confirm")
            p, self._pending = self._pending, None
            return self._apply(p, confirmed=True)
        self._pending = None  # any new command drops a stale confirmation
        return self._apply(cmd, confirmed=False)

    def _apply(self, cmd, confirmed: bool) -> EditResult:
        nxt = self.doc.copy()
        if isinstance(cmd, SetValue):
            r = nxt.find_row(cmd.item)
            if r < 0:
                return self._not_found(cmd.item)
            c = nxt.find_column(cmd.column)
            if c < 0:
                return EditResult(False, f"No column '{cmd.column}'")
            self._pad(nxt.rows[r], c)
            old = nxt.rows[r][c]
            nxt.rows[r][c] = cmd.value
            msg = f"{cmd.item} {nxt.header[c]}: {old} -> {cmd.value}"
        elif isinstance(cmd, Adjust):
            r = nxt.find_row(cmd.item)
            if r < 0:
                return self._not_found(cmd.item)
            c = nxt.find_column(None)
            if c < 0:
                return EditResult(False, "No value column")
            self._pad(nxt.rows[r], c)
            try:
                old = float(nxt.rows[r][c])
            except ValueError:
                return EditResult(False, f"'{nxt.rows[r][c]}' is not a number")
            new = fmt(round(old + cmd.delta, 6))
            nxt.rows[r][c] = new
            msg = f"{cmd.item} {nxt.header[c]}: {fmt(old)} -> {new}"
        elif isinstance(cmd, AddRow):
            if nxt.find_row(cmd.item) >= 0:
                return EditResult(False, f"'{cmd.item}' already exists")
            row = [""] * max(len(nxt.header), 1)
            row[0] = cmd.item
            if cmd.value is not None and len(row) > 1:
                row[1] = cmd.value
            nxt.rows.append(row)
            msg = "Added row " + ", ".join(row)
        elif isinstance(cmd, DeleteRow):
            r = nxt.find_row(cmd.item)
            if r < 0:
                return self._not_found(cmd.item)
            if not confirmed:
                self._pending = cmd
                return EditResult(True, f"Delete '{cmd.item}'? Say \"confirm\" or \"cancel\"", needs_confirm=True)
            del nxt.rows[r]
            msg = f"Deleted row {cmd.item}"
        else:
            return EditResult(False, "Unsupported")
        self._snapshot()
        self._save(nxt)
        return EditResult(True, msg)

    def _undo(self) -> EditResult:
        vs = self.versions()
        if not vs:
            return EditResult(False, "Nothing to undo")
        self._save(CsvDocument.parse(vs[-1].read_text(encoding="utf-8")))
        vs[-1].unlink()
        return EditResult(True, "Undone")

    def _snapshot(self) -> None:
        self._seq += 1
        name = f"{time.time_ns():020d}-{self._seq:04d}.csv"
        atomic_write(self.history_dir / name, self.doc.serialize())

    def _save(self, nxt: CsvDocument) -> None:
        atomic_write(self.path, nxt.serialize())
        self.doc = nxt

    @staticmethod
    def _pad(row, c):
        while len(row) <= c:
            row.append("")

    @staticmethod
    def _not_found(item):
        return EditResult(False, f"No row named '{item}'")
