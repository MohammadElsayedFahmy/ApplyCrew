#!/bin/sh
# Starts the crew's browser, the web terminals and the control panel. Every service listens only inside the
# container; nginx is the one gatekeeper on the published ports (see nginx.conf.tmpl).
set -e
mkdir -p "$HOME" /data/chrome /data/logs/services
cd /srv && python3 -m app.init

# Optional password for the terminal and browser view (the panel reads APP_PASSWORD itself)
: > "$HOME/.kasmpasswd"
SCREEN_AUTH='$http_authorization'
if [ -n "$APP_PASSWORD" ]; then
  if [ "${#APP_PASSWORD}" -lt 6 ]; then
    echo "APP_PASSWORD must be at least 6 characters. Change it in the .env file, then start ApplyCrew again."; exit 1
  fi
  SCREEN_PASSWORD=$APP_PASSWORD
else
  # The screen listens on a port, which a page in the crew's browser could try: give it a password only nginx knows
  SCREEN_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_hex(24))')
  SCREEN_AUTH="\"Basic $(printf 'crew:%s' "$SCREEN_PASSWORD" | base64 -w0)\""
fi
# Terminals: nginx checks the password, so it never sits on a command line (where any program in the container could read it)
TERM_AUTH='default 1;'
[ -n "$APP_PASSWORD" ] && TERM_AUTH="default 0; \"Basic $(printf 'crew:%s' "$APP_PASSWORD" | base64 -w0)\" 1;"
printf '%s\n%s\n' "$SCREEN_PASSWORD" "$SCREEN_PASSWORD" | kasmvncpasswd -u crew -w "$HOME/.kasmpasswd" >/dev/null 2>&1
unset SCREEN_PASSWORD

# Host names allowed to reach ApplyCrew: this computer, plus any in APP_HOSTS (comma-separated, e.g. a LAN name)
HOSTS='localhost|127\.0\.0\.1|\[::1\]'
P=${APP_PORT:-8080}  # the port this computer uses for the panel (see docker-compose.yml)
PANEL="http://localhost:$P http://127.0.0.1:$P"
if [ -n "${APP_HOSTS:-}" ] && [ -z "$APP_PASSWORD" ]; then
  echo "APP_HOSTS is ignored without APP_PASSWORD: other devices would get in with no password."; APP_HOSTS=""
fi
for h in $(echo "${APP_HOSTS:-}" | tr ',' ' '); do
  case "$h" in *[!A-Za-z0-9.-]*) echo "Ignoring APP_HOSTS entry '$h'"; continue ;; esac
  HOSTS="$HOSTS|$(echo "$h" | sed 's/\./\\./g')"; PANEL="$PANEL http://$h:$P"
done
sed -e "s#__HOSTS__#$HOSTS#g" -e "s#__PANEL__#$PANEL#g" -e "s#__SCREEN_AUTH__#$SCREEN_AUTH#g" -e "s#__TERM_AUTH__#$TERM_AUTH#g" /srv/nginx.conf.tmpl > /tmp/nginx.conf
nginx -t -c /tmp/nginx.conf -e /dev/stderr 2>/dev/null || { echo "nginx config invalid"; nginx -t -c /tmp/nginx.conf; exit 1; }

# Each background service restarts by itself if it stops. Locks left by a shutdown or restart are cleared
# first, or the virtual screen refuses to start and takes the browser down with it.
# keep NAME COMMAND...: the loop shell traps signals and starts the service in its own session, so a service that
# dies (or takes its process group with it) can't take its restarter down too. Output goes to /data/logs/services/NAME.log.
keep() {
  name=$1; shift
  ( set +e  # the script runs with set -e: without this, the first service that exits non-zero ends its own restart loop
    trap : INT TERM HUP QUIT PIPE
    while true; do
      log=/data/logs/services/$name.log
      [ -f "$log" ] && [ "$(wc -c < "$log")" -gt 1000000 ] && mv -f "$log" "$log.1"
      echo "--- start $(date -u +%FT%TZ)" >> "$log"
      setsid "$@" >> "$log" 2>&1 < /dev/null
      echo "--- exit $? $(date -u +%FT%TZ)" >> "$log"
      sleep 2
    done ) &
  LOOPS="$LOOPS $!"
}
LOOPS=""
rm -f /tmp/.X99-lock /tmp/.X11-unix/X99 /data/chrome/SingletonLock /data/chrome/SingletonSocket /data/chrome/SingletonCookie

