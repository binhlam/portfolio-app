import asyncio
from app.config import Settings
from app.adapters.outbound.ai.gemini import GeminiLanguageModel
from app.application.ports.chat import ToolDefinition

async def test():
    settings = Settings(_env_file="backend/.env")
    model = GeminiLanguageModel(settings.gemini_api_key.get_secret_value(), settings.gemini_model, 30)
    tools = [
        ToolDefinition("search_projects", "search projects", {"type": "object", "properties": {"keyword": {"type": "string"}}}),
        ToolDefinition("get_project", "get project", {"type": "object", "properties": {"project_id": {"type": "string"}}})
    ]
    try:
        res = await model.select_tool("which project related to security?", "li-fung-plm-ai-workflow", tools)
        print(res.calls)
    except Exception as e:
        import traceback
        traceback.print_exc()
    
if __name__ == "__main__":
    asyncio.run(test())
