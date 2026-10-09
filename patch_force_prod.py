with open("frontend/src/features/portfolio/Portfolio.tsx", "r") as f:
    content = f.read()

import re
content = content.replace(
"{(import.meta.env.DEV || localStorage.getItem('admin-token')) && (",
"{((import.meta.env.DEV && import.meta.env.VITE_FORCE_PROD !== 'true') || localStorage.getItem('admin-token')) && ("
)

with open("frontend/src/features/portfolio/Portfolio.tsx", "w") as f:
    f.write(content)
