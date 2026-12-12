"""Word exports: the interview study plan for one job, and the career learning plan."""
import datetime as dt
import io
import os
import re

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .diagram import alt_text, clean as clean_diagram, render as render_diagram
from .tasks import blocks

NAVY, BLUE, MUTED = RGBColor(0x0B, 0x12, 0x20), RGBColor(0x1E, 0x3A, 0x8A), RGBColor(0x55, 0x60, 0x70)
LABELS = {  # text, font colour, fill
    "core": ("CORE", "FFFFFF", "1D4ED8"), "nice": ("NICE TO HAVE", "1E3A8A", "DBEAFE"),
    "verified": ("✓ Quote found in your files", "166534", "DCFCE7"), "partial": ("≈ Partly matched", "9A3412", "FFEDD5"),
    "verified_more": ("✓ Quote found · add one example", "166534", "DCFCE7"), "not_found": ("! Not found: check it", "991B1B", "FEE2E2"), "needs_you": ("✎ Needs your story", "9A3412", "FFEDD5"),
}


# ---------------------------------------------------------------- small helpers
def _doc(title):
    d = Document()
    sec = d.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)  # A4
    sec.left_margin = sec.right_margin = Cm(2.0)
    sec.top_margin, sec.bottom_margin = Cm(1.8), Cm(1.8)
    st = d.styles
    st["Normal"].font.name, st["Normal"].font.size = "Calibri", Pt(10.5)
    st["Normal"].paragraph_format.space_after = Pt(4)
    st["Normal"].paragraph_format.line_spacing = 1.15
    for name, size, color in (("Title", 26, NAVY), ("Heading 1", 16, BLUE), ("Heading 2", 12.5, NAVY), ("Heading 3", 11, BLUE)):
        s = st[name]
        s.font.name, s.font.size, s.font.color.rgb, s.font.bold = "Calibri", Pt(size), color, True
        s.paragraph_format.space_before = Pt(14 if name == "Heading 1" else 10)
        s.paragraph_format.space_after = Pt(4)
        s.paragraph_format.keep_with_next = True
    for el in d.settings.element.iter(qn("w:compatSetting")):
        if el.get(qn("w:name")) == "compatibilityMode":
            el.set(qn("w:val"), "15")
    d.core_properties.title = title
    d.core_properties.author = "ApplyCrew"
    _footer(d, title)
    return d


def _footer(d, title):
    p = d.sections[0].footer.paragraphs[0]
    p.alignment = 2  # right
    r = p.add_run(f"{title}  ·  page ")
    r.font.size, r.font.color.rgb = Pt(8.5), MUTED
    for code in ("PAGE", None, "NUMPAGES"):
        if code is None:
            r = p.add_run(" of ")
            r.font.size, r.font.color.rgb = Pt(8.5), MUTED
            continue
        run = p.add_run()
        run.font.size, run.font.color.rgb = Pt(8.5), MUTED
        for tag, text in (("begin", None), (None, code), ("end", None)):
            if tag:
                el = OxmlElement("w:fldChar")
                el.set(qn("w:fldCharType"), tag)
            else:
                el = OxmlElement("w:instrText")
                el.set(qn("xml:space"), "preserve")
                el.text = text
            run._r.append(el)


def _field(p, kind, code=None):
    """One piece of a Word field: begin / separate / end, or the instruction text itself."""
    r = p.add_run()
    if code:
        el = OxmlElement("w:instrText")
        el.set(qn("xml:space"), "preserve")
        el.text = code
    else:
        el = OxmlElement("w:fldChar")
        el.set(qn("w:fldCharType"), kind)
    r._r.append(el)


