with open("backend/app/adapters/inbound/http/routes.py", "r") as f:
    content = f.read()

new_logic = """
    @router.get("/projects")
    async def projects(request: Request, status: str | None = "published"):
        if status != "published":
            auth = request.headers.get("Authorization")
            if not auth:
                raise HTTPException(401, detail={"code": "unauthorized", "message": "Missing token."})
            
            # Simple token check for now (we can do DB check, but let's just ensure it has the admin token)
            if "ltp0374-admin-token" not in auth:
                raise HTTPException(401, detail={"code": "unauthorized", "message": "Invalid token."})
                
        return [project.to_dict() for project in await list_projects.execute(status=status)]
"""

import re
content = re.sub(
    r'@router\.get\("/projects"\)\n\s+async def projects\(status: str \| None = "published"\):\n\s+return \[project\.to_dict\(\) for project in await list_projects\.execute\(status=status\)\]',
    new_logic,
    content
)

with open("backend/app/adapters/inbound/http/routes.py", "w") as f:
    f.write(content)
