#!/usr/bin/env bash
# Post one pipeline event to Slack. Every stage has its own icon and colour bar so the channel reads as a timeline:
#   ci-started   :ci-running:     checks are running for a pull request
#   merged       :pr-merged:      a pull request was merged, checks run before the deployment
#   deploying    :rocket:         checks passed, the deployment to production has started
#   result       :ci-passed: :ci-failed:        checks of a pull request passed or failed
#                :deploy-live: :deploy-failed:  the production deployment succeeded or failed
# The icons are custom emoji of the Slack workspace (see docs/slack-notifications.md); only :rocket: is built in.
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

# One line per check, as in the checks list of a pull request.
line() {
  case "$2" in
    success) echo ":ci-passed:  *$1*  passed" ;;
    failure) echo ":ci-failed:  *$1*  failed" ;;
    cancelled) echo ":ci-skipped:  *$1*  cancelled" ;;
    skipped) echo ":ci-skipped:  *$1*  skipped" ;;
    running) echo ":ci-running:  *$1*  running" ;;
    *) echo ":ci-skipped:  *$1*  waiting" ;;
  esac
}
checks() {
  printf '%s\n%s\n%s' "$(line frontend-ci "$1")" "$(line backend-ci "$2")" "$(line terraform-ci "$3")"
}

YELLOW="#d4a72c"; GREEN="#1f883d"; RED="#cf222e"; PURPLE="#8250df"; BLUE="#0969da"
case "$stage" in
  ci-started)
    icon=":ci-running:"; color="$YELLOW"; headline="CI is running for ${label}"
    sub="Nothing is deployed from a pull request."
    lines="$(checks running running running)" ;;
  merged)
    icon=":pr-merged:"; color="$PURPLE"; headline="${label} merged into ${target}"
    [ -z "$pr_number" ] && headline="${label} pushed to ${target}"
    sub="Checks run once more on ${target}. The deployment starts when they pass."
    lines="$(checks running running running)
$(line deploy-to-aws waiting)" ;;
  deploying)
    icon=":rocket:"; color="$BLUE"; headline="Deploying ${label} to production"
    sub="Building images, applying migrations and restarting the containers."
    lines="$(checks success success success)
$(line deploy-to-aws running)" ;;
  result)
    lines="$(checks "${FRONTEND:-}" "${BACKEND:-}" "${TERRAFORM:-}")"
    checks_ok=false
    [ "${FRONTEND:-}" = "success" ] && [ "${BACKEND:-}" = "success" ] && [ "${TERRAFORM:-}" = "success" ] && checks_ok=true
    if [ "${GITHUB_EVENT_NAME:-}" = "pull_request" ]; then
      if $checks_ok; then
        icon=":ci-passed:"; color="$GREEN"; headline="CI passed for ${label}"; sub="The pull request is ready to review and merge."
      else
        icon=":ci-failed:"; color="$RED"; headline="CI failed for ${label}"; sub="Open the workflow run to see the failing check."
      fi
    else
      lines="${lines}
$(line deploy-to-aws "${DEPLOY:-}")"
      if [ "${DEPLOY:-}" = "success" ]; then
        icon=":deploy-live:"; color="$GREEN"; headline="${label} is live in production"; sub="The deployment finished and the containers were restarted."
      elif [ "${DEPLOY:-}" = "failure" ]; then
        icon=":deploy-failed:"; color="$RED"; headline="Production deployment of ${label} failed"; sub="Production may be in a partial state. Check the workflow run."
      elif [ "${DEPLOY:-}" = "cancelled" ]; then
        icon=":ci-skipped:"; color="#6e7781"; headline="Production deployment of ${label} was cancelled"; sub="Nothing further was deployed."
      else
        icon=":ci-failed:"; color="$RED"; headline="Checks failed on ${target}, nothing was deployed"; sub="Production still runs the previous version."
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

# Label line and headline as in the other report channels; the details sit behind a colour bar.
# A pull request gets an "Open PR" button: on a phone it opens the pull request in the GitHub app.
payload="$(jq -n \
  --arg channel "$SLACK_CHANNEL" --arg text "$headline" --arg color "$color" \
  --arg kicker "PORTFOLIO · $(printf '%s' "$branch" | tr '[:lower:]' '[:upper:]')" \
  --arg headline "$icon  $headline" --arg sub "$sub" --arg lines "$lines" --arg what "$what" --arg links "$links" \
  --arg pr_url "$pr_url" --arg pr_label "$label" \
  '{channel:$channel, text:$text, unfurl_links:false, unfurl_media:false,
    blocks: [
      {type:"context", elements:[{type:"mrkdwn", text:$kicker}]},
      {type:"header", text:{type:"plain_text", text:$headline[0:150], emoji:true}}],
    attachments: [{color:$color, fallback:$text, blocks: (
      (if $what != "" then [{type:"section", text:{type:"mrkdwn", text:("*" + ($what | gsub("&";"&amp;") | gsub("<";"&lt;") | gsub(">";"&gt;")) + "*\n" + $sub)}}]
       else [{type:"section", text:{type:"mrkdwn", text:$sub}}] end)
      + [{type:"section", text:{type:"mrkdwn", text:$lines}},
         {type:"context", elements:[{type:"mrkdwn", text:$links}]}]
      + (if $pr_url != "" then [{type:"actions", elements:[{type:"button", action_id:"open_pr", url:$pr_url,
           text:{type:"plain_text", text:("Open " + $pr_label), emoji:true}}]}] else [] end))}]}')"

response="$(curl -sS --max-time 20 -X POST https://slack.com/api/chat.postMessage \
  -H "Authorization: Bearer $SLACK_BOT_TOKEN" -H "Content-Type: application/json; charset=utf-8" \
  --data "$payload")" || { echo "Slack was not reachable. The notification was not sent."; exit 0; }
if [ "$(printf '%s' "$response" | jq -r '.ok')" = "true" ]; then
  echo "Posted to Slack: $headline ($(printf '%s' "$response" | jq -r '.ts'))"
else
  echo "Slack refused the notification: $(printf '%s' "$response" | jq -r '.error')"
fi
exit 0