def _running_header(d, text):
    """A header on every page but the cover, and a plain 'Page N' footer (the cover has neither)."""
    sec = d.sections[0]
    sec.different_first_page_header_footer = True
    p = sec.header.paragraphs[0]
    r = p.add_run(text)
    r.font.size, r.font.color.rgb = Pt(8.5), MUTED
    p = sec.footer.paragraphs[0]
    for r in list(p.runs):
        r._r.getparent().remove(r._r)  # drop the title footer _doc() added
    p.alignment = 2
    r = p.add_run("Page ")
    r.font.size, r.font.color.rgb = Pt(8.5), MUTED
    r = p.add_run()
    r.font.size, r.font.color.rgb = Pt(8.5), MUTED
    for kind, code in (("begin", None), (None, " PAGE "), ("separate", None)):
        _field(p, kind, code)
    p.add_run("1").font.size = Pt(8.5)
    _field(p, "end")


def _shade(el, fill):
    """Background colour on a run (rPr) or a table cell (tcPr)."""
    pr = el.get_or_add_rPr() if hasattr(el, "get_or_add_rPr") else el.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pr.append(shd)


def _label(p, key):
    text, fg, bg = LABELS[key]
    r = p.add_run(f" {text} ")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(8.5), RGBColor.from_string(fg)
    _shade(r._r, bg)
    p.add_run("  ")
    return r


def _hyperlink(p, text, url):
    if not re.match(r"(?i)^https?://", url or ""):
        p.add_run(text)
        return
    rid = p.part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    h = OxmlElement("w:hyperlink")
    h.set(qn("r:id"), rid)
    r = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    for tag, val in (("w:color", "1D4ED8"), ("w:u", "single")):
        e = OxmlElement(tag)
        e.set(qn("w:val"), val)
        rpr.append(e)
    r.append(rpr)
    t = OxmlElement("w:t")
    t.text = text
    t.set(qn("xml:space"), "preserve")
    r.append(t)
    h.append(r)
    p._p.append(h)


def _para(d, text="", bold_lead=None, italic=False, color=None, size=None, style=None):
    p = d.add_paragraph(style=style)
    if bold_lead:
        r = p.add_run(bold_lead + " ")
        r.bold = True
    _runs(p, text, italic=italic, color=color, size=size)
    return p


# Word rejects paragraph settings that are out of order (the order the file format defines)
_PPR = ("shd tabs suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd "
        "snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment textboxTightWrap "
        "outlineLvl divId cnfStyle rPr sectPr pPrChange").split()


def _after(tag):
    return [f"w:{t}" for t in _PPR[_PPR.index(tag) + 1:]]


def _runs(p, text, italic=False, color=None, size=None):
    """Adds text; any 'FILL IN: ...' part is highlighted so the owner can't miss it."""
    # bold markers hug their words; "x**2 + y**2" is code, not bold
    for part in re.split(r"(FILL IN:[^\n]*|(?<![\w)\]])\*\*(?=\S).+?(?<=\S)\*\*)", str(text or "")):
        if not part:
            continue
        bold = part.startswith("**") and part.endswith("**") and len(part) > 4
        r = p.add_run(part[2:-2] if bold else part.replace("`", ""))
        r.italic = italic
        if re.search("[\u0590-\u08ff]", part):  # Arabic and Hebrew read right to left
            r.font.rtl = True
            pr = p._p.get_or_add_pPr()
            if pr.find(qn("w:bidi")) is None:
                pr.insert_element_before(OxmlElement("w:bidi"), *_after("bidi"))
        if bold:
            r.bold = True
        if color:
            r.font.color.rgb = color
        if size:
            r.font.size = Pt(size)
        if part.startswith("FILL IN"):
            r.font.highlight_color = WD_COLOR_INDEX.YELLOW
            r.bold = True


def _box(d, text, fill="EEF2FF", bold_lead=None):
    t = d.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    c = t.cell(0, 0)
    _shade(c._tc, fill)
    p = c.paragraphs[0]
    p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(4)
    if bold_lead:
        r = p.add_run(bold_lead + " ")
        r.bold = True
    _runs(p, text)
    d.add_paragraph()


