"""Simple box diagrams for the assessment pack, drawn from a short spec the AI agent writes:
  flow: 2 to 8 steps, left to right and back again, arrows between them (a pipeline, a process)
  star: the first label in the middle, the others around it (a fact table and its dimensions)
Anything we can't draw well (right-to-left text, no font, a bad spec) gives no diagram, never a broken one."""
import io
import math
import re

FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-{}.ttf"  # fonts-liberation is installed in the image
RTL = re.compile("[֐-ࣿ]")
INK, FILL, LINE, MID = (11, 18, 32), (219, 234, 254), (30, 58, 138), (85, 96, 112)


def _text(v):
    return " ".join(re.sub(r"[^\x20-퟿-�]", "", str(v)).split())


def clean(d):
    """The spec made safe: {"kind", "title", "nodes"}, or None when it can't be drawn."""
    nodes = d.get("nodes") if isinstance(d, dict) else None
    if not isinstance(nodes, list) or not all(isinstance(n, (str, int, float)) for n in nodes):
        return None
    nodes = [_text(n) for n in nodes]
    if not 2 <= len(nodes) <= 8 or any(not n or len(n) > 40 for n in nodes):
        return None
    return {"kind": "star" if str(d.get("kind", "")).lower() == "star" else "flow", "title": _text(d.get("title") or "")[:80], "nodes": nodes}


def alt_text(spec):
    n = spec["nodes"]
    body = " → ".join(n) if spec["kind"] == "flow" else f"{n[0]}, connected to {', '.join(n[1:])}"
    return (spec["title"] + ": " if spec["title"] else "Diagram: ") + body


def _lines(draw, text, font, width, most=3):
    out, cur = [], ""
    for word in text.split():
        while draw.textlength(word, font=font) > width:  # one very long word: cut it where it fits
            k = max(1, next((i for i in range(len(word), 0, -1) if draw.textlength(word[:i], font=font) <= width), 1))
            if cur:
                out.append(cur)
                cur = ""
            out.append(word[:k])
            word = word[k:]
        t = f"{cur} {word}".strip()
        if draw.textlength(t, font=font) <= width:
            cur = t
        else:
            out.append(cur)
            cur = word
    out.append(cur)
    return [x for x in out if x][:most]


def _box(draw, font, cx, cy, w, h, text, strong=False):
    draw.rounded_rectangle((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), radius=22, fill=LINE if strong else FILL, outline=LINE, width=5)
    lines = _lines(draw, text, font, w - 44)
    top = cy - len(lines) * 38 / 2
    for i, line in enumerate(lines):
        draw.text((cx, top + i * 38 + 19), line, font=font, fill=(255, 255, 255) if strong else INK, anchor="mm")


def _arrow(draw, a, b, head=26):
    (x1, y1), (x2, y2) = a, b
    ang = math.atan2(y2 - y1, x2 - x1)
    draw.line((x1, y1, x2 - head * 0.8 * math.cos(ang), y2 - head * 0.8 * math.sin(ang)), fill=MID, width=7)
    draw.polygon([(x2, y2), (x2 - head * math.cos(ang - 0.4), y2 - head * math.sin(ang - 0.4)),
                  (x2 - head * math.cos(ang + 0.4), y2 - head * math.sin(ang + 0.4))], fill=MID)


def render(spec):
    """A PNG (bytes) of the diagram, or None."""
    spec = clean(spec)
    if not spec or RTL.search(" ".join([spec["title"]] + spec["nodes"])):
        return None
    try:
        from PIL import Image, ImageDraw, ImageFont
        font, bold = ImageFont.truetype(FONT.format("Regular"), 30), ImageFont.truetype(FONT.format("Bold"), 34)
    except (ImportError, OSError):
        return None
    nodes, W, top = spec["nodes"], 2000, 40 + (80 if spec["title"] else 0)
    if spec["kind"] == "flow":
        bw, bh, gap, per = 520, 150, 115, 3
        rows = -(-len(nodes) // per)
        H = top + rows * bh + (rows - 1) * gap + 50
        side = (W - per * bw - (per - 1) * gap) / 2
        pos = []
        for i in range(len(nodes)):  # the second row runs right to left, so every arrow is a straight line
            r, k = divmod(i, per)
            slot = k if r % 2 == 0 else per - 1 - k
            pos.append((side + bw / 2 + slot * (bw + gap), top + bh / 2 + r * (bh + gap)))
    else:
        bw, bh, H = 520, 150, 1280
        k = len(nodes) - 1
        cx, cy = W / 2, top + (H - top) / 2 - 20
        pos = [(cx, cy)] + [(cx + 650 * math.cos(-math.pi / 2 + 2 * math.pi * i / k), cy + 410 * math.sin(-math.pi / 2 + 2 * math.pi * i / k))
                            for i in range(k)]
    img = Image.new("RGB", (W, int(H)), "white")
    draw = ImageDraw.Draw(img)
    if spec["title"]:
        draw.text((W / 2, 60), spec["title"], font=bold, fill=LINE, anchor="mm")
    if spec["kind"] == "flow":
        for (x1, y1), (x2, y2) in zip(pos, pos[1:]):
            if y1 == y2:
                s = 1 if x2 > x1 else -1
                _arrow(draw, (x1 + s * bw / 2, y1), (x2 - s * bw / 2, y2))
            else:
                _arrow(draw, (x1, y1 + bh / 2), (x2, y2 - bh / 2))
    else:
        for x, y in pos[1:]:
            draw.line((pos[0][0], pos[0][1], x, y), fill=MID, width=6)
    for i, (x, y) in enumerate(pos):
        _box(draw, font, x, y, bw if spec["kind"] == "flow" or i == 0 else 460, bh if spec["kind"] == "flow" or i == 0 else 130, nodes[i],
             strong=spec["kind"] == "star" and i == 0)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
