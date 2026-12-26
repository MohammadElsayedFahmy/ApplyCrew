"""The mailroom: the only part of ApplyCrew that holds the email password or opens what strangers send.

It runs in its own container (docker-compose.yml, service "mailroom"), apart from the app, the crew, your files and the
browser. Every few minutes it reads the mailbox, checks every email whose subject names the app, and leaves the result in
the shared /mail folder: accepted emails in inbox/, failed ones in quarantine/ (never processed), and an audit line for
every check. It sends only what the app puts in outbox/, and only to the owner, or to someone who already wrote in and
passed every check. Email text and files are data: nothing in them is ever run or obeyed here.

  python -m app.mailroom            the loop (the container's command)
  python -I mailroom.py --read NAME FILE   check and read one file (run in a child process with tight limits)
"""
import datetime as dt
import email
import email.message
import email.policy
import email.utils
import hashlib
import html
import imaplib
import io
import ipaddress
import json
import os
import re
import smtplib
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
import zipfile

MAIL = os.environ.get("MAIL_DIR", "/mail")
ADDRESS = os.environ.get("MAIL_ADDRESS", "").strip().lower()
OWNER = (os.environ.get("OWNER_ADDRESS") or ADDRESS).strip().lower()
TEST_ONLY = os.environ.get("MAIL_TEST_ONLY", "1") != "0"  # until the owner switches it off, mail meant for others goes to the owner
# the owner's own other addresses, which get real mail even in test mode (to try invitations and replies end to end)
TEST_ALLOW = {a.strip().lower() for a in os.environ.get("MAIL_TEST_ALLOW", "").split(",") if "@" in a}
CLAMD = (os.environ.get("CLAMD_HOST", "clamav"), int(os.environ.get("CLAMD_PORT", "3310")))
EVERY = int(os.environ.get("MAIL_EVERY", "300"))
READER = os.environ.get("READER_DIR", "")  # the reader container's drop folder; without it, files are read in a local child process
SUBJECT = re.compile(r"^(?:(?:re|fwd?|aw|tr|sv|rv)\s*:\s*)*\W*(?:applycrew|applycrew)\b", re.I)
MAX_FILE, MAX_FRIENDS_A_DAY, MAX_PER_SENDER, MAX_SENT_PER_RECIPIENT = 10 * 1024 * 1024, 5, 10, 20
PDF_BAD = {"/JavaScript": "JavaScript", "/JS": "JavaScript", "/Launch": "a program launcher", "/EmbeddedFile": "an embedded file",
           "/EmbeddedFiles": "embedded files", "/RichMedia": "embedded media", "/XFA": "an XFA form", "/SubmitForm": "a form that sends data",
           "/ImportData": "a data import", "/GoToR": "a link to another file", "/GoToE": "a link to an embedded file"}
EICAR_HINT = "FOUND"


# ---------------------------------------------------------------- small helpers
def now():
    return dt.datetime.now(dt.timezone.utc)


def path(*p):
    return os.path.join(MAIL, *p)


def load(name, default):
    try:
        with open(path(name), encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, type(default)) else default
    except (OSError, ValueError):
        return default


