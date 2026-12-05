# ApplyCrew web app (Docker)

The control panel that runs the original ApplyCrew in a container: you sign in to Claude Code, OpenAI Codex or Gemini CLI,
and the agent follows `SETUP.md` and `RUN_ROUND.md`. The end-user guide is [`docs/GUIDE.md`](../docs/GUIDE.md).

Design rules for every page (colours, components, wording, accessibility): [`docs/DESIGN.md`](../docs/DESIGN.md).

## Build and run

From the repository root:

```bash
docker compose up -d --build
```

Open http://localhost:8080. All ports are published on `127.0.0.1` only. Data lives in the `/data` volume.

## Test

The full suite runs offline in the built image, with the one test-only package (`httpx2`) unpacked next to the repository:

```bash
python3 -m pip download -q --only-binary=:all: --python-version 3.11 --implementation py --abi none --platform any -d .testlib httpx2
python3 -c 'import glob, zipfile; [zipfile.ZipFile(w).extractall(".testlib/lib") for w in glob.glob(".testlib/*.whl")]'
docker run --rm --network none --tmpfs /tmp:exec -v "$PWD:/repo:ro" -v "$PWD/.testlib/lib:/testlib:ro" -w /repo/web \
  -e PYTHONPATH=/testlib --entrypoint /opt/venv/bin/python applycrew:latest -m tests.test_app
```

It prints `ALL CHECKS PASSED`. The tests use a stand-in agent; they don't call a real model. The security probe runs inside a running container:

```bash
docker exec -i applycrew sh < web/tests/probe.sh
```

## What is where

- `app/main.py`: the pages and forms. `app/agents.py`: running the agents, what each may do unattended, and the job boards. `app/tasks.py`: the writing tasks (assessment, plan, CV) and the checks on what an agent wrote.
- `app/docx_export.py` and `app/xlsx_export.py`: the Word and Excel files, laid out like the reference assessment and 26-week tracker. `app/diagram.py` draws the simple box diagrams (Pillow, and the Liberation fonts the image installs).
- `app/backup.py`: backup and restore. `app/init.py`: puts the program's own files back at every start.
- `app/gemini-policy.toml`: what Gemini may run unattended, loaded with `--admin-policy`. It must list every script in `SCRIPTS` in `agents.py`; the tests check that.
- `nginx.conf.tmpl`: the gatekeeper in front of every port. It refuses requests from inside the container (the crew's browser), and reaches the panel and terminals through socket files, not ports. It also sets the larger upload limit for restoring a backup.
- `../edition.json`: which copy this is: its name, version, where **Send feedback** emails go, and where the note naming the newest version is (for the update banner).
- `tests/probe.sh`: plays a hostile page inside the container and checks it can't reach the panel, the terminals, the screen or the run-code tool.
