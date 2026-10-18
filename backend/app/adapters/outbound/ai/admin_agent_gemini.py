from __future__ import annotations

import logging
from typing import Any

from google import genai
from google.genai import errors, types

from app.application.ports.admin_agent import (
    AdminAgentModelPort,
    AdminAgentModelTurn,
    AdminAgentToolCall,
)
from app.application.ports.chat import ModelUnavailable

logger = logging.getLogger("admin.agent.gemini")

ADMIN_SYSTEM_INSTRUCTION = """You are the Autonomous Admin AI Agent for Thai Binh Lam's Portfolio Platform.
You have direct administrative access via FastMCP tools to:
1. create_draft_project: Create a new project draft with title, category, summary, technologies, and rich article HTML.
2. toggle_archive_project: Archive (hide) or restore an existing project by its slug ID.
3. upload_media_to_s3: Upload an image or architecture diagram from a URL/data URI to AWS S3 & CloudFront CDN, returning a CDN URL.
4. send_admin_alert: Publish an operational summary notification to the site administrator via AWS SNS.

Guidelines:
- Carefully analyze the administrator's command and plan sequential tool calls.
- When drafting a project with a new image, call upload_media_to_s3 FIRST to obtain the edge CDN URL, then embed that CDN URL in the body_html of create_draft_project.
- If requested (or upon executing critical actions), call send_admin_alert to notify the admin email.
- You can call multiple tools across multiple turns. Only produce your final natural language response when all actions are completely executed.
- Always provide a clear, concise reasoning thought explaining your current step before invoking a tool.
- Answer in professional, friendly English, summarizing every mutation executed and linking to created resources.
"""


class AdminAgentGeminiAdapter(AdminAgentModelPort):
    """Adapts Google Gemini Flash API for multi-turn ReAct reasoning and FastMCP tool execution."""

    def __init__(self, api_key: str, models: list[str], timeout_seconds: float = 30.0):
        self.models = models or ["gemini-2.0-flash", "gemini-2.5-flash"]
        self.timeout_seconds = timeout_seconds
        self.client = (
            genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(timeout=int(timeout_seconds * 1000)),
            )
            if api_key
            else None
        )

    async def close(self) -> None:
        if self.client:
            await self.client.aio.aclose()
            self.client.close()

    async def _generate(self, contents: list[Any], config: types.GenerateContentConfig) -> Any:
        if self.client is None or not self.models:
            raise ModelUnavailable(
                "missing_api_key",
                "Admin Agent is not connected. Ensure GEMINI_API_KEY is configured in backend/.env.",
            )

        last_exc = None
        for model in self.models:
            try:
                return await self.client.aio.models.generate_content(
                    model=model,
                    contents=contents,
                    config=config,
                )
            except errors.APIError as exc:
                if exc.code in (401, 403):
                    raise ModelUnavailable("invalid_api_key", "Gemini rejected access. Check the API key.") from exc
                last_exc = exc
                continue
            except Exception as exc:
                last_exc = exc
                continue

        if isinstance(last_exc, errors.APIError):
            if last_exc.code == 429:
                raise ModelUnavailable("quota_exceeded", "Gemini API quota exhausted. Try again later.") from last_exc
            raise ModelUnavailable("provider_error", f"Gemini provider error: {last_exc}") from last_exc

        raise ModelUnavailable("provider_unreachable", f"Gemini unreachable: {last_exc}") from last_exc

    async def react_step(
        self,
        user_command: str,
        history: list[dict[str, Any]],
        available_tools: list[dict[str, Any]],
    ) -> AdminAgentModelTurn:
        """Execute one reasoning turn given the user command and turn history."""
        # Build contents from history
        contents: list[types.Content] = []

        # Initial user command
        contents.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=f"Administrator Command: {user_command}")],
            )
        )

        # Replay conversation history (model assistant calls and tool responses)
        for entry in history:
            role = entry.get("role")
            if role == "model":
                raw_state = entry.get("raw_state")
                if raw_state is not None:
                    if hasattr(raw_state, "candidates") and raw_state.candidates and raw_state.candidates[0].content:
                        contents.append(raw_state.candidates[0].content)
                        continue
                    elif isinstance(raw_state, types.Content):
                        contents.append(raw_state)
                        continue

                parts = []
                if entry.get("thought"):
                    parts.append(types.Part.from_text(text=entry["thought"]))
                for call in entry.get("calls", []):
                    parts.append(
                        types.Part(
                            function_call=types.FunctionCall(
                                id=call.get("id", f"call-{call['name']}"),
                                name=call["name"],
                                args=call["arguments"],
                            )
                        )
                    )
                if entry.get("text"):
                    parts.append(types.Part.from_text(text=entry["text"]))
                contents.append(types.Content(role="model", parts=parts))

            elif role == "tool":
                tool_parts = [
                    types.Part(
                        function_response=types.FunctionResponse(
                            name=entry["name"],
                            id=entry.get("call_id", f"call-{entry['name']}"),
                            response={"result": entry["result"]},
                        )
                    )
                ]
                contents.append(types.Content(role="user", parts=tool_parts))

        # Convert tool definitions to Gemini types.Tool
        func_decls = [
            types.FunctionDeclaration(
                name=tool["name"],
                description=tool["description"],
                parameters_json_schema=tool.get("parameters", {}),
            )
            for tool in available_tools
        ]

        config = types.GenerateContentConfig(
            system_instruction=ADMIN_SYSTEM_INSTRUCTION,
            temperature=0.1,
            max_output_tokens=2048,
            tools=[types.Tool(function_declarations=func_decls)] if func_decls else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="AUTO")
            )
            if func_decls
            else None,
        )

        response = await self._generate(contents, config)
        if not response.candidates or not response.candidates[0].content:
            raise ModelUnavailable("empty_response", "Gemini returned empty candidate.")

        content = response.candidates[0].content
        parts = content.parts or []

        # Parse calls, thought, and text
        calls: list[AdminAgentToolCall] = []
        thought_segments: list[str] = []
        text_segments: list[str] = []

        for part in parts:
            if part.function_call:
                calls.append(
                    AdminAgentToolCall(
                        id=part.function_call.id or f"call-{part.function_call.name}",
                        name=part.function_call.name or "",
                        arguments=dict(part.function_call.args or {}),
                    )
                )
            elif getattr(part, "thought", False):
                thought_segments.append(part.text or "")
            elif part.text:
                if calls:
                    # Text preceding function call is reasoning thought
                    thought_segments.append(part.text)
                else:
                    text_segments.append(part.text)

        thought = "\n".join(t.strip() for t in thought_segments if t.strip())
        final_text = "\n".join(t.strip() for t in text_segments if t.strip())

        prompt_tokens = getattr(response.usage_metadata, "prompt_token_count", 0) or 0
        completion_tokens = getattr(response.usage_metadata, "candidates_token_count", 0) or 0

        return AdminAgentModelTurn(
            thought=thought,
            calls=tuple(calls),
            text=final_text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            raw_state=response,
        )
