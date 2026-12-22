# Adds one record to a tracker log, safely while other agents add theirs (shell ">>" needs approval in an unattended run).
#   python3 -I scripts/log_append.py applied_log '{"date": "...", ...}'
#   python3 -I scripts/log_append.py replies tmp/record.json      (a file with the record: for agents that can't quote)
# Logs: applied_log, replies, reply_actions (tracker/<name>.jsonl). Prints ADDED, or why not and exits 1.
import fcntl, json, os, pathlib, sys

LOGS = ("applied_log", "replies", "reply_actions")
WS = pathlib.Path(__file__).resolve().parent.parent


def fail(msg):
    print("NOT ADDED: " + msg)
    sys.exit(1)


if len(sys.argv) != 3 or sys.argv[1] not in LOGS:
    fail("usage: log_append.py " + "|".join(LOGS) + " '<one JSON object>' (or a file holding it)")
raw = sys.argv[2].strip()
if not raw.startswith("{"):  # a file inside the work folder, never a link out of it
    src = (WS / raw).resolve()
    if not src.is_relative_to(WS) or (WS / raw).is_symlink() or not src.is_file() or src.stat().st_size > 64000:
        fail("the record file must be a small file inside the work folder")
    raw = src.read_text(encoding="utf-8").strip()
try:
    rec = json.loads(raw)
except ValueError as e:
    fail(f"not valid JSON ({e})")
if not isinstance(rec, dict) or not rec:
    fail("the record must be one JSON object")
line = json.dumps(rec, ensure_ascii=False)  # one line, however it was written
if len(line) > 20000:
    fail("the record is too long")
tracker = WS / "tracker"
if tracker.is_symlink() or not tracker.resolve().is_relative_to(WS):
    fail("tracker/ must be a folder in the work folder")
fd = os.open(tracker / (sys.argv[1] + ".jsonl"), os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o644)
try:
    fcntl.flock(fd, fcntl.LOCK_EX)  # one writer at a time; O_APPEND keeps every line whole
    size = os.fstat(fd).st_size
    lead = "\n" if size and os.pread(fd, 1, size - 1) != b"\n" else ""  # never glue onto a line left without its newline
    os.write(fd, (lead + line + "\n").encode("utf-8"))
finally:
    os.close(fd)
print("ADDED to tracker/" + sys.argv[1] + ".jsonl")
