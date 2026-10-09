import re

with open("frontend/src/features/portfolio/AdminLayout.tsx", "r") as f:
    content = f.read()

content = content.replace(
    "{ key: '/admin', icon: <ProjectOutlined />, label: 'Project Management' }",
    "{ key: '/admin/projects', icon: <ProjectOutlined />, label: 'Project Management' }"
)

with open("frontend/src/features/portfolio/AdminLayout.tsx", "w") as f:
    f.write(content)
