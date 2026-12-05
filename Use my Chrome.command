#!/bin/bash
# ApplyCrew: lets the crew use your own Chrome (Mac). Double-click to start; keep this window open.
TOKEN_FILE="$HOME/.applycrew/chrome-token"
VERSION="0.0.86"
clear
echo "ApplyCrew · Use my Chrome"
echo "-------------------------"
if ! command -v npx >/dev/null 2>&1; then
  for p in /opt/homebrew/bin /usr/local/bin; do [ -x "$p/npx" ] && PATH="$p:$PATH"; done
fi
if ! command -v npx >/dev/null 2>&1; then
  echo "Node.js is needed (free). Install it from https://nodejs.org, then open this again."
  open "https://nodejs.org/en/download" 2>/dev/null
  read -n 1 -s -r -p "Press any key to close."; exit 1
fi
if [ ! -s "$TOKEN_FILE" ]; then
  echo "First time only: in Chrome, click the Playwright extension's icon and copy the token it shows."
  read -r -p "Paste the token here and press Enter: " TOKEN
  TOKEN="$(echo "$TOKEN" | sed 's/.*=//; s/[[:space:]]//g')"
  mkdir -p "$(dirname "$TOKEN_FILE")" && umask 077 && printf '%s' "$TOKEN" > "$TOKEN_FILE"
fi
export PLAYWRIGHT_MCP_EXTENSION_TOKEN="$(cat "$TOKEN_FILE")"
echo
echo "Connected helper is starting. Keep this window and Chrome open while the crew works."
echo "To stop, close this window."
echo
exec npx -y "@playwright/mcp@$VERSION" --extension --port 8931 --blocked-origins "http://localhost:*;http://127.0.0.1:*" \
  --allowed-hosts "host.docker.internal:8931,localhost:8931,127.0.0.1:8931"
