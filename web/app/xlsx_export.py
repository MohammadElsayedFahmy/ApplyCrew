"""The learning plan as an Excel tracker: a dashboard, the weekly plan with dates that move with the hours you log,
an hours log, reading list, milestones, weekly rhythm and resources. Formulas only, no macros."""
import datetime as dt
import io

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import DataBarRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L
from openpyxl.worksheet.datavalidation import DataValidation

NAVY, SOFT, LINE = "1F3A5F", "F3F4F6", "D9DEE5"
HEAD = dict(font=Font(name="Arial", size=10, bold=True, color="FFFFFF"), fill=PatternFill("solid", fgColor=NAVY),
            alignment=Alignment(wrap_text=True, vertical="center"))
BODY = Font(name="Arial", size=10)
WRAP = Alignment(wrap_text=True, vertical="top")
EDGE = Border(bottom=Side(style="thin", color=LINE))
DATE, PCT = "d mmm yyyy", "0%"
HOURS = [("course", "Course hrs"), ("hands_on", "Hands-on hrs"), ("prep", "Exam / interview prep hrs"),
         ("reading", "Reading hrs"), ("soft", "Soft skills hrs")]


def _text_only(x):
    """The agent's words stay words: a value starting with "=" would otherwise become a live formula."""
    if isinstance(x, str):
        return " " + x.lstrip() if x.lstrip().startswith("=") else x
    if isinstance(x, list):
        return [_text_only(v) for v in x]
    if isinstance(x, dict):
        return {_text_only(k): _text_only(v) for k, v in x.items()}
    return x


def _sheet(wb, title, widths, first=False):
    ws = wb.active if first else wb.create_sheet(title)
    ws.title = title
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[L(i)].width = w
    ws.sheet_view.showGridLines = False
    return ws


def _head(ws, row, names):
    for i, n in enumerate(names, 1):
        c = ws.cell(row, i, n)
        c.font, c.fill, c.alignment = HEAD["font"], HEAD["fill"], HEAD["alignment"]
    ws.row_dimensions[row].height = 30


