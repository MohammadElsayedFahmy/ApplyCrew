# Get the virus definitions (retrying while the internet is down), keep them fresh, then scan.
until freshclam --stdout --quiet; do echo "Waiting for virus definitions..."; sleep 60; done
freshclam -d --checks=6 --stdout
exec clamd
