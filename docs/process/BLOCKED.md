# Blocked

Questions and steps that only the author can settle. The agent adds an entry and moves on to other work; the author answers in place or does the step, and the agent removes the entry in the next session after acting on it.

Entry format:

```
## <short title> (issue #N or pull request #N)
- Needed from the author: <one decision, or one command to run>
- Why the agent cannot do it: <key, cost, irreversible, public statement, ...>
- What waits on it: <which task or check>
```

## Anthropic key for local live checks (pull request #58)
- Needed from the author: put the key into the ignored root `.env` as `ANTHROPIC_API_KEY=...`.
- Why the agent cannot do it: the agent does not handle keys.
- What waits on it: the live checks of the visitor chat, the Admin Agent and the CV parser. Until then every model test is fixture-based.

## Anthropic key for production (pull request #58)
- Needed from the author: run `scripts/sync_anthropic_key.sh` once before merging; it copies the key from the local `.env` into the GitHub secret `ANTHROPIC_API_KEY`.
- Why the agent cannot do it: the agent does not handle keys.
- What waits on it: the deployment of pull request #58. Without the secret and without a key already on the host, the deployment stops before the build and the running containers stay as they are.