def _fit(ws, row, values):
    """Row height for wrapped text: Excel and LibreOffice don't grow rows written by a library."""
    lines = 1
    for i, v in enumerate(values, 1):
        if isinstance(v, str) and not v.startswith("="):
            width = ws.column_dimensions[L(i)].width or 10
            lines = max(lines, -(-len(v) // max(int(width * 1.05), 1)))
    ws.row_dimensions[row].height = max(15, 13 * min(lines, 8))  # always within Excel's 409


def _put(ws, row, values, fmt=None):
    for i, v in enumerate(values, 1):
        c = ws.cell(row, i, v)
        c.font, c.alignment, c.border = BODY, WRAP, EDGE
        if fmt and fmt.get(i):
            c.number_format = fmt[i]
    _fit(ws, row, values)


def _title(ws, text, sub=None):
    ws["A1"] = text
    ws["A1"].font = Font(name="Arial", size=14, bold=True, color=NAVY)
    if sub:
        ws["A2"] = sub
        ws["A2"].font = Font(name="Arial", size=9, italic=True, color="555F6D")


def _back(ws, col):
    c = ws.cell(1, col, "← Dashboard")
    c.hyperlink, c.font = "#'Dashboard'!A1", Font(name="Arial", size=9, color="1D4ED8", underline="single")


def _link(c, url):
    if isinstance(url, str) and url.lower().startswith(("https://", "http://")) and len(url) <= 2079:  # Excel's limit
        c.hyperlink, c.font = url, Font(name="Arial", size=10, color="1D4ED8", underline="single")


def next_monday(today=None):
    t = today or dt.date.today()
    return t + dt.timedelta(days=(7 - t.weekday()) % 7 or 7)


def plan_xlsx(plan, review=None, owner="", start=None):
    plan, review = _text_only(plan), _text_only(review)
    weeks = plan.get("weeks") or []
    fixed = {"Week", "Week starts (planned)", "Delay (wks)", "Status (auto)", "Focus", "Done when", "Reading", "Phase", "Target hrs",
             "Cumulative hrs", "Hours done (auto)", "% done", "Week starts (forecast)", "Notes", *(h for _, h in HOURS)}
    tracks = [t for t in dict.fromkeys(plan.get("tracks") or []) if t not in fixed]  # formulas find columns by name
    n = max(len(weeks), 1)
    first, last = 7, 6 + n
    hours = round(sum(w["target"] for w in weeks) / n) or 10  # 0 would break every date formula
    log_rows = min(max(n * 2, 26), 104)
    LOG = f"'Hours Log'!$B$5:$B${4 + log_rows}"
    last_logged = f'SUMPRODUCT(MAX(({LOG}<>"")*(ROW({LOG})-4)))'  # a skipped week still counts as time passed
    wb = Workbook()

    # ------------------------------------------------ Weekly Plan (built first: every other sheet points at it)
    cols = (["Week", "Week starts (planned)", "Delay (wks)", "Status (auto)", "Focus", "Done when"] + tracks +
            ["Reading", "Phase"] + [h for _, h in HOURS] + ["Target hrs", "Cumulative hrs", "Hours done (auto)", "% done", "Week starts (forecast)", "Notes"])
    C = {name: L(i) for i, name in enumerate(cols, 1)}
    wp = _sheet(wb, "Weekly Plan", [8, 13, 8, 12, 46, 34] + [26] * len(tracks) + [22, 22] + [9] * 5 + [9, 11, 11, 9, 13, 40])
    tgt, cum, done, pct, st = C["Target hrs"], C["Cumulative hrs"], C["Hours done (auto)"], C["% done"], C["Status (auto)"]
    settings = [
        ("Plan start date", start or next_monday(), "Expected hrs/week", hours, "Current week (first not finished)",
         f'=IF(B4>={n},"All done",B4+1)'),
        ("Hours planned", f"=SUM({tgt}{first}:{tgt}{last})", "Actual avg hrs/week", f'=IFERROR(B3/{last_logged},"—")',
         "Focus this week", f'=IFERROR(INDEX(E{first}:E{last},MATCH(H1,A{first}:A{last},0)),"")'),
        ("Hours logged", f"=SUM({LOG})", "Forecast using", "Expected", "Planned finish",
         f"=$B$1+INT(7*(B2/$E$1+SUM(C{first}:C{last})))"),
        (f"Weeks done (of {n})", f'=COUNTIF({st}{first}:{st}{last},"Done")', "Pace used (hrs/week)",
         '=IF(AND(E3="Actual",ISNUMBER(E2)),IF(E2>0,E2,E1),E1)', "Forecast finish",
         f'=IF(B3>=B2,"Done",$B$1+INT(7*({last_logged}+(B2-B3)/E4+SUM(C{first}:C{last}))))'),
        ("% of plan done", "=IF(B2=0,0,B3/B2)", "", "", "Weeks behind (+) / ahead (−)", "=IF(ISNUMBER(H4),ROUND((H4-H3)/7,1),0)"),
    ]
    for r, (a, b, d_, e, g, h) in enumerate(settings, 1):
        for col, v, bold in (("A", a, True), ("B", b, False), ("D", d_, True), ("E", e, False), ("G", g, True), ("H", h, False)):
            c = wp[f"{col}{r}"]
            c.value, c.font = v, Font(name="Arial", size=10, bold=bold)
            if not bold:
                c.fill = PatternFill("solid", fgColor=SOFT)
    for ref in ("B1", "H3", "H4"):
        wp[ref].number_format = DATE
    wp["B5"].number_format = PCT
    wp["E1"].fill = wp["E3"].fill = wp["B1"].fill = PatternFill("solid", fgColor="FFF4CC")  # the cells the owner edits
    dv = DataValidation(type="list", formula1='"Expected,Actual"', allow_blank=False)
    wp.add_data_validation(dv)
    dv.add("E3")
    _back(wp, 10)
    _head(wp, 6, cols)
    for i, w in enumerate(weeks):
        r = first + i
        notes = w.get("notes") or ""
        tasks = "; ".join(str(t.get("title", "")) for t in w.get("tasks") or [] if isinstance(t, dict) and t.get("title"))
        row = ([w.get("week", i + 1), f"=$B$1+INT(7*(({cum}{r}-{tgt}{r})/$E$1+SUM($C${first}:C{r})))", None,
                f'=IF({pct}{r}>=1,"Done",IF({pct}{r}>0,"In progress","Not started"))', w.get("focus", ""), w.get("done_when", "")] +
               [(w.get("tracks") or {}).get(t, "—") or "—" for t in tracks] +
               [w.get("reading") or "—", w.get("phase", "")] + [w["hours"][k] for k, _ in HOURS] +
               [f"=SUM({C['Course hrs']}{r}:{C['Soft skills hrs']}{r})", f"=SUM(${tgt}${first}:{tgt}{r})",
                f"=MIN({tgt}{r},MAX(0,$B$3-({cum}{r}-{tgt}{r})))", f"=IF({tgt}{r}=0,0,{done}{r}/{tgt}{r})",
                # finished weeks keep their date; the rest start after the hours still owed, at the pace in E4
                f"=IF({pct}{r}>=1,B{r},$B$1+INT(7*({last_logged}+MAX(0,{cum}{r}-{tgt}{r}-$B$3)/$E$4+SUM($C${first}:C{r}))))",
                _text_only((notes + (" · Tasks: " + tasks if tasks else "")).strip(" ·"))])  # guard after the strip
        _put(wp, r, row, {2: DATE, cols.index("% done") + 1: PCT, cols.index("Week starts (forecast)") + 1: DATE})
        wp.cell(r, 3).fill = PatternFill("solid", fgColor="FFF4CC")
    wp.freeze_panes = "A7"
    rng = f"A{first}:{L(len(cols))}{last}"
    wp.conditional_formatting.add(rng, FormulaRule(formula=[f"$A{first}=$H$1"], fill=PatternFill("solid", fgColor="FFF1C2")))
    wp.conditional_formatting.add(f"{st}{first}:{st}{last}", FormulaRule(formula=[f'${st}{first}="Done"'],
                                  fill=PatternFill("solid", fgColor="E5F4E4"), font=Font(color="166534", bold=True)))
    wp.conditional_formatting.add(f"{pct}{first}:{pct}{last}", DataBarRule(start_type="num", start_value=0, end_type="num",
                                  end_value=1, color="5B9BD5"))
    W = lambda col: f"'Weekly Plan'!${C[col]}${first}:${C[col]}${last}"  # noqa: E731

    # ------------------------------------------------ Dashboard
    db = _sheet(wb, "Dashboard", [3, 28, 46, 12, 14, 14, 13, 12, 10], first=True)
    wb.move_sheet("Dashboard", offset=-1)
    db["B1"] = "Career learning plan" + (f" · {owner}" if owner else "")
    db["B1"].font = Font(name="Arial", size=16, bold=True, color=NAVY)
    db["B2"] = f"Made by ApplyCrew on {dt.date.today():%d %B %Y}. Log your hours in Hours Log and the status and forecast update themselves."
    db["B2"].font = Font(name="Arial", size=9, italic=True, color="555F6D")
    db["B3"] = ('=IF(\'Weekly Plan\'!H1="All done","▶ Plan complete!","▶ Now: week "&\'Weekly Plan\'!H1&IF(\'Weekly Plan\'!H2="","",'
                '" · "&\'Weekly Plan\'!H2))')
    db["B3"].font = Font(name="Arial", size=11, bold=True, color="1D4ED8")
    MS = "Milestones!$%s$2:$%s$60"  # the first milestone that isn't done yet
    kpis = (("Hours logged", "='Weekly Plan'!B3", "0.0"),
            ("Next milestone", f'=IFERROR(INDEX({MS % ("A", "A")},MATCH("Upcoming",{MS % ("D", "D")},0)),"—")', None),
            ("% done", "='Weekly Plan'!B5", PCT), ("Weeks behind (+) / ahead (−)", "='Weekly Plan'!H5", "0.0"),
            ("Forecast finish", "='Weekly Plan'!H4", DATE),
            ("Next milestone date", f'=IFERROR(INDEX({MS % ("C", "C")},MATCH("Upcoming",{MS % ("D", "D")},0)),"—")', DATE),
            ("Hours planned", "='Weekly Plan'!B2", "0"))
    for i, (label, formula, fmt) in enumerate(kpis):
        a, v = db.cell(5, 2 + i, label), db.cell(6, 2 + i, formula)
        a.font, a.fill, a.alignment = Font(name="Arial", size=9, bold=True, color="FFFFFF"), PatternFill("solid", fgColor=NAVY), Alignment(wrap_text=True, vertical="center")
        v.font, v.fill, v.alignment = Font(name="Arial", size=13, bold=True, color=NAVY), PatternFill("solid", fgColor=SOFT), Alignment(horizontal="left", vertical="center", wrap_text=True)
        if fmt:
            v.number_format = fmt
    db.row_dimensions[5].height, db.row_dimensions[6].height = 28, 34
    r = 8
    for label, value in (("Next step", plan.get("next_step")), ("Goal", plan.get("goal")), ("Why this step", plan.get("why_this_step")),
                         ("Where you are", plan.get("where_you_are")),
                         ("CV review", f"{review.get('score')}/100 · {review.get('summary', '')}" if review else None)):
        if value:
            db[f"B{r}"], db[f"C{r}"] = label, value
            db[f"B{r}"].font = Font(name="Arial", size=10, bold=True)
            db[f"C{r}"].font, db[f"C{r}"].alignment = BODY, WRAP
            db.merge_cells(f"C{r}:I{r}")
            db.row_dimensions[r].height = min(409, max(15, 13 * -(-len(str(value)) // 120)))
            r += 1
    r += 1
    for label, ref, fmt in (("Plan start", "'Weekly Plan'!B1", DATE), ("Current week", "'Weekly Plan'!H1", "0"),
                            ("Focus this week", "'Weekly Plan'!H2", None), ("Planned finish", "'Weekly Plan'!H3", DATE)):
        db[f"B{r}"], db[f"C{r}"] = label, f"={ref}"
        db[f"B{r}"].font = Font(name="Arial", size=10, bold=True)
        db[f"C{r}"].font, db[f"C{r}"].fill, db[f"C{r}"].alignment = BODY, PatternFill("solid", fgColor=SOFT), Alignment(horizontal="left", wrap_text=True)
        if fmt:
            db[f"C{r}"].number_format = fmt
        r += 1
    r += 1
    phases = plan.get("phases") or [{"name": p, "outcome": ""} for p in dict.fromkeys(w.get("phase", "") for w in weeks)]
    hdr = ["", "Phase", "What you'll be able to do", "Plan weeks", "Starts", "Ends", "Hours planned", "Hours done", "% done"]
    _head(db, r, hdr)
    db.cell(r, 1).fill = PatternFill(fill_type=None)
    top = r + 1
    for ph in phases:
        r += 1
        name = ph.get("name", "")
        _put(db, r, ["", name, ph.get("outcome", ""), f"=COUNTIF({W('Phase')},B{r})",
                     f'=IFERROR(INDEX({W("Week starts (planned)")},MATCH(B{r},{W("Phase")},0)),"")',
                     f'=IFERROR(INDEX({W("Week starts (planned)")},MATCH(B{r},{W("Phase")},0)+D{r}-1)+6,"")',
                     f"=SUMIFS({W('Target hrs')},{W('Phase')},B{r})", f"=SUMIFS({W('Hours done (auto)')},{W('Phase')},B{r})",
                     f"=IF(G{r}=0,0,H{r}/G{r})"], {5: DATE, 6: DATE, 9: PCT})
    if phases:
        db.conditional_formatting.add(f"I{top}:I{r}", DataBarRule(start_type="num", start_value=0, end_type="num", end_value=1, color="5B9BD5"))
    gaps = plan.get("gaps") or []
    if gaps:
        r += 2
        _head(db, r, ["", "Skill to build", "Level needed", "Priority", "Asked in", "You have"])
        db.cell(r, 1).fill = PatternFill(fill_type=None)
        for g in gaps:
            r += 1
            _put(db, r, ["", g.get("skill", ""), g.get("needed", ""), "Core" if str(g.get("priority", "core")).startswith("core") else "Nice to have",
                         f"{g.get('seen_in', 0)} jobs", g.get("you_have", "")])
            db.merge_cells(f"F{r}:I{r}")
    miles = plan.get("milestones") or []
    if miles:  # the Milestones sheet again, so the Dashboard shows what's next without a click
        r += 2
        _head(db, r, ["", "Milestone", "", "Plan week", "Target date", "Forecast date", "Status"])
        db.cell(r, 1).fill = PatternFill(fill_type=None)
        db.merge_cells(f"B{r}:C{r}")
        top_m = r + 1
        for k in range(len(miles)):
            r += 1
            i = 2 + k  # the row on the Milestones sheet
            _put(db, r, ["", f"=Milestones!A{i}", "", f"=Milestones!B{i}", f"=Milestones!C{i}", f"=Milestones!E{i}", f"=Milestones!D{i}"],
                 {5: DATE, 6: DATE})
            db.merge_cells(f"B{r}:C{r}")
        db.conditional_formatting.add(f"G{top_m}:G{r}", FormulaRule(formula=[f'$G{top_m}="Done"'], fill=PatternFill("solid", fgColor="E5F4E4"),
                                                                    font=Font(color="166534", bold=True)))
    if weeks and phases:  # two charts, fed by a small block of numbers to the right (outside the print area)
        grey = Font(name="Arial", size=9, color="8A94A3")
        db["K4"], db["K5"], db["L5"] = "Chart data – feeds the charts, no need to edit", "Last week with hours logged (#)", f"={last_logged}"
        for ref in ("K4", "K5", "L5"):
            db[ref].font = grey
        for col, name in ((11, "Week"), (12, "Planned (cumulative)"), (13, "Actual (cumulative)"), (15, "Phase"), (16, "Hours done"), (17, "Hours remaining")):
            db.cell(7, col, name).font = grey
        for i in range(len(weeks)):  # the actual line stops after the last logged week (#N/A is not drawn)
            for col, v in ((11, i + 1), (12, f"='Weekly Plan'!{cum}{first + i}"),
                           (13, f"=IF({i + 1}>$L$5,NA(),SUM('Hours Log'!$B$5:B{5 + i}))")):
                db.cell(8 + i, col, v).font = grey
        for k in range(len(phases)):
            for col, v in ((15, f"=B{top + k}"), (16, f"=H{top + k}"), (17, f"=MAX(0,G{top + k}-H{top + k})")):
                db.cell(8 + k, col, v).font = grey
        line = LineChart()
        line.title, line.y_axis.title, line.x_axis.title = "Study hours: plan vs actual (cumulative)", "Hours", "Week"
        line.add_data(Reference(db, min_col=12, max_col=13, min_row=7, max_row=7 + len(weeks)), titles_from_data=True)
        line.set_categories(Reference(db, min_col=11, min_row=8, max_row=7 + len(weeks)))
        line.series[0].graphicalProperties.line.solidFill = "9AA5B1"
        line.series[0].graphicalProperties.line.dashStyle = "dash"
        line.series[1].graphicalProperties.line.solidFill = NAVY
        bars = BarChart()
        bars.type, bars.grouping, bars.overlap, bars.title = "col", "stacked", 100, "Progress by phase (hours)"
        bars.add_data(Reference(db, min_col=16, max_col=17, min_row=7, max_row=7 + len(phases)), titles_from_data=True)
        bars.set_categories(Reference(db, min_col=15, min_row=8, max_row=7 + len(phases)))
        bars.series[0].graphicalProperties.solidFill, bars.series[1].graphicalProperties.solidFill = NAVY, "C9D3E0"
        for chart, anchor in ((line, f"B{r + 2}"), (bars, f"E{r + 2}")):
            chart.width, chart.height = 14, 7.5
            chart.x_axis.delete = chart.y_axis.delete = False  # newer openpyxl hides the axes unless told
            db.add_chart(chart, anchor)
        r += 18
    r += 2
    db[f"B{r}"] = "Sheets"
    db[f"B{r}"].font = Font(name="Arial", size=10, bold=True)
    for name in ("Weekly Plan", "Hours Log", "Reading", "Milestones", "Weekly Rhythm", "Resources", "CV & Interviews"):
        r += 1
        c = db[f"B{r}"]
        c.value, c.hyperlink = name, f"#'{name}'!A1"
        c.font = Font(name="Arial", size=10, color="1D4ED8", underline="single")
    db.print_area = f"A1:I{r}"

    # ------------------------------------------------ Hours Log
    hl = _sheet(wb, "Hours Log", [16, 15, 50])
    _title(hl, "Hours Log", "Enter the hours you actually studied each week. The weekly plan's status and forecast follow these numbers.")
    _back(hl, 5)
    _head(hl, 4, ["Week starting", "Hours studied", "Notes"])
    for i in range(log_rows):
        _put(hl, 5 + i, ["='Weekly Plan'!$B$1" if i == 0 else f"=A{4 + i}+7", None, None], {1: DATE})
        hl.cell(5 + i, 2).fill = PatternFill("solid", fgColor="FFF4CC")
    hl.freeze_panes = "A5"

    # ------------------------------------------------ Reading
    rd = _sheet(wb, "Reading", [8, 40, 9, 44, 12, 13, 30])
    books = list(dict.fromkeys(str(x.get("book", "")) for x in plan.get("reading") or []))
    _back(rd, 9)
    hr = len(books) + 3
    end = hr + max(len(plan.get("reading") or []), 1)
    for i, b in enumerate(books, 1):
        rd[f"B{i}"], rd[f"C{i}"] = b, f'=COUNTIFS(B${hr + 1}:B${end},B{i},A${hr + 1}:A${end},TRUE)&" of "&COUNTIF(B${hr + 1}:B${end},B{i})'
        rd[f"B{i}"].font = Font(name="Arial", size=10, bold=True)
    rd[f"B{len(books) + 1}"], rd[f"C{len(books) + 1}"] = "Total chapters read", f'=COUNTIF(A{hr + 1}:A{end},TRUE)&" of {len(plan.get("reading") or [])}"'
    rd[f"B{len(books) + 1}"].font = Font(name="Arial", size=10, bold=True)
    _head(rd, hr, ["Done", "Book", "Chapter", "Title", "Target week", "Week starts", "Notes"])
    tick = DataValidation(type="list", formula1='"TRUE,FALSE"')
    for i, x in enumerate(plan.get("reading") or [], hr + 1):
        _put(rd, i, [False, x.get("book", ""), x.get("chapter", ""), x.get("title", ""), x.get("week", ""),
                     f"=IFERROR(INDEX({W('Week starts (planned)')},MATCH(E{i},{W('Week')},0)),\"\")", x.get("notes", "")], {6: DATE})
        tick.add(f"A{i}")
        rd.cell(i, 1).fill = PatternFill("solid", fgColor="FFF4CC")
    if plan.get("reading"):  # an empty validation list makes Excel offer to "repair" the file
        rd.add_data_validation(tick)
    rd.freeze_panes = f"A{hr + 1}"

    # ------------------------------------------------ Milestones
    ms = _sheet(wb, "Milestones", [44, 16, 18, 14, 18])
    _head(ms, 1, ["Milestone", "Plan week (edit to move)", "Target date (planned)", "Status", "Forecast date"])
    _back(ms, 7)
    for i, m in enumerate(plan.get("milestones") or [], 2):
        _put(ms, i, [m.get("name", ""), m.get("week", ""),
                     f"=IFERROR(INDEX({W('Week starts (planned)')},MATCH(B{i},{W('Week')},0))+6,\"\")",
                     f"=IFERROR(IF(INDEX({W('Status (auto)')},MATCH(B{i},{W('Week')},0))=\"Done\",\"Done\",\"Upcoming\"),\"\")",
                     f"=IFERROR(INDEX({W('Week starts (forecast)')},MATCH(B{i},{W('Week')},0))+6,\"\")"], {3: DATE, 5: DATE})
        ms.cell(i, 2).fill = PatternFill("solid", fgColor="FFF4CC")
    ms.freeze_panes = "A2"
    ms.conditional_formatting.add("D2:D60", FormulaRule(formula=['$D2="Done"'], fill=PatternFill("solid", fgColor="E5F4E4"), font=Font(color="166534", bold=True)))

    # ------------------------------------------------ Weekly Rhythm
    rh = _sheet(wb, "Weekly Rhythm", [16, 12, 55, 45])
    _title(rh, f"Weekly Rhythm – about {hours} study hours a week", "A sample week. Swap days around freely; keep the total.")
    _back(rh, 6)
    _head(rh, 4, ["Day", "Study (hrs)", "Study session", "Work & life"])
    r = 4
    for r, x in enumerate(plan.get("rhythm") or [], 5):
        _put(rh, r, [x.get("day", ""), x.get("hours", 0), x.get("session", ""), x.get("life", "")])
    if plan.get("rhythm"):
        r += 1
        rh[f"A{r}"], rh[f"B{r}"] = "Total", f"=SUM(B5:B{r - 1})"
        rh[f"A{r}"].font = rh[f"B{r}"].font = Font(name="Arial", size=10, bold=True)
    if plan.get("ground_rules"):
        r += 2
        rh[f"A{r}"] = "Ground rules"
        rh[f"A{r}"].font = Font(name="Arial", size=11, bold=True, color=NAVY)
        for i, g in enumerate(plan["ground_rules"], 1):
            r += 1
            rh[f"A{r}"] = f"{i}. {g}"
            rh[f"A{r}"].font = BODY

    # ------------------------------------------------ Resources
    rs = _sheet(wb, "Resources", [14, 50, 24, 10, 36, 50, 40])
    _head(rs, 1, ["Track", "Resource", "Cost", "Weeks", "What it's for", "Link", "Second link"])
    _back(rs, 9)
    for i, x in enumerate(plan.get("resources") or [], 2):
        _put(rs, i, [x.get("track", ""), x.get("resource", ""), x.get("cost", ""), str(x.get("weeks", "")), x.get("what_for", ""),
                     x.get("link", ""), x.get("link2", "")])
        _link(rs.cell(i, 6), x.get("link"))
        _link(rs.cell(i, 7), x.get("link2"))
    rs.freeze_panes = "A2"

    # ------------------------------------------------ CV & Interviews
    cv = _sheet(wb, "CV & Interviews", [6, 90])
    _back(cv, 4)
    r = 1
    for key, title in (("resume_updates", "Add to your CV once it's true"), ("interview_ready", "How to talk about it in interviews")):
        r += 1
        cv[f"A{r}"] = title
        cv[f"A{r}"].font = Font(name="Arial", size=12, bold=True, color=NAVY)
        for s in plan.get(key) or []:
            r += 1
            cv[f"A{r}"], cv[f"B{r}"] = "☐", str(s)
            cv[f"B{r}"].font, cv[f"B{r}"].alignment = BODY, WRAP
            _fit(cv, r, ["", str(s)])
        r += 1
    fixes = [f for f in (review or {}).get("fixes") or [] if isinstance(f, dict)]
    if fixes:
        r += 1
        cv[f"A{r}"] = "CV fixes from your review"
        cv[f"A{r}"].font = Font(name="Arial", size=12, bold=True, color=NAVY)
    for f in fixes:
        r += 1
        cv[f"A{r}"], cv[f"B{r}"] = "☐", f"{f.get('issue', '')}: {f.get('suggestion', '')} ({f.get('why', '')})"
        cv[f"B{r}"].font, cv[f"B{r}"].alignment = BODY, WRAP

    for ws in wb.worksheets:
        ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.sheet_properties.tabColor = NAVY if ws.title in ("Dashboard", "Weekly Plan") else "9AA5B1"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
