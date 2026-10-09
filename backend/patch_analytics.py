import sys

with open("backend/app/adapters/inbound/http/analytics_routes.py", "r") as f:
    content = f.read()

new_imports = """from fastapi import APIRouter, Request, Depends, HTTPException, UploadFile, File
import httpx
import os
import json
from google import genai
from google.genai import types"""

content = content.replace("from fastapi import APIRouter, Request, Depends, HTTPException\nfrom pydantic import BaseModel\nimport httpx", new_imports + "\nfrom pydantic import BaseModel")

new_route = """
@router.post("/parse-cv")
async def parse_cv(request: Request, file: UploadFile = File(...)):
    auth = request.headers.get("Authorization")
    if auth != "Bearer ltp0374-admin-token":
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    contents = await file.read()
    
    api_key = os.getenv("GEMINI_API_KEY")
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    if not api_key:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY not configured")
        
    client = genai.Client(api_key=api_key)
    
    prompt = \"\"\"
    Extract the following information from the uploaded CV PDF:
    - experience: A list of objects, each with 'period' (e.g. '08/2024 - PRESENT'), 'role', 'company', and 'description' (bullet points or paragraphs).
    - education: A list of objects, each with 'period', 'degree', 'institution', and 'details'.
    - tech_stack: A list of objects, each with 'category' (e.g. 'Programming', 'Databases') and 'items' (a list of strings).
    - name: Full name
    - title: Professional title
    - email: Email address
    - linkedin: LinkedIn URL
    - github: GitHub URL
    
    Respond STRICTLY in JSON format matching this exact structure.
    \"\"\"
    
    try:
        response = await client.aio.models.generate_content(
            model=model,
            contents=[
                types.Part.from_bytes(data=contents, mime_type=file.content_type),
                prompt
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
            )
        )
        
        return json.loads(response.text)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
"""

content = content + "\n" + new_route

with open("backend/app/adapters/inbound/http/analytics_routes.py", "w") as f:
    f.write(content)
