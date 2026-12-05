"""Word exports: the interview study plan for one job, and the career learning plan."""
import datetime as dt
import io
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


def _update_fields_on_open(d):
    st = d.settings.element
    el = OxmlElement("w:updateFields")
    el.set(qn("w:val"), "true")
    st.insert_element_before(el, "w:hdrShapeDefaults", "w:footnotePr", "w:endnotePr", "w:compat", "w:docVars", "w:rsids", "m:mathPr",
                             "w:attachedSchema", "w:themeFontLang", "w:clrSchemeMapping", "w:doNotIncludeSubdocsInStats",
                             "w:doNotAutoCompressPictures", "w:forceUpgrade", "w:captions", "w:readModeInkLockDown",
                             "w:smartTagType", "sl:schemaLibrary", "w:shapeDefaults", "w:doNotEmbedSmartTags", "w:decimalSymbol",
                             "w:listSeparator")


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
TAGS = {"core": ("E5F4E4", "166534"), "nice": ("F9EEDA", "8A5A00"), "mixed": ("E7F1FB", "1E4E8C")}
TAG_MEANING = {"core": "Maps to a required skill or a named responsibility. Must answer well.",
               "nice": "Maps to a desirable skill or an 'advantage' line. Concept level is enough.",
               "mixed": "Mixes both; required parts first."}
TITLE_BLUE, H3_BLUE = RGBColor(0x1F, 0x3A, 0x5F), RGBColor(0x2E, 0x5C, 0x8A)


def _pshade(p, fill):
    pr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pr.insert_element_before(shd, *_after("shd"))


def _tag(d, x):
    fill, fg = TAGS[x["priority"]]
    p = d.add_paragraph()
    p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(2), Pt(6)
    _pshade(p, fill)
    r = p.add_run(x["tag"])
    r.bold, r.font.size, r.font.color.rgb = True, Pt(9), RGBColor.from_string(fg)
    jd = x.get("jd", "") + ("" if x.get("requirement_found") else " (not word for word in the job description)")
    bits = ([f"JD: {jd}"] if x.get("jd") else []) + [f"Verified: {x.get('verified_by', '')}"]
    r = p.add_run("  ·  " + "  ·  ".join(bits))
    r.font.size, r.font.color.rgb = Pt(9), RGBColor.from_string(fg)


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


