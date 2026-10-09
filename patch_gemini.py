import re
with open('backend/app/adapters/outbound/ai/gemini.py', 'r') as f:
    content = f.read()

content = content.replace(
    'def select_tool(\n        self, question: str, project_id: str, tools: list[ToolDefinition]\n    )',
    'def select_tool(\n        self, question: str, project_id: str | None, tools: list[ToolDefinition]\n    )'
)
content = content.replace(
    'text=f"Selected project ID: {project_id}\\nVisitor question: {question}"',
    'text=f"Selected project ID: {project_id or \'None\'}\\nVisitor question: {question}"'
)

with open('backend/app/adapters/outbound/ai/gemini.py', 'w') as f:
    f.write(content)
