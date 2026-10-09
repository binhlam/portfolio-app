with open("frontend/src/features/portfolio/Portfolio.tsx", "r") as f:
    content = f.read()

import re

# Remove the fixed positioned button from the page-grid
content = re.sub(
    r'\{?\(\(import\.meta\.env\.DEV && import\.meta\.env\.VITE_FORCE_PROD !== \'true\'\) \|\| localStorage\.getItem\(\'admin-token\'\)\) && \(\n\s*<Link to="/admin" style=\{\{ position: \'fixed\', top: \'16px\', right: \'16px\', zIndex: 1000, background: \'#1890ff\', color: \'white\', padding: \'6px 12px\', borderRadius: \'4px\', textDecoration: \'none\', fontWeight: \'bold\', fontSize: \'14px\', boxShadow: \'0 2px 8px rgba\(0,0,0,0\.15\)\' \}\}>\n\s*Admin Portal\n\s*</Link>\n\s*\)\}?\n',
    '',
    content
)

# Insert the button inside header-actions, BEFORE the Avatar
button_html = """
        {((import.meta.env.DEV && import.meta.env.VITE_FORCE_PROD !== 'true') || localStorage.getItem('admin-token')) && (
          <Link to="/admin" style={{ background: '#1890ff', color: 'white', padding: '6px 12px', borderRadius: '4px', textDecoration: 'none', fontWeight: 'bold', fontSize: '14px', boxShadow: '0 2px 8px rgba(0,0,0,0.15)' }}>
            Admin Portal
          </Link>
        )}
"""

content = re.sub(
    r'<div className="header-actions">',
    '<div className="header-actions">\n' + button_html,
    content
)

with open("frontend/src/features/portfolio/Portfolio.tsx", "w") as f:
    f.write(content)