def _table(d, headers, rows, widths):
    t = d.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))  # header repeats on each page
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        _shade(c._tc, "1E3A8A")
        r = c.paragraphs[0].add_run(h)
        r.bold, r.font.size, r.font.color.rgb = True, Pt(9), RGBColor(0xFF, 0xFF, 0xFF)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            if isinstance(v, tuple):  # (label key,)
                _label(cells[i].paragraphs[0], v[0])
            else:
                r = cells[i].paragraphs[0].add_run(str(v))
                r.font.size = Pt(9)
    t.autofit = False  # Word and LibreOffice only keep column widths with autofit off and the grid set too
    for i, w in enumerate(widths):
        t.columns[i].width = Cm(w)
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Cm(w)
    d.add_paragraph()
    return t


def _diagram(d, spec):
    """A picture drawn from the agent's short spec; nothing at all when it can't be drawn well."""
    png = render_diagram(spec)
    if png:
        p = d.add_paragraph()
        p.alignment = 1
        p.paragraph_format.keep_together = True
        pic = p.add_run().add_picture(io.BytesIO(png), width=Cm(15))
        pic._inline.docPr.set("descr", alt_text(clean_diagram(spec)))  # what a screen reader says


def _bytes(d):
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- interview assessment (answer key)
TITLE_BLUE, H3_BLUE = RGBColor(0x1F, 0x3A, 0x5F), RGBColor(0x2E, 0x5C, 0x8A)


def _pshade(p, fill):
    pr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pr.insert_element_before(shd, *_after("shd"))


def _code(d, text):
    for line in text.split("\n") or [""]:
        p = d.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = pf.space_after = Pt(0)
        pf.line_spacing = 1.0
        pf.left_indent = Cm(0.3)
        _pshade(p, "F3F4F6")
        r = p.add_run(line or " ")
        r.font.name, r.font.size = "Consolas", Pt(8.5)
        r._r.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Consolas")
    d.add_paragraph().paragraph_format.space_after = Pt(0)


def _rich(d, text, lead=None):
    """Text with ```code``` blocks; the lead ('Model answer:') goes on its own line when the text starts with code."""
    first = True
    for kind, part in blocks(text):
        if kind == "code":
            if first and lead:
                _para(d, "", bold_lead=lead)
            _code(d, part)
        else:
            lines, i = part.split("\n"), 0
            while i < len(lines):
                line = lines[i].strip()
                if line.startswith("|") and i + 1 < len(lines) and re.match(r"^\|?\s*:?-{2,}", lines[i + 1].strip()):
                    j = i
                    while j < len(lines) and lines[j].strip().startswith("|"):
                        j += 1
                    cells = lambda r: [c.strip().replace("**", "")  # a | inside `code` stays in its cell  # noqa: E731
                                       for c in re.split(r"\|(?=(?:[^`]*`[^`]*`)*[^`]*$)", r.strip().strip("|"))]
                    head = cells(lines[i])
                    n = len(head)
                    if first and lead and i == 0:
                        _para(d, "", bold_lead=lead)
                    _table(d, head, [(cells(r) + [""] * n)[:n] for r in lines[i + 2:j]], [17.0 / n] * n)
                    i = j
                    continue
                lead_here = lead if first and i == 0 else None
                if m := re.match(r"#{1,4}\s+(.*)", line):
                    _para(d, "", bold_lead=m.group(1).replace("**", ""))
                elif (m := re.match(r"[-*•]\s+(.*)", line)) and not lead_here:
                    _runs(d.add_paragraph(style="List Bullet"), m.group(1))
                elif line or i == 0:
                    _para(d, line, bold_lead=lead_here)
                i += 1
        first = False
    if first and lead:
        _para(d, "", bold_lead=lead)


BOX, NO_BOX = "☑", "☐"  # ☑ ☐
ANGLE_FILL = {"verified": "ECFDF3", "verified_more": "ECFDF3", "partial": "FFF4E5", "not_found": "FEF2F2", "needs_you": "FFF4E5"}


