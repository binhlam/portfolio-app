#!/usr/bin/env bash
# Email the deploy-alert SNS topic when a filesystem is nearly full.
#
# Runs from a systemd timer on the host itself, so it keeps working when Prometheus,
# Grafana or Docker are the services that ran out of space. It alerts once when usage
# crosses the threshold, repeats at most every DISK_ALERT_REPEAT_SECONDS while usage
# stays high, and sends one recovery message when usage drops below the threshold.
set -euo pipefail

THRESHOLD="${DISK_ALERT_THRESHOLD:-85}"
MOUNT="${DISK_ALERT_MOUNT:-/}"
REPEAT_SECONDS="${DISK_ALERT_REPEAT_SECONDS:-21600}"
STATE_DIR="${DISK_ALERT_STATE_DIR:-/var/lib/portfolio-disk-alert}"
REGION="${AWS_REGION:-eu-central-1}"
DRY_RUN="${DISK_ALERT_DRY_RUN:-0}"
HOST_LABEL="${DISK_ALERT_HOST_LABEL:-$(hostname)}"

if [[ "$DRY_RUN" != 1 && -z "${DISK_ALERT_TOPIC_ARN:-}" ]]; then
  echo "DISK_ALERT_TOPIC_ARN is required unless DISK_ALERT_DRY_RUN=1" >&2
  exit 2
fi

used="$(df -P "$MOUNT" | awk 'NR == 2 { gsub("%", "", $5); print $5 }')"
available="$(df -Ph "$MOUNT" | awk 'NR == 2 { print $4 }')"
size="$(df -Ph "$MOUNT" | awk 'NR == 2 { print $2 }')"
if ! [[ "$used" =~ ^[0-9]+$ ]]; then
  echo "Could not read usage for $MOUNT" >&2
  exit 2
fi

state_file="$STATE_DIR/last-alert"
now="$(date +%s)"
mkdir -p "$STATE_DIR"

publish() {
  local subject="$1" message="$2"
  if [[ "$DRY_RUN" == 1 ]]; then
    printf 'DRY RUN: %s\n%s\n' "$subject" "$message"
    return
  fi
  aws sns publish --region "$REGION" --topic-arn "$DISK_ALERT_TOPIC_ARN" \
    --subject "$subject" --message "$message" >/dev/null
}

details() {
  # Best effort: the alert must still go out if Docker itself is unhealthy.
  timeout 20 docker system df 2>/dev/null || echo "docker system df unavailable"
}

if (( used >= THRESHOLD )); then
  last="$(cat "$state_file" 2>/dev/null || echo 0)"
  if (( now - last >= REPEAT_SECONDS )); then
    publish "[portfolio] Disk ${used}% used on ${HOST_LABEL}" \
"Filesystem ${MOUNT} on ${HOST_LABEL} is ${used}% used (${available} free of ${size}); alert threshold ${THRESHOLD}%.

Docker usage:
$(details)

Usual first steps: docker builder prune -af, check the Prometheus volume size, journalctl --vacuum-size=100M."
    echo "$now" > "$state_file"
    echo "alerted: ${MOUNT} ${used}% >= ${THRESHOLD}%"
  else
    echo "still high: ${MOUNT} ${used}% (repeat suppressed)"
  fi
elif [[ -f "$state_file" ]]; then
  publish "[portfolio] Disk recovered to ${used}% on ${HOST_LABEL}" \
"Filesystem ${MOUNT} on ${HOST_LABEL} is back to ${used}% used (${available} free of ${size}); threshold ${THRESHOLD}%."
  rm -f "$state_file"
  echo "recovered: ${MOUNT} ${used}%"
else
  echo "ok: ${MOUNT} ${used}% < ${THRESHOLD}%"
fi
