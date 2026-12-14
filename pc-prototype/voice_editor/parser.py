"""Fixed command grammar (mirrors the Android CommandParser). Returns None when unsure: never guesses."""
import re
from dataclasses import dataclass
from typing import Optional, Union


@dataclass
class SetValue:
    item: str
    column: Optional[str]
    value: str

@dataclass
class Adjust:
    item: str
    delta: float

@dataclass
class AddRow:
    item: str
    value: Optional[str]

@dataclass
class DeleteRow:
    item: str

class Undo: pass
class Confirm: pass
class Cancel: pass

Command = Union[SetValue, Adjust, AddRow, DeleteRow, Undo, Confirm, Cancel]

_SET1 = re.compile(r"^(?:set|change) (.+?) (\w+) to (.+)$")
_SET0 = re.compile(r"^(?:set|change) (.+?) to (.+)$")
_ADJ = re.compile(r"^(increase|decrease|add|remove|subtract) (.+?) by (.+)$")
_ADD = re.compile(r"^add (?:row|item) (.+?)(?: with (.+))?$")
_DEL = re.compile(r"^(?:delete|remove) (?:row|item) (.+)$")


def parse(raw: str, columns: list[str]) -> Optional[Command]:
    t = re.sub(r"\s+", " ", raw.lower().strip())
    if not t:
        return None
    if t in ("undo", "undo that", "go back"):
        return Undo()
    if t in ("confirm", "yes", "yes confirm"):
        return Confirm()
    if t in ("cancel", "no"):
        return Cancel()
    if m := _DEL.match(t):
        return DeleteRow(m[1])
    if m := _ADD.match(t):
        return AddRow(m[1], normalize(m[2]) if m[2] else None)
    if m := _ADJ.match(t):
        n = to_number(m[3])
        if n is None:
            return None
        sign = -1 if m[1] in ("decrease", "remove", "subtract") else 1
        return Adjust(m[2], sign * n)
    if (m := _SET1.match(t)) and any(c.strip().lower() == m[2] for c in columns):
        return SetValue(m[1], m[2], normalize(m[3]))
    if m := _SET0.match(t):
        return SetValue(m[1], None, normalize(m[2]))
    return None


_UNITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
          "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}


def to_number(s: str) -> Optional[float]:
    """Spoken numbers ("twelve point five") to float, since offline STT returns words."""
    try:
        return float(s.strip())
    except ValueError:
        pass
    words = [w for w in s.strip().lower().replace("-", " ").split() if w != "and"]
    if not words:
        return None
    point = words.index("point") if "point" in words else -1
    int_part = words[:point] if point >= 0 else words
    total = current = 0
    for w in int_part:
        if w in _UNITS:
            current += _UNITS.index(w)
        elif w in _TENS:
            current += _TENS[w]
        elif w == "hundred":
            current = max(current, 1) * 100
        elif w == "thousand":
            total += max(current, 1) * 1000
            current = 0
        else:
            return None
    if point >= 0:
        digits = []
        for w in words[point + 1:]:
            if w not in _UNITS[:10]:
                return None
            digits.append(str(_UNITS.index(w)))
        return float(f"{total + current}.{''.join(digits) or '0'}")
    return float(total + current)


def fmt(d: float) -> str:
    return str(int(d)) if d == int(d) else str(d)


def normalize(s: str) -> str:
    n = to_number(s)
    return fmt(n) if n is not None else s.strip()