def _cover(d, kicker, title, subtitle, owner):
    _para(d, kicker, color=MUTED, size=11)
    d.add_paragraph(title, style="Title")
    _para(d, subtitle, color=H3_BLUE, size=14)
    _para(d, f"Prepared {'for ' + owner + ' ' if owner else ''}· {dt.date.today():%d %B %Y} · ApplyCrew", color=MUTED, size=9.5)


def _progress(d, done, total, what):
    p = _para(d, "", bold_lead=f"Progress: {done} of {total} {what}.", color=MUTED)
    _runs(p, " Ticked in the app; tick the boxes here as you go on paper.", color=MUTED, size=9.5)


def _bullets(d, lines):
    for line in lines:
        p = d.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(3)
        _runs(p, str(line))


def _ticked(d, text, done, style=None, size=None):
    """A line that starts with a box to tick on paper: ☑ when ticked in the app."""
    p = d.add_paragraph(style=style)
    r = p.add_run((BOX if done else NO_BOX) + "  ")
    r.font.size, r.font.color.rgb = Pt(size or 12), RGBColor.from_string("15803D" if done else "556070")
    r.bold = False
    _runs(p, text, size=size)
    return p


def _label_line(d, text, color=H3_BLUE):
    p = d.add_paragraph()
    p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(8), Pt(2)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text.upper())
    r.bold, r.font.size, r.font.color.rgb = True, Pt(8.5), color
    return p


def _shaded_rich(d, text, fill):
    """Text (with code and tables) in a shaded box: a one-cell table, so it never splits from its own background."""
    t = d.add_table(rows=1, cols=1)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    c = t.cell(0, 0)
    _shade(c._tc, fill)
    c.width = Cm(17.0)
    first = c.paragraphs[0]
    for kind, part in blocks(str(text or "")):
        if kind == "code":
            for line in part.split("\n"):
                p = c.add_paragraph()
                p.paragraph_format.space_after = Pt(0)
                r = p.add_run(line or " ")
                r.font.name, r.font.size = "Consolas", Pt(8.5)
        else:
            for line in part.strip("\n").split("\n"):
                m = re.match(r"\s*[-*•]\s+(.*)", line)
                p = c.add_paragraph(style="List Bullet") if m else c.add_paragraph()
                p.paragraph_format.space_after = Pt(2)
                _runs(p, m.group(1) if m else line.strip())
    first._p.getparent().remove(first._p)
    d.add_paragraph().paragraph_format.space_after = Pt(2)


