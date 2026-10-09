with open("frontend/src/features/portfolio/Portfolio.tsx", "r") as f:
    content = f.read()

import re
content = re.sub(
r'<Link to="/admin" style=\{\{ position: \'fixed\', top: \'16px\', right: \'16px\', zIndex: 1000, background: \'#1890ff\', color: \'white\', padding: \'6px 12px\', borderRadius: \'4px\', textDecoration: \'none\', fontWeight: \'bold\', fontSize: \'14px\', boxShadow: \'0 2px 8px rgba\(0,0,0,0\.15\)\' \}\}>Admin Portal<\/Link>',
r"""{(import.meta.env.DEV || localStorage.getItem('admin-token')) && (
        <Link to="/admin" style={{ position: 'fixed', top: '16px', right: '16px', zIndex: 1000, background: '#1890ff', color: 'white', padding: '6px 12px', borderRadius: '4px', textDecoration: 'none', fontWeight: 'bold', fontSize: '14px', boxShadow: '0 2px 8px rgba(0,0,0,0.15)' }}>
          Admin Portal
        </Link>
      )}""",
content
)

with open("frontend/src/features/portfolio/Portfolio.tsx", "w") as f:
    f.write(content)
