import re
with open("frontend/vite.config.ts", "r") as f:
    content = f.read()

content = content.replace(
    "proxy: { '/api': 'http://127.0.0.1:8000' }",
    "proxy: { '/api': { target: 'http://127.0.0.1:8000', xfwd: true } }"
)

with open("frontend/vite.config.ts", "w") as f:
    f.write(content)