def save(name, data):
    p = path(name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(p), prefix=".tmp-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)


def audit(msg_id, sender, step, result, detail=""):
    line = json.dumps({"at": now().isoformat(timespec="seconds"), "msg": msg_id, "from": sender, "step": step, "result": result,
                       "detail": str(detail)[:300]}, ensure_ascii=False)
    fd = os.open(path("audit.jsonl"), os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def addr(header):
    return (email.utils.parseaddr(str(header or ""))[1] or "").strip().lower()


def subject_ok(s):
    return bool(SUBJECT.match(re.sub(r"\s+", " ", str(s or "")).strip()))


# ---------------------------------------------------------------- is the sender who they say they are?
def authentication(msg):
    """SPF, DKIM and DMARC as Gmail's own server recorded them on arrival. Only the topmost Authentication-Results from
    mx.google.com counts: a sender can write their own such headers, but Gmail adds its one above everything they sent."""
    res = {"spf": "none", "dkim": "none", "dmarc": "none", "from_domain": ""}
    for h in msg.get_all("Authentication-Results") or []:
        h = re.sub(r"\s+", " ", str(h))
        while re.search(r"\([^()]*\)", h):  # comments, such as an ARC summary "(i=1 spf=pass ...)", aren't results
            h = re.sub(r"\([^()]*\)", " ", h)
        parts = [p.strip() for p in h.split(";")]
        if parts[0].lower() != "mx.google.com":
            break  # the topmost header isn't Gmail's: don't look further down, where a sender's own headers sit
        for p in parts[1:]:
            m = re.match(r"(spf|dkim|dmarc)\s*=\s*(\w+)", p, re.I)
            if m and (res[m[1].lower()] == "none" or (m[1].lower() == "dkim" and m[2].lower() == "pass")):
                res[m[1].lower()] = m[2].lower()  # the first result counts; for DKIM, any passing signature (DMARC ties it to the sender)
            if m and m[1].lower() == "dmarc":
                f = re.search(r"\bheader\.from\s*=\s*([^\s;]+)", p, re.I)
                res["from_domain"] = (f.group(1) if f else "").lower()
        break
    return res


def genuine(msg):
    a = authentication(msg)
    sender = addr(msg["From"])
    if not all(a[k] == "pass" for k in ("spf", "dkim", "dmarc")):
        return False, "the sender couldn't be verified (SPF {spf}, DKIM {dkim}, DMARC {dmarc})".format(**a)
    if sender.rsplit("@", 1)[-1] != a["from_domain"]:
        return False, "the verified domain doesn't match the sender's address"
    return True, ""


# ---------------------------------------------------------------- files
def clamd_scan(data):
    """(clean, verdict). Any trouble reaching the scanner is "not clean": nothing goes through unscanned."""
    try:
        with socket.create_connection(CLAMD, timeout=60) as s:
            s.sendall(b"zINSTREAM\0")
            for i in range(0, len(data), 65536):
                chunk = data[i:i + 65536]
                s.sendall(struct.pack("!L", len(chunk)) + chunk)
            s.sendall(struct.pack("!L", 0))
            reply = b""
            while not reply.endswith(b"\0"):
                c = s.recv(4096)
                if not c:
                    break
                reply += c
    except OSError as e:
        return None, f"the virus scanner isn't reachable ({e.__class__.__name__})"
    verdict = reply.decode("utf-8", "replace").strip("\0").strip()
    return verdict.endswith(" OK"), verdict


def file_kind(name, data):
    """'pdf', 'docx', 'image' (a JPG or PNG photo), or None for a type that isn't accepted. Raises ValueError when the
    content contradicts the name."""
    ext = os.path.splitext(name.lower())[1]
    if ext not in (".pdf", ".docx", ".jpg", ".jpeg", ".png"):
        return None
    if len(data) > MAX_FILE:
        raise ValueError("it's larger than 10 MB")
    if ext in (".jpg", ".jpeg", ".png"):
        if not data.startswith(b"\x89PNG\r\n\x1a\n" if ext == ".png" else b"\xff\xd8\xff"):
            raise ValueError("it isn't really a photo")
        return "image"
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise ValueError("it's password-protected or an old Word file")
    if ext == ".pdf" and not data.lstrip()[:5] == b"%PDF-":
        raise ValueError("it isn't really a PDF")
    if ext == ".docx" and data[:4] != b"PK\x03\x04":
        raise ValueError("it isn't really a Word document")
    return ext[1:]


def docx_problem(data):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        infos = z.infolist()
    except (zipfile.BadZipFile, ValueError) as e:
        return f"it can't be opened as a Word document ({e})"
    names = {i.filename.lower() for i in infos}
    if len(infos) > 2000 or sum(i.file_size for i in infos) > 100 * 1024 * 1024:
        return "it unpacks to something far too large"
    if any(i.flag_bits & 0x1 for i in infos):
        return "it's password-protected"
    if "[content_types].xml" not in names or "word/document.xml" not in names:
        return "it isn't really a Word document"
    types = z.read("[Content_Types].xml").decode("utf-8", "replace").lower()
    if "macroenabled" in types or "vbaproject" in types or any(n.endswith((".bin", "vbadata.xml")) for n in names):
        return "it contains macros"
    if any(n.startswith("word/embeddings/") or n.startswith("word/activex/") for n in names):
        return "it contains embedded objects or controls"
    return ""


def pdf_problem(data):
    from pypdf import PdfReader
    try:
        r = PdfReader(io.BytesIO(data), strict=False)
    except Exception as e:  # pypdf raises many kinds for broken files
        return f"it can't be opened as a PDF ({e.__class__.__name__})", None
    if r.is_encrypted:
        return "it's password-protected", None
    from pypdf.generic import IndirectObject

    def walk(o, depth=0):
        """The first forbidden name in o or anything nested in it (other objects are checked on their own)."""
        if depth > 40 or isinstance(o, IndirectObject):
            return ""
        if isinstance(o, str) and o in PDF_BAD:
            return o
        items = list(o.items()) if isinstance(o, dict) else [(None, v) for v in o] if isinstance(o, list) else []
        for k, v in items:
            hit = (k if k in PDF_BAD else "") or walk(v, depth + 1)
            if hit:
                return hit
        return ""
    nums = set(getattr(r, "xref_objStm", {}) or {})  # every object the file lists, including those packed inside object streams
    for gen in (getattr(r, "xref", {}) or {}).values():
        nums |= set(gen)
    nums |= set(range(1, min(int(r.trailer.get("/Size", 0) or 0), 50000)))
    for num in sorted(nums)[:50000]:
        try:
            o = r.get_object(num)
        except Exception:
            continue
        hit = walk(o)
        if hit:
            return f"it contains {PDF_BAD[hit]}", None
    return "", r


def read_file(name, data):
    """Check one file and read its text. Runs in the child process. Returns {"ok", "reason", "text"}."""
    try:
        kind = file_kind(name, data)
    except ValueError as e:
        return {"ok": False, "reason": str(e), "text": ""}
    if not kind:
        return {"ok": False, "reason": "only PDF and Word (.docx) files and JPG or PNG photos are accepted", "text": ""}
    if kind == "image":  # decoded only here, in the reader, and kept as a fresh JPEG: nothing else of the original survives
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = 40_000_000
        try:
            im = Image.open(io.BytesIO(data))
            im.load()
            im = im.convert("RGB")
            im.thumbnail((1600, 1600))
            out = io.BytesIO()
            im.save(out, "JPEG", quality=88)
        except Exception:  # Pillow raises many kinds for broken or oversized files
            return {"ok": False, "reason": "it couldn't be opened as a photo", "text": ""}
        import base64
        return {"ok": True, "reason": "", "text": "", "image": base64.b64encode(out.getvalue()).decode()}
    if kind == "docx":
        bad = docx_problem(data)
        if bad:
            return {"ok": False, "reason": bad, "text": ""}
        import docx
        d = docx.Document(io.BytesIO(data))
        text = "\n".join(p.text for p in d.paragraphs)
        for t in d.tables:
            for row in t.rows:
                text += "\n" + " | ".join(c.text for c in row.cells)
    else:
        bad, r = pdf_problem(data)
        if bad:
            return {"ok": False, "reason": bad, "text": ""}
        text = "\n".join((p.extract_text() or "") for p in r.pages[:30])
    return {"ok": True, "reason": "", "text": text[:60000]}


def to_pdf_here(data, timeout=120):
    """A Word file as PDF, by LibreOffice in a limited child process. Returns {"ok", "reason", "pdf" (base64), "pages"}."""
    import base64
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "resume.docx")
        with open(src, "wb") as f:
            f.write(data)

        def limits():
            import resource
            resource.setrlimit(resource.RLIMIT_CPU, (90, 90))
            resource.setrlimit(resource.RLIMIT_FSIZE, (50 * 1024 * 1024,) * 2)
        try:
            subprocess.run(["soffice", "--headless", "--norestore", "--nolockcheck", "--convert-to", "pdf", "--outdir", d, src],
                           capture_output=True, timeout=timeout, preexec_fn=limits, cwd=d, env={"PATH": "/usr/bin:/bin", "HOME": d})
            with open(os.path.join(d, "resume.pdf"), "rb") as f:
                pdf = f.read()
            from pypdf import PdfReader
            return {"ok": True, "reason": "", "pdf": base64.b64encode(pdf).decode(), "pages": len(PdfReader(io.BytesIO(pdf)).pages)}
        except (OSError, subprocess.TimeoutExpired, ValueError) as e:
            return {"ok": False, "reason": f"it couldn't be made into a PDF ({e.__class__.__name__})", "pdf": "", "pages": 0}


def to_pdf(data, timeout=150):
    """to_pdf_here in the reader container when there is one."""
    return read_isolated("resume.docx", data, timeout, op="pdf")


def read_isolated(name, data, timeout=90, op="read"):
    """read_file in the reader container (no network, no password, no other files), or a limited child process here."""
    if not READER:
        return to_pdf_here(data) if op == "pdf" else read_here(name, data)
    job = hashlib.sha256(data + name.encode()).hexdigest()[:24] + "-" + str(time.time_ns())
    for sub in ("in", "out"):
        os.makedirs(os.path.join(READER, sub), exist_ok=True)
    with open(os.path.join(READER, "in", job + ".bin"), "wb") as f:
        f.write(data)
    tmp = os.path.join(READER, "in", job + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"name": name, "op": op}, f)
    os.replace(tmp, os.path.join(READER, "in", job + ".job"))
    out = os.path.join(READER, "out", job + ".json")
    for _ in range(timeout * 4):
        if os.path.exists(out):
            try:
                with open(out, encoding="utf-8") as f:
                    r = json.load(f)
            finally:
                os.remove(out)
            return r
        time.sleep(0.25)
    for ext in (".bin", ".job"):
        try:
            os.remove(os.path.join(READER, "in", job + ext))
        except OSError:
            pass
    raise ConnectionError("the file reader isn't answering")


