# Slack notifications of the pipeline

`.github/scripts/notify-slack.sh` posts each stage of the CI/CD pipeline to one Slack channel.
It needs the repository secret `SLACK_BOT_TOKEN` (a bot token with `chat:write`) and the repository
variable `SLACK_DEPLOY_CHANNEL` (the channel ID). Without them every notification is skipped and the
run still passes.

| Stage | Icon | Colour bar | Posted when |
|---|---|---|---|
| CI is running for PR #N | `:ci-running:` | yellow | a pull request is opened or updated |
| CI passed for PR #N | `:ci-passed:` | green | the checks of the pull request pass |
| CI failed for PR #N | `:ci-failed:` | red | a check of the pull request fails |
| PR #N merged into main | `:pr-merged:` | purple | the merge commit is pushed |
| Deploying PR #N to production | `:rocket:` | blue | the checks on main passed and the deploy job starts |
| PR #N is live in production | `:deploy-live:` | green | the deploy job succeeds |
| Production deployment failed | `:deploy-failed:` | red | the deploy job fails |
| Checks failed on main | `:ci-failed:` | red | a check fails after the merge; nothing is deployed |

Each message lists the checks one per line with `:ci-passed:`, `:ci-failed:`, `:ci-running:` or `:ci-skipped:`.

A message about a pull request ends with an **Open PR #N** button. It is a plain link: on a phone it opens the
pull request in the GitHub app, where it can be reviewed and merged. Nothing is merged from Slack. If Slack shows
a warning mark beside the button, the Slack app has no interactivity URL; the link still opens.

## Custom emoji

All icons except `:rocket:` are custom emoji. Add the files of [`slack-emoji/`](slack-emoji/) to the
workspace once (Slack: Customize workspace, Emoji, Add custom emoji) and give each the name of its
file: `ci-running`, `ci-passed`, `ci-failed`, `ci-skipped`, `pr-merged`, `deploy-live`, `deploy-failed`.
Until an emoji exists Slack shows its name as text. The icons were drawn for this project.
