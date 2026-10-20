"""Small serial write guardrail, not a maximum-write-throughput claim."""

import asyncio
import json
import os
import statistics
import time

import httpx


async def main():
    target = os.environ["TARGET"]
    samples = []
    async with httpx.AsyncClient(
        base_url=target,
        timeout=10,
        cookies={"portfolio_admin_session": "local-cache-lab-test-session"},
    ) as c:
        path = "/api/projects/lab-project-01"
        current = (await c.get(path)).json()
        original = current["summary"]
        for i in range(31):
            current["summary"] = original if i == 30 else original + f" write probe {i}"
            start = time.perf_counter()
            response = await c.put(path, json=current)
            samples.append((time.perf_counter() - start) * 1000)
            assert response.status_code == 200, response.text
            current = response.json()
        print(
            json.dumps(
                {
                    "target": target,
                    "samples": 30,
                    "warm_median_ms": statistics.median(samples[1:]),
                    "warm_p95_ms": sorted(samples[1:])[28],
                    "errors": 0,
                }
            )
        )


asyncio.run(main())