def questions_docx(q, j, owner="", ticks=None):
    ticks = ticks or {}
    d = _doc(f"{j['company']} · Interview study")
    st = d.styles
    st["Title"].font.size, st["Title"].font.color.rgb = Pt(28), TITLE_BLUE
    st["Heading 1"].font.size, st["Heading 1"].font.color.rgb = Pt(18), TITLE_BLUE
    st["Heading 2"].font.size, st["Heading 2"].font.color.rgb = Pt(12.5), H3_BLUE
    st["Heading 2"].paragraph_format.space_before = Pt(16)
    secs, c = q.get("sections") or [], q.get("counts") or {}
    every = [x for s in secs for x in s["questions"]]
    done = sum(1 for x in every if ticks.get(x.get("id")))
    d.sections[0].top_margin = d.sections[0].bottom_margin = Cm(2.0)
    _running_header(d, " · ".join(x for x in (j.get("company"), j.get("role")) if x) + " · Interview study")

    # page 1: what this is and how to use it
    _cover(d, " · ".join(x for x in (j["company"], q.get("team", "")) if x), j["role"] or "Interview preparation",
           "Interview study: technical questions with model answers", owner)
    if q.get("summary"):
        _box(d, q["summary"], fill="EEF2F7", bold_lead="What this interview will test:")
    _progress(d, done, len(every), "questions practised")
    d.add_heading("How to use this", level=1)
    _bullets(d, [f"Start with the **core** questions ({q.get('core', 0)} of {q.get('total', len(every))}): they map to what the job requires. "
                 "Nice-to-have ones only need the concept.",
                 "Read the question, answer it out loud, then check the model answer. Tick the box once you can answer without looking.",
                 "**Your angle** ties each answer to your own work. Boxes marked FILL IN need a real story from you"
                 + (f" ({c.get('needs_you', 0) + c.get('not_found', 0) + c.get('partial', 0) + c.get('verified_more', 0)} questions)." if c else "."),
                 "These are likely-style practice questions written from the job description, not the company's real ones. "
                 "Sources the AI cited are listed at the end: check what matters."])

    # page 2: every question, to tick off; it's the contents too
    d.add_page_break()
    d.add_heading("Practice tracker", level=1)
    rows, heads = [], []
    for s in secs:
        heads.append(len(rows))
        rows.append(("", f"{s.get('letter', '')}. {s.get('title', '')}", ""))
        rows += [(BOX if ticks.get(x.get("id")) else NO_BOX, f"{x.get('id', '')}. {x.get('title') or x.get('q', '')[:80]}",
                  {"core": "Core", "nice": "Nice to have", "mixed": "Core + nice"}.get(x.get("priority"), "")) for x in s["questions"]]
    t = _table(d, ["Done", "Question", "Priority"], rows, [1.4, 12.6, 3.0])
    for i in heads:
        for cell in t.rows[i + 1].cells:
            _shade(cell._tc, "EEF2F7")
            for r in cell.paragraphs[0].runs:
                r.bold = True
    for row in t.rows[1:]:
        row.cells[0].paragraphs[0].alignment = 1
        for r in row.cells[0].paragraphs[0].runs:
            r.font.size = Pt(12)

    for s in secs:
        d.add_page_break()
        d.add_heading(f"{s.get('letter', '')}. {s.get('title', '')}", level=1)
        for x in s["questions"]:
            h = d.add_heading(level=2)
            r = h.add_run((BOX if ticks.get(x.get("id")) else NO_BOX) + "  ")
            r.font.color.rgb = RGBColor.from_string("15803D" if ticks.get(x.get("id")) else "556070")
            h.add_run(f"{x.get('id', '')}. {x.get('title') or x.get('q', '')[:80]}")
            meta = [{"core": "Core", "nice": "Nice to have", "mixed": "Core + nice to have"}.get(x.get("priority"), "")]
            if x.get("jd"):
                meta.append("From the job description: " + x["jd"] + ("" if x.get("requirement_found") else " (not word for word)"))
            _para(d, " · ".join(m for m in meta if m), color=MUTED, size=8.5)
            _label_line(d, "Question")
            _rich(d, x.get("q", ""))
            if x.get("tests"):
                _para(d, x["tests"].replace("**", ""), bold_lead="What they check:", italic=True, color=MUTED, size=9.5)
            _label_line(d, "Model answer", color=RGBColor(0x15, 0x80, 0x3D))
            _rich(d, x.get("model_answer", ""))
            tb = x.get("table")
            if tb and tb["headers"]:
                n = len(tb["headers"])
                _table(d, [str(v) for v in tb["headers"]],
                       [[str(v) for v in (list(r) + [""] * n)[:n]] for r in tb["rows"] if isinstance(r, list)], [17.0 / n] * n)
            _diagram(d, x.get("diagram"))
            if x.get("learn_it"):
                _label_line(d, "Learn it")
                _shaded_rich(d, x["learn_it"], "F3F6FA")
            _label_line(d, "Your angle", color=RGBColor(0x9A, 0x34, 0x12) if x.get("check") in ("needs_you", "not_found", "partial") else H3_BLUE)
            _shaded_rich(d, x.get("your_angle", "") or "FILL IN: a real example from your work", ANGLE_FILL.get(x.get("check"), "FFF4E5"))
            found = [a for a in x.get("angle_sources") or [] if isinstance(a, dict)]
            if found or x.get("check_label"):
                p = d.add_paragraph()
                r = p.add_run(x.get("check_label", ""))
                r.bold, r.font.size, r.font.color.rgb = True, Pt(8.5), MUTED
                for i, a in enumerate(found):
                    where = (os.path.splitext(os.path.basename(a.get("found_in") or ""))[0]
                             if a.get("status") != "not_found" else "not found in your files")
                    last = i + 1 == len(found) or where != (os.path.splitext(os.path.basename(found[i + 1].get("found_in") or ""))[0]
                                                            if found[i + 1].get("status") != "not_found" else "not found in your files")
                    r = p.add_run(f"  “{a.get('quote', '')}”" + (f" ({where})" if last and where else ""))
                    r.italic, r.font.size, r.font.color.rgb = True, Pt(8.5), MUTED
            if x.get("references"):
                p = d.add_paragraph()
                r = p.add_run("Docs: ")
                r.bold, r.font.size = True, Pt(9)
                for i, ref in enumerate(x["references"]):
                    if i:
                        p.add_run(" · ")
                    _hyperlink(p, ref["title"], ref.get("url", ""))

    cs = q.get("case_study")
    if cs:
        d.add_page_break()
        d.add_heading(f"Case study: {cs.get('title', '')}", level=1)
        for key, title in (("brief", "The brief"), ("model_solution", "Model solution")):
            if cs.get(key):
                d.add_heading(title, level=2)
                _rich(d, cs[key])
        _diagram(d, cs.get("diagram"))
        if cs.get("strong_answer"):
            d.add_heading("What a strong answer shows", level=2)
            _bullets(d, cs["strong_answer"] if isinstance(cs["strong_answer"], list) else [cs["strong_answer"]])
        if cs.get("exercise"):
            d.add_heading("Take-home style exercise", level=2)
            _rich(d, cs["exercise"])

    if q.get("sources"):
        d.add_page_break()
        d.add_heading("Sources", level=1)
        _para(d, "Documentation cited in the model answers.", color=MUTED, size=9)
        last = None
        for ref in q["sources"]:
            if ref.get("section") != last:
                last = ref.get("section")
                d.add_heading(last or "General", level=2)
            p = d.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(0)
            _hyperlink(p, ref["title"], ref.get("url", ""))
            if ref.get("url"):
                r = p.add_run("  " + ref["url"])
                r.font.size, r.font.color.rgb = Pt(7.5), MUTED
    return _bytes(d)


