#!/usr/bin/env bash
# Post one pipeline event to Slack. Every stage has its own icon so the channel reads as a timeline:
#   ci-started   🔄  checks are running for a pull request
#   merged       🔀  a pull request was merged, checks run before the deployment
#   deploying    🚀  checks passed, the deployment to production has started
#   result       ✅ ❌  checks of a pull request passed or failed
#                🟢 🔴  the production deployment succeeded or failed
# Usage: notify-slack.sh <stage>. Reads SLACK_BOT_TOKEN and SLACK_CHANNEL; without them it skips.
# A Slack problem never fails the pipeline.
set -u
stage="${1:?stage}"

if [ -z "${SLACK_BOT_TOKEN:-}" ] || [ -z "${SLACK_CHANNEL:-}" ]; then
  echo "SLACK_BOT_TOKEN or SLACK_DEPLOY_CHANNEL is not configured. Skipping the Slack notification."
  exit 0
fi

branch="${GITHUB_HEAD_REF:-${GITHUB_REF_NAME:-}}"
target="${GITHUB_BASE_REF:-${GITHUB_REF_NAME:-}}"
sha="${COMMIT_SHA:-${GITHUB_SHA:-}}"
subject="$(printf '%s' "${COMMIT_MESSAGE:-}" | head -n 1 | cut -c1-150)"
pr_number="${PR_NUMBER:-}"
pr_title="${PR_TITLE:-}"
pr_url="${PR_URL:-}"

# A merge commit names its pull request; its title is the third line of the message.
if [ -z "$pr_number" ] && printf '%s' "$subject" | grep -Eq '^Merge pull request #[0-9]+'; then
  pr_number="$(printf '%s' "$subject" | sed -E 's/^Merge pull request #([0-9]+).*/\1/')"
  pr_title="$(printf '%s' "${COMMIT_MESSAGE:-}" | sed -n '3p' | cut -c1-150)"
  pr_url="${GITHUB_SERVER_URL}/${GITHUB_REPOSITORY}/pull/${pr_number}"
fi
what="${pr_title:-$subject}"
[ -n "$pr_number" ] && label="PR #${pr_number}" || label="${sha:0:7}"

mark() {
  case "$1" in
    success) echo "✅ passed" ;;
    failure) echo "❌ failed" ;;
    cancelled) echo "⚪ cancelled" ;;
    skipped) echo "⏭ skipped" ;;
    *) echo "… ${1:-pending}" ;;
  esac
}

fields="[]"
case "$stage" in
  ci-started)
    icon="🔄"; headline="CI is running for ${label}"
    sub="Frontend, backend and Terraform checks have started. Nothing is deployed from a pull request." ;;
  merged)
    icon="🔀"; headline="${label} merged into ${target}"
    [ -z "$pr_number" ] && headline="${label} pushed to ${target}"
    sub="Checks run once more on ${target}. The deployment to production starts when they pass." ;;
  deploying)
    icon="🚀"; headline="Deploying ${label} to production"
    sub="All checks passed. Building images, applying migrations and restarting the containers." ;;
  result)
    fields="$(jq -n --arg f "$(mark "${FRONTEND:-}")" --arg b "$(mark "${BACKEND:-}")" --arg t "$(mark "${TERRAFORM:-}")" \
      '[{type:"mrkdwn",text:("*frontend-ci*\n"+$f)},{type:"mrkdwn",text:("*backend-ci*\n"+$b)},{type:"mrkdwn",text:("*terraform-ci*\n"+$t)}]')"
    checks_ok=false
    [ "${FRONTEND:-}" = "success" ] && [ "${BACKEND:-}" = "success" ] && [ "${TERRAFORM:-}" = "success" ] && checks_ok=true
    if [ "${GITHUB_EVENT_NAME:-}" = "pull_request" ]; then
      if $checks_ok; then
        icon="✅"; headline="CI passed for ${label}"; sub="The pull request is ready to review and merge."
      else
        icon="❌"; headline="CI failed for ${label}"; sub="Open the workflow run to see the failing check."
      fi
    else
      fields="$(printf '%s' "$fields" | jq --arg d "$(mark "${DEPLOY:-}")" '. + [{type:"mrkdwn",text:("*deploy-to-aws*\n"+$d)}]')"
      if [ "${DEPLOY:-}" = "success" ]; then
        icon="🟢"; headline="${label} is live in production"; sub="The deployment finished and the containers were restarted."
      elif [ "${DEPLOY:-}" = "failure" ]; then
        icon="🔴"; headline="Production deployment of ${label} failed"; sub="Production may be in a partial state. Check the workflow run."
      elif [ "${DEPLOY:-}" = "cancelled" ]; then
        icon="⚪"; headline="Production deployment of ${label} was cancelled"; sub="Nothing further was deployed."
      else
        icon="❌"; headline="Checks failed on ${target}, nothing was deployed"; sub="Production still runs the previous version."
      fi
    fi ;;
  *)
    echo "Unknown stage: $stage"; exit 0 ;;
esac

run_url="${GITHUB_SERVER_URL}/${GITHUB_REPOSITORY}/actions/runs/${GITHUB_RUN_ID}"
commit_url="${GITHUB_SERVER_URL}/${GITHUB_REPOSITORY}/commit/${sha}"
links="<${commit_url}|${sha:0:7}> by ${GITHUB_ACTOR:-unknown} · <${run_url}|workflow run>"
[ -n "$pr_url" ] && links="<${pr_url}|${label}> · ${links}"
[ "$stage" = "result" ] && [ "${GITHUB_EVENT_NAME:-}" != "pull_request" ] && links="${links} · <https://portfolio.lbapps.dev|live site>"

# Same layout as the other report channels: label line, headline, summary, numbers, the item, links.
payload="$(jq -n \
  --arg channel "$SLACK_CHANNEL" --arg text "$icon $headline" \
  --arg kicker "PORTFOLIO · $(printf '%s' "$branch" | tr '[:lower:]' '[:upper:]')" \
  --arg headline "$icon $headline" --arg sub "$sub" --arg what "$what" --arg links "$links" \
  --argjson fields "$fields" \
  '{channel:$channel, text:$text, unfurl_links:false, unfurl_media:false,
    blocks: ([
      {type:"context", elements:[{type:"mrkdwn", text:$kicker}]},
      {type:"header", text:{type:"plain_text", text:$headline[0:150]}},
      {type:"context", elements:[{type:"mrkdwn", text:$sub}]}]
      + (if ($fields|length) > 0 then [{type:"section", fields:$fields}] else [] end)
      + (if $what != "" then [{type:"divider"}, {type:"section", text:{type:"plain_text", text:$what}}] else [] end)
      + [{type:"context", elements:[{type:"mrkdwn", text:$links}]}])}')"

response="$(curl -sS --max-time 20 -X POST https://slack.com/api/chat.postMessage \
  -H "Authorization: Bearer $SLACK_BOT_TOKEN" -H "Content-Type: application/json; charset=utf-8" \
  --data "$payload")" || { echo "Slack was not reachable. The notification was not sent."; exit 0; }
if [ "$(printf '%s' "$response" | jq -r '.ok')" = "true" ]; then
  echo "Posted to Slack: $icon $headline"
else
  echo "Slack refused the notification: $(printf '%s' "$response" | jq -r '.error')"
fi
exit 0
