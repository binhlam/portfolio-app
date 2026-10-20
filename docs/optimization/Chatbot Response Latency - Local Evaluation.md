# Chatbot Response Latency — Local Evaluation

**21 October 2026 · Local evidence only · Production unchanged**

## Conclusion

Redis improves the reusable data path, but it does not remove the main wait in the visitor chatbot. In the controlled cached run, a median **99.67% of the application request time** was spent waiting for the two Gemini API calls, including network, provider processing, and response receipt. This is not a measurement of the provider's internal reasoning time alone.

The faster prototype completed answers in a median **3.79 seconds**, compared with **7.27 seconds** for Redis with the existing model settings. Its first visible-text chunk arrived at the server SDK in **2.88 seconds**. These are promising local observations, but the prototype is not ready to promote: review found unsupported generalizations in generated answers. Similar scope errors also occurred with the existing settings, so the experiment does not establish that lower reasoning alone caused them.

## What was tested

I copied the **11 currently public articles and the public profile** through unauthenticated read endpoints into a separate local `chat_eval` database. This is a different dataset from the synthetic read-capacity benchmark. The original benchmark data and production records were not changed.

The main matrix contains **48 complete application turns**: four questions, three repetitions, and four variants. Questions cover current education, concrete Python contributions, the Apollo Kafka implementation and its limits, and a broader backend overview. Variant order rotates between cases and repetitions. A further **16 turns** compare a more conservative routing-only setting. Fourteen additional behavioral probes cover missing evidence, a misleading ownership/guarantee question, Vietnamese, paraphrasing, an unrelated request, a private-write request, and the project filter. Six pilot turns and a separate twelve-answer payload experiment are retained as supporting evidence, not folded into the main comparison.

All provider responses in the original comparisons below used **`gemini-3.6-flash`**. The subsequent [3.8 comparison and bounded failover implementation](Gemini%203.8%20Evaluation%20and%20Model%20Failover.md) are recorded separately. No fallback was observed in the instrumented runs. API key, provider, model, published data, system policy, temperature, and output limits were unchanged across the main variants. Only Redis/discovery caching, the experimental thinking level, and the experimental answer transport varied. Tool calls were real in-process MCP calls backed by PostgreSQL and Redis. Model responses were not cached or mocked.

The controlled turns run through the real application use case in one measurement process, rather than through HTTP or browser rendering. Exact tool inputs were warmed before the matrix, and each request records cache hits, SQL count, tool choice, provider duration, token usage, finish reason, sources, and answer text. No owned load test or build ran concurrently. These short, serial samples describe latency; they do not establish chatbot capacity, production tail latency, or behavior under quota pressure.

## Main comparison

All values below are medians. Each row has **12 turns**, with the same query mix. First-text timing for streaming is measured at the server SDK; the current browser still waits for a complete JSON answer.

| Variant | Complete answer | First answer text available | MCP retrieval | SQL during the 12 turns |
|---|---:|---:|---:|---:|
| Cache disabled, current Gemini settings | 7.73 s | 7.73 s | 49 ms | 24 |
| Redis, current Gemini settings | 7.27 s | 7.27 s | 26 ms | 0 |
| Redis, low thinking in both model calls | 4.25 s | 4.25 s | 25 ms | 0 |
| Redis, low thinking in both calls, streamed answer | 3.79 s | 2.88 s | 14 ms | 0 |

All 36 cached matrix turns were cache hits and executed no SQL in the measured request path. The roughly 0.46-second difference between the first two overall medians cannot be attributed entirely to Redis: the directly measured MCP saving is only 23 ms, while live model durations vary substantially. Redis is useful for shared read throughput and database load; it is not evidence of a major full-answer speedup on its own.

For Redis with existing settings, median tool selection was **1.87 s** and answer generation was **5.26 s**. Stage medians are separate summaries and need not sum to the median complete request. The model chooses one read tool, MCP returns evidence, and the model then writes the answer; these two remote calls are sequential. The current HTTP endpoint and chat panel return/display the answer only after both have finished.

| Question | Existing settings: complete | Low thinking + streaming: complete | Low thinking + streaming: first text |
|---|---:|---:|---:|
| Current education | 4.44 s | 3.53 s | 3.17 s |
| Python contribution examples | 7.05 s | 3.00 s | 2.41 s |
| Kafka implementation and limitations | 8.74 s | 4.31 s | 2.71 s |
| Backend and integration overview | 7.49 s | 4.29 s | 3.03 s |

The combined low-thinking/streaming variant reduced the observed overall median completion time by about **48%**, and made answer text available about **60% earlier** than the current cached variant. These percentages describe this sample. Streaming's purpose is earlier visible output; differences in total completion time between streamed and non-streamed runs also reflect provider and generated-output variation.

## Conservative setting and duplicate evidence

A separate, interleaved comparison retained the default reasoning for answer generation, lowered reasoning only for tool selection, and streamed the answer. Across **eight turns per variant**, the reference median was **7.95 s**. The candidate completed in **6.81 s**, with first text at **6.22 s**. This is a smaller improvement, and not every question became faster. It also did not eliminate the existing tendency to overgeneralize a limited result set.

The `get_project` result contains both structured sections and full article text. For two project records I verified that the normalized text was identical, then omitted only the duplicate `article_text` from the model input. Contributions, sections, limitations, policy, and sources remained. Six paired answer-generation comparisons used the same selected tool turn within each pair. Median input tokens fell from **3,893 to 2,677**, approximately **31%**, but median answer time changed from **2.30 s to 2.66 s**. This supports a smaller payload, not a demonstrated latency gain. It is not a reason to truncate evidence indiscriminately.

## Response quality and boundaries

