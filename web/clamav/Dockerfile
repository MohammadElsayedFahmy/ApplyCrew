# The virus scanner for email attachments (Debian's ClamAV, which runs on Intel and Apple computers alike).
# Its daemon listens only inside the app's private network; its virus definitions refresh every few hours.
FROM node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb
RUN apt-get update && apt-get install -y --no-install-recommends clamav-daemon clamav-freshclam ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && chown clamav:clamav /var/lib/clamav
COPY web/clamav/clamd.conf web/clamav/freshclam.conf /etc/clamav/
COPY web/clamav/start.sh /start.sh
USER clamav
CMD ["sh", "/start.sh"]
