# Gemini 3.8 Evaluation and Model Failover

**21 October 2026 · Local implementation and live API checks · Production unchanged**

## Decision

The user has selected **Gemini 3.8 Flash as the default for both the visitor chatbot and the Admin Agent**, with Gemini 3.6 Flash as the configured fallback. This supersedes the earlier recommendation to defer model selection pending more comparisons. No further live model benchmarks were requested. The implementation is prepared for PR review; production is unchanged.

Both agents read the same ordered `GEMINI_MODELS` variable. The Python default and `.env.example` now use `gemini-3.8-flash,gemini-3.6-flash`. An explicit environment value remains authoritative, so an existing production `.env` must be updated before deployment if it still names the older primary. No automatic switch is made merely because another model was faster in a benchmark.

The latency observations below remain unchanged. Selecting 3.8 is a user-approved model preference, not a claim that it is faster or that the streaming prototype is ready to ship.

The previously discussed **3.79-second complete answer and 2.88-second first text belong to Gemini 3.6 Flash**, not 3.8. They remain separate experimental observations.

## Measured comparison

The comparison uses the same frozen 11 public articles and public profile, real MCP retrieval, warm Redis, and four questions: education, Python contributions, Kafka implementation, and a backend overview. Each variant has two repetitions per question, for **24 complete turns**. Variant order rotates. There was no concurrent owned load test or build. All 24 returned answers; the cached data path executed no SQL during the measured turns.

| Variant | Complete answer, median | First text at server, median | Longest complete answer | Sample |
|---|---:|---:|---:|---:|
| 3.6 Flash, default thinking | 7.68 s | 7.68 s | 9.83 s | 8 |
| 3.8 Flash, default thinking | 11.07 s | 11.07 s | 16.94 s | 8 |
| 3.8 Flash, low thinking + streaming prototype | 5.89 s | 3.82 s | 37.30 s | 8 |

These are application-use-case timings from a single measurement process, not browser timings or production percentiles. For the 37.30-second education answer, tool selection took 1.62 seconds and the answer-generation call took 35.66 seconds. First visible text arrived at 37.16 seconds. The evidence places the wait in that remote call, but does not distinguish provider queueing, SDK retry, network delay, or internal processing. It would be misleading to omit this sample or attribute it to CPU saturation.

The comparison above predates the bounded-retry and prompt changes below. It used the SDK's existing retry behavior. Do not combine it with the later smoke checks as if they were one unchanged benchmark.

## Accuracy checks

Both 3.8 settings initially generalized a filtered Python result into an unsupported claim that the entire portfolio contained no coursework. The existing 3.6 experiments had shown a similar problem. This is an evidence-scope problem, not proof that one model is universally less accurate.

The visitor policy now explicitly prohibits whole-portfolio absence claims from a filtered or limited result. It tells the model to qualify the lookup's scope. Custom temperature settings were also removed: Google's current guidance says 3.6+ models ignore these settings and may reject them in a future release. Default thinking remains enabled in the running application.

A follow-up through the actual ASGI application and HTTP route used real Gemini 3.8 calls and the frozen public database. Nine requests returned HTTP 200: six evidence answers, two policy refusals, and one validated project-filter action. The three English/Vietnamese Python probes now qualified coursework coverage rather than asserting its absence. The Kafka answer separated Binh's work from the shared team infrastructure and did not claim exactly-once delivery or guaranteed per-product ordering. The unrelated and private-write probes made no tool call.

The six evidence answers took **5.60–14.45 seconds**. This is a short smoke and regression set, not a matched performance comparison or a general accuracy score. Failover does not detect a plausible but factually wrong answer; grounding and answer-quality evaluation remain separate controls.

## Runtime behavior

```mermaid
flowchart TD
    Q[Visitor question] --> P[Try configured primary]
    P --> T[Select one validated public MCP tool]
    T --> C[Reuse cached tool result or load current public data]
    C --> A[Generate grounded answer]
    A --> R[Return complete answer and sources]
    P -. transient failure .-> F[Try next configured model]
    A -. transient failure .-> F
    F --> N[Start a fresh model turn]
    N --> T
    F -. no model or time left .-> E[Return bounded error and release chat slot]
```

