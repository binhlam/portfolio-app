with open("frontend/src/features/portfolio/Portfolio.tsx", "r") as f:
    content = f.read()

import re

# Insert a ProtectedRoute component
protected_route_code = """
function ProtectedRoute({ children }: { children: JSX.Element }) {
  if (!localStorage.getItem('admin-token')) {
    return <Navigate to="/admin/login" replace />;
  }
  return children;
}
"""

if "ProtectedRoute" not in content:
    content = content.replace("function About() {", protected_route_code + "\nfunction About() {")

# Add Navigate to imports if missing
if "Navigate," not in content and " Navigate " not in content:
    content = content.replace("Route, Routes, useLocation, useParams", "Navigate, Route, Routes, useLocation, useParams")

# Wrap admin routes in ProtectedRoute
content = re.sub(r'<Route path="/admin" element=\{<AdminProjects />\} />', r'<Route path="/admin" element={<ProtectedRoute><AdminProjects /></ProtectedRoute>} />', content)
content = re.sub(r'<Route path="/admin/analytics" element=\{<AnalyticsDashboard />\} />', r'<Route path="/admin/analytics" element={<ProtectedRoute><AnalyticsDashboard /></ProtectedRoute>} />', content)
content = re.sub(r'<Route path="/admin/profile" element=\{<ErrorBoundary><AdminProfileEditor /></ErrorBoundary>\} />', r'<Route path="/admin/profile" element={<ProtectedRoute><ErrorBoundary><AdminProfileEditor /></ErrorBoundary></ProtectedRoute>} />', content)
content = re.sub(r'<Route path="/admin/projects/:id/edit" element=\{<ErrorBoundary><AdminProjectEditor /></ErrorBoundary>\} />', r'<Route path="/admin/projects/:id/edit" element={<ProtectedRoute><ErrorBoundary><AdminProjectEditor /></ErrorBoundary></ProtectedRoute>} />', content)
content = re.sub(r'<Route path="/admin/projects/new" element=\{<ErrorBoundary><AdminProjectEditor /></ErrorBoundary>\} />', r'<Route path="/admin/projects/new" element={<ProtectedRoute><ErrorBoundary><AdminProjectEditor /></ErrorBoundary></ProtectedRoute>} />', content)

with open("frontend/src/features/portfolio/Portfolio.tsx", "w") as f:
    f.write(content)