def questions_docx(q, j, owner=""):
    d = _doc(f"{j['company']} · Technical assessment")
    st = d.styles
    st["Title"].font.size, st["Title"].font.color.rgb = Pt(28), TITLE_BLUE
    st["Heading 1"].font.color.rgb = TITLE_BLUE
    st["Heading 2"].font.size, st["Heading 2"].font.color.rgb = Pt(16), TITLE_BLUE
    st["Heading 3"].font.size, st["Heading 3"].font.color.rgb = Pt(12.5), H3_BLUE
    secs, total = q.get("sections") or [], q.get("total", 0)
    c = q.get("counts") or {}
    d.sections[0].top_margin = d.sections[0].bottom_margin = Cm(2.0)
    _running_header(d, " ".join(x for x in (j.get("company"), j.get("role")) if x) + " · Technical assessment")

    _para(d, " · ".join(x for x in (j["company"], q.get("team", "")) if x), color=MUTED, size=11)
    d.add_paragraph(j["role"] or "Interview preparation", style="Title")
    _para(d, "Technical Assessment with Answer Key", color=H3_BLUE, size=14)
    _para(d, f"{total} questions · {q.get('core', 0)} core · Documentation cited by your AI agent · "
             f"Your-angle quotes checked against your files", color=MUTED, size=9.5)
    _para(d, f"Prepared {'for ' + owner + ' ' if owner else ''}· {dt.date.today():%d %B %Y} · ApplyCrew", color=MUTED, size=9.5)
    if q.get("summary"):
        _box(d, q["summary"], fill="EEF2F7", bold_lead="What this interview will test:")

    d.add_heading("How to read this", level=1)
    for key in ("core", "nice", "mixed"):
        p = d.add_paragraph()
        fill, fg = TAGS[key]
        _pshade(p, fill)
        r = p.add_run(PRIORITY_TXT[key] + "  ")
        r.bold, r.font.size, r.font.color.rgb = True, Pt(9), RGBColor.from_string(fg)
        r = p.add_run(TAG_MEANING[key])
        r.font.size, r.font.color.rgb = Pt(9), RGBColor.from_string(fg)
    _para(d, "Each question: Q (the scenario) · Tests (what they check) · Model answer · Learn it (the concept) · "
             "Your angle (how to tie it to your own experience). \u201cVerified\u201d names the documentation the AI cited for "
             "the model answer. ApplyCrew can't open those pages, so confirm what matters.", size=9.5)
    p = d.add_paragraph("Quotes under Your angle are checked against your CV and profile; the claim itself is yours to confirm:  ")
    for key in ("verified", "verified_more", "partial", "not_found", "needs_you"):
        _label(p, key)
    _para(d, f"At a glance: {c.get('verified', 0)} quotes found · {c.get('partial', 0)} partly matched · {c.get('not_found', 0)} not found · "
             f"{c.get('needs_you', 0)} need your story · {c.get('verified_more', 0)} found, add one example.", color=MUTED, size=9)
    _para(d, "Questions are likely-style practice questions written from the job description, not the company's actual interview questions.",
          italic=True, color=MUTED, size=9)

    # A real Word contents field (Heading 2 and 3) with page numbers. The list inside it is a stand-in for viewers that
    # don't refresh fields; Word asks to update fields on opening and then fills in the page numbers.
    d.add_heading("Contents", level=1)
    entries = []
    for s in secs:
        entries.append((0, f"Section {s.get('letter', '')} — {s.get('title', '')}", None))
        entries += [(1, f"{x.get('id', '')}. {x.get('title') or x.get('q', '')[:80]}", x) for x in s["questions"]]
    if q.get("case_study"):
        entries.append((0, "Case study: " + str(q["case_study"].get("title", "")), None))
    if q.get("sources"):
        entries.append((0, "Sources", None))
    for i, (lvl, text, x) in enumerate(entries):
        p = d.add_paragraph()
        p.paragraph_format.left_indent, p.paragraph_format.space_after = Cm(0.6 * lvl), Pt(0 if lvl else 1)
        if i == 0:
            _field(p, "begin")
            _field(p, None, ' TOC \\o "2-3" \\h \\z \\u ')
            _field(p, "separate")
        r = p.add_run(text)
        r.bold, r.font.size = not lvl, Pt(9 if lvl else 10.5)
        if x:
            r = p.add_run(f"   {x['tag']}")
            r.font.size, r.font.color.rgb = Pt(7.5), RGBColor.from_string(TAGS[x["priority"]][1])
        if i == len(entries) - 1:
            _field(p, "end")
    _update_fields_on_open(d)

    for s in secs:
        d.add_page_break()
        d.add_heading(f"Section {s.get('letter', '')} — {s.get('title', '')}", level=2)
        for x in s["questions"]:
            d.add_heading(f"{x.get('id', '')}. {x.get('title') or x.get('q', '')[:80]}", level=3)
            _tag(d, x)
            _rich(d, x.get("q", ""), "Q:")
            if x.get("tests"):
                _para(d, x["tests"], bold_lead="Tests:", italic=True, color=MUTED)
            _rich(d, x.get("model_answer", ""), "Model answer:")
            t = x.get("table")
            if t and t["headers"]:
                n = len(t["headers"])
                rows = [[str(v) for v in (list(r) + [""] * n)[:n]] for r in t["rows"] if isinstance(r, list)]
                _table(d, [str(h) for h in t["headers"]], rows, [17.0 / n] * n)
            _diagram(d, x.get("diagram"))
            if x.get("learn_it"):
                _rich(d, x["learn_it"], "Learn it:")
            _para(d, x.get("your_angle", "") or "FILL IN: a real example from your work", bold_lead="Your angle:")
            p = d.add_paragraph()
            _label(p, x.get("check", "not_found"))
            for a in x.get("angle_sources") or []:
                where = a.get("found_in") if a.get("status") != "not_found" else "NOT found in your files"
                r = p.add_run(f"\u201c{a.get('quote', '')}\u201d ({where})  ")
                r.italic, r.font.size, r.font.color.rgb = True, Pt(8.5), MUTED
            if x.get("references"):
                p = d.add_paragraph()
                p.add_run("Docs: ").bold = True
                for i, ref in enumerate(x["references"]):
                    if i:
                        p.add_run(" · ")
                    _hyperlink(p, ref["title"], ref.get("url", ""))

    cs = q.get("case_study")
    if cs:
        d.add_page_break()
        d.add_heading(f"Case study: {cs.get('title', '')}", level=2)
        for key, title in (("brief", "The brief"), ("model_solution", "Model solution")):
            if cs.get(key):
                d.add_heading(title, level=3)
                _rich(d, cs[key])
        _diagram(d, cs.get("diagram"))
        if cs.get("strong_answer"):
            d.add_heading("What a strong answer shows", level=3)
            for line in cs["strong_answer"] if isinstance(cs["strong_answer"], list) else [cs["strong_answer"]]:
                _para(d, str(line), style="List Bullet")
        if cs.get("exercise"):
            d.add_heading("Take-home style exercise", level=3)
            _rich(d, cs["exercise"])

    if q.get("sources"):
        d.add_page_break()
        d.add_heading("Sources", level=2)
        _para(d, "Documentation cited in the model answers.", color=MUTED, size=9)
        last = None
        for ref in q["sources"]:
            if ref.get("section") != last:
                last = ref.get("section")
                p = d.add_paragraph()
                r = p.add_run(last or "General")
                r.bold, r.font.size = True, Pt(9.5)
            p = d.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(0)
            _hyperlink(p, ref["title"], ref.get("url", ""))
            if ref.get("url"):
                r = p.add_run("  " + ref["url"])
                r.font.size, r.font.color.rgb = Pt(7.5), MUTED
    return _bytes(d)


PRIORITY_TXT = {"core": "CORE", "nice": "NICE-TO-HAVE", "mixed": "CORE + NICE-TO-HAVE"}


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
