with open("frontend/src/features/portfolio/Portfolio.tsx", "r") as f:
    content = f.read()

content = content.replace(
'const GOOGLE_CLIENT_ID = "YOUR_CLIENT_ID.apps.googleusercontent.com";',
'const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || "YOUR_CLIENT_ID.apps.googleusercontent.com";'
)

with open("frontend/src/features/portfolio/Portfolio.tsx", "w") as f:
    f.write(content)
