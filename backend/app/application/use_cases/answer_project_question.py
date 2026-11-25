from dataclasses import asdict, dataclass
from time import perf_counter
from urllib.parse import quote
from uuid import uuid4

from app.application.ports.chat import (
    LanguageModel,
    ModelTurn,
    ModelUnavailable,
    ToolCall,
    ToolGateway,
    ToolResult,
    ToolUnavailable,
)

LIMITATION = "This portfolio assistant does not provide services unrelated to Binh's documented work. Ask about his background, skills, project challenges, implementation, outcomes or interview topics."

@dataclass(frozen=True)
class TraceEvent:
    step: str
    label: str
    elapsed_ms: int
    data: dict


@dataclass(frozen=True)
class ChatResult:
    request_id: str
    answer: str
    sources: list[dict]
    trace: list[TraceEvent]
    status: str


class ChatFailure(Exception):
    def __init__(self, code: str, message: str, request_id: str, trace: list[TraceEvent], *, retry_after: float = 0):
        self.code, self.request_id, self.trace = code, request_id, trace
        self.retry_after = retry_after
        super().__init__(message)


class AnswerProjectQuestion:
    """A bounded, read-only agent loop over validated MCP lookups.

    The model may request up to ``max_calls_per_round`` lookups per step for at most
    ``max_rounds`` steps. Every call passes the host allowlist before dispatch; an invalid
    call fails closed. One failed lookup is returned to the model as an error result so it
    can correct an argument; a second failure ends the request. After the last round the
    model must answer from the evidence it already has.
    """

    def __init__(self, model: LanguageModel, tools: ToolGateway, max_rounds: int = 3, max_calls_per_round: int = 3):
        self.model, self.tools = model, tools
        self.max_rounds, self.max_calls_per_round = max_rounds, max_calls_per_round

    async def execute(self, question: str, project_id: str | None = None) -> ChatResult:
        request_id = str(uuid4())
        trace: list[TraceEvent] = []
        start = perf_counter()

        def record(step: str, label: str, data: dict) -> None:
            trace.append(TraceEvent(step, label, round((perf_counter() - start) * 1000), data))

        try:
            definitions = await self.tools.discover()
            if not any(t.name == "get_project" for t in definitions):
                raise ToolUnavailable("The project tool is unavailable.")
            names = {t.name for t in definitions}
            record("discovery", "MCP client discovered the available tools", {
                "operation": "tools/list",
                "transport": "in-process MCP",
                "tools": [asdict(tool) for tool in definitions],
            })
            turn = await self.model.select_tool(question, project_id, definitions)
            record("model_selection", "The model returned its tool selection", {
                "round": 1, "calls": [call_data(call) for call in turn.calls],
            })
            if not turn.calls:
                return ChatResult(request_id, LIMITATION, [], trace, "unsupported")

            if any(call.name == "filter_projects" for call in turn.calls):
                # A UI side effect is never mixed with evidence lookups.
                if len(turn.calls) != 1 or not valid_call("filter_projects", turn.calls[0].arguments):
                    raise ToolUnavailable("This portfolio demo accepts only documented tools and valid arguments.")
                call = turn.calls[0]
                record("Tool call: filter_projects", "Filtering projects via UI", {
                    "operation": "tools/call", "name": call.name, "arguments": call.arguments,
                })
                technologies = call.arguments["technologies"]
                answer = (f"I have filtered the projects for you based on: {', '.join(technologies)}."
                          if technologies else "I have cleared the project filter.")
                return ChatResult(request_id, answer, [], trace, "answered")

            usage = {"prompt_tokens": 0, "cached_tokens": 0, "completion_tokens": 0}

            def count(step: ModelTurn) -> None:
                usage["prompt_tokens"] += step.prompt_tokens
                usage["cached_tokens"] += step.cached_tokens
                usage["completion_tokens"] += step.completion_tokens

            count(turn)
            sources: list[dict] = []
            failures = 0
            rounds = 0
            while turn.calls:
                rounds += 1
                if len(turn.calls) > self.max_calls_per_round:
                    raise ToolUnavailable(
                        f"This portfolio demo supports at most {self.max_calls_per_round} evidence lookups per step."
                    )
                for call in turn.calls:
                    if call.name not in names or call.name == "filter_projects" or not valid_call(call.name, call.arguments):
                        raise ToolUnavailable("This portfolio demo accepts only documented tools and valid arguments.")
                results: list[ToolResult] = []
                for call in turn.calls:
                    record("tool_call", f"MCP client called {call.name}", {
                        "operation": "tools/call", "round": rounds, "name": call.name, "arguments": call.arguments,
                    })
                    try:
                        result = await self.tools.call(call.name, call.arguments)
                    except ToolUnavailable as exc:
                        failures += 1
                        if failures > 1:
                            raise
                        record("tool_error", f"{call.name} failed; the error was returned to the model", {"round": rounds})
                        results.append(ToolResult(call, {"error": str(exc)[:300]}, is_error=True))
                        continue
                    if call.name == "get_project" and (not isinstance(result, dict) or result.get("id") != call.arguments["project_id"]):
                        raise ToolUnavailable("The returned project does not match the requested record.")
                    record("tool_result", f"MCP server returned result for {call.name}", {"round": rounds, "result": result})
                    sources.extend(source_references(result))
                    results.append(ToolResult(call, result))
                allow_tools = rounds < self.max_rounds
                turn = await self.model.continue_turn(turn, results, definitions, allow_tools)
                count(turn)
                if turn.calls and not allow_tools:
                    # The host's round limit is authoritative even if a provider ignores it.
                    turn = ModelTurn((), turn.state, turn.text)
                if turn.calls:
                    record("model_selection", "The model requested more evidence", {
                        "round": rounds + 1, "calls": [call_data(call) for call in turn.calls],
                    })
            answer = turn.text
            if not answer.strip():
                raise ModelUnavailable("empty_response", "The model did not return an answer. Try again.")
            record("answer", "The model answered using the returned records", {"rounds": rounds, "usage": usage})
            return ChatResult(request_id, answer, unique_sources(sources), trace, "answered")
        except ModelUnavailable as exc:
            record("error", "The model request could not be completed", {"code": exc.code})
            raise ChatFailure(exc.code, str(exc), request_id, trace, retry_after=exc.retry_after) from exc
        except ToolUnavailable as exc:
            record("error", "The project lookup could not be completed", {"code": "tool_unavailable"})
            raise ChatFailure("tool_unavailable", str(exc), request_id, trace) from exc


