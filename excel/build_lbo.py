"""Write lbo_model.xlsx: the top-ranked target's LBO in live Excel formulas, one sheet per case.

    python excel/build_lbo.py     # needs openpyxl, and LibreOffice to calculate the saved values

The target is synthetic, as everywhere in this repository. Blue cells are typed inputs, black cells are formulas,
green cells link to another sheet. tests/test_excel_lbo.py checks the result against buyout_toolkit/lbo_model.py.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from buyout_toolkit.deal_pipeline import generate_pipeline, rank_pipeline  # noqa: E402
from buyout_toolkit.lbo_model import apply_case, default_assumptions  # noqa: E402

OUT = ROOT / "excel" / "lbo_model.xlsx"
CASES = ["Base", "Upside", "Downside", "Stress"]
USD, PCT, X = '#,##0;(#,##0);"-"', "0.0%", '0.00"x"'
HEAD, SUB, KEY = (PatternFill("solid", fgColor=c) for c in ("1F3864", "D9E2F3", "FFF2CC"))
TOP = Border(top=Side(style="thin"))


def put(ws, ref, v, fmt=None, bold=False, color=None, fill=None, border=None, align=None):
    c = ws[ref]
    c.value = v
    if color is None:
        color = ("007A33" if "!" in v else "000000") if isinstance(v, str) else "0000FF"
    c.font = Font(name="Arial", size=10, bold=bold, color=color)
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    if border:
        c.border = border
    if align:
        c.alignment = Alignment(horizontal=align)


def band(ws, r, text, n, fill=HEAD):
    for i in range(1, n + 1):
        ws.cell(r, i).fill = fill
    put(ws, f"A{r}", text, bold=True, color="FFFFFF" if fill is HEAD else "000000", fill=fill)


def heads(ws, r, labels, start=2):
    for i, h in enumerate(labels, start):
        put(ws, f"{L(i)}{r}", h, bold=True, color="FFFFFF", fill=HEAD, align="right")


def build() -> Workbook:
    target = rank_pipeline(generate_pipeline())[0]
    a = default_assumptions(target)
    wb = Workbook()
    summ, inp = wb.active, wb.create_sheet("Inputs")
    summ.title = "Summary"

    ws = inp
    put(ws, "A1", f"Inputs: {target.company_name} ({target.target_id}), synthetic", bold=True)
    band(ws, 3, "Target", 5)
    P, r = {}, 4

    def param(key, label, v, fmt, note=""):
        nonlocal r
        put(ws, f"A{r}", label)
        put(ws, f"B{r}", v, fmt)
        if note:
            put(ws, f"C{r}", note, color="595959")
        P[key] = f"Inputs!$B${r}"
        r += 1

    param("rev", "Revenue, last twelve months", target.revenue, USD)
    param("margin", "EBITDA margin", target.ebitda_margin, PCT)
    r += 1
    band(ws, r, "Purchase and financing", 5)
    r += 1
    param("entry", "Entry multiple of EBITDA", a.entry_multiple, X)
    param("fee", "Transaction fees, % of price", a.transaction_fee_pct, PCT)
    param("lev", "Senior debt, multiple of EBITDA", a.senior_leverage_x_ebitda, X)
    param("rate", "Senior interest rate", a.senior_interest_rate, PCT, "charged on the opening balance")
    param("amort", "Mandatory amortization, % of original principal", a.senior_mandatory_amort_pct, PCT)
    param("sn", "Seller note, % of price", a.seller_note_pct_of_ev, PCT)
    param("snr", "Seller note rate", a.seller_note_rate, PCT, "accrues, paid from the sweep once senior debt is gone")
    param("sweep", "Cash sweep, % of cash after amortization", a.cash_sweep_pct, "0%")
    r += 1
    band(ws, r, "Operations", 5)
    r += 1
    param("capex", "Capital expenditures, % of revenue", a.capex_pct_revenue, PCT)
    param("da", "Depreciation, % of revenue", a.da_pct_revenue, PCT)
    param("nwc", "Working capital, % of change in revenue", a.nwc_pct_revenue_change, PCT,
          "as in the Python model: this year's revenue times the growth rate")
    param("tax", "Cash tax rate", a.cash_tax_rate, PCT)
    r += 1
    band(ws, r, "Cases", 5)
    heads(ws, r, CASES)
    r += 1
    case_row = {}
    for key, label, vals, fmt in [
        ("g", "Revenue growth", [apply_case(a, c.lower()).revenue_growth_rate for c in CASES], PCT),
        ("exp", "Margin change per year", [apply_case(a, c.lower()).margin_expansion_bps_per_year for c in CASES], "0.00%"),
        ("exit", "Exit multiple", [apply_case(a, c.lower()).exit_multiple for c in CASES], X),
    ]:
        put(ws, f"A{r}", label)
        for c, v in zip("BCDE", vals):
            put(ws, f"{c}{r}", v, fmt)
        case_row[key] = r
        r += 1

    for name, cc in zip(CASES, "BCDE"):
        ws = wb.create_sheet(name)
        put(ws, "A1", f"{name} case", bold=True)
        g, exp, ext = (f"Inputs!${cc}${case_row[k]}" for k in ("g", "exp", "exit"))
        band(ws, 3, "Uses", 7)
        band(ws, 3, "Uses", 2)
        put(ws, "A4", "Purchase price")
        put(ws, "B4", f"={P['rev']}*{P['margin']}*{P['entry']}", USD)
        put(ws, "A5", "Transaction fees")
        put(ws, "B5", f"=B4*{P['fee']}", USD)
        put(ws, "A6", "Total uses", bold=True)
        put(ws, "B6", "=B4+B5", USD, bold=True, border=TOP)
        put(ws, "D3", "Sources", bold=True, color="FFFFFF", fill=HEAD)
        put(ws, "D4", "Senior debt")
        put(ws, "F4", f"={P['rev']}*{P['margin']}*{P['lev']}", USD)
        put(ws, "D5", "Seller note")
        put(ws, "F5", f"=B4*{P['sn']}", USD)
        put(ws, "D6", "Sponsor equity")
        put(ws, "F6", "=B6-F4-F5", USD)
        put(ws, "D7", "Total sources", bold=True)
        put(ws, "F7", "=SUM(F4:F6)", USD, bold=True, border=TOP)
        band(ws, 9, "$", 7)
        heads(ws, 9, ["Close"] + [f"Year {i}" for i in range(1, 6)])
        rows = [
            (10, "Revenue", f"={P['rev']}", lambda c, p: f"={p}10*(1+{g})", USD),
            (11, "EBITDA margin", f"={P['margin']}", lambda c, p: f"={p}11+{exp}", PCT),
            (12, "EBITDA", "=B10*B11", lambda c, p: f"={c}10*{c}11", USD),
            (13, "Senior interest", None, lambda c, p: f"=-{p}25*{P['rate']}", USD),
            (14, "Depreciation", None, lambda c, p: f"=-{c}10*{P['da']}", USD),
            (15, "Taxable income", None, lambda c, p: f"=SUM({c}12:{c}14)", USD),
            (16, "Cash taxes", None, lambda c, p: f"=-MAX({c}15,0)*{P['tax']}", USD),
            (17, "Capital expenditures", None, lambda c, p: f"=-{c}10*{P['capex']}", USD),
            (18, "Working capital", None, lambda c, p: f"=-{c}10*{g}*{P['nwc']}", USD),
            (19, "Cash flow before debt repayment", None, lambda c, p: f"={c}12+{c}13+{c}16+{c}17+{c}18", USD),
            (21, "Mandatory amortization", None, lambda c, p: f"=-MIN($F$4*{P['amort']},{p}25)", USD),
            (22, "Cash available to sweep", None, lambda c, p: f"=MAX({c}19+{c}21,0)*{P['sweep']}", USD),
            (23, "Sweep to senior debt", None, lambda c, p: f"=-MIN({c}22,{p}25+{c}21)", USD),
            (24, "Sweep to seller note", None, lambda c, p: f"=-MIN({c}22+{c}23,{p}26*(1+{P['snr']}))", USD),
            (25, "Senior debt", "=F4", lambda c, p: f"={p}25+{c}21+{c}23", USD),
            (26, "Seller note", "=F5", lambda c, p: f"={p}26*(1+{P['snr']})+{c}24", USD),
            (27, "Cash", 0, lambda c, p: f"={p}27+{c}19+{c}21+{c}23+{c}24", USD),
            (28, "Senior debt / EBITDA", "=B25/B12", lambda c, p: f"={c}25/{c}12", X),
            (29, "EBITDA / senior interest", None, lambda c, p: f"=IF({c}13=0,\"n/a\",-{c}12/{c}13)", X),
        ]
        for rr, label, close, fn, fmt in rows:
            b = rr in (12, 19)
            put(ws, f"A{rr}", label, bold=b)
            if close is not None:
                put(ws, f"B{rr}", close, fmt, bold=b, color="000000" if close == 0 else None)
            for i in range(3, 8):
                put(ws, f"{L(i)}{rr}", fn(L(i), L(i - 1)), fmt, bold=b, border=TOP if b else None)
        band(ws, 31, "Exit at the end of each year", 7)
        heads(ws, 31, [f"Year {i}" for i in range(1, 6)], 3)
        for rr, label, fn, fmt in [
            (32, "Enterprise value at the exit multiple", lambda c, n: f"={c}12*{ext}", USD),
            (33, "Net debt", lambda c, n: f"={c}25+{c}26-{c}27", USD),
            (34, "Equity value", lambda c, n: f"={c}32-{c}33", USD),
            (35, "Multiple of money", lambda c, n: f"={c}34/$F$6", X),
            (36, "IRR", lambda c, n: f"=IF({c}35>0,{c}35^(1/{n})-1,-1)", PCT)]:
            put(ws, f"A{rr}", label, bold=rr > 34)
            for n in range(1, 6):
                put(ws, f"{L(n + 2)}{rr}", fn(L(n + 2), n), fmt, bold=rr > 34, fill=KEY if rr > 34 and n == 5 else None)
        band(ws, 38, "Where the year 5 equity gain comes from", 7, SUB)
        for rr, label, f_ in [
            (39, "EBITDA growth, at the entry multiple", f"=(G12-B12)*{P['entry']}"),
            (40, "Change in the multiple", f"=G12*({ext}-{P['entry']})"),
            (41, "Debt paid down and cash built", "=F4+F5-G33"),
            (42, "Transaction fees", "=-B5"),
            (43, "Total gain", "=SUM(B39:B42)")]:
            put(ws, f"A{rr}", label, bold=rr == 43)
            put(ws, f"B{rr}", f_, USD, bold=rr == 43, border=TOP if rr == 43 else None)
        band(ws, 45, "Year 5 IRR by exit multiple", 7, SUB)
        put(ws, "A46", "Exit multiple")
        put(ws, "A47", "IRR", bold=True)
        for i, step in enumerate((-1.5, -0.75, 0, 0.75, 1.5)):
            c = L(i + 3)
            put(ws, f"{c}46", f"={P['entry']}{step:+g}" if step else f"={P['entry']}", X)
            put(ws, f"{c}47", f"=IF(G12*{c}46>G33,((G12*{c}46-G33)/$F$6)^(1/5)-1,-1)", PCT, bold=True)
        ws.column_dimensions["A"].width = 40
        for i in range(2, 8):
            ws.column_dimensions[L(i)].width = 15
        ws.freeze_panes = "B10"

    ws = summ
    put(ws, "A1", f"LBO of {target.company_name}", bold=True)
    put(ws, "A2", f"{target.sub_sector}, {target.geography}. Synthetic company. Not investment advice.", color="595959")
    band(ws, 4, "Year 5 exit", 5)
    heads(ws, 4, CASES)
    for rr, label, ref, fmt in [(5, "Sponsor equity invested", "F6", USD), (6, "Exit equity value", "G34", USD),
                                (7, "Multiple of money", "G35", X), (8, "IRR", "G36", PCT),
                                (9, "Senior debt / EBITDA at close", "B28", X), (10, "Senior debt / EBITDA, year 5", "G28", X),
                                (11, "Lowest cash balance", None, USD)]:
        put(ws, f"A{rr}", label, bold=rr in (7, 8))
        for c, n in zip("BCDE", CASES):
            put(ws, f"{c}{rr}", f"={n}!{ref}" if ref else f"=MIN({n}!B27:G27)", fmt, bold=rr in (7, 8))
    band(ws, 13, "Checks", 5)
    heads(ws, 13, CASES)
    for rr, label, f_ in [(14, "Sources equal uses", "ABS({n}!F7-{n}!B6)<0.01"),
                          (15, "Gain breakdown equals exit equity less equity invested", "ABS({n}!B43-({n}!G34-{n}!F6))<0.01"),
                          (16, "Debt never negative", "MIN({n}!B25:G26)>=-0.01"),
                          (17, "No cash shortfall", "MIN({n}!B27:G27)>=-0.01")]:
        put(ws, f"A{rr}", label)
        for c, n in zip("BCDE", CASES):
            put(ws, f"{c}{rr}", f'=IF({f_.format(n=n)},"OK","CHECK")', align="right")
    ws.column_dimensions["A"].width = 52
    inp.column_dimensions["A"].width = 48
    for c in "BCDE":
        ws.column_dimensions[c].width = inp.column_dimensions[c].width = 16
    for sh in wb.worksheets:
        sh.sheet_view.showGridLines = False
        sh.page_setup.orientation = "landscape"
        sh.page_setup.fitToHeight = 1
        sh.sheet_properties.pageSetUpPr.fitToPage = True
    return wb


def main() -> None:
    build().save(OUT)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["soffice", "--headless", "--convert-to", "xlsx:Calc MS Excel 2007 XML", "--outdir", tmp, str(OUT)],
                       check=True, capture_output=True, timeout=180)
        shutil.copy(Path(tmp) / OUT.name, OUT)


if __name__ == "__main__":
    main()
