import re
with open('backend/app/application/use_cases/answer_project_question.py', 'r') as f:
    content = f.read()

# Replace the restriction
content = re.sub(
    r'if call\.name != "get_project" or call\.arguments != \{"project_id": project_id\}:.*?raise ToolUnavailable\("The model requested a tool or project outside this demo\."\)',
    'if call.name != "get_project":\n                raise ToolUnavailable("The model requested an unknown tool.")',
    content,
    flags=re.DOTALL
)

# Replace the constraint that result.get("id") != project_id
content = re.sub(
    r'if result\.get\("id"\) != project_id:.*?raise ToolUnavailable\("The tool did not return the selected project\."\)',
    'if not result.get("id"):\n                raise ToolUnavailable("The tool did not return a valid project.")',
    content,
    flags=re.DOTALL
)

# And update the URL returned: f"/projects/{project_id}" to f"/projects/{result['id']}"
content = content.replace(
    '{"title": result["title"], "url": f"/projects/{project_id}"}',
    '{"title": result["title"], "url": f"/projects/{result[\'id\']}"}'
)

with open('backend/app/application/use_cases/answer_project_question.py', 'w') as f:
    f.write(content)
