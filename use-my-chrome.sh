#!/bin/bash
# ApplyCrew: lets the crew use your own Chrome (Linux). Run: ./use-my-chrome.sh  and keep it running.
# On Linux the container reaches your computer through Docker's own network address, so the helper
# listens there (not on your local network).
TOKEN_FILE="$HOME/.applycrew/chrome-token"
command -v npx >/dev/null 2>&1 || { echo "Node.js is needed: https://nodejs.org"; exit 1; }
if [ ! -s "$TOKEN_FILE" ]; then
  echo "First time only: in Chrome, click the Playwright extension's icon and copy the token it shows."
  read -r -p "Paste the token here and press Enter: " TOKEN
  TOKEN="$(echo "$TOKEN" | sed 's/.*=//; s/[[:space:]]//g')"
  mkdir -p "$(dirname "$TOKEN_FILE")" && umask 077 && printf '%s' "$TOKEN" > "$TOKEN_FILE"
fi
export PLAYWRIGHT_MCP_EXTENSION_TOKEN="$(cat "$TOKEN_FILE")"
DOCKER_IP="$(ip -4 addr show docker0 2>/dev/null | awk '/inet /{sub(/\/.*/,"",$2); print $2; exit}')"
echo "The helper is starting${DOCKER_IP:+ on $DOCKER_IP}. Keep this and Chrome open while the crew works."
exec npx -y @playwright/mcp@0.0.86 --extension --port 8931 --blocked-origins "http://localhost:*;http://127.0.0.1:*" ${DOCKER_IP:+--host "$DOCKER_IP"} \
  --allowed-hosts "host.docker.internal:8931,localhost:8931,127.0.0.1:8931${DOCKER_IP:+,$DOCKER_IP:8931}"
