#!/usr/bin/env bash
# Fixture test: stubs df, aws and docker on PATH; never calls AWS.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/bin" "$work/state"

cat > "$work/bin/df" <<'STUB'
#!/usr/bin/env bash
pct="$(cat "$FAKE_DF_PCT")"
if [[ "$*" == *-Ph* ]]; then
  printf 'Filesystem Size Used Avail Use%% Mounted on\n/dev/x 16G 15G 1G %s%% /\n' "$pct"
else
  printf 'Filesystem 1024-blocks Used Available Capacity Mounted on\n/dev/x 16000 15000 1000 %s%% /\n' "$pct"
fi
STUB
cat > "$work/bin/aws" <<'STUB'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$FAKE_AWS_LOG"
STUB
cat > "$work/bin/docker" <<'STUB'
#!/usr/bin/env bash
echo "Build Cache 2GB"
STUB
chmod +x "$work/bin/"*

export PATH="$work/bin:$PATH" FAKE_DF_PCT="$work/pct" FAKE_AWS_LOG="$work/aws.log"
export DISK_ALERT_STATE_DIR="$work/state" DISK_ALERT_TOPIC_ARN="arn:aws:sns:eu-central-1:000000000000:test"
export DISK_ALERT_THRESHOLD=85 DISK_ALERT_HOST_LABEL=test-host
touch "$work/aws.log"
run() { echo "$1" > "$work/pct"; bash "$here/portfolio-disk-alert.sh"; }
publishes() { grep -c "sns publish" "$work/aws.log" || true; }
fail() { echo "FAIL: $*" >&2; exit 1; }

[[ "$(run 42)" == "ok: / 42% < 85%" ]] || fail "below threshold"
[[ "$(publishes)" == 0 ]] || fail "no publish below threshold"

[[ "$(run 91)" == alerted* ]] || fail "alert at 91%"
[[ "$(publishes)" == 1 ]] || fail "one publish on alert"
grep -q -- "--subject \[portfolio\] Disk 91% used on test-host" "$work/aws.log" || fail "subject"
grep -q "Build Cache 2GB" "$work/aws.log" || fail "docker details in message"

[[ "$(run 93)" == "still high: / 93% (repeat suppressed)" ]] || fail "repeat suppressed"
[[ "$(publishes)" == 1 ]] || fail "no second publish within repeat window"

DISK_ALERT_REPEAT_SECONDS=0 run 94 >/dev/null
[[ "$(publishes)" == 2 ]] || fail "repeat after window"

[[ "$(run 60)" == "recovered: / 60%" ]] || fail "recovery"
[[ "$(publishes)" == 3 ]] || fail "one recovery publish"
[[ "$(run 60)" == "ok: / 60% < 85%" ]] || fail "no repeated recovery"
[[ "$(publishes)" == 3 ]] || fail "recovery sent once"

if DISK_ALERT_TOPIC_ARN="" run 90 2>/dev/null; then fail "missing topic must fail"; fi
[[ "$(DISK_ALERT_TOPIC_ARN="" DISK_ALERT_DRY_RUN=1 run 90)" == "DRY RUN: [portfolio] Disk 90% used on test-host"* ]] || fail "dry run"
[[ "$(publishes)" == 3 ]] || fail "dry run never publishes"
echo "disk alert tests passed"
