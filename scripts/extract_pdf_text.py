#!/usr/bin/env python3
"""Extract plain text from CV PDFs so the agent can read them.
usage: python3 -I scripts/extract_pdf_text.py cv profile/cv_text      (needs: pip install pypdf)
Check the output: if the text looks garbled (broken letters), ATS parsers will read your PDF badly; re-export the PDF."""
import os, sys, pathlib
from pypdf import PdfReader
src = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "cv")
out = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else "profile/cv_text")
here = pathlib.Path.cwd().resolve()
for p in (src, out):  # both folders stay in the workspace this runs from
    if not p.resolve().is_relative_to(here):
        sys.exit(f"{p} must be a folder inside {here}")
out.mkdir(parents=True, exist_ok=True)
for pdf in sorted(p for d in (src, src/"_candidates") if d.is_dir() for p in d.iterdir() if p.suffix.lower() == ".pdf" and not p.is_symlink()):
    pages = 0
    try:
        r = PdfReader(str(pdf)); pages = len(r.pages); txt = "\n".join((p.extract_text() or "") for p in r.pages)
    except Exception as e:
        txt = f"[extract failed: {e}]"
    dst = out / (pdf.stem + ".txt")
    if dst.is_symlink():  # never write through a link someone planted
        dst.unlink()
    with os.fdopen(os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o644), "w", encoding="utf-8") as f:
        f.write(txt)
    print(f"{pdf.name}: {pages} pages, {len(txt)} chars")
