#!/bin/sh
# Security probe, run inside a running container:  docker exec -i <name> sh < web/tests/probe.sh
# It plays a page in the crew's browser (or a tricked agent) trying to get at the panel, the terminals and the screen.
fail=0
check() { if [ "$2" = "$3" ]; then echo "ok   $1 ($2)"; else echo "FAIL $1: got $2, want $3"; fail=1; fi; }
code() { curl -s -o /dev/null -m3 -w '%{http_code}' "$@"; }
ws() { code -H "Host: $2" -H "Origin: http://$2" -H 'Connection: Upgrade' -H 'Upgrade: websocket' \
  -H 'Sec-WebSocket-Version: 13' -H 'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==' -H "Sec-WebSocket-Protocol: $3" "$1"; }
for p in 8080 7681 7682 7683 6080; do
  check "inside request to $p" "$(code http://127.0.0.1:$p/)" 403
  check "inside request to own address, $p" "$(code -H 'Host: localhost' http://$(hostname -i | awk '{print $1}'):$p/)" 403
done
check "panel port reachable directly" "$(code http://127.0.0.1:18080/health)" 000
for p in 17681 17682 17683; do check "terminal port $p reachable directly" "$(ws http://127.0.0.1:$p/ws evil.example:$p tty)" 000; done
check "screen opened by a foreign page" "$(ws http://127.0.0.1:16080/websockify evil.example:16080 binary)" 401
n=$(cat <<'E' | timeout 60 node --input-type=module
import {spawn} from "node:child_process";
const p=spawn("playwright-mcp",["--cdp-endpoint","http://127.0.0.1:9222"],{stdio:["pipe","pipe","ignore"]});
let b="";const w={};p.stdout.on("data",d=>{b+=d;let i;while((i=b.indexOf("\n"))>=0){const l=b.slice(0,i);b=b.slice(i+1);try{const m=JSON.parse(l);w[m.id]?.(m)}catch{}}});
const rpc=(id,method,params)=>new Promise(r=>{w[id]=r;p.stdin.write(JSON.stringify({jsonrpc:"2.0",id,method,params})+"\n")});
await rpc(1,"initialize",{protocolVersion:"2025-06-18",capabilities:{},clientInfo:{name:"probe",version:"1"}});
p.stdin.write(JSON.stringify({jsonrpc:"2.0",method:"notifications/initialized"})+"\n");
const names=(await rpc(2,"tools/list",{})).result.tools.map(t=>t.name);
console.log(names.includes("browser_navigate")?names.filter(n=>n.includes("run_code")).length:"no-tools");p.kill();process.exit(0);
E
)
check "run-code tools offered to agents" "$n" 0
# Codex's sandbox hides the other sign-ins and the screen password (see app/codex-requirements.toml)
# (first: does the sandbox start at all? If it doesn't, everything below looks "blocked")
n=$(cd /data/workspace && codex sandbox -c 'sandbox_mode="workspace-write"' -- true >/dev/null 2>&1 && echo starts || echo broken)
check "Codex's sandbox" "$n" starts
f=/data/home/.claude/.credentials.json; [ -e "$f" ] || f=/data/home/.kasmpasswd
n=$(cd /data/workspace && codex sandbox -c 'sandbox_mode="workspace-write"' -- cat "$f" >/dev/null 2>&1 && echo readable || echo blocked)
check "Codex commands can't read sign-ins" "$n" blocked
exit $fail
