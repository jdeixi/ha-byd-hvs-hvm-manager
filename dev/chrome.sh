#!/bin/sh
# Chrome ohne Fenster für die Browser-Prüfungen von 2.0: sh dev/chrome.sh start|stop
# Eigener Port 9350 und eigenes Profil (nie 9333/9336 – die gehören anderen Tabs).
P=${CHROME_PORT:-9350}; PROFIL=${TMPDIR:-/tmp}/zwei-null-chrome-$P
C="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
if [ "$1" = stop ]; then
  pkill -f -- "--user-data-dir=$PROFIL" 2>/dev/null; rm -rf "$PROFIL"; exit 0
fi
if curl -s -m 2 "http://127.0.0.1:$P/json/version" >/dev/null 2>&1; then echo "Port $P ist belegt"; exit 1; fi
mkdir -p "$PROFIL"
"$C" --headless=new --remote-debugging-port=$P --user-data-dir="$PROFIL" --no-first-run --no-default-browser-check \
  --window-size=1280,900 about:blank >/dev/null 2>&1 &
for i in 1 2 3 4 5 6 7 8 9 10; do curl -s -m 1 "http://127.0.0.1:$P/json/version" >/dev/null 2>&1 && { echo "Chrome auf $P"; exit 0; }; sleep 1; done
echo "Chrome startet nicht"; exit 1
