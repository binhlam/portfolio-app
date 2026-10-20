"""Paired live Gemini requests. No answer caching and no simulated model latency."""

import asyncio
import json
import time
from pathlib import Path

import httpx


async def main():
    questions = [
        ("What does the public profile say about Python skills? Answer in two sentences.", None),
        ("Describe the cache strategy used in this project in two sentences.", "lab-project-00"),
        (
            "What PostgreSQL evidence is documented in this portfolio? Answer in two sentences.",
            None,
        ),
    ] * 2
    rows = []
    async with httpx.AsyncClient(timeout=90) as c:
        for i, (question, project) in enumerate(questions):
            for name in ["baseline", "candidate"] if i % 2 == 0 else ["candidate", "baseline"]:
                start = time.perf_counter()
                response = await c.post(
                    f"http://{name}:8000/api/chat",
                    json={"question": question, "project_id": project},
                )
                payload = response.json()
                trace = payload.get("trace", payload.get("detail", {}).get("trace", []))
                by_step = {item["step"]: item["elapsed_ms"] for item in trace}
                row = {
                    "pair": i,
                    "variant": name,
                    "question": question,
                    "http_status": response.status_code,
                    "status": payload.get("status"),
                    "total_ms": round((time.perf_counter() - start) * 1000, 2),
                    "discovery_ms": by_step.get("discovery"),
                    "tool_ms": by_step.get("tool_result", 0) - by_step.get("tool_call", 0),
                    "model_selection_ms": by_step.get("model_selection", 0)
                    - by_step.get("discovery", 0),
                    "answer_ms": by_step.get("answer", 0) - by_step.get("tool_result", 0),
                    "request_id": payload.get("request_id"),
                    "trace": trace,
                }
                rows.append(row)
                Path("/results/chat-pairs.json").write_text(json.dumps(rows, indent=2))
                print(
                    json.dumps(
                        {
                            k: v
                            for k, v in row.items()
                            if k not in ["question", "trace", "request_id"]
                        }
                    ),
                    flush=True,
                )
                if response.status_code != 200:
                    print("Stopped live probe after provider or application error.", flush=True)
                    return


asyncio.run(main())
