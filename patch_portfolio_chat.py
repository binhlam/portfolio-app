import re

with open("frontend/src/features/portfolio/Portfolio.tsx", "r") as f:
    content = f.read()

# Add activeProjectId state
content = content.replace(
    "const [isChatOpen, setIsChatOpen] = useState(true);",
    "const [isChatOpen, setIsChatOpen] = useState(true);\n  const [activeChatProjectId, setActiveChatProjectId] = useState<string | null>(null);"
)

# Rename the url projectId parsing variable to avoid confusion, or just use it
content = content.replace(
    "const projectId = location.pathname.startsWith('/projects/') ? location.pathname.split('/')[2] : null;",
    "const urlProjectId = location.pathname.startsWith('/projects/') ? location.pathname.split('/')[2] : null;\n\n  useEffect(() => {\n    if (location.pathname === '/' || location.pathname === '/about') {\n      setActiveChatProjectId(null);\n    }\n  }, [location.pathname]);"
)

# Update the ProjectDetail route to pass onAsk correctly
content = content.replace(
    '<Route path="/projects/:projectId" element={<ProjectDetail onAsk={() => setIsChatOpen(true)} />} />',
    '<Route path="/projects/:projectId" element={<ProjectDetail onAsk={() => { setIsChatOpen(true); setActiveChatProjectId(urlProjectId); }} />} />'
)

# Update FloatingChat prop
content = content.replace(
    'projectId={projectId ?? projects[0]?.id ?? null}',
    'projectId={activeChatProjectId}'
)

with open("frontend/src/features/portfolio/Portfolio.tsx", "w") as f:
    f.write(content)
