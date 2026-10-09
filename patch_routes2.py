with open("backend/app/adapters/inbound/http/analytics_routes.py", "r") as f:
    content = f.read()

content = content.replace(
'model = settings.gemini_models[0] if settings.gemini_models else "gemini-2.5-flash"',
'model = settings.gemini_models.split(",")[0] if settings.gemini_models else "gemini-2.5-flash"'
)

with open("backend/app/adapters/inbound/http/analytics_routes.py", "w") as f:
    f.write(content)

with open("backend/restore_db.py", "r") as f:
    content = f.read()

content = content.replace(
'model=settings.gemini_models[0]',
'model=settings.gemini_models.split(",")[0]'
)

with open("backend/restore_db.py", "w") as f:
    f.write(content)

