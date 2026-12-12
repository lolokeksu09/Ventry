#!/usr/bin/env bash
set -euo pipefail
image="${VENTRY_CADDY_IMAGE:-ventry-caddy:patched-test}"
name="ventry-license-ci-${GITHUB_RUN_ID:-local}-$$"
tmp="$(mktemp -d)"
cleanup() {
  if [[ -n "${mock_pid:-}" ]]; then kill "$mock_pid" 2>/dev/null || true; fi
  docker rm -f "$name-front" "$name-back" >/dev/null 2>&1 || true
  docker network rm "$name" >/dev/null 2>&1 || true
  rm -rf "$tmp"
}
trap cleanup EXIT
# Test the production license site block with HTTP instead of ACME.
sed 's/^license[.]ventrylab[.]top {/http:\/\/license.ventrylab.top {/' delivery/public/license.Caddyfile > "$tmp/front"
# Test same block is shipped in the real site config.
python3 - <<'PY'
from pathlib import Path
assert Path("deploy/Caddyfile").read_text().endswith(Path("delivery/public/license.Caddyfile").read_text())
PY
# Exercise the exact MCP route with an isolated Unix socket and no live credentials.
mkdir "$tmp/mcp"
sed -n '/^mcp[.]ventrylab[.]top {$/,/^}$/p' deploy/Caddyfile | sed 's|^mcp[.]ventrylab[.]top {|http://mcp.ventrylab.top {|' >> "$tmp/front"
node --input-type=module - "$tmp/mcp/gateway.sock" <<'NODE' &
import http from 'node:http';
import fs from 'node:fs';
const path = process.argv[2];
http.createServer((req, res) => {
  const valid = req.headers.host === 'mcp.ventrylab.top' && req.method === 'POST' && req.url === '/mcp';
  res.writeHead(valid ? 401 : 400);
  res.end('socket-fixture');
}).listen(path, () => fs.chmodSync(path, 0o666));
NODE
mock_pid=$!
cat > "$tmp/back" <<'CADDY'
:18090 {
    respond "{http.request.header.X-Ventry-Client-IP}" 200
}
CADDY
docker network create "$name" >/dev/null
docker run -d --name "$name-back" --network "$name" --network-alias ventry-public-gateway -v "$tmp/back:/etc/caddy/Caddyfile:ro" "$image" >/dev/null
docker run -d --name "$name-front" --network "$name" -p 127.0.0.1:18089:80 -v "$tmp/front:/etc/caddy/Caddyfile:ro" -v "$tmp/mcp:/run/ventry-mcp:ro" "$image" >/dev/null
url=http://127.0.0.1:18089
for i in $(seq 1 30); do
  if curl -fsS -H 'Host: license.ventrylab.top' -H 'X-Ventry-Client-IP: 203.0.113.99' -X POST "$url/api/v1/entitlement" > "$tmp/body"; then break; fi
  sleep 1
done
python3 - "$tmp/body" <<'PY'
import ipaddress,sys
ip=ipaddress.ip_address(open(sys.argv[1]).read().strip())
assert str(ip)!="203.0.113.99"
PY
for path in / /download /download.js /api/v1/download /api/v1/session /api/v1/projects /api/v1/customers/x /api/v1/subscriptions/x/grant; do
  for method in GET POST; do
    test "$(curl -sS -H 'Host: license.ventrylab.top' -X "$method" -o /dev/null -w '%{http_code}' "$url$path")" = 404
  done
done
for path in /api/v1/activate /api/v1/entitlement /api/v1/backups/list /api/v1/backups/1/read /api/v1/backups/3/put; do
  test "$(curl -sS -H 'Host: license.ventrylab.top' -X GET -o /dev/null -w '%{http_code}' "$url$path")" = 404
  test "$(curl -sS -H 'Host: license.ventrylab.top' -X POST -o /dev/null -w '%{http_code}' "$url$path")" = 200
done
for path in /api/v1/backups/0/put /api/v1/backups/4/read /api/v1/backups/delete /api/v1/backups/1/put/; do
  test "$(curl -sS -H 'Host: license.ventrylab.top' -X POST -o /dev/null -w '%{http_code}' "$url$path")" = 404
done
echo LICENSE_INGRESS_BOUNDARY_OK

test -S "$tmp/mcp/gateway.sock"
status="$(curl -sS -H 'Host: mcp.ventrylab.top' -X POST -o "$tmp/reply" -w '%{http_code}' "$url/mcp")"
test "$status" = 401
grep -Fxq socket-fixture "$tmp/reply"
for request in 'GET /mcp' 'POST /' 'POST /mcp/extra'; do
  read -r method path <<< "$request"
  test "$(curl -sS -H 'Host: mcp.ventrylab.top' -X "$method" -o /dev/null -w '%{http_code}' "$url$path")" = 404
done
echo MCP_SOCKET_INGRESS_OK
