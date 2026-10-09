import re

with open("frontend/src/features/portfolio/AdminLayout.tsx", "r") as f:
    content = f.read()

# Replace the items array
old_items = """items={[
            { key: '/admin', icon: <ProjectOutlined />, label: 'Project Management' },
            { key: '/admin/analytics', icon: <DashboardOutlined />, label: 'Dashboard' },
            { key: '/admin/profile', icon: <UserOutlined />, label: 'Account Profile' },
          ]}"""

new_items = """items={[
            { key: '/admin/analytics', icon: <DashboardOutlined />, label: 'Dashboard' },
            { key: '/admin', icon: <ProjectOutlined />, label: 'Project Management' },
            { key: '/admin/profile', icon: <UserOutlined />, label: 'Account Profile' },
          ]}"""

content = content.replace(old_items, new_items)

with open("frontend/src/features/portfolio/AdminLayout.tsx", "w") as f:
    f.write(content)
