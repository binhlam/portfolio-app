#!/usr/bin/env bash
# Runs on the production host during a deployment: rewrites the AI settings of the env file.
#
#   printf '%s' "$ANTHROPIC_API_KEY" | sync-ai-env.sh /opt/Portfolio/.env
#
# - The Claude API key is read from stdin (never an argument, so it is in no process list or log)
#   and stored as ANTHROPIC_API_KEY. With empty stdin the key already in the file is kept.
# - AI_PROVIDER is set to anthropic.
# - Every setting with GEMINI in its name, and the old single-model setting ANTHROPIC_MODEL, are
#   deleted, so no Gemini key stays on the host.
# The deployment stops here, before any build, when no Claude key is available: the running
# containers keep serving instead of a release that cannot answer.
set -euo pipefail

env_file="${1:?usage: sync-ai-env.sh <env-file>}"
[ -f "$env_file" ] || { echo "sync-ai-env: $env_file not found" >&2; exit 1; }

key="$(cat)"
if [ -z "$key" ]; then
  key="$(sed -n -E 's/^(export +)?ANTHROPIC_API_KEY=//p' "$env_file" | tail -n 1)"
  [ -n "$key" ] || {
    echo "sync-ai-env: no Claude key. Set the ANTHROPIC_API_KEY repository secret (gh secret set ANTHROPIC_API_KEY)." >&2
    exit 1
  }
  echo "sync-ai-env: ANTHROPIC_API_KEY secret is empty; keeping the key already on the host."
fi

umask 077
tmp="$(mktemp "${env_file}.XXXXXX")"
trap 'rm -f "$tmp"' EXIT
# Every setting with GEMINI in its name goes, with or without a leading "export".
status=0
grep -v -E '^(export +)?([A-Z_]*GEMINI[A-Z_]*|AI_PROVIDER|ANTHROPIC_API_KEY|ANTHROPIC_MODEL)=' "$env_file" > "$tmp" || status=$?
# grep exits 1 when it kept no line; anything above that is a read error and must not replace the file.
[ "$status" -le 1 ] || { echo "sync-ai-env: could not read $env_file" >&2; exit 1; }
printf 'AI_PROVIDER=anthropic\nANTHROPIC_API_KEY=%s\n' "$key" >> "$tmp"
chmod --reference="$env_file" "$tmp" 2>/dev/null || chmod 600 "$tmp"
mv "$tmp" "$env_file"
trap - EXIT
echo "sync-ai-env: AI settings written (provider anthropic, Gemini settings removed)."
