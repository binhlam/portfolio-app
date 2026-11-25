"""Read-only REST and real MCP-over-HTTP checks. --live opts into one live model question."""
import argparse
import asyncio
import json
from pathlib import Path

import httpx
from fastmcp import Client


async def main(live: bool):
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", timeout=85) as http:
        health = await http.get("/api/health")
        health.raise_for_status()
        projects = await http.get("/api/projects")
        projects.raise_for_status()
        project = projects.json()[0]
        detail = await http.get(f"/api/projects/{project['id']}")
        detail.raise_for_status()
        async with Client("http://127.0.0.1:8000/mcp/") as client:
            tools = await client.list_tools()
            assert set([tool.name for tool in tools]) == {"get_project", "filter_projects"}
            result = await client.call_tool("get_project", {"project_id": project["id"]})
            assert result.data == detail.json()
        print("PASS: REST and real MCP-over-HTTP return the same PostgreSQL record.")
        print(f"Model configuration: {health.json()['chat']}")
        if live:
            response = await http.post("/api/chat", json={
                "project_id": project["id"], "question": "What did Binh build in this project?",
            })
            response.raise_for_status()
            data = response.json()
            assert data["status"] == "answered"
            steps = [event["step"] for event in data["trace"]]
            # The agent loop may take several lookup rounds; the trace still starts and ends the same way.
            assert steps[:2] == ["discovery", "model_selection"] and steps[-1] == "answer"
            assert "tool_call" in steps and "tool_result" in steps
            target = Path(__file__).resolve().parents[2] / ".local/live-demo.json"
            target.parent.mkdir(exist_ok=True)
            target.write_text(json.dumps(data, indent=2))
            print("PASS: real model selection, MCP call, database result, and final answer.")
            print(data["answer"])
            print("Evidence saved to .local/live-demo.json (ignored by Git).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Send the demo question and curated record to the configured model")
    asyncio.run(main(parser.parse_args().live))

