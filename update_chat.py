import re

# 1. Update FloatingChat.tsx to accept isOpen and onToggle
with open('frontend/src/features/chat/FloatingChat.tsx', 'r') as f:
    fc_content = f.read()

fc_content = re.sub(
    r'export function FloatingChat\(\{ projectId, health, onRefresh, onFilter \}: \{.*?\}\) \{.*?const \[isOpen, setIsOpen\] = useState\(true\);',
    'export function FloatingChat({ projectId, health, onRefresh, onFilter, isOpen, setIsOpen }: { projectId: string | null; health: any; onRefresh: () => void; onFilter?: (tech: string[] | null) => void; isOpen: boolean; setIsOpen: (o: boolean) => void; }) {',
    fc_content,
    flags=re.DOTALL
)

# Add key={projectId} to ChatPanel so it reloads!
fc_content = fc_content.replace(
    '<ChatPanel projectId={projectId} health={health} onRefresh={onRefresh} onFilter={onFilter} />',
    '<ChatPanel key={projectId || "home"} projectId={projectId} health={health} onRefresh={onRefresh} onFilter={onFilter} />'
)

with open('frontend/src/features/chat/FloatingChat.tsx', 'w') as f:
    f.write(fc_content)

# 2. Update Portfolio.tsx to hold isOpen state and pass it down
with open('frontend/src/features/portfolio/Portfolio.tsx', 'r') as f:
    p_content = f.read()

# Add isOpen state to Portfolio
if 'const [isChatOpen, setIsChatOpen] = useState(true);' not in p_content:
    p_content = re.sub(
        r'export function Portfolio\(\) \{',
        'export function Portfolio() {\n  const [isChatOpen, setIsChatOpen] = useState(true);',
        p_content
    )

# Update ProjectDetail prop
p_content = p_content.replace(
    '<Route path="/projects/:projectId" element={<ProjectDetail onAsk={() => {}} />} />',
    '<Route path="/projects/:projectId" element={<ProjectDetail onAsk={() => setIsChatOpen(true)} />} />'
)

# Update FloatingChat usage
p_content = p_content.replace(
    '<FloatingChat projectId={projectId ?? projects[0]?.id ?? null} health={health} onRefresh={() => setAttempt(value => value + 1)} onFilter={setActiveFilter} />',
    '<FloatingChat projectId={projectId ?? projects[0]?.id ?? null} health={health} onRefresh={() => setAttempt(value => value + 1)} onFilter={setActiveFilter} isOpen={isChatOpen} setIsOpen={setIsChatOpen} />'
)

with open('frontend/src/features/portfolio/Portfolio.tsx', 'w') as f:
    f.write(p_content)

