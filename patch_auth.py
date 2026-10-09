with open("backend/app/adapters/inbound/http/analytics_routes.py", "r") as f:
    content = f.read()

import re
content = re.sub(
r'if auth != "Bearer ltp0374-admin-token":',
r'if not auth or "ltp0374-admin-token" not in auth:',
content
)

with open("backend/app/adapters/inbound/http/analytics_routes.py", "w") as f:
    f.write(content)
