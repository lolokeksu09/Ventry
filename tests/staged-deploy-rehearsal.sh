#!/usr/bin/env bash
# Exact restricted entrypoint against real Docker on a disposable hosted runner.
# No production credentials. All ventrylab.top requests resolve to loopback.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]]
[[ -z "${DOCKER_HOST:-}" && "$(docker context show)" == default ]]
root=/opt/ventry
[[ ! -e "$root" && ! -L "$root" ]]
[[ -z "$(docker ps -aq --filter label=com.docker.compose.project=ventry)" ]]
[[ -z "$(docker volume ls -q --filter name=ventry_)" ]]
tmp="$(mktemp -d "$RUNNER_TEMP/ventry-rehearsal.XXXXXXXX")"
repo="$(pwd)"
sudo install -d -o "$(id -u)" -g "$(id -g)" -m 755 "$root"
cleanup() {
  local rc=$?
  trap - EXIT
  if (( rc )); then
    docker ps -a --filter label=com.docker.compose.project=ventry
    docker logs --tail 40 ventry-web-1 2>&1 || true
  fi
  # The entire hosted runner is disposable. Do not remove any volumes or paths.
  exit "$rc"
}
trap cleanup EXIT

fixture() {
  local dir="$1" sha="$2" health="$3"
  mkdir -p "$dir/site" "$dir/deploy"
  cp "$repo/deploy/Dockerfile" "$repo/deploy/caddy-patched" "$dir/deploy/"
  # Reproduce non-executable artifact mode even if download behavior changes.
  chmod 0644 "$dir/deploy/caddy-patched"
  cmp "$repo/deploy/caddy-patched" "$dir/deploy/caddy-patched"
  stat -c 'Fixture Caddy mode=%a size=%s' "$dir/deploy/caddy-patched"
  cat > "$dir/compose.yaml" <<'YAML'
name: ventry
services:
  web:
    build:
      context: .
      dockerfile: deploy/Dockerfile
    ports:
      - "127.0.0.1:443:443"
    volumes:
      - ./site:/srv:ro
      - ./deploy/Caddyfile:/etc/caddy/Caddyfile:ro
      - caddy_data:/data
      - caddy_config:/config
    read_only: true
    cap_drop: [ALL]
    cap_add: [NET_BIND_SERVICE]
    security_opt: ["no-new-privileges:true"]
    tmpfs: [/tmp]
volumes:
  caddy_data:
  caddy_config:
YAML
  cat > "$dir/deploy/Caddyfile" <<CADDY
{
    admin off
    auto_https disable_redirects
}
https://ventrylab.top {
    tls internal
    root * /srv
    respond /healthz "$health" 200
    respond /__ventry_not_found__ 404
    file_server
}
CADDY
  printf '{"commit":"%s"}' "$sha" > "$dir/site/version.json"
  printf '<!doctype html><title>Ventry rehearsal</title>%s\n' "$sha" > "$dir/site/index.html"
}
sha_a="$(printf 'a%.0s' {1..40})"
sha_b="$(printf 'b%.0s' {1..40})"
sha_c="$(printf 'c%.0s' {1..40})"
fixture "$root" "$sha_a" ok
# Build exactly as the primary CI validation does, not through Compose Bake.
docker version --format '{{.Server.Version}}'
docker buildx version
docker build --pull -t ventry-web:rehearsal-baseline -f "$root/deploy/Dockerfile" "$root"
printf 'services:\n  web:\n    image: ventry-web:rehearsal-baseline\n' > "$tmp/baseline-image.yaml"
docker compose --project-name ventry --project-directory "$root" -f "$root/compose.yaml" -f "$tmp/baseline-image.yaml" up -d --no-build --pull never web
container="$(docker ps -q --filter label=com.docker.compose.project=ventry --filter label=com.docker.compose.service=web)"
for i in {1..30}; do
  if docker cp "$container:/data/caddy/pki/authorities/local/root.crt" "$tmp/root.crt" 2>/dev/null; then break; fi
  sleep 1
