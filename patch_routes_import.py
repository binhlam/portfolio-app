with open("backend/app/adapters/inbound/http/routes.py", "r") as f:
    content = f.read()

content = content.replace("from fastapi import APIRouter, HTTPException", "from fastapi import APIRouter, HTTPException, Request")

with open("backend/app/adapters/inbound/http/routes.py", "w") as f:
    f.write(content)
