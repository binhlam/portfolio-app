from fastapi import APIRouter, HTTPException, Query, Request, Response

from app.adapters.inbound.http.admin_session import COOKIE_NAME, require_admin_session
from app.adapters.inbound.http.visitor_identity import get_country_from_ip, visitor_ip
from app.adapters.outbound.persistence.visitor_chat import (
    delete_chat,
    exclude_ip,
    read_chats,
    record_chat,
)

router = APIRouter(prefix="/api/admin/visitor-chat")


async def capture_chat(request, *, question, answer, status, source, project_id):
    ip = visitor_ip(request)
    if not ip or not hasattr(request.app.state, "sessions"):
        return
    if request.cookies.get(COOKIE_NAME):
        try:
            await require_admin_session(request)
        except HTTPException as exc:
            if exc.status_code != 401:
                return
        except Exception:
            return
        else:
            return
    await record_chat(request.app.state.sessions, ip=ip, country_lookup=get_country_from_ip,
                      question=question, answer=answer, status=status, source=source, project_id=project_id)


@router.post("/exclude-current-ip")
async def exclude_current_ip(request: Request, response: Response):
    await require_admin_session(request)
    response.headers["Cache-Control"] = "no-store"
    ip = visitor_ip(request)
    await exclude_ip(request.app.state.sessions, ip)
    return {"excluded": bool(ip), "local": ip is None}


@router.get("")
async def history(request: Request, response: Response,
                  page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    await require_admin_session(request)
    response.headers["Cache-Control"] = "no-store"
    return await read_chats(request.app.state.sessions, page=page, page_size=page_size)


@router.delete("/{event_id}", status_code=204)
async def remove(request: Request, event_id: str):
    await require_admin_session(request)
    if not await delete_chat(request.app.state.sessions, event_id):
        raise HTTPException(404, "Conversation not found")
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