def serve_reader():
    """The reader container's loop: read each file dropped in, in a limited child process, and leave the result."""
    os.umask(0o077)
    for sub in ("in", "out"):
        os.makedirs(os.path.join(READER, sub), exist_ok=True)
    while True:
        for n in sorted(os.listdir(os.path.join(READER, "in"))):
            if not n.endswith(".job"):
                continue
            job, base = n[:-4], os.path.join(READER, "in", n[:-4])
            try:
                with open(base + ".job", encoding="utf-8") as f:
                    j = json.load(f)
                name = str(j.get("name") or "file")
                with open(base + ".bin", "rb") as f:
                    data = f.read(MAX_FILE + 1)
                r = to_pdf_here(data) if j.get("op") == "pdf" else read_here(name, data)
            except (OSError, ValueError):
                r = {"ok": False, "reason": "the file couldn't be handed to the reader", "text": ""}
            tmp = os.path.join(READER, "out", job + ".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(r, f)
            os.replace(tmp, os.path.join(READER, "out", job + ".json"))
            for ext in (".bin", ".job"):
                try:
                    os.remove(base + ext)
                except OSError:
                    pass
        time.sleep(0.5)


def read_here(name, data, timeout=60):
    """read_file in a child process with tight limits on memory, time and file writes."""
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "f")
        with open(p, "wb") as f:
            f.write(data)

        def limits():
            import resource
            resource.setrlimit(resource.RLIMIT_AS, (1024 * 1024 * 1024,) * 2)
            resource.setrlimit(resource.RLIMIT_CPU, (40, 40))
            resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
            resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))
        try:
            out = subprocess.run([sys.executable, "-I", os.path.abspath(__file__), "--read", name, p], capture_output=True, timeout=timeout,
                                 preexec_fn=limits, cwd=d, env={"PATH": "/usr/bin:/bin"})
            return json.loads(out.stdout.decode("utf-8", "replace").strip().splitlines()[-1])
        except (subprocess.TimeoutExpired, ValueError, IndexError):
            return {"ok": False, "reason": "it couldn't be read safely (it took too long or broke the reader)", "text": ""}


