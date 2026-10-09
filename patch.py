with open("frontend/src/features/portfolio/AdminProfileEditor.tsx", "r") as f:
    content = f.read()

content = content.replace(
"""              <Form.Item name="resume_url" label="Resume URL (e.g. /resume.pdf)" style={{ marginBottom: '12px' }}>
                <Input />
              </Form.Item>""",
""
)
with open("frontend/src/features/portfolio/AdminProfileEditor.tsx", "w") as f:
    f.write(content)

with open("frontend/src/features/portfolio/Portfolio.tsx", "r") as f:
    content = f.read()

content = content.replace(
"""            {profile.resume_url && (
              <Button type="primary" icon={<DownloadOutlined />} href={profile.resume_url} target="_blank" style={{ borderRadius: '6px' }}>
                Resume
              </Button>
            )}""",
""
)
with open("frontend/src/features/portfolio/Portfolio.tsx", "w") as f:
    f.write(content)
