#!/usr/bin/env bash
# Copies the Claude API key from the ignored root .env to the GitHub repository secret
# ANTHROPIC_API_KEY, which the deployment writes into the production host's .env.
# Run it once after putting the key in .env, and again after rotating the key.
# The key is piped to gh on stdin: it is never printed and never part of a command line.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
env_file="${1:-$root/.env}"
[ -f "$env_file" ] || { echo "No env file at $env_file" >&2; exit 1; }

key="$(sed -n 's/^ANTHROPIC_API_KEY=//p' "$env_file" | tail -n 1 | tr -d '"'"'"'\r')"
[ -n "$key" ] || { echo "ANTHROPIC_API_KEY is empty in $env_file" >&2; exit 1; }

repo="$(git -C "$root" remote get-url origin | sed -E 's#.*github.com[:/]##; s#\.git$##')"
printf '%s' "$key" | gh secret set ANTHROPIC_API_KEY --repo "$repo"
echo "ANTHROPIC_API_KEY secret updated for $repo (${#key} characters). It reaches production with the next deployment."
