with open("frontend/src/features/portfolio/AdminProfileEditor.tsx", "r") as f:
    content = f.read()

import re
content = re.sub(
r'<Form\.Item \{\.\.\.restField\} name=\{\[name, \'description\'\]\} label="Description" style=\{\{ marginBottom: 0 \}\}>\s*<Input\.TextArea rows=\{3\} placeholder="Job description\.\.\." \/>\s*<\/Form\.Item>',
"",
content
)

with open("frontend/src/features/portfolio/AdminProfileEditor.tsx", "w") as f:
    f.write(content)

with open("frontend/src/features/portfolio/Portfolio.tsx", "r") as f:
    content = f.read()

content = re.sub(
r'<span className="muted" style=\{\{ whiteSpace: \'pre-wrap\' \}\}>\{exp\.description\}<\/span>',
"",
content
)

with open("frontend/src/features/portfolio/Portfolio.tsx", "w") as f:
    f.write(content)
