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
  # No --volumes: it also deletes named volumes that existed before this run.
  "${compose[@]}" down --remove-orphans --timeout 5 >/dev/null 2>&1 ||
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

# duration_seconds <Go duration, e.g. 2m0s>: prints whole seconds, rounded up.
duration_seconds() {
  awk -v d="$1" 'BEGIN {
    total = 0
    while (d != "") {
      if (match(d, /^[0-9]+(\.[0-9]+)?(ms|s|m|h)/) == 0) exit 1
      tok = substr(d, 1, RLENGTH)
      d = substr(d, RLENGTH + 1)
      match(tok, /(ms|s|m|h)$/)
      unit = substr(tok, RSTART)
      num = substr(tok, 1, RSTART - 1) + 0
      if (unit == "ms") total += num / 1000
      else if (unit == "s") total += num
      else if (unit == "m") total += num * 60
      else total += num * 3600
    }
    print int(total + 0.999)
  }'
}

# Swarm waits restart_policy.delay before it restarts a task. Plain Compose
# ignores the setting, so the delay is counted against the 30 s here.
rendered=$("${compose[@]}" config 2>&1) ||
  fail config "docker compose config renders both files" "$(printf '%s\n' "$rendered" | tail -n 3)" restart_policy
rendered=${rendered//$'\r'/}
delay_text=$(printf '%s\n' "$rendered" | awk '
  /^ *restart_policy:/ { inside = 1; base = match($0, /[^ ]/) - 1; next }
  inside && NF && match($0, /[^ ]/) - 1 <= base { inside = 0 }
  inside && $1 == "delay:" { print $2; exit }
')
delay_s=$(duration_seconds "${delay_text:-5s}") ||
  fail restart "restart_policy.delay is a duration such as 5s" "delay is '$delay_text'" restart_policy
if ((delay_s >= 30)); then
  fail restart "restart_policy.delay leaves time for a restart within 30 s" \
    "restart_policy.delay is '${delay_text:-5s}' in docker-compose.yml, which uses up all 30 s" restart_policy
fi
budget=$((30 - delay_s))

# The app must have its own healthcheck. Without one, the Dockerfile's
# HEALTHCHECK is used and this file's healthcheck settings are not tested.
if ! printf '%s\n' "$rendered" | awk '
  /^  app:$/ { svc = 1; next }
  /^[^ ]/ || /^  [^ ]/ { svc = 0 }
  svc && /^    healthcheck:$/ { found = 1 }
  END { exit !found }
'; then
  fail healthcheck "docker-compose.yml gives the app service its own healthcheck" \
    "the rendered app service has none, so the Dockerfile HEALTHCHECK would be used" healthcheck
fi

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
while [ -z "$back" ] && ((SECONDS - started <= budget)); do
  sleep 1
  [ "$(docker inspect --format '{{.State.StartedAt}}' "$cid")" != "$before" ] || continue
  request "$(url /health)"
  if [ "$status" = 200 ] && ((SECONDS - started <= budget)); then back=$((SECONDS - started)); fi
done
if [ -z "$back" ]; then
  state=$(docker inspect --format 'running={{.State.Running}} exit={{.State.ExitCode}} restarts={{.RestartCount}} policy={{.HostConfig.RestartPolicy.Name}}' "$cid")
  fail restart "after a clean exit the app restarts and answers /health within $budget s (30 s less restart_policy.delay of ${delay_text:-5s})" "no answer: $state" restart_policy
fi
# A non-zero exit would also restart under "on-failure", and prove nothing.
code=$(docker events --since "$before" --until 0s --filter "container=$cid" --filter event=die \
  --format '{{.Actor.Attributes.exitCode}}' | head -n 1)
if [ "$code" != 0 ]; then
  fail restart "the app exits with code 0 on SIGTERM" "exit code '$code'" restart_policy
fi
echo "PASS back $back s after a clean exit"
