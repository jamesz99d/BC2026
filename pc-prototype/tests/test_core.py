import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from voice_editor.engine import EditEngine  # noqa: E402
from voice_editor.parser import (AddRow, Adjust, Cancel, Confirm, DeleteRow,  # noqa: E402
                                 SetValue, Undo, parse, to_number)

COLS = ["item", "quantity", "unit", "supplier"]
CSV = "item,quantity,unit,supplier\ntomatoes,24,kg,Fresh Farms\nolive oil,6,litre,\"Med, Imports\"\n"


@pytest.mark.parametrize("s,n", [("12", 12), ("twelve", 12), ("twenty four", 24), ("one hundred and five", 105),
                                 ("twelve point five", 12.5), ("two thousand three hundred", 2300), ("lots", None)])
def test_numbers(s, n):
    assert to_number(s) == n


def test_parse():
    assert parse("Set tomatoes to twenty", COLS) == SetValue("tomatoes", None, "20")
    assert parse("set olive oil unit to bottle", COLS) == SetValue("olive oil", "unit", "bottle")
    assert parse("set olive oil to five", COLS) == SetValue("olive oil", None, "5")
    assert parse("decrease tomatoes by three", COLS) == Adjust("tomatoes", -3)
    assert parse("add item garlic with ten", COLS) == AddRow("garlic", "10")
    assert parse("delete item onions", COLS) == DeleteRow("onions")
    assert isinstance(parse("undo", COLS), Undo)
    assert isinstance(parse("yes", COLS), Confirm)
    assert isinstance(parse("no", COLS), Cancel)
    assert parse("increase tomatoes by a lot", COLS) is None
    assert parse("what's the weather", COLS) is None


@pytest.fixture
def eng(tmp_path):
    f = tmp_path / "inv.csv"
    f.write_text(CSV)
    return EditEngine(f, history_root=tmp_path / "hist")


def run(e, s):
    return e.execute(parse(s, e.doc.header), s)


def test_edits_save_and_undo(eng):
    assert run(eng, "increase tomatoes by six").ok
    assert "tomatoes,30,kg" in eng.path.read_text()
    assert run(eng, "set olive oil unit to bottle").ok
    assert 'olive oil,6,bottle,"Med, Imports"' in eng.path.read_text()
    assert len(eng.versions()) == 2
    run(eng, "undo"); run(eng, "undo")
    assert eng.path.read_text() == CSV
    assert not run(eng, "undo").ok
    assert (eng.history_dir / "log.txt").read_text().count("\n") == 5


def test_delete_needs_confirm(eng):
    r = run(eng, "delete item tomatoes")
    assert r.needs_confirm and "tomatoes" in eng.path.read_text()
    run(eng, "cancel")
    assert not run(eng, "confirm").ok
    run(eng, "delete item tomatoes"); run(eng, "confirm")
    assert "tomatoes" not in eng.path.read_text()
    run(eng, "undo")
    assert eng.path.read_text() == CSV


def test_errors_change_nothing(eng):
    assert not run(eng, "set garlic to 3").ok
    assert not run(eng, "add item tomatoes").ok
    assert eng.path.read_text() == CSV and eng.versions() == []


def test_add_row(eng):
    run(eng, "add item garlic with two point five")
    assert eng.path.read_text().endswith("garlic,2.5,,\n")


def test_no_temp_files_left(eng):
    run(eng, "increase tomatoes by 1")
    assert [p.name for p in eng.path.parent.iterdir() if p.suffix == ".tmp"] == []
