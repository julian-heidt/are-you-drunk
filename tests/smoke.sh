#!/usr/bin/env bash
# Builds the app image, starts it from docker-compose.yml, calls it, and checks
# that it comes back after a clean exit. CI and laptops run the same command:
#
#   bash tests/smoke.sh [repo-dir]
#
# repo-dir defaults to this checkout. It takes another one to test an old commit.
set -uo pipefail

# pwd -W gives Git Bash a C:/ path that the native docker CLI accepts.
abspath() { (cd "$1" && { pwd -W 2>/dev/null || pwd; }); }
here=$(abspath "$(dirname "$0")")
repo=$(abspath "${1:-$here/..}") || exit 2
rerun="bash tests/smoke.sh${1:+ $(printf '%q' "$repo")}"

project="ayd-smoke-$$-$RANDOM"
export SMOKE_IMAGE="$project-image"
compose=(docker compose -p "$project" -f "$repo/docker-compose.yml" -f "$here/smoke.compose.yml")
cid=""

cleanup() {
  "${compose[@]}" down --volumes --remove-orphans --timeout 5 >/dev/null 2>&1 ||
    echo "warning: cleanup failed, check: docker compose -p $project ps -a" >&2
  if docker image inspect "$SMOKE_IMAGE" >/dev/null 2>&1; then
    docker image rm "$SMOKE_IMAGE" >/dev/null 2>&1 || echo "warning: image $SMOKE_IMAGE is left" >&2
  fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# Prints every block of docker-compose.yml under the given key, with line numbers.
show_block() {
  awk -v key="$1:" '
    { sub(/\r$/, ""); match($0, /^ */); indent = RLENGTH }
    inside && NF && indent <= base { inside = 0 }
    !inside && $1 == key { inside = 1; found = 1; base = indent }
    inside { print NR ": " $0 }
    END { if (!found) print "there is no \"" key "\" block" }
  ' "$repo/docker-compose.yml"
}

# fail <part> <expected> <happened> <docker-compose.yml key>
fail() {
  echo
  echo "SMOKE FAILED: $1"
  echo "Expected: $2"
  echo "Happened: $3"
  if [ -n "$cid" ]; then
    echo "--- container health log, newest last ---"
    docker inspect --format '{{if .State.Health}}{{range .State.Health.Log}}exit={{.ExitCode}} {{println .Output}}{{end}}{{else}}no healthcheck{{end}}' "$cid" |
      tail -n 15 | cut -c 1-300
    echo "--- last container log lines ---"
    docker logs --tail 30 "$cid" 2>&1 | cut -c 1-300
  fi
  echo "--- look at this part of docker-compose.yml ---"
  show_block "$4"
  echo "--- repeat it locally, from the repo root ---"
  echo "$rerun"
  exit 1
}

# URL of a path on the published port. Docker may pick a new port on restart.
url() {
  local address
  address=$(docker port "$cid" 5000/tcp 2>/dev/null | head -n 1)
  echo "http://${address:-127.0.0.1:0}$1"
}

# request <curl args>: sets $status and $body.
request() {
  local out
  out=$(curl -s -m 5 -w '\n%{http_code}' "$@" | tr -d '\r')
  status=${out##*$'\n'}
  body=${out%$'\n'*}
  body=${body%$'\n'}
}

echo "Building the image from $repo/app"
if ! out=$(docker build -t "$SMOKE_IMAGE" "$repo/app" 2>&1); then
  echo "$out" | tail -n 40
  fail build "docker build of app/ succeeds" "it failed, output above" image
fi

echo "Starting the service from docker-compose.yml"
started=$SECONDS
out=$("${compose[@]}" up -d --wait --wait-timeout 180 2>&1)
up=$?
cid=$("${compose[@]}" ps -a -q app 2>/dev/null)
health=""
[ -n "$cid" ] && health=$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}no healthcheck{{end}}' "$cid")
if [ "$up" != 0 ] || [ "$health" != healthy ]; then
  echo "$out" | tail -n 20
  fail start "docker compose up --wait ends with the container healthy" \
    "exit code $up, health '${health:-no container}' after $((SECONDS - started)) s" healthcheck
fi
echo "PASS healthy after $((SECONDS - started)) s"

request "$(url /health)"
if [ "$status" != 200 ] || [[ $body != *'"status":"healthy"'* ]]; then
  fail /health 'HTTP 200 with "status":"healthy" (see app/main.py)' "HTTP $status: $body" environment
fi
echo "PASS GET /health"

payload='{"weight":70,"gender":"male","current_drinks":2}'
want='{"drinks_to_reach_target":1.4,"time_to_sober":3.9}'
request -H 'Content-Type: application/json' -d "$payload" "$(url /api/calculate)"
if [ "$status" != 200 ] || [ "$body" != "$want" ]; then
  fail /api/calculate "HTTP 200 with $want for $payload (see app/calculator.py)" "HTTP $status: $body" environment
fi
echo "PASS POST /api/calculate"

# gunicorn exits 0 on SIGTERM, the case an "on-failure" restart policy ignores.
before=$(docker inspect --format '{{.State.StartedAt}}' "$cid")
if ! out=$(docker exec "$cid" sh -c 'kill -TERM 1' 2>&1); then
  fail restart "SIGTERM reaches the app process" "$out" restart_policy
fi
started=$SECONDS
back=""
while [ -z "$back" ] && ((SECONDS - started <= 30)); do
  sleep 1
  [ "$(docker inspect --format '{{.State.StartedAt}}' "$cid")" != "$before" ] || continue
  request "$(url /health)"
  if [ "$status" = 200 ] && ((SECONDS - started <= 30)); then back=$((SECONDS - started)); fi
done
if [ -z "$back" ]; then
  state=$(docker inspect --format 'running={{.State.Running}} exit={{.State.ExitCode}} restarts={{.RestartCount}} policy={{.HostConfig.RestartPolicy.Name}}' "$cid")
  fail restart "after a clean exit the app restarts and answers /health within 30 s" "no answer: $state" restart_policy
fi
# A non-zero exit would also restart under "on-failure", and prove nothing.
code=$(docker events --since "$before" --until 0s --filter "container=$cid" --filter event=die \
  --format '{{.Actor.Attributes.exitCode}}' | head -n 1)
if [ "$code" != 0 ]; then
  fail restart "the app exits with code 0 on SIGTERM" "exit code '$code'" restart_policy
fi
echo "PASS back $back s after a clean exit"
