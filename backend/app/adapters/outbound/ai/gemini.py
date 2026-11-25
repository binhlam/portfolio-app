from dataclasses import dataclass

from google import genai
from google.genai import errors, types

from app.adapters.outbound.ai.prompts import VISITOR_SYSTEM_INSTRUCTION as SYSTEM_INSTRUCTION
from app.application.ports.chat import (
    ModelTurn,
    ModelUnavailable,
    ToolCall,
    ToolDefinition,
    ToolResult,
)

NO_MORE_LOOKUPS = "No more lookups are available. Answer now from the results above and state what is missing."


@dataclass
class GeminiState:
    contents: list[types.Content]


class GeminiLanguageModel:
    def __init__(self, api_key: str, models: list[str], timeout_seconds: float, *, sdk_attempts: int | None = None):
        self.models = models
        self.client = (
            genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(timeout=int(timeout_seconds * 1000), retry_options=types.HttpRetryOptions(attempts=sdk_attempts) if sdk_attempts is not None else None),
            ) if api_key else None
        )

    async def close(self) -> None:
        if self.client:
            await self.client.aio.aclose()
            self.client.close()

    async def _generate(self, contents: list, config: types.GenerateContentConfig):
        if self.client is None or not self.models:
            raise ModelUnavailable(
                "missing_api_key",
                "Chat is not connected yet. Add GEMINI_API_KEY to backend/.env and restart the backend.",
            )
        
        last_exception = None
        for model in self.models:
            try:
                return await self.client.aio.models.generate_content(
                    model=model, contents=contents, config=config,
                )
            except errors.APIError as exc:
                if exc.code in (401, 403):
                    # Invalid API key or permissions; no point trying other models
                    raise ModelUnavailable("invalid_api_key", "Gemini rejected access. Check the API key and project permissions.") from exc
                
                # For 429 (Quota), 404 (Not Found), 503 (Unavailable), 504 (Timeout), we save it and try the next model
                last_exception = exc
                continue
            except Exception as exc:
                last_exception = exc
                continue
                
        # If all models failed, parse the last exception
        if isinstance(last_exception, errors.APIError):
            if last_exception.code == 429:
                code, message = "quota_exceeded", "Gemini's quota is exhausted or temporarily limited on all fallback models. Try again later."
            elif last_exception.code == 404:
                code, message = "model_unavailable", "All configured Gemini models are unavailable. Check GEMINI_MODELS."
            else:
                code, message = "provider_error", "Gemini could not complete this request across any fallback models. Try again later."
            raise ModelUnavailable(code, message) from last_exception
            
        raise ModelUnavailable(
            "provider_unreachable", "Gemini could not be reached in time across any fallback models. Check your connection and try again."
        ) from last_exception

    def _config(self, tools: list[ToolDefinition], allow_tools: bool) -> types.GenerateContentConfig:
        return types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            max_output_tokens=1800,
            tools=[types.Tool(function_declarations=[
                types.FunctionDeclaration(
                    name=tool.name, description=tool.description,
                    parameters_json_schema=tool.input_schema,
                ) for tool in tools
            ])] if tools else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            tool_config=types.ToolConfig(function_calling_config=types.FunctionCallingConfig(
                mode="AUTO" if allow_tools else "NONE",
            )) if tools else None,
        )

    async def _step(self, contents: list, tools: list[ToolDefinition], allow_tools: bool) -> ModelTurn:
        response = await self._generate(contents, self._config(tools, allow_tools))
        if not response.candidates or not response.candidates[0].content:
            raise ModelUnavailable("empty_response", "Gemini did not return a usable response. Try again.")
        content = response.candidates[0].content
        # Keep the complete model content, including thought signatures, for the next round.
        history = [*contents, content]
        parts = content.parts or []
        calls = tuple(
            ToolCall(part.function_call.name or "", dict(part.function_call.args or {}), part.function_call.id or "")
            for part in parts if part.function_call
        )
        text = "\n".join(part.text for part in parts if part.text and not part.thought and not part.function_call)
        usage = response.usage_metadata
        return ModelTurn(
            calls, GeminiState(history), text,
            getattr(usage, "prompt_token_count", 0) or 0, getattr(usage, "candidates_token_count", 0) or 0,
            # Implicit caching: Gemini reports the reused prefix when the system/tools/history prefix matches.
            getattr(usage, "cached_content_token_count", 0) or 0,
        )

    async def select_tool(
        self, question: str, project_id: str | None, tools: list[ToolDefinition]
    ) -> ModelTurn:
        contents = [types.Content(role="user", parts=[types.Part.from_text(
            text=f"Selected project ID: {project_id or 'None'}\nVisitor question: {question}",
        )])]
        return await self._step(contents, tools, allow_tools=True)

    async def continue_turn(
        self, turn: ModelTurn, results: list[ToolResult], tools: list[ToolDefinition], allow_tools: bool
    ) -> ModelTurn:
        state: GeminiState = turn.state
        # All results of one step go back in a single user content, matched by call ID.
        parts = [types.Part(function_response=types.FunctionResponse(
            name=r.call.name, id=r.call.id or None,
            response={"error": r.result} if r.is_error else {"result": r.result},
        )) for r in results]
        if not allow_tools:
            parts.append(types.Part.from_text(text=NO_MORE_LOOKUPS))
        return await self._step([*state.contents, types.Content(role="user", parts=parts)], tools, allow_tools)
