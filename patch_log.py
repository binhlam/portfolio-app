with open("frontend/src/features/portfolio/AdminProfileEditor.tsx", "r") as f:
    content = f.read()

content = content.replace(
"const res = await fetch('/api/analytics/profile', {",
"console.log('Sending token:', localStorage.getItem('admin-token'));\n      const res = await fetch('/api/analytics/profile', {"
)

with open("frontend/src/features/portfolio/AdminProfileEditor.tsx", "w") as f:
    f.write(content)