def check_file(name, data, scan=clamd_scan):
    """Scan first, then open: (accepted?, reason, text). None for a file type that is simply ignored."""
    try:
        if file_kind(name, data) is None:
            return None
    except ValueError as e:
        return False, str(e), ""
    clean, verdict = scan(data)
    if clean is None:
        raise ConnectionError(verdict)  # try again later, rather than pass or reject it unscanned
    if not clean:
        return False, f"the virus scanner flagged it ({verdict})", ""
    r = read_isolated(name, data)
    return r["ok"], r["reason"], r.get("image") or r["text"]  # a photo: its fresh JPEG, base64


# ---------------------------------------------------------------- links: https only, public addresses only, no programs
def public_ip(host):
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        return None
    ips = {i[4][0] for i in infos}
    if not ips or not all(ipaddress.ip_address(ip.split("%")[0]).is_global for ip in ips):
        return None
    return sorted(ips)[0]


def fetch_link(url, max_bytes=3 * 1024 * 1024, hops=3, resolve=public_ip):
    """(ok, reason, content type, bytes). Connects to the address it checked, so a name can't switch to a private one."""
    import http.client
    for _ in range(hops + 1):
        u = urllib.parse.urlparse(url)
        if u.scheme != "https" or not u.hostname or u.username or u.password or (u.port not in (None, 443)):
            return False, "only https links to the usual port are opened", "", b""
        ip = resolve(u.hostname)
        if not ip:
            return False, "the link points to a local or private address", "", b""
        ctx = ssl.create_default_context()
        conn = http.client.HTTPSConnection(u.hostname, 443, timeout=15, context=ctx)
        conn.sock = ctx.wrap_socket(socket.create_connection((ip, 443), timeout=15), server_hostname=u.hostname)
        try:
            conn.request("GET", (u.path or "/") + (f"?{u.query}" if u.query else ""), headers={"User-Agent": "Mozilla/5.0 (portfolio check)",
                                                                                                "Accept": "text/html,application/pdf"})
            r = conn.getresponse()
            if r.status in (301, 302, 303, 307, 308) and r.getheader("Location"):
                url = urllib.parse.urljoin(url, r.getheader("Location"))
                continue
            ctype = (r.getheader("Content-Type") or "").split(";")[0].strip().lower()
            if r.status != 200:
                return False, f"the page answered {r.status}", ctype, b""
            if ctype not in ("text/html", "text/plain", "application/pdf"):
                return False, f"it's a download ({ctype or 'unknown type'}), not a page or a PDF", ctype, b""
            body = r.read(max_bytes + 1)
            if len(body) > max_bytes:
                return False, "the page is too large", ctype, b""
            return True, "", ctype, body
        except (OSError, http.client.HTTPException) as e:
            return False, f"it couldn't be opened ({e.__class__.__name__})", "", b""
        finally:
            conn.close()
    return False, "too many redirects", "", b""


