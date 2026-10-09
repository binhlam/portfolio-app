import asyncio
from google import genai
from app.config import Settings
settings = Settings(_env_file="backend/.env")
client = genai.Client(api_key=settings.gemini_api_key.get_secret_value())
for m in client.models.list():
    if 'gemini' in m.name:
        print(m.name)