def prep_docx(p, ticks=None, owner=""):
    """One interview's prep pack, in the order it's used: the cheat sheet, the checklist, the questions; background last."""
    ticks = ticks or {}
    from .tasks import tick_key
    d = _doc(f"{p['company']} · Interview prep")
    st = d.styles
    st["Title"].font.size, st["Title"].font.color.rgb = Pt(28), TITLE_BLUE
    st["Heading 1"].font.size, st["Heading 1"].font.color.rgb = Pt(16), TITLE_BLUE
    st["Heading 2"].font.size, st["Heading 2"].font.color.rgb = Pt(12), H3_BLUE
    _running_header(d, f"{p['company']} · {p['role']} · Interview prep")
    when = p.get("deadline_text") or p.get("deadline") or "no date yet"
    stage = (p.get("stage") or "").strip()
    _cover(d, " · ".join(x for x in ((stage[:1].upper() + stage[1:] + " interview") if stage else "Interview", when) if x),
           p["company"], p["role"] or "Interview prep", owner)
    if p.get("invitation"):
        _box(d, p["invitation"], fill="EEF2F7", bold_lead="The invitation:")
    items = [("c:", c) for c in p.get("logistics") or []] + [("q:", x["q"]) for x in p.get("likely_questions") or []]
    if items:
        _progress(d, sum(1 for k, t in items if ticks.get(k + tick_key(t))), len(items), "steps and questions done")

    if p.get("cheat_sheet"):
        d.add_heading("Cheat sheet: read 10 minutes before", level=1)
        _bullets(d, p["cheat_sheet"])
    if p.get("logistics"):
        d.add_heading("Checklist", level=1)
        for c in p["logistics"]:
            _ticked(d, c, ticks.get("c:" + tick_key(c))).paragraph_format.space_after = Pt(4)

    if p.get("likely_questions"):
        d.add_page_break()
        d.add_heading("Likely questions, with draft answers", level=1)
        _para(d, "Say each answer out loud, in your own words, then tick it.", color=MUTED, size=9.5)
        for x in p["likely_questions"]:
            h = d.add_heading(level=2)
            done = ticks.get("q:" + tick_key(x["q"]))
            r = h.add_run((BOX if done else NO_BOX) + "  ")
            r.font.color.rgb = RGBColor.from_string("15803D" if done else "556070")
            h.add_run(x["q"])
            if x.get("why"):
                _para(d, x["why"], bold_lead="Why they ask:", italic=True, color=MUTED, size=9.5)
            _shaded_rich(d, x.get("answer") or "FILL IN: your answer", "FFF4E5" if "FILL IN" in (x.get("answer") or "FILL IN") else "F3F6FA")
    if p.get("questions_to_ask"):
        d.add_heading("Questions to ask them", level=1)
        _bullets(d, p["questions_to_ask"])

    if p.get("brief") or p.get("fit"):
        d.add_page_break()
        d.add_heading("Background", level=1)
        if p.get("brief"):
            d.add_heading("The company", level=2)
            _bullets(d, p["brief"])
        if p.get("fit"):
            d.add_heading("You against the role", level=2)
            t = _table(d, ["They want", "You have"], [(f["req"], f["me"]) for f in p["fit"]], [6.0, 11.0])
            for row, f in zip(t.rows[1:], p["fit"]):
                for r in row.cells[0].paragraphs[0].runs:
                    r.bold = True
                if "Gap" in (f.get("me") or ""):
                    _shade(row.cells[1]._tc, "FFF4E5")
    if p.get("sources"):
        d.add_heading("Sources", level=2)
        for ref in p["sources"]:
            q = d.add_paragraph(style="List Bullet")
            _hyperlink(q, ref["title"] or ref["url"], ref.get("url", ""))
    return _bytes(d)




