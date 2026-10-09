with open("backend/app/adapters/inbound/mcp/server.py", "r") as f:
    content = f.read()

import re
content = re.sub(
r'def create_mcp_server\(get_project: GetProject, list_projects: ListProjects = None\) -> FastMCP:',
r'from app.application.use_cases.profile import GetProfile\n\ndef create_mcp_server(get_project: GetProject, list_projects: ListProjects = None, get_profile: GetProfile = None) -> FastMCP:',
content
)

new_tool = """
    if get_profile:
        @server.tool(annotations={"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False})
        async def get_about_profile() -> dict:
            \"\"\"Fetch the developer's full personal profile, including bio, work experience, education, tech stack/skills, and contact information (email, GitHub, LinkedIn). Use this tool whenever the user asks questions about the developer's background, career history, education, or skills.\"\"\"
            profile = await get_profile.execute()
            if not profile:
                return {"message": "Profile not found or not configured."}
            return profile.to_dict()
"""

# Insert before "return server"
content = content.replace("    return server", new_tool + "\n    return server")

with open("backend/app/adapters/inbound/mcp/server.py", "w") as f:
    f.write(content)
