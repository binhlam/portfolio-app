with open("frontend/src/features/portfolio/AdminProjects.tsx", "r") as f:
    content = f.read()

import re

new_fetch = """
    fetch('/api/projects?status=', {
      headers: { 'Authorization': `Bearer ${localStorage.getItem('admin-token')}` }
    })
      .then(res => {
        if (!res.ok) {
          if (res.status === 401) {
             navigate('/admin/login');
          }
          return [];
        }
        return res.json();
      })
      .then(data => {
        if (Array.isArray(data)) setProjects(data);
      });
"""

content = re.sub(
    r'fetch\(\'/api/projects\?status=\'\)\n\s*\.then\(res => res\.json\(\)\)\n\s*\.then\(data => setProjects\(data\)\);',
    new_fetch.strip(),
    content
)

with open("frontend/src/features/portfolio/AdminProjects.tsx", "w") as f:
    f.write(content)