def call_data(call: ToolCall) -> dict:
    return {"name": call.name, "arguments": call.arguments}


def unique_sources(sources: list[dict]) -> list[dict]:
    seen, unique = set(), []
    for source in sources:
        if source["url"] not in seen:
            seen.add(source["url"])
            unique.append(source)
    return unique


def valid_call(name: str, arguments: dict) -> bool:
    """Host allowlist: validate before any MCP dispatch, including the UI filter."""
    if not isinstance(arguments, dict):
        return False
    specs = {
        "get_project": ({"project_id"}, {"project_id"}),
        "search_projects": ({"keyword"}, {"keyword", "limit"}),
        "get_skill_evidence": ({"skill"}, {"skill", "limit"}),
        "filter_projects": ({"technologies"}, {"technologies"}),
        "get_interview_preparation": (set(), {"audience", "topic", "project_id"}),
        "list_portfolio_content": (set(), set()),
        "get_engineering_background": (set(), set()),
        "get_technical_skills": (set(), set()),
        "get_profile_info": (set(), set()),
        "get_contact_info": (set(), set()),
    }
    if name not in specs:
        return False
    required, allowed = specs[name]
    if not required.issubset(arguments) or set(arguments) - allowed:
        return False
    for key, value in arguments.items():
        if key == "limit":
            if type(value) is not int or not 1 <= value <= 20:
                return False
        elif key == "audience":
            if not isinstance(value, str) or value not in {"recruiter", "tech_lead"}:
                return False
        elif key == "technologies":
            if not isinstance(value, list) or len(value) > 20 or any(not isinstance(t, str) or not t.strip() or len(t) > 120 for t in value):
                return False
        elif key == "project_id" and value is None and name == "get_interview_preparation":
            continue
        elif not isinstance(value, str) or not value.strip() or len(value) > (100 if key == "project_id" else 120):
            return False
    return True


def source_references(result) -> list[dict]:
    rows = result if isinstance(result, list) else result.get("sources", []) if isinstance(result, dict) else []
    if isinstance(result, dict) and not rows and "id" in result:
        rows = [result]
    sources, seen = [], set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("title"), str):
            continue
        project_id = row.get("id")
        url = f"/projects/{quote(project_id, safe='')}" if isinstance(project_id, str) and project_id else row.get("url")
        if not isinstance(url, str) or not (url == "/about" or url.startswith("/projects/")) or url in seen:
            continue
        seen.add(url)
        sources.append({"title": row["title"], "url": url})
    return sources