The implementation pins each adapter to one model. If a model fails after selecting a tool, the next model starts a fresh turn and selects its own tool. Its provider state and thought signatures are not mixed with the failed model's state. This conservative boundary avoids relying on undocumented cross-model state compatibility. Only public reads can repeat; Redis can satisfy the repeated lookup. The Admin Agent uses the same bounded provider adapter, but keeps its preparation workspace and approval requirements. It stays on the selected model during a preparation request. On a switch, it passes an explicit transcript of completed tool calls and results as data instead of forwarding another model’s signed function history. The host does not re-execute completed tool calls during that conversion. Admin preparation retains its existing 150-second overall deadline and its separately configured provider timeout.

- A transient server error can receive **one short retry with jitter** on the same model. SDK automatic retries are disabled for this adapter to avoid multiplying retry layers.
- Rate limiting, an unavailable model, a timed-out call, or an unusable empty/truncated completion can move to the next configured model. A token-limited response is not presented as a complete answer.
- Invalid credentials, billing errors, invalid requests, and tool-validation failures stop. Unsupported questions remain unsupported; fallback cannot weaken the public tool allowlist.
- Each provider call has a **20-second wall-clock limit**, the whole visitor turn has **50 seconds**, and at most **three distinct configured models** are considered. The total limit can expire before every standby is reached. These are configurable local starting values, not latency guarantees.
- Availability failures put that model into a **30-second per-worker cooldown**, extended by a longer `Retry-After`. Empty/truncated responses do not globally cool down a model because they may be specific to one prompt. After cooldown, a later request tries the primary again.
- Cancellation propagates, attempts have one request identifier, and the trace records model attempts, failure codes, and elapsed time. Errors release the existing two-slot-per-worker admission limit.

This is bounded failover, not a high-availability guarantee. All models share a provider and API project, so account-wide quota, billing, credentials, or network failures may affect every standby. Cooldown is process-local, not a distributed circuit breaker. Availability needs observation over time; a few successful calls cannot establish uptime.

## Configuration

The tested visitor-only setting is:

```dotenv
GEMINI_MODELS=gemini-3.8-flash,gemini-3.6-flash
CHAT_PROVIDER_TIMEOUT_SECONDS=20
CHAT_TOTAL_TIMEOUT_SECONDS=50
CHAT_MODEL_ATTEMPTS=3
CHAT_MODEL_COOLDOWN_SECONDS=30
```

`GEMINI_MODELS` controls both agents. `MODEL_TIMEOUT_SECONDS` remains the Admin Agent provider-call timeout; the visitor-specific timeout and cooldown controls above apply to the public chatbot. Neither flow exposes model reasoning. Keep the API key in ignored configuration.

The production Compose file now includes the private Redis container. Before deploying the reviewed PR, set `GEMINI_MODELS=gemini-3.8-flash,gemini-3.6-flash` and `REDIS_URL=redis://redis:6379/0` in the existing root `.env`, retaining all credentials and other values. The single-file configuration contract remains intact: the PR does not silently override an existing environment. See [deployment notes](Deployment%20Notes.md).

## Verification and evidence

The regression suite covers fresh model state after an answer-stage failure, transient versus permanent errors, timeout/cancellation, all-model exhaustion, cooldown and recovery, long `Retry-After`, SDK retry bounds, truncation, HTTP status codes, and concurrency-slot release. Exact test output is retained in `resilience-tests.txt`.

A live fault injection used a deliberately nonexistent primary ID only in local configuration. The provider returned a real 404; the application restarted with real Gemini 3.6 and returned HTTP 200 in **5.74 seconds**. A second request skipped that failed primary during cooldown and succeeded in **4.17 seconds**. This confirms the integrated fallback path. Server errors, timeout, and quota conditions were covered by controlled tests, not by causing a provider outage.

The raw matrix, follow-up answers, attempt traces, summaries, and manual review are indexed in [the evidence folder](evidence/2026-10-21-chatbot/model-38-summary.json). `model-38-comparison.json` contains the 24-turn matrix; `resilience-live.json` contains nine primary and two fault-injection requests; `model-38-quality-review.json` records the scope findings and decision. The existing evaluation report preserves all earlier 3.6 results.

Official references: [Gemini 3.8 Flash model ID and supported thinking levels](https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash), [Gemini troubleshooting and bounded retry guidance](https://ai.google.dev/gemini-api/docs/troubleshooting), and [thought-signature handling](https://ai.google.dev/gemini-api/docs/generate-content/thought-signatures). Vendor documentation establishes API behavior; the performance values in this note come from local measurements.

The final Admin Agent change was verified with deterministic regression checks, including fallback after a signed tool turn and preservation of approval boundaries. The earlier real-provider fault injection exercised the visitor flow only. No new live Admin Agent comparison was run after the user asked to stop model benchmarking.
