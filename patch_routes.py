import re

with open("frontend/src/features/portfolio/Portfolio.tsx", "r") as f:
    content = f.read()

# Update SideNav
content = content.replace(
    '<NavLink to="/" end><HomeOutlined /> Projects</NavLink>',
    '<NavLink to="/projects"><HomeOutlined /> Projects</NavLink>'
)

# Replace the Route block
old_routes = """<Routes>
          <Route path="/" element={<Home projects={activeFilter ? projects.filter(p => p.technologies.some(t => activeFilter.includes(t)) || p.summary.toLowerCase().includes(activeFilter[0]?.toLowerCase() ?? '')) : projects} />} />
          <Route path="/projects/:projectId" element={<ProjectDetail onAsk={() => { setIsChatOpen(true); setActiveChatProjectId(urlProjectId); }} />} />
          <Route path="/about" element={<About />} />
          <Route path="/admin/login" element={<Login />} />
          <Route path="/admin" element={<ProtectedRoute><AdminLayout /></ProtectedRoute>}>
            <Route index element={<AdminProjects />} />
            <Route path="analytics" element={<AnalyticsDashboard />} />
            <Route path="profile" element={<ErrorBoundary><AdminProfileEditor /></ErrorBoundary>} />
            <Route path="projects/:id/edit" element={<ErrorBoundary><AdminProjectEditor /></ErrorBoundary>} />
            <Route path="projects/new" element={<ErrorBoundary><AdminProjectEditor /></ErrorBoundary>} />
          </Route>
          <Route path="*" element={<div className="not-found"><h1>Page not found</h1><Link to="/">Return to projects</Link></div>} />
        </Routes>"""

new_routes = """<Routes>
          <Route path="/" element={<Navigate to="/about" replace />} />
          <Route path="/projects" element={<Home projects={activeFilter ? projects.filter(p => p.technologies.some(t => activeFilter.includes(t)) || p.summary.toLowerCase().includes(activeFilter[0]?.toLowerCase() ?? '')) : projects} />} />
          <Route path="/projects/:projectId" element={<ProjectDetail onAsk={() => { setIsChatOpen(true); setActiveChatProjectId(urlProjectId); }} />} />
          <Route path="/about" element={<About />} />
          <Route path="/admin/login" element={<Login />} />
          <Route path="/admin" element={<ProtectedRoute><AdminLayout /></ProtectedRoute>}>
            <Route index element={<Navigate to="/admin/analytics" replace />} />
            <Route path="projects" element={<AdminProjects />} />
            <Route path="analytics" element={<AnalyticsDashboard />} />
            <Route path="profile" element={<ErrorBoundary><AdminProfileEditor /></ErrorBoundary>} />
            <Route path="projects/:id/edit" element={<ErrorBoundary><AdminProjectEditor /></ErrorBoundary>} />
            <Route path="projects/new" element={<ErrorBoundary><AdminProjectEditor /></ErrorBoundary>} />
          </Route>
          <Route path="*" element={<div className="not-found"><h1>Page not found</h1><Link to="/">Return to projects</Link></div>} />
        </Routes>"""

# We need to make sure Navigate is imported if not already.
# It is imported since ProtectedRoute uses it!

content = content.replace(old_routes, new_routes)

# Wait, in the layout, the "Admin Portal" link is `<Link to="/admin">Admin Portal</Link>`.
# This is fine, because `/admin` will redirect to `/admin/analytics`.

with open("frontend/src/features/portfolio/Portfolio.tsx", "w") as f:
    f.write(content)