def page_text(raw):
    t = raw.decode("utf-8", "replace")
    t = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()[:30000]


# ---------------------------------------------------------------- reading one email
def body_text(msg):
    part = msg.get_body(preferencelist=("plain", "html"))
    if not part:
        return ""
    try:
        text = part.get_content()
    except (LookupError, ValueError):
        text = part.get_payload(decode=True).decode("utf-8", "replace")
    return page_text(text.encode()) if part.get_content_type() == "text/html" else text


def new_part(text):
    """The reply itself, without the quoted email below it."""
    out, lines = [], text.splitlines()
    for n, line in enumerate(lines):
        if line.startswith(">") or re.match(r"^\s*On .{5,200} wrote:\s*$", line) or line.strip().startswith("-----Original Message") \
                or re.fullmatch(r"\s*_{10,}\s*", line) \
                or (line.startswith("From: ") and any(re.match(r"(Sent|Date): ", x) for x in lines[n + 1:n + 4])):  # Outlook's header, unquoted
            break
        out.append(line)
    return "\n".join(out).strip()


COMMAND = re.compile(r"\b(approve|reject)\s*:?\s*((?:\d+\s*(?:,|and|&|\s)\s*)*\d+|all)\b", re.I)


def owner_commands(text):
    """{"approve": [1, 3], "reject": [2]} from "approve 1, 3" and "reject 2"; "approve all" gives ["all"]. The app approves only one per reply."""
    out = {"approve": [], "reject": []}
    for verb, nums in COMMAND.findall(new_part(text)):
        out[verb.lower()] += ["all"] if nums.lower() == "all" else [int(n) for n in re.findall(r"\d+", nums)]
    return out


QUOTES = "\"'\u201c\u201d\u2018\u2019"
FRIEND_WORDS = {"yes": "yes", "no summary": "no_summary", "pause": "pause", "resume": "resume", "stop": "stop"}


def friend_command(text):
    """A friend's reply is one of a few fixed words, on its own line at the top. Anything else is an answer, not a command."""
    first = next((ln.strip().lower().strip(".!").strip(QUOTES).strip(".!") for ln in new_part(text).splitlines() if ln.strip()), "")  # "stop" as the emails quote it
    return FRIEND_WORDS.get(re.sub(r"\s+", " ", first), "")


def refs(msg):
    return set(re.findall(r"<[^>]+>", " ".join(str(msg.get(h) or "") for h in ("In-Reply-To", "References"))))


def invited():
    """Addresses the owner invited in the last 30 days, still open: they may be written to, and don't count as new people."""
    cut = (now() - dt.timedelta(days=30)).isoformat()
    return {str(r.get("email", "")).lower(): r for r in load("invites.json", []) if isinstance(r, dict) and r.get("at", "") >= cut
            and r.get("state") != "expired"}


