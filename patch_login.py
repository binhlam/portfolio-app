with open("backend/app/adapters/inbound/http/analytics_routes.py", "r") as f:
    content = f.read()

import re

new_login_logic = """
    email_found = email
    if credential:
        from google.auth import jwt
        try:
            decoded = jwt.decode(credential, verify=False)
            email_found = decoded.get("email")
        except Exception:
            raise HTTPException(401, "Invalid Google credential")

    if not email_found:
        raise HTTPException(401, "Email not provided")

    from sqlalchemy import select
    from app.adapters.outbound.persistence.models import User
    sessions = request.app.state.sessions
    async with sessions() as session:
        user = await session.scalar(select(User).where(User.email == email_found))
        if user and user.role == "admin":
            return {"token": "ltp0374-admin-token"}
        else:
            raise HTTPException(401, "Unauthorized email or role")
"""

content = re.sub(
    r'email = body\.get\("email"\)\n.*raise HTTPException\(401, "Unauthorized email"\)',
    'email = body.get("email")\n' + new_login_logic,
    content,
    flags=re.DOTALL
)

with open("backend/app/adapters/inbound/http/analytics_routes.py", "w") as f:
    f.write(content)
