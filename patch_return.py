import re
with open('backend/app/adapters/inbound/http/routes.py', 'r') as f:
    content = f.read()

content = content.replace("body_html=body_html\n        )", "body_html=body_html\n        )\n        return (await save_project.execute(project)).to_dict()")

with open('backend/app/adapters/inbound/http/routes.py', 'w') as f:
    f.write(content)
