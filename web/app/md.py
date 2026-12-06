"""A small, safe markdown subset for text the agent writes (reports, model answers). Everything is HTML-escaped
first; only headings, lists, tables, ```code```, `code` and **bold** become tags. Job-page text can't inject HTML."""
import html
import re

from markupsafe import Markup


def _inline(escaped):
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    return re.sub(r"(FILL IN:.*)$", r'<mark class="fill">\1</mark>', t)  # the owner must add something here


def _cells(row):
    return [c.strip() for c in re.split(r"\|(?=(?:[^`]*`[^`]*`)*[^`]*$)", row.strip().strip("|"))]  # a | inside `code` stays


def md(text):
    lines, out, i, lst = str(text or "").replace("\r", "").split("\n"), [], 0, None

    def close():
        nonlocal lst
        if lst:
            out.append(f"</{lst}>")
            lst = None

    while i < len(lines):
        s = lines[i].strip()
        if s.startswith("```"):
            close()
            j, code = i + 1, []
            while j < len(lines) and not lines[j].strip().startswith("```"):
                code.append(lines[j])
                j += 1
            out.append(f'<pre class="code">{html.escape(chr(10).join(code))}</pre>')
            i = j + 1
            continue
        if s.startswith("|") and i + 1 < len(lines) and re.match(r"^\|?\s*:?-{2,}", lines[i + 1].strip()):
            close()
            j = i
            while j < len(lines) and lines[j].strip().startswith("|"):
                j += 1
            head, body = _cells(lines[i]), [_cells(r) for r in lines[i + 2:j]]
            cell = lambda c, tag: f"<{tag}>{_inline(html.escape(c))}</{tag}>"  # noqa: E731
            out.append('<div class="scroll"><table class="md"><thead><tr>' + "".join(cell(c, "th") for c in head) + "</tr></thead><tbody>" +
                       "".join("<tr>" + "".join(cell(c, "td") for c in r) + "</tr>" for r in body) + "</tbody></table></div>")
            i = j
            continue
        if re.fullmatch(r"(-{3,}|\*{3,})", s):
            close()
            out.append("<hr>")
        elif m := re.match(r"(#{1,4})\s+(.*)", s):
            close()
            n = min(len(m.group(1)) + 1, 4)
            out.append(f"<h{n}>{_inline(html.escape(m.group(2)))}</h{n}>")
        elif m := re.match(r"([-*•]|\d+[.)])\s+(.*)", s):
            kind = "ol" if m.group(1)[0].isdigit() else "ul"
            if lst != kind:
                close()
                n = int(m.group(1)[:-1]) if kind == "ol" else 1  # "2." after a code block goes on from 2
                out.append(f'<ol start="{n}">' if n > 1 else f"<{kind}>")
                lst = kind
            out.append(f"<li>{_inline(html.escape(m.group(2)))}</li>")
        else:
            close()
            if s:
                out.append(f"<p>{_inline(html.escape(s))}</p>")
        i += 1
    close()
    return Markup("".join(out))


if __name__ == "__main__":  # self-check: python -m app.md
    h = md("# T\n- a **b**\n- <script>x</script>\n\n| Q | A |\n|---|---|\n| **<b>i</b>** | `c<` |\n```sql\nSELECT '<x>';\n```\n1. one")
    assert "<h2>T</h2>" in h and "<li>a <strong>b</strong></li>" in h and "<script>" not in h and "&lt;script&gt;" in h
    assert "<th>Q</th>" in h and "<td><strong>&lt;b&gt;i&lt;/b&gt;</strong></td>" in h and "<code>c&lt;</code>" in h
    assert "SELECT &#x27;&lt;x&gt;&#x27;;" in h and "<ol><li>one</li></ol>" in h
    assert md("**<img src=x onerror=1>**") == "<p><strong>&lt;img src=x onerror=1&gt;</strong></p>"
    assert '<ol start="2"><li>b</li></ol>' in md("1. a\n```\nx\n```\n2. b")
    print("md ok")
