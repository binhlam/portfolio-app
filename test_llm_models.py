import asyncio
from google import genai
from app.config import Settings
async def test():
    settings = Settings(_env_file="backend/.env")
    client = genai.Client(api_key=settings.gemini_api_key.get_secret_value())
    for model in ["gemini-2.5-flash", "gemini-3.5-flash", "gemini-3.8-flash", "gemini-2.5-pro"]:
        try:
            res = await client.aio.models.generate_content(model=model, contents="hello", config={"http_options": {"timeout": 15000}})
            print(f"{model}: success")
        except Exception as e:
            print(f"{model}: {e}")
if __name__ == "__main__":
    asyncio.run(test())
