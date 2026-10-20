import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import Response, StreamingResponse


def create_content_events_router(cache):
    router = APIRouter()

    @router.get("/api/content/events", include_in_schema=False)
    async def content_events(request: Request):
        if cache is None:
            return Response(status_code=204)

        async def stream():
            queue = asyncio.Queue(maxsize=1)
            cache.listeners.add(queue)
            try:
                # Every connection/reconnection rechecks the current article. No private IDs.
                yield 'retry: 3000\nevent: content_updated\ndata: {"recheck":true}\n\n'
                while not await request.is_disconnected():
                    try:
                        await asyncio.wait_for(queue.get(), timeout=15)
                        yield 'event: content_updated\ndata: {"recheck":true}\n\n'
                    except TimeoutError:
                        yield ": heartbeat\n\n"
            finally:
                cache.listeners.discard(queue)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-store",
                "X-Accel-Buffering": "no",
            },
        )

    return router
