# Build from the repository root:  docker build -f web/Dockerfile -t applycrew .
# Pinned to one exact image so every build starts the same. To update: docker buildx imagetools inspect node:22-bookworm-slim
FROM node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb

# Browser the crew drives (Chromium on a virtual screen you can watch), web terminal, Python
RUN apt-get update && apt-get install -y --no-install-recommends \
      chromium matchbox-window-manager xdotool nginx-light tzdata \
      python3 python3-venv git curl ca-certificates fonts-liberation fonts-noto-core procps \
      libreoffice-writer-nogui \
    && rm -rf /var/lib/apt/lists/*
ARG TARGETARCH
# KasmVNC: streams the crew's browser to your browser, sharp, resizing, with copy and paste. Official release, pinned.
RUN curl -fsSL -o /tmp/kasmvnc.deb \
      "https://github.com/kasmtech/KasmVNC/releases/download/v1.5.2/kasmvncserver_debian_bookworm_1.5.2_$TARGETARCH.deb" \
    && echo "$([ "$TARGETARCH" = arm64 ] && echo b847429cbcf95736fdd5c3be682eea38cae4d689f012eec9c2d5f221b175d1c2 || echo 5f4bfda43e89178782eac37ae463b1d95d16ac5e45da8b7989ec75404e764993)  /tmp/kasmvnc.deb" | sha256sum -c - \
    && apt-get update && apt-get install -y --no-install-recommends /tmp/kasmvnc.deb \
    && rm -rf /tmp/kasmvnc.deb /var/lib/apt/lists/*
# Web terminal (not packaged in Debian): official release binary, pinned
RUN curl -fsSL -o /usr/local/bin/ttyd \
      "https://github.com/tsl0922/ttyd/releases/download/1.7.7/ttyd.$([ "$TARGETARCH" = arm64 ] && echo aarch64 || echo x86_64)" \
    && echo "$([ "$TARGETARCH" = arm64 ] && echo b38acadd89d1d396a0f5649aa52c539edbad07f4bc7348b27b4f4b7219dd4165 || echo 8a217c968aba172e0dbf3f34447218dc015bc4d5e59bf51db2f2cd12b7be4f55)  /usr/local/bin/ttyd" | sha256sum -c - \
    && chmod +x /usr/local/bin/ttyd && ttyd --version

# The three agent programs, plus the browser bridge they all share
RUN npm install -g --no-audit --no-fund \
      @anthropic-ai/claude-code@2.1.332 @openai/codex@0.172.0 @google/gemini-cli@0.71.1 @playwright/mcp@0.0.86 \
    && npm cache clean --force && rm -rf /root/.cache
# The browser bridge's "run code" tool runs any program in the container, and every agent may use the bridge, so a
# tricked agent must not have it. Move it to a capability nobody switches on; the build fails if that stops working.
RUN f="$(npm root -g)/@playwright/mcp/node_modules/playwright-core/lib/coreBundle.js" \
    && perl -0pi -e 's/capability: "core",(\s+schema: \{\s+name: "browser_run_code_unsafe")/capability: "off",$1/' "$f" \
    && perl -0ne 'exit(!/capability: "off",\s+schema: \{\s+name: "browser_run_code_unsafe"/)' "$f"

ENV VIRTUAL_ENV=/opt/venv PATH=/opt/venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    APPLYCREW_DATA=/data HOME=/data/home DISPLAY=:99 NO_BROWSER=true DISABLE_AUTOUPDATER=1
# requirements.lock pins every package by hash (made from requirements.txt: see web/README.md)
COPY web/requirements.lock /srv/requirements.lock
RUN python3 -m venv /opt/venv && pip install --no-cache-dir --require-hashes --no-deps -r /srv/requirements.lock \
    && pip uninstall -y setuptools pip

# The original ApplyCrew instructions and scripts (only public files: see .dockerignore)
COPY CLAUDE.md SETUP.md RUN_ROUND.md AGENT_BRIEF.md ASHFORD_BRIEF.md FRIEND_BRIEF.md README.md LICENSE NOTICE /opt/applycrew/
COPY blank /opt/applycrew/blank
COPY scripts /opt/applycrew/scripts
COPY templates /opt/applycrew/templates
COPY dashboard /opt/applycrew/dashboard
COPY sterling /opt/applycrew/sterling
COPY ashford /opt/applycrew/ashford
COPY .claude /opt/applycrew/.claude
RUN chmod -R a+rX /opt/applycrew

# The control panel
COPY web/app /srv/app
# Codex's limits: no command it runs may read the other sign-ins, the screen password or the browser's cookies
COPY web/app/codex-requirements.toml /etc/codex/requirements.toml
# Chromium must not sign itself in to Google: its account sync ("Dice") then signs Gmail out on the web at every restart
COPY web/chromium-policy.json /etc/chromium/policies/managed/applycrew.json
COPY edition.json /srv/edition.json
COPY web/entrypoint.sh web/signin.sh web/setup.sh web/nginx.conf.tmpl /srv/
WORKDIR /srv
# the web terminal and agents that start a login shell get the same Python as the app
RUN echo 'export PATH=/opt/venv/bin:$PATH' > /etc/profile.d/venv.sh

# Nothing in the app runs npm or yarn, and their bundled packages carry most of the published advisories
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/corepack /opt/yarn-* \
    && rm -f /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack /usr/local/bin/yarn /usr/local/bin/yarnpkg
RUN useradd --create-home --uid 10001 crew && mkdir -p /data /mail /reader && chown crew /data /mail /reader && chmod 700 /mail /reader && chmod -R a+rX /srv && chmod +x /srv/entrypoint.sh /srv/signin.sh /srv/setup.sh
USER crew
VOLUME ["/data"]

# 8080 control panel · 7681 terminal · 7682 sign-in · 7683 setup chat · 6080 the crew's browser
EXPOSE 8080 7681 7682 7683 6080
# Healthy means the panel, nginx, the browser, its screen and all three terminals answer
HEALTHCHECK --interval=30s --timeout=20s --start-period=40s CMD curl -fsm3 -o /dev/null --unix-socket /tmp/panel.sock http://localhost/health \
    && for p in 8080 16080; do curl -sm3 -o /dev/null http://127.0.0.1:$p/ || exit 1; done \
    && curl -fsm3 -o /dev/null http://127.0.0.1:9222/json/version \
    && for n in terminal signin setup; do curl -sm3 -o /dev/null --unix-socket /tmp/$n.sock http://localhost/ || exit 1; done
ENTRYPOINT ["/srv/entrypoint.sh"]
