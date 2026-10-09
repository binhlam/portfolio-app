import re

with open("frontend/src/features/chat/ChatPanel.tsx", "r") as f:
    content = f.read()

new_examples = """
const EXAMPLES = [
  'Who is Thai Binh Lam?',
  'What is his tech stack and strengths?',
  'What are his career interests or goals?'
];
"""

content = re.sub(
    r'const EXAMPLES = \[\n\s*\'What did Binh build in the project of AI workflow\?\',\n\s*\'What is the Azure DevOps Pipeline Security Scan project about\?\',\n\s*\'What visualization tools were used in the Interactive NYC Airbnb Dashboard\?\'\n\];',
    new_examples.strip(),
    content
)

with open("frontend/src/features/chat/ChatPanel.tsx", "w") as f:
    f.write(content)
