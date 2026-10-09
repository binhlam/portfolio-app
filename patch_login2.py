with open("backend/app/adapters/inbound/http/analytics_routes.py", "r") as f:
    content = f.read()

import re

# Add request parameter if missing
content = re.sub(
    r'async def login\(body: dict\):',
    r'async def login(request: Request, body: dict):',
    content
)

# Fix credential NameError
content = re.sub(
    r'email = body\.get\("email"\)',
    r'email = body.get("email")\n    credential = body.get("credential")',
    content
)

with open("backend/app/adapters/inbound/http/analytics_routes.py", "w") as f:
    f.write(content)
