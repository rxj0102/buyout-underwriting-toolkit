"""The Excel LBO must agree with the Python model, year by year, in every case."""
from pathlib import Path

import pytest

from buyout_toolkit.deal_pipeline import generate_pipeline, rank_pipeline
from buyout_toolkit.lbo_model import run_all_cases

openpyxl = pytest.importorskip("openpyxl")
PATH = Path(__file__).resolve().parent.parent / "excel" / "lbo_model.xlsx"


@pytest.fixture(scope="module")
def book():
    return openpyxl.load_workbook(PATH, data_only=True)


@pytest.fixture(scope="module")
def cases():
    return run_all_cases(rank_pipeline(generate_pipeline())[0])


@pytest.mark.parametrize("name", ["Base", "Upside", "Downside", "Stress"])
def test_excel_matches_python(book, cases, name):
    ws, res = book[name], cases[name.lower()]
    assert ws["F6"].value == pytest.approx(res.initial_equity, abs=0.05)
    for col, yr in zip("CDEFG", res.schedule):
        for row, want in [(10, yr.revenue), (12, yr.ebitda), (19, yr.free_cash_flow_pre_debt_service),
                          (25, yr.senior_debt_end), (26, yr.seller_note_end), (27, yr.cash_end)]:
            assert ws[f"{col}{row}"].value == pytest.approx(want, abs=0.05), (col, row)
    assert ws["G34"].value == pytest.approx(res.exit_equity_value, abs=0.1)
    assert ws["G35"].value == pytest.approx(res.moic, abs=1e-4)
    assert ws["G36"].value == pytest.approx(res.irr, abs=1e-4)


def test_accounting_checks_pass(book):
    ws = book["Summary"]
    assert [ws[f"{c}{r}"].value for r in (14, 15, 16) for c in "BCDE"] == ["OK"] * 12


def test_schedule_cells_are_formulas():
    ws = openpyxl.load_workbook(PATH)["Base"]
    typed = [f"{c}{r}" for r in range(10, 48) for c in "CDEFG" if isinstance(ws[f"{c}{r}"].value, (int, float))]
    assert typed == []
