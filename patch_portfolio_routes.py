import re

with open("frontend/src/features/portfolio/Portfolio.tsx", "r") as f:
    content = f.read()

# Import AdminLayout and AnalyticsDashboard
content = content.replace(
    "import { FloatingChat } from '../chat/FloatingChat';",
    "import { FloatingChat } from '../chat/FloatingChat';\nimport { AdminLayout, AnalyticsDashboard } from './AdminLayout';"
)

# Remove the old AnalyticsDashboard definition
content = re.sub(
    r'export function AnalyticsDashboard\(\) \{.*?return \(\n\s*<div.*?</div>\n\s*\);\n\}',
    '',
    content,
    flags=re.DOTALL
)

# Update the Routes to use AdminLayout for /admin paths
new_admin_routes = """
          <Route path="/admin/login" element={<Login />} />
          <Route path="/admin" element={<ProtectedRoute><AdminLayout /></ProtectedRoute>}>
            <Route index element={<AdminProjects />} />
            <Route path="analytics" element={<AnalyticsDashboard />} />
            <Route path="profile" element={<ErrorBoundary><AdminProfileEditor /></ErrorBoundary>} />
            <Route path="projects/:id/edit" element={<ErrorBoundary><AdminProjectEditor /></ErrorBoundary>} />
            <Route path="projects/new" element={<ErrorBoundary><AdminProjectEditor /></ErrorBoundary>} />
          </Route>
"""

content = re.sub(
    r'<Route path="/admin/login" element=\{<Login />\} />\s*<Route path="/admin/analytics" element=\{<ProtectedRoute><AnalyticsDashboard /></ProtectedRoute>\} />\s*<Route path="/admin" element=\{<ProtectedRoute><AdminProjects /></ProtectedRoute>\} />\s*<Route path="/admin/profile" element=\{<ProtectedRoute><ErrorBoundary><AdminProfileEditor /></ErrorBoundary></ProtectedRoute>\} />\s*<Route path="/admin/projects/:id/edit" element=\{<ProtectedRoute><ErrorBoundary><AdminProjectEditor /></ErrorBoundary></ProtectedRoute>\} />\s*<Route path="/admin/projects/new" element=\{<ProtectedRoute><ErrorBoundary><AdminProjectEditor /></ErrorBoundary></ProtectedRoute>\} />',
    new_admin_routes.strip(),
    content
)

with open("frontend/src/features/portfolio/Portfolio.tsx", "w") as f:
    f.write(content)