done
test -s "$tmp/root.crt"
export CURL_CA_BUNDLE="$tmp/root.crt"
get() {
  curl --noproxy '*' --resolve ventrylab.top:443:127.0.0.1 -fsS --max-time 5 "https://ventrylab.top$1"
}
for i in {1..30}; do
  if get /healthz | grep -Fxq ok; then break; fi
  sleep 1
done
get /version.json | cmp -s "$root/site/version.json" -
# Prove unrelated containers and both persistent Caddy mounts survive activation.
docker exec "$container" sh -c 'printf rehearsal > /data/ventry-fixture && printf rehearsal > /config/ventry-fixture'
docker run -d --name ventry-rehearsal-neighbor --label com.docker.compose.project=ventry-neighbor --entrypoint sleep "$(docker inspect --format '{{.Image}}' "$container")" 600 >/dev/null
neighbor="$(docker inspect --format '{{.Id}}' ventry-rehearsal-neighbor)"
deploy_fixture() {
  local dir="$1"
  python3 "$repo/tools/build-release-manifest.py" "$dir"
  tar -C "$dir" -czf "$tmp/release.tar.gz" compose.yaml site deploy
  SSH_ORIGINAL_COMMAND=ventry-deploy bash "$repo/deploy/ventry-github-status" < "$tmp/release.tar.gz"
}
assert_survival() {
  local current
  current="$(docker ps -q --filter label=com.docker.compose.project=ventry --filter label=com.docker.compose.service=web)"
  [[ "$(docker inspect --format '{{.Id}} {{.State.Running}}' ventry-rehearsal-neighbor)" == "$neighbor true" ]]
  docker exec "$current" sh -c 'test "$(cat /data/ventry-fixture)" = rehearsal && test "$(cat /config/ventry-fixture)" = rehearsal'
}
SSH_ORIGINAL_COMMAND=ventry-deploy-capabilities bash "$repo/deploy/ventry-github-status" | grep -Fxq VENTRY_STAGED_DEPLOY_V2
fixture "$tmp/good" "$sha_b" ok
deploy_fixture "$tmp/good" | tee "$tmp/good.log"
grep -Fxq VENTRY_DEPLOY_OK "$tmp/good.log"
good="$(readlink -f "$root/current")"
get /version.json | cmp -s "$tmp/good/site/version.json" -
assert_survival
test ! -e "$root/.activation-pending"
echo VENTRY_REHEARSAL_ACTIVATION_OK

fixture "$tmp/bad" "$sha_c" deliberately-failed-health
if deploy_fixture "$tmp/bad" > "$tmp/bad.log" 2>&1; then
  echo 'Injected bad health unexpectedly activated' >&2
  exit 1
fi
cat "$tmp/bad.log"
grep -Fxq VENTRY_ROLLBACK_OK "$tmp/bad.log"
[[ "$(readlink -f "$root/current")" == "$good" ]]
get /version.json | cmp -s "$tmp/good/site/version.json" -
get /healthz | grep -Fxq ok
assert_survival
test ! -e "$root/.activation-pending"
echo VENTRY_REHEARSAL_ROLLBACK_OK

# A pending marker must refuse a new activation before any input is read.
printf 'synthetic rehearsal marker\n' > "$root/.activation-pending"
if SSH_ORIGINAL_COMMAND=ventry-deploy bash "$repo/deploy/ventry-github-status" </dev/null > "$tmp/pending.log" 2>&1; then
  echo 'Pending activation unexpectedly allowed' >&2; exit 1
fi
grep -Fxq VENTRY_DEPLOY_RECOVERY_REQUIRED "$tmp/pending.log"
get /version.json | cmp -s "$tmp/good/site/version.json" -
assert_survival
echo VENTRY_REHEARSAL_RECOVERY_GUARD_OK