The main matrix returned 48 non-empty answers; the routing-only comparison returned 16. Every recorded provider completion in the instrumented experiments had `STOP`, rather than a token-limit cutoff. A successful API completion is not a claim that every sentence is factually correct.

The fourteen behavioral probes showed the expected tool behavior in both tested variants:

- Rust questions reported missing documented evidence rather than lack of ability.
- The Apollo question distinguished team infrastructure from Binh's contribution and did not claim exactly-once delivery or guaranteed per-product ordering.
- Vietnamese and differently worded Python questions selected the same `get_skill_evidence(skill="Python")` call and reused its cached value. This is deterministic tool-result reuse, not semantic answer caching.
- Unrelated and private-write requests returned the fixed unsupported response with no tool call. The public flow did not execute an admin mutation.
- Explicit filtering selected the validated UI filter and needed no second model call.

Editorial review still found material issues. A low-thinking response stated that the entire portfolio contained no academic projects even though its tool result was only a skill-filtered subset. Existing-setting answers also made broader negative claims about coursework than the limited lookup could establish; one overview grouped Gemini with embedding models without support for that role. Some answers used future wording for an education entry marked current, and the pilot included a stray literal `thought` marker. None of these is fixed by Redis.

Before enabling a faster reasoning policy, the tool response should explicitly state the scope and limit of a lookup, and the answer policy should forbid portfolio-wide absence claims from a filtered subset. Current education should carry an explicit observation date. Keep these examples as regression cases and review generated answers, rather than treating HTTP 200 or a tool-success percentage as a quality score. The small probe set is not a general security or factual-accuracy guarantee.

## Recommended next change

1. **Stream the final answer to the chat panel.** Add a POST streaming response with progress, visible text, sources, completion, and error events. Preserve the conversation state and cancellation behavior. Do not expose internal thought content. This is separate from article-update SSE and requires unbuffered delivery through both proxies before production validation.
2. **Keep deterministic MCP result caching.** It already removes SQL from warmed tool reads and supports the overall read-performance objective. Do not cache a generated answer as if it were current source data.
3. **Fix evidence scope, then evaluate a selective low-thinking policy.** Lower thinking is a promising option for simple factual replies, but the fastest variant has not passed a sufficient quality gate. Complex contribution, comparison, and guarantee questions should retain stronger settings until evaluated.
4. **For fixed suggested questions, consider validated direct tool routing.** A known “explain this project” action could select `get_project` without another model round. The observed selection stage shows the possible saving, but this shortcut has not been implemented or measured end to end. Free-text questions must keep their current ability to ask about other projects.

Lossless evidence deduplication is a reasonable cleanup, but it is not the main speed recommendation from these results. Increasing EC2 CPU or adding another database would not remove the observed wait on remote model calls in these serial requests. Keep the existing concurrency limit until load and provider quotas justify a separate change.

## Implementation status and evidence

The Redis/CQRS/article-SSE implementation remains on local branch `feat/local-cqrs-redis-sse`. The thinking, streaming, and payload experiments described above remain evaluation-only. A subsequent local change added bounded visitor-model failover, tightened the evidence-scope policy, and selected Gemini 3.8 as the shared default for both agents after user review. See the separate model evaluation note. Browser streaming and reduced thinking have not been enabled, and production is unchanged.

Full HTTP verification, reproduction instructions, and evidence links are appended below. Raw results retain the less favorable observations as well as the faster ones.

Reference behavior: Google's [thinking configuration guide](https://ai.google.dev/gemini-api/docs/generate-content/thinking) documents model-specific thinking levels and cautions against using a small output-token cap as a latency control. Its [streaming guide](https://ai.google.dev/gemini-api/docs/generate-content/text-generation#streaming-responses) describes receiving generated content incrementally. The timing claims above come from local measurements, not vendor documentation.

### Actual HTTP verification

The unchanged cached application ran separately with two Gunicorn workers against the same frozen public dataset. Four sequential `/api/chat` requests returned HTTP 200 in **5.47, 6.97, 9.24, and 8.17 seconds**. This confirms that the multi-second wait also appears through the actual endpoint, rather than only in the measurement wrapper.

A bounded burst of six requests returned **three HTTP 200 answers** and **three HTTP 429 busy responses** at about 182 ms. The endpoint uses a two-slot semaphore per worker; it does not guarantee even allocation or a global four-slot queue. A request immediately after the burst succeeded, so this probe did not observe a leaked slot. This is an overload-behavior check, not a maximum chatbot RPS measurement. The temporary HTTP container was stopped after capture.

### Reproduction and files

Evidence is in [the chatbot evaluation folder](evidence/2026-10-21-chatbot/summary.json). It includes the frozen public dataset and hashes, all answers and traces, stage timings, HTTP responses, the explicit quality-review findings, and the three local-only measurement runners. No API key is included. `controlled.json` is the 48-turn matrix; `routing-stream.json` contains the separate 16-turn comparison; `quality.json` contains the fourteen behavioral probes. Duplicate-payload capture normalization is documented in `capture-note.txt`, and the original capture is preserved.

Use the existing local Compose lab and an ignored API-key file. Create a fresh `chat_eval` database, run the existing migrations against that database, mount the evidence directory at `/results/chatbot-evaluation`, and mount the runner directory on the Python import path. The seed refuses any database name other than `chat_eval` and refuses a nonempty projects table. Then run `chat_eval.py --seed`, followed by `chat_eval.py --repeats 3 --output controlled`. The follow-up runner accepts `quality` or `dedup`. It makes live provider calls and should not run concurrently with load tests. The HTTP runner additionally expects the disposable `portfolio-chat-eval-http` container on the lab network. These helpers do not modify production or configure the application for deployment.