keep nginx nginx -c /tmp/nginx.conf -e /dev/stderr -g 'daemon off;'
# The crew's screen: KasmVNC streams it (inside the container on 16080) and resizes to fit the window.
# -publicIP: without it KasmVNC looks up a public IP over STUN and exits when the network blocks that.
keep screen sh -c "rm -f /tmp/.X99-lock /tmp/.X11-unix/X99; exec Xvnc :99 -geometry 1440x900 -depth 24 -websocketPort 16080 \
  -httpd /usr/share/kasmvnc/www -SecurityTypes None -sslOnly 0 -interface 127.0.0.1 -FrameRate 30 -AlwaysShared -publicIP 127.0.0.1 \
  -KasmPasswordFile $HOME/.kasmpasswd -DisableBasicAuth 0 -BlacklistThreshold 1000000"
for i in 1 2 3 4 5 6 7 8 9 10; do [ -e /tmp/.X11-unix/X99 ] && break; sleep 0.5; done
# Keeps Chrome filling the screen whatever its size
keep windows matchbox-window-manager -use_titlebar no
# Chromium also restarts if the owner closes it. Its profile (sign-ins) lives in the /data volume.
# Chrome's own sandbox protects the container from the job pages it opens. It needs the seccomp.json next to the
# compose file; where the computer doesn't allow it, Chrome still starts, with the container as the only boundary.
export SANDBOX=""
if ! timeout 30 chromium --headless=new --disable-gpu --user-data-dir=/tmp/sandbox-test --dump-dom about:blank >/dev/null 2>&1; then
  SANDBOX="--no-sandbox --test-type"
  echo "Chrome's sandbox isn't available here: running it without (the container is the boundary)."
fi
rm -rf /tmp/sandbox-test
keep chrome sh -c 'rm -f /data/chrome/SingletonLock; exec chromium $SANDBOX --no-first-run --no-default-browser-check \
  --hide-crash-restore-bubble --lang=en-US --accept-lang=en-US,en \
  --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222 --user-data-dir=/data/chrome \
  --start-maximized https://www.google.com'
# The panel and terminals listen on socket files, not ports, so no web page can open them directly
# Web terminal opens in the workspace, where `claude`, `codex` or `gemini` + "Start" runs the setup
# -O: only pages from the same address may connect to a terminal
keep terminal ttyd -i /tmp/terminal.sock -W -O -t titleFixed=ApplyCrew -t fontSize=15 -w /data/workspace bash -l
# Sign-in box: only runs /srv/signin.sh <agent>, which allows nothing but the three logins
keep signin ttyd -i /tmp/signin.sock -W -O -a -t titleFixed="ApplyCrew sign-in" -t fontSize=15 -t disableReconnect=true /srv/signin.sh
# Setup chat: only runs /srv/setup.sh <agent>, which starts that agent with "Start"
keep setup ttyd -i /tmp/setup.sock -W -O -a -t titleFixed="ApplyCrew setup" -t fontSize=15 /srv/setup.sh
# A service that hangs without exiting is ended (its loop starts it again); long logs are cut back
keep watchdog sh -c 'ok() { curl -s -m 10 -o /dev/null "$@" || { sleep 20; curl -s -m 10 -o /dev/null "$@"; }; }
  while sleep 60; do
    ok http://127.0.0.1:9222/json/version || { c=$(pgrep -o -x chromium) && kill -INT $c && sleep 20 && kill -0 $c 2>/dev/null && kill -9 $c; } # INT saves sign-ins first
    ok http://127.0.0.1:16080/ || pkill -9 -x Xvnc
    for n in terminal signin setup; do ok --unix-socket /tmp/$n.sock http://localhost/ || pkill -9 -f "^ttyd -i /tmp/$n.sock "; done
    for f in /data/logs/services/*.log; do [ "$(wc -c < "$f")" -gt 1000000 ] && cp "$f" "$f.1" && : > "$f"; done
  done'

uvicorn app.main:app --uds /tmp/panel.sock --no-access-log &
APP=$!
# On stop or restart, let Chrome save its sign-ins before the container goes away
stop() {
  kill -KILL $LOOPS 2>/dev/null || true
  c=$(pgrep -o -x chromium) && kill -INT "$c" 2>/dev/null || true  # INT writes cookies to disk; TERM was seen not to
  n=0; while [ -n "$c" ] && kill -0 "$c" 2>/dev/null && [ $n -lt 300 ]; do sleep 0.1; n=$((n+1)); done  # up to 30 s: Google signs out a session whose cookies weren't saved
  kill -TERM $APP 2>/dev/null || true; wait $APP || true; exit 0
}
trap stop TERM INT
wait $APP