def process(raw, labels, gm_id, st, scan=clamd_scan, via=None):
    """Check one email and file it. Returns what happened, for the audit. via: the app's email whose Gmail thread it's in."""
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    sender, subject = addr(msg["From"]), re.sub(r"\s+", " ", str(msg["Subject"] or ""))[:200]
    mid = str(msg["Message-ID"] or gm_id).strip()
    key = hashlib.sha256(gm_id.encode()).hexdigest()[:16]
    today = now().date().isoformat()
    if mid in st["sent"]:
        return "own"  # one of the app's own emails
    replied_to = [st["sent"][r] for r in refs(msg) if r in st["sent"]] + ([via] if via else [])
    invitation = next((r for r in replied_to if r.get("kind") == "invite"), None)
    if not subject_ok(subject) and not invitation:  # a reply in an invitation's thread counts, whatever its subject
        return "subject"
    item = {"id": key, "from": sender, "name": email.utils.parseaddr(str(msg["From"] or ""))[0][:100], "subject": subject,
            "date": str(msg["Date"] or ""), "message_id": mid, "received": now().isoformat(timespec="seconds")}

    if "\\Sent" in labels:  # written from this account: only the owner's reply to one of the app's approval emails counts
        if sender != OWNER or not any(r.get("kind") == "digest" for r in replied_to):
            audit(key, sender, "owner reply", "ignored", "not a reply to an approval email")
            return "ignored"
        digest = next(r for r in replied_to if r.get("kind") == "digest")
        cmds = owner_commands(body_text(msg))
        audit(key, sender, "owner reply", "accepted", json.dumps(cmds))
        save(f"inbox/{key}.json", {**item, "kind": "owner_command", "ref": digest.get("ref", ""), **cmds})
        return "owner_command"

    if msg["List-Id"] or msg["List-Unsubscribe"] or str(msg["Precedence"] or "").lower() in ("bulk", "list", "junk") \
            or str(msg["Auto-Submitted"] or "no").lower() != "no":
        audit(key, sender, "bulk or automatic", "ignored", subject)  # newsletters, out-of-office replies: never a friend
        return "bulk"
    blocked = {b.lower() for b in load("blocked.json", [])}
    if sender in blocked or sender.rsplit("@", 1)[-1] in blocked:
        audit(key, sender, "blocked list", "dropped")
        return "blocked"

    def quarantine(step, reason):
        audit(key, sender, step, "quarantined", reason)
        save(f"quarantine/{key}.json", {**item, "step": step, "reason": reason, "files": [p.get_filename() for p in msg.iter_attachments()]})
        st["alerts"].append({"from": sender, "subject": subject, "reason": reason})
        return "quarantined"

    ok, why = genuine(msg)
    audit(key, sender, "sender check", "pass" if ok else "fail", why or "SPF, DKIM and DMARC pass")
    if not ok:
        return quarantine("sender check", why)
    if invitation and invitation.get("to") != sender:
        return quarantine("invitation", f"a reply to the invitation sent to {invitation.get('to')}, but from a different address")
    counts = st["counts"].setdefault(today, {"senders": {}, "new": 0})
    counts["senders"][sender] = counts["senders"].get(sender, 0) + 1
    if counts["senders"][sender] > MAX_PER_SENDER:
        return quarantine("limits", f"more than {MAX_PER_SENDER} emails from this sender today")
    known = sender in st["known"] or sender in invited()  # invited friends don't count toward the 5 new people a day
    if not known and counts["new"] >= MAX_FRIENDS_A_DAY:
        return quarantine("limits", f"already {MAX_FRIENDS_A_DAY} new people today")

    files = []
    for part in msg.iter_attachments():
        name = os.path.basename(str(part.get_filename() or "file"))[:120]
        data = part.get_payload(decode=True) or b""
        pic = os.path.splitext(name.lower())[1] in (".jpg", ".jpeg", ".png")
        if pic and part.get_content_disposition() != "attachment":  # a picture in the email itself, such as a signature logo
            audit(key, sender, "attachment", "ignored", f"{name}: a picture in the email, not an attached photo")
            continue
        res = check_file(name, data, scan)  # ConnectionError when the scanner is down: retried next time
        if res is None:
            audit(key, sender, "attachment", "ignored", f"{name}: not a PDF, Word file or photo")
            continue
        good, reason, text = res
        if pic and not good and not reason.startswith("the virus scanner"):  # a broken picture is skipped, not held
            audit(key, sender, "attachment", "ignored", f"{name}: {reason}")
            continue
        audit(key, sender, "attachment", "pass" if good else "fail", f"{name}: {reason or 'clean'}")
        if not good:
            return quarantine("attachment", f"{name}: {reason}")
        if os.path.splitext(name.lower())[1] in (".jpg", ".jpeg", ".png"):  # keep only the reader's fresh copy
            import base64
            data, text, name = base64.b64decode(text), "", os.path.splitext(name)[0][:100] + ".jpg"
        digest = hashlib.sha256(data).hexdigest()
        stored = path("files", digest + os.path.splitext(name)[1].lower())
        if not os.path.exists(stored):
            os.makedirs(path("files"), exist_ok=True)
            fd = os.open(stored, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(data)
        files.append({"name": name, "sha256": digest, "size": len(data), "text": text})
    text = body_text(msg)
    links = sorted(set(re.findall(r"https://[^\s<>\"')\]]+", text)))[:5]
    if not known:
        counts["new"] += 1
        st["known"][sender] = today
    friend_ref = next((r for r in replied_to if r.get("to") == sender), None)
    kind = "friend_reply" if friend_ref and friend_ref.get("kind") != "invite" else "intake"  # answering an invitation is signing up
    save(f"inbox/{key}.json", {**item, "kind": kind, "ref": (friend_ref or {}).get("ref", ""), "text": text[:20000],
                               "invite": invited().get(sender, {}).get("id", ""),
                               "command": friend_command(text) if kind == "friend_reply" else "", "files": files, "links": links})
    audit(key, sender, "filed", kind, f"{len(files)} file(s), {len(links)} link(s)")
    return kind


# ---------------------------------------------------------------- the mailbox
def imap_login():
    m = imaplib.IMAP4_SSL("imap.gmail.com", 993, ssl_context=ssl.create_default_context(), timeout=60)
    m.login(ADDRESS, os.environ["MAIL_APP_PASSWORD"])
    return m


def check_mail(st):
    m = imap_login()
    try:
        typ, boxes = m.list()
        allmail = next((re.search(r'"([^"]+)"\s*$', b.decode()).group(1) for b in boxes or [] if b and b"\\All" in b), "[Gmail]/All Mail")
        typ, _ = m.select(f'"{allmail}"', readonly=True)  # "All Mail" has another name in other languages: found by its \All flag
        if typ != "OK":
            raise imaplib.IMAP4.error(f"can't open {allmail}")
        typ, data = m.uid("SEARCH", "X-GM-RAW", '"newer_than:3d (subject:applycrew OR subject:applycrew)"')
        if typ != "OK":
            raise imaplib.IMAP4.error(f"search failed: {data}")
        uids, via = (data[0] or b"").split()[-200:], {}
        cut = (now() - dt.timedelta(days=15)).isoformat()
        for mid, rec in list(st["sent"].items()):  # replies in an invitation's thread, even with another subject
            if rec.get("kind") != "invite" or rec.get("at", "") < cut:
                continue
            if not rec.get("thread"):
                typ, found = m.uid("SEARCH", "X-GM-RAW", f'"rfc822msgid:{mid.strip("<>")}"')
                first = (found[0] or b"").split()[:1] if typ == "OK" else []
                if first:
                    typ, meta = m.uid("FETCH", first[0], "(X-GM-THRID)")
                    t = re.search(rb"X-GM-THRID (\d+)", b" ".join(x if isinstance(x, bytes) else x[0] for x in meta if x))
                    rec["thread"] = t.group(1).decode() if t else ""
            if rec.get("thread"):
                typ, found = m.uid("SEARCH", "X-GM-THRID", rec["thread"])
                for u in (found[0] or b"").split() if typ == "OK" else []:
                    via[u] = rec
                    if u not in uids:
                        uids.append(u)
        for uid in uids:
            typ, meta = m.uid("FETCH", uid, "(X-GM-MSGID X-GM-LABELS RFC822.SIZE)")
            info = b" ".join(x if isinstance(x, bytes) else x[0] for x in meta if x).decode("utf-8", "replace")
            gm = (re.search(r"X-GM-MSGID (\d+)", info) or [None, uid.decode()])[1]
            if gm in st["seen"]:
                continue
            labels = (re.search(r"X-GM-LABELS \((.*?)\)", info) or [None, ""])[1]
            size = int((re.search(r"RFC822.SIZE (\d+)", info) or [None, "0"])[1])
            if size > 30 * 1024 * 1024:
                audit(gm, "", "size", "skipped", f"{size} bytes")
                st["seen"].append(gm)
                continue
            typ, body = m.uid("FETCH", uid, "(BODY.PEEK[])")
            raw = next((x[1] for x in body if isinstance(x, tuple)), b"")
            try:
                process(raw, labels, gm, st, via=via.get(uid))
            except ConnectionError as e:  # the scanner or reader isn't up yet: leave the email for the next check
                audit(gm, "", "virus scan", "retry later", e)
                continue
            except Exception as e:  # one broken email must never stop the mailroom: hold it, and go on
                audit(gm, "", "reading the email", "quarantined", f"{e.__class__.__name__}: {e}")
                save(f"quarantine/{hashlib.sha256(gm.encode()).hexdigest()[:16]}.json", {
                    "id": gm, "from": "", "subject": "", "received": now().isoformat(timespec="seconds"), "step": "reading the email",
                    "reason": f"the email couldn't be read safely ({e.__class__.__name__})", "files": []})
                st["alerts"].append({"from": "unknown", "subject": "", "reason": "an email couldn't be read safely"})
            st["seen"] = (st["seen"] + [gm])[-5000:]
    finally:
        try:
            m.logout()
        except Exception:
            pass


def allowed(to, st):
    return to == OWNER or to in st["known"] or to in invited()


def named(name, address):
    """'Name <address>' for a From or To line, encoded by formataddr (Arabic letters, commas and quotes are safe), or the bare
    address when there is no name. Line breaks and control characters are taken out first, so a name can't add a header."""
    name = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]", " ", str(name or ""))).strip()[:80]
    return email.utils.formataddr((name, address)) if name else address


