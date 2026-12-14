"""Minimal CSV model: first row is the header, first column is the item name."""
import csv
import io


class CsvDocument:
    def __init__(self, rows: list[list[str]]):
        self.rows = rows

    @classmethod
    def parse(cls, text: str) -> "CsvDocument":
        return cls([r for r in csv.reader(io.StringIO(text)) if any(c for c in r)])

    def serialize(self) -> str:
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\n").writerows(self.rows)
        return buf.getvalue()

    @property
    def header(self) -> list[str]:
        return self.rows[0] if self.rows else []

    def copy(self) -> "CsvDocument":
        return CsvDocument([list(r) for r in self.rows])

    def find_row(self, item: str) -> int:
        for i in range(1, len(self.rows)):
            if self.rows[i] and self.rows[i][0].strip().lower() == item.strip().lower():
                return i
        return -1

    def find_column(self, name: str | None) -> int:
        """Column by name; with no name, the second column (e.g. quantity)."""
        if name is not None:
            for i, h in enumerate(self.header):
                if h.strip().lower() == name.strip().lower():
                    return i
            return -1
        return 1 if len(self.header) > 1 else -1