# ---------------------------------------------------------------- career learning plan
def plan_docx(plan, review=None, coach=None, answers=None, progress=None, owner=""):
    d = _doc("Career learning plan")
    d.add_paragraph("Career learning plan", style="Title")
    if plan.get("next_step"):
        _para(d, f"Next step: {plan['next_step']}", color=BLUE, size=14)
    _para(d, f"Prepared {'for ' + owner + ' ' if owner else ''}on {dt.date.today():%d %B %Y} by ApplyCrew", color=MUTED, size=9.5)
    if plan.get("goal"):
        _box(d, plan["goal"], bold_lead="Goal:")

    d.add_heading("Where you are", level=1)
    if review:
        _para(d, f"{review.get('score', '')}/100. {review.get('summary', '')}", bold_lead="CV review:")
        for s in review.get("strengths") or []:
            _para(d, s, style="List Bullet")
    if plan.get("where_you_are"):
        _para(d, plan["where_you_are"])
    if plan.get("why_this_step"):
        d.add_heading("Why this next step", level=1)
        _para(d, plan["why_this_step"])

    qs = (coach or {}).get("questions") or []
    given = (answers or {}).get("answers") or {}
    if qs and given:
        d.add_heading("What you told your coach", level=1)
        _table(d, ["Question", "Your answer"], [(x.get("q", ""), given.get(x.get("id"), "")) for x in qs if isinstance(x, dict)], [9.0, 8.2])

    gaps = [g for g in plan.get("gaps") or [] if isinstance(g, dict)]
    if gaps:
        d.add_heading("Skills to build", level=1)
        _table(d, ["Skill", "Priority", "Asked in", "Level needed", "You have"],
               [(g.get("skill", ""), ("core" if str(g.get("priority", "core")).startswith("core") else "nice",),
                 f"{g.get('seen_in', '')} jobs", g.get("needed", ""), g.get("you_have", "")) for g in gaps], [3.2, 2.6, 1.8, 4.6, 5.0])

    if plan.get("phases"):
        d.add_heading("Phases", level=1)
        _table(d, ["Phase", "What you'll be able to do", "Weeks", "Hours"],
               [(ph.get("name", ""), ph.get("outcome", ""), _weeks_of(plan, ph.get("name")),
                 f"{sum(w['target'] for w in plan['weeks'] if w.get('phase') == ph.get('name')):g}") for ph in plan["phases"]],
               [4.0, 9.0, 2.2, 2.0])
    if plan.get("milestones"):
        d.add_heading("Milestones", level=1)
        _table(d, ["Milestone", "Plan week"], [(m.get("name", ""), m.get("week", "")) for m in plan["milestones"]], [13.0, 4.2])

    d.add_heading("Week by week", level=1)
    _para(d, "The full tracker, with dates that move when you log your hours, is in the Excel download.", color=MUTED, size=9)
    done = progress or {}
    for w in plan.get("weeks") or []:
        if not isinstance(w, dict):
            continue
        d.add_heading(f"Week {w.get('week', '')} · {w.get('focus', '')}", level=2)
        meta = [x for x in (w.get("phase"), f"{w.get('target', 0):g} h" if w.get("target") else "") if x]
        if meta:
            _para(d, " · ".join(meta), color=MUTED, size=9)
        if w.get("why"):
            _para(d, w["why"], italic=True, color=MUTED)
        if w.get("done_when"):
            _para(d, w["done_when"], bold_lead="Done when:")
        for name, what in (w.get("tracks") or {}).items():
            if what and what.strip() not in ("—", "-"):
                _para(d, str(what), bold_lead=f"{name}:")
        if w.get("reading") and str(w["reading"]).strip() not in ("—", "-"):
            _para(d, str(w["reading"]), bold_lead="Reading:")
        for i, t in enumerate(w.get("tasks") or [], 1):
            if not isinstance(t, dict):
                continue
            p = d.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.4)
            box = "☑" if done.get(f"{w.get('week')}-{i}") else "☐"
            r = p.add_run(f"{box}  {t.get('title', '')}")
            r.bold = True
            p.add_run(f"  {t.get('detail', '')}" + (f" · about {t['hours']} h" if t.get("hours") else ""))
            res = t.get("resource") or {}
            if res.get("title"):
                p.add_run("  ")
                _hyperlink(p, res["title"], res.get("url", ""))
        if w.get("proof"):
            _para(d, w["proof"], bold_lead="By the end of the week, you can show:")

    for key, title in (("resume_updates", "Add to your CV once it's true"), ("interview_ready", "Talking about it in interviews")):
        if plan.get(key):
            d.add_heading(title, level=1)
            for s in plan[key]:
                _para(d, s, style="List Bullet")
    if review and review.get("fixes"):
        d.add_heading("CV fixes from your review", level=1)
        for f in review["fixes"]:
            if isinstance(f, dict):
                _para(d, f"{f.get('suggestion', '')} ({f.get('why', '')})", bold_lead=f"{f.get('issue', '')}:", style="List Bullet")
    return _bytes(d)


def _weeks_of(plan, phase):
    ws = [w.get("week") for w in plan.get("weeks") or [] if w.get("phase") == phase]
    return f"{ws[0]}–{ws[-1]}" if len(ws) > 1 else str(ws[0]) if ws else ""
