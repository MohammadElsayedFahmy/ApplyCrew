#!/bin/sh
# Sign-in only terminal: runs one agent's login and nothing else. The panel page closes it once signed in.
cd /data/workspace
case "$1" in
  claude) echo "Signing in to Claude Code. Follow the steps below; this page goes back to ApplyCrew by itself when you're done."; echo
          exec claude auth login ;;
  codex)  echo "Signing in to OpenAI Codex. Open the link below and enter the code; this page goes back to ApplyCrew by itself."; echo
          exec codex login --device-auth ;;
  gemini) echo "Personal Google accounts no longer work with Gemini CLI."
          echo "Business licence: choose 'Login with Google', open the link, then paste the code here."
          echo "Otherwise close this, put GEMINI_API_KEY in the .env file and restart ApplyCrew."; echo
          exec gemini ;;
  *)      echo "Unknown agent."; sleep 3 ;;
esac
