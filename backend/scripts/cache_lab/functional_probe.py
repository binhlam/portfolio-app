"""End-to-end API write -> Redis invalidation -> cross-worker SSE -> fresh read."""

import asyncio
import json
import time

import httpx


async def main():
    base = "http://candidate:8000"
    cookie = {"portfolio_admin_session": "local-cache-lab-test-session"}
    async with httpx.AsyncClient(base_url=base, timeout=10) as client:
        original = (await client.get("/api/projects/lab-project-00")).json()
        for _ in range(5):
            assert (await client.get("/api/projects/lab-project-00")).json() == original
        assert (await client.get("/api/projects/lab-project-23")).status_code == 401
        public_ids = {p["id"] for p in (await client.get("/api/projects")).json()}
        assert not {"lab-project-22", "lab-project-23"} & public_ids
        ready = [asyncio.Event() for _ in range(6)]
        changed = [asyncio.Event() for _ in range(6)]

        async def listen(i):
            async with client.stream("GET", "/api/content/events") as response:
                assert response.status_code == 200
                events = 0
                async for line in response.aiter_lines():
                    if line.startswith("data:"):
                        events += 1
                        if events == 1:
                            ready[i].set()
                        else:
                            changed[i].set()
                            return

        listeners = [asyncio.create_task(listen(i)) for i in range(6)]
        await asyncio.wait_for(asyncio.gather(*(e.wait() for e in ready)), 10)
        edited = dict(original, title=original["title"] + " refreshed")
        started = time.perf_counter()
        saved = await client.put("/api/projects/" + original["id"], json=edited, cookies=cookie)
        assert saved.status_code == 200, saved.text
        await asyncio.wait_for(asyncio.gather(*(e.wait() for e in changed)), 5)
        elapsed = (time.perf_counter() - started) * 1000
        fresh = (await client.get("/api/projects/" + original["id"])).json()
        assert fresh["title"] == edited["title"]
        stale = await client.put("/api/projects/" + original["id"], json=edited, cookies=cookie)
        assert stale.status_code == 409
        restored = dict(fresh, title=original["title"])
        result = await client.put("/api/projects/" + original["id"], json=restored, cookies=cookie)
        assert result.status_code == 200
        await asyncio.gather(*listeners)
        print(
            json.dumps(
                {
                    "sse_clients": 6,
                    "save_to_all_events_ms": elapsed,
                    "public_http_refreshed": True,
                    "draft_hidden": True,
                    "archive_excluded_from_listing": True,
                    "stale_write_rejected": True,
                }
            )
        )


asyncio.run(main())
