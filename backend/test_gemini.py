import asyncio
import os
import traceback
from dotenv import load_dotenv
from app.adapters.outbound.ai.gemini import GeminiLanguageModel
from app.application.ports.chat import ToolDefinition

async def main():
    load_dotenv()
    api_key = os.environ.get("GEMINI_API_KEY")
    model = os.environ.get("GEMINI_MODEL")
    timeout = float(os.environ.get("MODEL_TIMEOUT_SECONDS", "30"))
    
    print(f"Key: {api_key}, Model: {model}, Timeout: {timeout}")
    
    gemini = GeminiLanguageModel(api_key=api_key, model=model, timeout_seconds=timeout)
    
    try:
        turn = await gemini.select_tool("What is this project?", "proj_123", [])
        print(turn)
    except Exception as e:
        print(f"Error: {e}")
        traceback.print_exc()
    
if __name__ == "__main__":
    asyncio.run(main())
