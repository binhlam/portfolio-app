with open("backend/app/bootstrap.py", "r") as f:
    content = f.read()

import re

# Add import
if "PostgresProfileRepository" not in content:
    content = content.replace("PostgresProjectRepository", "PostgresProjectRepository, PostgresProfileRepository")
if "GetProfile" not in content:
    content = content.replace("app.application.use_cases.projects import", "app.application.use_cases.profile import GetProfile\nfrom app.application.use_cases.projects import")

# Add instantiation
if "profile_repository =" not in content:
    content = content.replace(
        "get_project = GetProject(repository)",
        "profile_repository = PostgresProfileRepository(async_sessionmaker(engine, expire_on_commit=False))\n    get_profile = GetProfile(profile_repository)\n    get_project = GetProject(repository)"
    )

# Inject to mcp
content = content.replace(
    "mcp = create_mcp_server(get_project, list_projects)",
    "mcp = create_mcp_server(get_project, list_projects, get_profile)"
)

with open("backend/app/bootstrap.py", "w") as f:
    f.write(content)