def send_outbox(st):
    """Send what the app queued. Owner, or people who already wrote in and passed every check; in test mode, only the owner."""
    os.makedirs(path("outbox"), exist_ok=True)
    names = sorted(n for n in os.listdir(path("outbox")) if n.endswith(".json"))
    if not names:
        return
    smtp = None
    try:
        for n in names[:30]:
            p = path("outbox", n)
            try:
                with open(p, encoding="utf-8") as f:
                    o = json.load(f)
            except (OSError, ValueError):
                os.remove(p)
                continue
            to, subject = addr(o.get("to")), re.sub(r"[\r\n]+", " ", str(o.get("subject") or ""))[:200]
            result = ""
            today = now().date().isoformat()
            sent_today = st["sent_counts"].setdefault(today, {})
            if not allowed(to, st):
                result = "refused: not the owner or someone who wrote in"
            elif not subject_ok(subject):
                result = "refused: the subject must start with the app's name"
            elif sent_today.get(to, 0) >= MAX_SENT_PER_RECIPIENT:
                result = "refused: daily limit for this address"
            if not result:
                real_to = OWNER if TEST_ONLY and to != OWNER and to not in TEST_ALLOW else to
                msg = email.message.EmailMessage()
                msg["From"] = named(o.get("from_name"), ADDRESS)
                msg["To"] = named(o.get("to_name") if real_to == to else o.get("from_name"), real_to)  # test mode: to the owner, by their name
                msg["Subject"] = subject if real_to == to else f"{subject} [TEST: meant for {to}]"
                msg["Message-ID"] = email.utils.make_msgid(domain=ADDRESS.split("@")[-1] or "applycrew.local")
                if o.get("in_reply_to"):
                    msg["In-Reply-To"] = msg["References"] = str(o["in_reply_to"])[:400]
                msg.set_content(str(o.get("body") or "")[:20000])
                att = str(o.get("attach") or "")
                if re.fullmatch(r"[0-9a-f]{16}\.docx", att) and os.path.isfile(path("attach", att)):
                    with open(path("attach", att), "rb") as f:
                        msg.add_attachment(f.read(), maintype="application", subtype="vnd.openxmlformats-officedocument.wordprocessingml.document",
                                           filename=re.sub(r"[^A-Za-z0-9_.-]", "_", str(o.get("attach_name") or "Resume.docx"))[:80])
                if smtp is None:
                    smtp = smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=60)
                    smtp.login(ADDRESS, os.environ["MAIL_APP_PASSWORD"])
                smtp.send_message(msg)
                sent_today[to] = sent_today.get(to, 0) + 1
                st["sent"][msg["Message-ID"]] = {"to": to, "kind": str(o.get("kind") or ""), "ref": str(o.get("ref") or ""),
                                                 "at": now().isoformat(timespec="seconds")}
                result = "sent" + (" to the owner (test mode)" if real_to != to else "")
                o["message_id"] = msg["Message-ID"]
            audit(n, to, "send", result, subject)
            if re.fullmatch(r"[0-9a-f]{16}\.docx", str(o.get("attach") or "")):
                try:  # the plain copy goes, sent or refused
                    os.remove(path("attach", o["attach"]))
                except OSError:
                    pass
            o.update(result=result, done=now().isoformat(timespec="seconds"))
            save(f"sent/{n}", o)
            os.remove(p)
    finally:
        if smtp:
            smtp.quit()


