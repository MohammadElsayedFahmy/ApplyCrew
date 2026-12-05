#!/bin/sh
# Setup chat: opens the chosen agent in the workspace with "Start" already sent, so SETUP.md begins (or resumes).
# Put the app's rules back first, as before every run
(cd /srv && python3 -c 'from app import init; init.restore_rules()') || exit 1
cd /data/workspace
case "$1" in
  claude) exec claude "Start" ;;
  codex)  exec codex "Start" ;;
  gemini) exec gemini -i "Start" ;;
  *)      echo "Choose an agent on the Setup page."; sleep 3 ;;
esac