def alert_owner(st):
    if not st["alerts"]:
        return
    lines = [f"- {a['from']} ({a['subject'][:80]}): {a['reason']}" for a in st["alerts"][:20]]
    save(f"outbox/{int(time.time() * 1000)}-quarantine.json", {
        "to": OWNER, "kind": "alert", "subject": f"ApplyCrew: {len(st['alerts'])} email(s) put in quarantine",
        "body": "These emails failed a security check. Nothing in them was opened or followed:\n\n" + "\n".join(lines)
                + "\n\nSee them on Email and quarantine in the app."})
    st["alerts"] = []


def state():
    st = load("state.json", {})
    for k, v in (("seen", []), ("sent", {}), ("known", {}), ("counts", {}), ("sent_counts", {}), ("alerts", [])):
        st.setdefault(k, v)
    keep = (now().date() - dt.timedelta(days=3)).isoformat()
    st["counts"] = {d: v for d, v in st["counts"].items() if d >= keep}
    st["sent_counts"] = {d: v for d, v in st["sent_counts"].items() if d >= keep}
    return st


def loop():
    os.umask(0o077)
    for d in ("inbox", "quarantine", "outbox", "sent", "files"):
        os.makedirs(path(d), exist_ok=True)
    while True:
        st = state()
        status = {"at": now().isoformat(timespec="seconds"), "address": ADDRESS, "owner": OWNER, "test_only": TEST_ONLY,
                  "configured": bool(ADDRESS and os.environ.get("MAIL_APP_PASSWORD"))}
        if status["configured"]:
            try:
                check_mail(st)
                send_outbox(st)
                alert_owner(st)
                send_outbox(st)
                status["ok"], status["error"] = True, ""
            except (OSError, imaplib.IMAP4.error, smtplib.SMTPException) as e:
                status["ok"], status["error"] = False, f"{e.__class__.__name__}: {str(e)[:200]}"
            save("state.json", st)
        save("status.json", status)
        time.sleep(EVERY)


if __name__ == "__main__":
    if sys.argv[1:] == ["--reader"]:
        serve_reader()
    elif len(sys.argv) == 4 and sys.argv[1] == "--read":
        with open(sys.argv[3], "rb") as f:
            print(json.dumps(read_file(sys.argv[2], f.read())))
    else:
        loop()
